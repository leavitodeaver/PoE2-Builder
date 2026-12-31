"""Condition sources (PLAN.md §5.4): look for the cheapest source of each condition worth having,
instead of stumbling on one.

The other blocks score their moves with PoB what-ifs, which can't see a condition a move would
switch on: the resolver needs the move committed to find its evidence, so a source that does
nothing else never wins there. This block works from the other end. Each condition that is off
and has a possible source is valued with a what-if: its config option on, and any stat set it
allows (conditions.STAT_SET_NEEDS) chosen. For each condition worth at least MIN_GAIN, the
cheapest untried source of each kind is tried for real (commit, resolve, score):
- persistent: a persistent skill whose description is evidence, within spare Spirit (the one whose
  what-if scores best)
- passive: the nearest main-tree node with an evidence line, its path allocated; when no points are
  left, the weakest branches make room, and leftover points regrow
- affix: a slot's rare rebuilt around an evidence affix (the slot where that affix alone scores best)
- jewel: a rare jewel built around an evidence affix, in the allocated socket where it scores best
Supports get the same treatment inside the supports block (Gems.discover). For a condition read
from PoB's numbers (enough ignite chance), only sources whose what-if passes the resolver's test
are tried. The best trial that switched the condition on is kept if the build scores higher than
before. Nothing is assumed: a trial counts only once the resolver finds the evidence in the
committed build. Passives kept this way are protected from pruning (Tree.sources).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass

from builder import clock
from builder.search import fine_turns
from builder.search.conditions import (CHARGE_OVERRIDES, CONDITIONS, EVIDENCE_FIELDS, STAT_SET_NEEDS, Condition, Conditions,
                                       charges_reaching)
from builder.search.context import GEM_QUALITY, gem_group_limit
from builder.search.flasks import is_flask_slot
from builder.search.gems import PERSISTENT_LABEL, Gems, entry_levels
from builder.search.jewels import JEWEL_BASES, Jewels
from builder.search.objective import number
from builder.search.rares import rare_text
from builder.search.state import EPSILON, Build

MIN_GAIN = 0.01  # what-if score gain (about 1% damage) that makes a condition worth a source
CONDITIONS_PER_ROUND = 3  # the most valuable conditions looked for per round
PASSIVE_REACH = 12  # farthest main-tree node (in points) considered as a source
STAT_SCREEN = 12  # nearest candidates screened with PoB's numbers, for conditions decided by them
NEEDED_BY_STAT_SETS = {var for _, var in STAT_SET_NEEDS if var}
# (SEARCHB30) Sources.worth values a charge kind the build holds none of yet (POE2_SEARCH_NEW_CHARGE_WORTH, ON; "0" off:
# skipped as before)
NEW_CHARGE_WORTH = os.environ.get("POE2_SEARCH_NEW_CHARGE_WORTH", "1") != "0"
# (SEARCHB31; AUDIT89 A67-203) the what-if for a charge kind the build holds none of runs only where the build USES that
# kind: a gem of the build (its description or skill types) or a line of its items / tree / jewels names it, or names
# charges of no kind. Charges "do not grant any inherent benefits, but can be consumed to fuel many skills and other
# effects" (checked: the game's KeywordPopups "Charges"; PoB adds no per-charge base mod, CalcSetup / Misc), so a build
# naming none gains nothing from them and the what-if (2 recalcs a kind a round) is spent for nothing.
# POE2_SEARCH_CHARGE_USE_GATE=0: every build, as before.
CHARGE_USE_GATE = os.environ.get("POE2_SEARCH_CHARGE_USE_GATE", "1") != "0"
_CHARGE_KINDS = ("Power", "Frenzy", "Endurance")


def charge_kinds_used(texts, skill_types=()) -> set[str]:
    """(SEARCHB31) The charge kinds (CHARGE_OVERRIDES' values) the build's texts / skill types use: a line naming
    "<kind> Charge(s)" uses that kind; a line naming Charges with no kind ("consume all your Charges") uses every kind;
    a skill type "...<kind>Charges..." or "ConsumesCharges" likewise."""
    import re

    used: set[str] = set()
    for text in texts:
        t = str(text or "")
        if not re.search(r"\bcharges?\b", t, re.I):
            continue
        named = {k for k in _CHARGE_KINDS if re.search(rf"\b{k}\b[^.]*?\bcharges?\b|\b{k}\s+charges?\b", t, re.I)}
        if named:
            used |= named
        elif not re.search(r"\b(Infusion|Flask|Charm|Spirit|Abyssal|Rage|Remnant|Glory|Volatility|Charged)\w*", t, re.I):
            used |= set(_CHARGE_KINDS)  # (charges of no named kind)
    for st in skill_types:
        st = str(st or "")
        named = {k for k in _CHARGE_KINDS if f"{k}Charge" in st}
        used |= named or (set(_CHARGE_KINDS) if st == "ConsumesCharges" else set())
    return used


@dataclass
class Trial:
    kind: str
    key: object
    label: str
    apply: Callable[[float], bool]  # commit it (by the deadline); False if it couldn't be done
    keep: Callable[[], None] = lambda: None  # after it's kept


def _kept_reading(sources: Any) -> dict:
    """What the line's turns have read of this step on the build as it is now (fine_turns.trials_read); off, an empty one that
    nothing keeps, and the gems aren't asked."""
    return fine_turns.trials_read(sources.gems, "sources", sources.build.score) if fine_turns.on() else {}


class Sources:
    def __init__(self, build: Build, conditions: Conditions, gems: Gems, tree, gear, jewels: Jewels,
                 resolve: Callable[[], bool]) -> None:
        self.build = build
        self.ctx = build.ctx
        self.conditions = conditions
        self.gems = gems
        self.tree = tree
        self.gear = gear
        self.jewels = jewels
        self.resolve = resolve
        self.tried: set[tuple[str, str, object]] = set()  # (condition, kind, source) tried since the last kick
        self.kept: list[str] = []  # what the block added, for the result
        self._possible: dict[str, bool] = {}

    def forget(self) -> None:
        """After a kick the build is different enough to try everything again."""
        self.tried.clear()
        fine_turns.forget(self.gems, "sources")

    # Candidates ---------------------------------------------------------------------------------

    def sources(self, condition: Condition, text: str) -> bool:
        return self.conditions.could_source(condition, text)

    def required(self, condition: Condition) -> Callable:
        return lambda affix: any(self.sources(condition, line) for line in affix.lines)

    def possible(self, condition: Condition) -> bool:
        """Does the game data hold any source of a kind this block tries? (Fixed for a search.)"""
        if condition.var not in self._possible:
            ctx = self.ctx
            gems = (ctx.gems[n].get("description") or "" for n in ctx.persistent_candidates)
            lines = (line for node in ctx.data.tree["nodes"] if not node.get("ascendancy")
                     for line in node.get("stats") or [])
            affixes = (line for mod in self.gear.pools.mods + self.jewels.pools.mods
                       for key, line in mod.items() if key.isdigit())
            self._possible[condition.var] = any(self.sources(condition, text) for source in (gems, lines, affixes)
                                                for text in source)
        return self._possible[condition.var]

    def enabling(self, condition: Condition, method: str, cases: list[dict], **kwargs) -> list[bool]:
        """For a condition decided by PoB's numbers: which what-ifs pass the resolver's test."""
        if condition.stat is None or not cases:
            return [True] * len(cases)
        results = self.build.call(method, cases=cases, fields=EVIDENCE_FIELDS, fullDPS=self.build.objective.full,
                                  **kwargs)["results"]
        return [bool(condition.stat(stats)) for stats in results]

    def persistent_trials(self, condition: Condition) -> list[Trial]:
        build, gems = self.build, self.gems
        groups = build.groups()
        if len([g for g in groups if not g["fromItem"]]) >= gem_group_limit(build) or not build.stats.get("Spirit"):
            return []
        present = {g["name"] for group in groups for g in group["gems"]}
        left = gems.budget_left()
        fit: dict = {}
        names = [n for n in self.ctx.persistent_candidates
                 if n not in present and gems.affordable(n, 0.0, left) and gems.usable(n)
                 and gems.weapon_fits(n, fit)  # (MISSING11 U167)
                 and self.sources(condition, self.ctx.gems[n].get("description") or "")]
        levels = entry_levels(build, names)  # (SEARCHB50: as they would go in)
        cases = [{"newGroup": [n], "level": levels[n], "quality": GEM_QUALITY} for n in names]
        if not cases:
            return []
        floor = max(0, self.ctx.request.floors.spare_spirit or 0)
        scored = build.gem_deltas(cases, skip_ehp=False)
        passing = self.enabling(condition, "gemDeltas", cases, skipEHP=True)
        ranked = sorted(((score, name) for (score, stats), name, ok in zip(scored, names, passing)
                         if ok and isinstance(spirit := stats.get("SpiritUnreserved"), (int, float)) and spirit >= floor),
                        key=lambda x: -x[0])

        def apply(name: str) -> bool:
            build.set_group(gems=Gems.gem_list([name]), label=PERSISTENT_LABEL)
            return True

        return [Trial("persistent", name, name, lambda _, name=name: apply(name)) for _, name in ranked]

    def passive_trials(self, condition: Condition) -> list[Trial]:
        build, tree = self.build, self.tree
        forbidden = tree.forbidden
        nodes = [n for n in build.call("frontier", maxDistance=PASSIVE_REACH)["nodes"]
                 if n["id"] not in forbidden and not forbidden.intersection(n["path"])
                 and any(self.sources(condition, line) for line in self.node_stats(n["id"]))]
        nodes.sort(key=lambda n: (n["distance"], n["id"]))
        if condition.stat is not None:
            nodes = [n for n in nodes if (condition.var, "passive", n["id"]) not in self.tried][:STAT_SCREEN]
            cases = [{"add": [n["id"]], "addPaths": True, "attribute": tree.attribute} for n in nodes]
            nodes = [n for n, ok in zip(nodes, self.enabling(condition, "nodeDeltas", cases)) if ok]

        def apply(node: dict, deadline: float) -> bool:
            path = set(node["path"])
            for _, branch in tree.weakest_branches():
                if tree.points_left() >= node["distance"]:
                    break
                if not branch & path:
                    tree.remove_branch(branch)
            if tree.points_left() < node["distance"]:
                return False
            build.allocate(add=[node["id"]], attribute=tree.attribute)
            tree.round += 1
            self.resolve()
            tree.grow(deadline)
            return True

        return [Trial("passive", n["id"], f"{n['name']} (passive, {n['distance']} points)",
                      lambda deadline, n=n: apply(n, deadline), lambda n=n: tree.sources.add(n["id"]))
                for n in nodes]

    def node_stats(self, node_id: int) -> list[str]:
        tree = self.tree
        return self.ctx.node_as(self.ctx.nodes[node_id], tree.class_name, tree.ascendancy).get("stats") or []

    def affix_trials(self, condition: Condition) -> list[Trial]:
        build, gear = self.build, self.gear
        required = self.required(condition)
        level = gear.pools.item_level
        estimates = []
        for slot in gear.slots:
            if slot in build.locked_slots or is_flask_slot(slot):
                continue
            base, affixes = None, []
            for option in gear.options(slot):
                if not option.unique:
                    base = self.ctx.bases_by_name[option.base]
                    affixes = [a for a in gear.pools.pool(base["name"]) if required(a)]
                    if affixes:
                        break
            if not affixes:
                continue
            raws = [rare_text(slot, base, level, [a]) for a in affixes]
            passing = self.enabling(condition, "itemDeltas", [{"slot": slot, "raw": r} for r in raws])
            scores = [score for (score, _), ok in zip(gear.deltas(slot, raws), passing) if ok]
            if scores:
                estimates.append((max(scores), slot))
        estimates.sort(key=lambda x: -x[0])

        def apply(slot: str, deadline: float) -> bool:
            rare = gear.build_rare(slot, deadline, required)
            if rare is None:
                return False
            gear.put(slot, rare)
            return True

        return [Trial("affix", slot, f"a rare {slot} with an evidence affix",
                      lambda deadline, slot=slot: apply(slot, deadline)) for _, slot in estimates]

    def jewel_trials(self, condition: Condition) -> list[Trial]:
        build, jewels = self.build, self.jewels
        required = self.required(condition)
        sockets = [s for s in jewels.sockets() if not jewels.plain_only(s)]  # (SEARCH34: a Time-Lost base can't go there)
        if not sockets or not any(required(a) for base in JEWEL_BASES for a in jewels.pools.pool(base)):
            return []

        def apply(deadline: float) -> bool:
            slots = [Jewels.slot(s) for s in sockets]
            jewel = jewels.build_rare(slots[0], deadline, required)
            if jewel is None:
                return False
            scored = build.item_deltas([{"slot": s, "raw": jewel.raw} for s in slots])
            build.equip(max(zip((s for s, _ in scored), slots), key=lambda x: x[0])[1], jewel)
            return True

        return [Trial("jewel", "rare", "a rare jewel with an evidence affix", apply)]

    def trials(self, condition: Condition) -> list[Trial]:
        """The cheapest untried source of each kind."""
        found = []
        for kind in (self.persistent_trials, self.passive_trials, self.affix_trials, self.jewel_trials):
            found += [t for t in kind(condition) if (condition.var, t.kind, t.key) not in self.tried][:1]
        return found

    # Rounds -------------------------------------------------------------------------------------

    def worth(self) -> list[tuple[float, Condition]]:
        """Conditions that are off, by what switching them on would gain (at least MIN_GAIN). (U330 C) What an earlier turn read on
        this build isn't read again: the list alone took about 4 s, as long as most turns, so 14 of the 18 logged runs of this
        step were cut, and those of 4 s began with the list anew each time."""
        read = _kept_reading(self)
        base, found = self.build.score, []
        self._used = None  # (SEARCHB31, A67-203: the charge kinds the build uses, read once a call when needed)
        for condition in CONDITIONS:
            gain = read.get(condition.var)
            if gain is None or condition.var in self.conditions.active:
                gain = Sources.gain_of(self, condition, base)  # (a stand-in for the step holds no methods)
                if gain is not None:
                    read[condition.var] = gain
            if gain is not None and gain >= MIN_GAIN:
                found.append((gain, condition))
        return sorted(found, key=lambda x: -x[0])

    def gain_of(self, condition: Condition, base: float) -> float | None:
        """What switching this condition on (a charge: at its maximum) would add to the score `base`; None where it isn't asked."""
        build = self.build
        charge = CHARGE_OVERRIDES.get(condition.var)
        held = self.conditions.active.get(condition.var)
        if charge is not None:
            starved = self.starved_charge_gain(condition, charge, base) if STARVED_CHARGE_WORTH else None
            if starved is not None:  # (R10 MODEL21: STARVED_CHARGE_WORTH's note)
                return starved
            # (charges below their maximum: what more sources would be worth, so a support or passive that adds a
            # source of them is tried for real; the count is a Configuration value a plain what-if can't see)
            most = number(build.call("stats", fields=[f"{charge}ChargesMax"]).get(f"{charge}ChargesMax"))
            use = f"use{charge}Charges"
            if held is None and NEW_CHARGE_WORTH and most > 0 and CHARGE_USE_GATE:
                if self._used is None:
                    self._used = self.charges_used()
                if charge not in self._used:
                    return None
            if held is None and NEW_CHARGE_WORTH and most > 0 and self.possible(condition):
                # (SEARCHB30; SYNERGY8's bt7 route, the manager 12 Dec 09:00) a charge kind the build holds NONE of
                # yet: valued at its maximum with the "use" box on, so a source of it (gear / passive / persistent)
                # gets a real trial; before, `held is None` skipped it, and a build starved of a charge never
                # looked for one. Put back to the config's own values after.
                config = build.call("getConfig")["input"]
                was = {use: config.get(use, False), condition.var: config.get(condition.var, False)}
                build.set_config({use: True, condition.var: most})
                gain = build.score - base
                build.set_config(was)
                return gain
            if held is None or use not in self.conditions.active or most <= 0 \
                    or held["value"] >= most or not self.possible(condition):
                return None
            build.set_config({condition.var: most})
            gain = build.score - base
            build.set_config({condition.var: held["value"]})
            return gain
        if condition.var in self.conditions.active or not self.possible(condition):
            return None
        value: object = True
        if condition.value_field:
            value = number(build.call("stats", fields=[condition.value_field]).get(condition.value_field))
            if value <= 0:
                return None
        build.set_config({condition.var: value})
        score = build.score
        stat_set = condition.var in NEEDED_BY_STAT_SETS
        if stat_set:
            self.gems.choose_active_skill(settle=False, assume=(condition.var,))
            score = max(score, build.score)
        build.set_config({condition.var: False})
        if stat_set:
            self.gems.choose_active_skill()
        return score - base

    def starved_charge_gain(self, condition: Condition, charge: str, base: float) -> float | None:
        """(R10 MODEL21: STARVED_CHARGE_WORTH's note) the score gain of feeding every consumer of `charge` (a resolved
        what-if, put back after), or None where no model consumer of it is starved (worth's own what-if then)."""
        build = self.build
        wanted = (getattr(build, "charge_wanted", None) or {}).get(charge) or {}
        starved = [n for n, asks in wanted.items()
                   if number(asks) > 0 and charges_reaching(build, charge, n)[0] < number(asks) - 1e-9]
        if not starved or not self.possible(condition):
            return None
        most = number(build.call("stats", fields=[f"{charge}ChargesMax"]).get(f"{charge}ChargesMax"))
        snap = build.snapshot()
        fed = dict(getattr(build, "charge_fed", None) or {})
        try:
            build.charge_fed = {**fed, charge: True}
            build.set_config({f"use{charge}Charges": True, **({condition.var: most} if most > 0 else {})})
            self.resolve()
            return build.score - base
        finally:
            build.charge_fed = fed
            build.restore(snap)
            self.tree.round += 1

    def charges_used(self) -> set[str]:
        """(SEARCHB31, A67-203) charge_kinds_used over the build: every gem's description and skill types (supports too)
        and its source lines (items, tree, jewels). A failed read: every kind (the what-if runs, as before)."""
        build = self.build
        try:
            gems = getattr(self.ctx, "all_gems", None) or self.ctx.gems
            names = {g["name"] for group in build.groups() if group.get("enabled", True) is not False
                     for g in group.get("gems") or [] if g.get("enabled", True) is not False}
            texts = [(gems.get(n) or {}).get("description") or "" for n in names]
            types = [t for n in names for t in (gems.get(n) or {}).get("skillTypes") or ()]
            texts += [line["text"] for line in build.call("sourceLines")["lines"]]
            return charge_kinds_used(texts, types)
        except Exception:  # noqa: BLE001
            return set(_CHARGE_KINDS)

    def find(self, condition: Condition, deadline: float) -> bool:
        """Try the cheapest source of each kind; keep the best one that switched the condition on
        and gained."""
        build = self.build
        before = build.score
        start = build.snapshot()
        best = None
        made = _kept_reading(self).setdefault("made", [])
        for trial in self.trials(condition):
            if clock.now() > deadline:
                break
            self.tried.add((condition.var, trial.kind, trial.key))
            made.append((condition.var, trial.kind, trial.key))
            if trial.apply(deadline):
                self.resolve()
                if (condition.var in self.conditions.active and build.score > before + EPSILON
                        and (best is None or build.score > best[0])):
                    best = (build.score, build.snapshot(), trial)
            build.restore(start)
            self.tree.round += 1
        if best is None:
            return False
        build.restore(best[1])
        self.tree.round += 1
        best[2].keep()
        self.resolve()
        self.kept.append(f"{condition.label}: {best[2].label}")
        return build.score > before + EPSILON

    def round(self, deadline: float) -> bool:
        improved = False
        self.tried.update(_kept_reading(self).get("made", ()))  # (the line's last task)
        for _, condition in self.worth()[:CONDITIONS_PER_ROUND]:
            if clock.now() > deadline:
                break
            improved = self.find(condition, deadline) or improved
        return improved


# (R10 MODEL21; SEARCHB30's routed note, the manager 10:01 / 10:22) A charge a MODEL consumes through the charge model's
# flow (conditions.charges_reaching: Raise Zombie's Power Charges, Ngamahu's Fire's and Potential's) never moved in
# worth()'s what-if, which changes PoB's count and re-scores without re-running the models, so a gear / passive source of
# a charge such a consumer is starved of never looked worth a trial (an UNDERCOUNT of the source). Where a consumer gets
# less than it asks, the what-if is: every consumer fed (build.charge_fed), the "use" box on and the count at its
# maximum, resolved, scored, and the state put back from a snapshot (Sources.find's own pattern). One resolve per starved
# charge kind a round (rare: only builds with such a consumer). POE2_SEARCH_STARVED_CHARGE_WORTH=0: off.
STARVED_CHARGE_WORTH = os.environ.get("POE2_SEARCH_STARVED_CHARGE_WORTH", "1") != "0"
