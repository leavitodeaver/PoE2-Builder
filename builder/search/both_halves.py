"""(MISSING6, U104; the manager 24 Dec 16:42) BALANCED searches see both halves: the boss's numbers and the map's side by side.

"Balanced" is the default goal: sqrt(boss DPS x clear). Both halves came from ONE state, the one beside the boss (its Armour
and resistances, its adds, its kills), so whatever pays only on maps (a second Mark, kills, packs, full-Life monsters) was
worth 0 to a normal search. THE USER: "having more marks would help with mapping if someone is using the optimizer on mapping
mode instead of boss mode"; and "the fine pass is what really matters": the search's speed counts.

TWO WHOLE STATES OF ONE BUILD, NEVER A MIX. The gear, the tree, the gems and the quest choices are the build's; the enemy, the
conditions, the kills, the press rates, the part-time effects and every model value are a side's own. PoB holds one side at a
time:

- a BOSS pass scores a try as sqrt(dps x clear x M), M = the build's clear on the map side / its clear on the boss side;
- a MAP pass scores it as sqrt(dps x B x clear), B = its DPS on the boss side / its DPS on the map side;
- M and B (Objective.half) come from the last time both sides were read, so `score` is the true balanced score there and an
  estimate between two readings. A try still costs one calculation;
- after a step that changed the build both sides are read again (Halves.check) and the step is undone when the TRUE score,
  sqrt(boss DPS on the boss side x clear on the map side) less the boss side's requirements, fell: a boss pass can't throw out
  what pays on maps, nor a map pass sell the boss's DPS. The readings are held to READ_SHARE of the search's time.

How the sides stay apart: Build.snapshot tags each snapshot with its side and Build.restore goes back to that side first
(Build.enter_side), so no road leads from one side's numbers into the other's; on the map side the REQUEST itself is a mapping
one with no boss named (about 30 readers take the boss from ctx.request, not from the build); the caches the models keep on
the build are a side's own (SIDE_CACHES). The search's bookkeeping (best build, requirements met, what a task hands on) is
always done on the boss side.

POE2_BALANCED_MAP=1 turns it on; OFF until its speed is measured, and then nothing here runs."""
from __future__ import annotations

import contextlib
import math
import os
import pickle
import re
from types import MappingProxyType
from typing import Any

from builder import clock
from builder.search.state import EPSILON

ON = os.environ.get("POE2_BALANCED_MAP", "0") == "1"
BOSS, MAP = "boss", "map"
READ_SHARE = 0.05  # of the search's time the readings between steps may take (a judgement: a try's speed is what matters)
RESTS = 3  # settles at most after a crossing (a loaded build rests in 1-4: inner.fresh_score)
AT_REST = 0.002  # a crossing has settled once DPS and clear move by less than this share (POE2T38051: a crossing on an
# unchanged build reads the same number to 3 decimals each time, so one settle is enough there)
NOISE = 0.002  # (on the score's ln scale) a fall this small undoes nothing by itself; falls add up against the best reading
SAME = 0.01  # a task's build is the one its line's last task read when DPS, clear and shortfall are this close
WEIGHS = {"conditions"}  # the steps that weigh the part-time effects again: the numbers move, not the build
FACTOR_LIMIT = 1e4  # M and B are held within 1 / this .. this: a side that reads 0 can't blind the search
OWN_REQUEST = "_both_halves_request"  # ctx attribute while the map side is up: the request as it was given
# The configuration inputs that are the BUILD's, whichever side chose them last: the campaign's reward choices, the broken boss
# faces and the coins' lines (bridge.resetConfig keeps the first two for the same reason)
SHARED_INPUTS = re.compile(r"^(quest.*|configBossFaceBroken|customMods)$")
# The parts of Search._scoring_state that belong to the BUILD: kept by group number, or read from its gems, so a side gets the
# build's as they are now. Everything else is the side's own, handed back when the search returns to it: its choices (press
# rates, stance), its conditions, its part-time ratios, and its models' last values, from which its next settle starts
# (POE2T38054: from the other side's, an unchanged build took three settles: 103.49, 45.18, 44.02 DPS)
BUILD_PARTS = ("totem_main", "unfed_metas")
BUILD_FIELDS = {"assumptions": ("extra_groups", "stat_sets", "full_set", "infused", "infused_skipped"),
                "objective": ("main_gem_count", "main_entry", "involvement")}
# What the models leave on the Build object for their next pass (Build.carried: kills, side rows, trigger rates, about 300
# of them) is a side's own too, but for these: the 1.0 classes' nodes (master_at_arms.VIRTUAL_FIELDS, added where it's read),
# the flasks and item skills the button cap switched off, the search's own hooks
BUILD_CARRIED = ("capped_flasks", "used_item_skills", "box_shares", "box_stats", "_deltas")
RECOVERY = ("recovery_sources", "recovery_main_hits")  # (Build.OWN_FIELDS: a snapshot keeps them by name)
# Caches the models keep and a restore leaves alone (Build.CARRY_SKIP, Search.NOT_CARRIED): each side fills its own
SIDE_CACHES = {"build": ("_stock_fights",),
               "assumptions": ("minion_cache", "monster_short", "monster_rated", "_rest_cert", "_glory_feed_cache", "_breach_walk",
                               "_target_walk")}


# The parts of PoB's XML that are the build itself (its <Build> holds the numbers, <Config> the side's choices)
BUILD_XML = re.compile(r"<(Skills|Tree|Items)\b.*?</\1>", re.S)


def build_shape(build: Any) -> tuple | None:
    """What tells whether the build itself changed between two readings: its gems, tree and items, and what the XML leaves
    out. None when PoB's text holds none of them (a stand-in): then nothing is taken as unchanged."""
    parts = tuple(m.group(0) for m in BUILD_XML.finditer(str(build.call("exportXml")["xml"])))
    own = [repr(getattr(build, name, None)) for name in ("squire_gear", "character_runes", "coins")]
    return (*parts, *own) if parts else None


def side_state(live: dict, own: dict) -> dict:
    """A side's own scoring state (`own`, as the search last left it) with the build's parts as they are now (`live`)."""
    out = {**own, **{k: live[k] for k in BUILD_PARTS if k in live}}
    for kind, names in BUILD_FIELDS.items():
        if isinstance(own.get(kind), dict) and isinstance(live.get(kind), dict):
            out[kind] = {**own[kind], **{k: live[kind][k] for k in names if k in live[kind]}}
    return out


def packed(parts: dict) -> bytes:
    """A side's parts (Halves._parts) for the line's next task, in another process: what can't cross (a hook on this search)
    is left out by name, and `unpacked` takes the ones there."""
    left: list[tuple] = []

    def plain(rows: dict, *at: str) -> dict:
        out = {}
        for k, v in rows.items():
            v = dict(v) if isinstance(v, MappingProxyType) else v
            try:
                pickle.dumps(v)
            except Exception:  # noqa: BLE001 (pickle raises what the value's class raises)
                left.append((*at, k))
            else:
                out[k] = v
        return out

    state = parts["state"]
    rest = {kind: plain(rows, "rest", kind) for kind, rows in (state.get("rest") or {}).items()}
    out = {**parts, "state": {**state, "rest": rest or None}, "carried": plain(parts.get("carried") or {}, "carried")}
    return pickle.dumps({"parts": out, "left": left})


def unpacked(data: bytes, live: dict) -> dict:
    """packed's parts, with what it left out as the build here (`live`) has it."""
    held = pickle.loads(data)
    parts, rest = held["parts"], live["state"].get("rest") or {}
    for *at, k in held["left"]:
        here = (live.get("carried") or {}) if at[0] == "carried" else rest.get(at[1]) or {}
        if k in here:
            (parts["carried"] if at[0] == "carried" else parts["state"]["rest"][at[1]])[k] = here[k]
    return parts


def map_request(request: Any) -> Any:
    """The same request asked for maps: what the map side's readers see."""
    return request.model_copy(update={"objective": "mapping", "boss": None})


def on(request: Any) -> bool:
    """Whether this request's searches read both halves: the switch, a balanced goal, and the pack model able to run."""
    if not ON or str(getattr(request, "objective", "") or "") not in ("balanced", "Objective.BALANCED"):
        return False
    from builder.search import packs
    from builder.search.inner import boss_config, boss_stats

    asked = map_request(request)
    return packs.active(boss_stats(asked)) and bool(boss_config(asked))


def clean(ctx: Any) -> None:
    """A task that was cut on the map side leaves its request on the shared Context: put the given one back."""
    given = ctx.__dict__.pop(OWN_REQUEST, None) if hasattr(ctx, "__dict__") else None
    if given is not None:
        ctx.request = given


def shown(objective: Any, dps: float, clear: float) -> tuple[float, float]:
    """(boss DPS, clear) to show or rank for the state the build is in: each half from its own side."""
    half = getattr(objective, "half", None) or (1.0, 1.0)
    return dps * half[0], clear * half[1]


def ratio(own: float, here: float) -> float:
    """What turns this side's number into the other side's own."""
    if not (own > 0 and here > 0):  # (one side reads 0: held at the limit when it's the counted one, else 1)
        return 1.0 if own > 0 or here <= 0 else 1.0 / FACTOR_LIMIT
    return min(max(own / here, 1.0 / FACTOR_LIMIT), FACTOR_LIMIT)


def true_score(dps: float, clear: float, penalty: float) -> float:
    """Objective.score's rule on the true pair: boss DPS from the boss side, clear from the map side."""
    from builder.search.objective import NO_DAMAGE_OFFSET

    both = math.sqrt(max(dps, 0.0) * max(clear, 0.0))
    return math.log1p(both) - penalty if both > 0 else -NO_DAMAGE_OFFSET - penalty


class Halves:
    """One search's two sides. `first`: the side its first pass works on; its steps are then held to the true score (`guard`),
    and with `passes` its passes take turns on the sides (without: always the boss's, finalize's polish). `first` None: the
    search runs as it always did and the map side is only read, at its end (`finish`): a probe, a boss-DPS line."""

    def __init__(self, search: Any, first: str | None = BOSS, passes: bool = True) -> None:
        self.search, self.build = search, search.build
        self.requests = {BOSS: search.ctx.request, MAP: map_request(search.ctx.request)}
        self.base: dict[str, dict] = {}  # side -> the configuration a reset to its enemy leaves
        self.kept: dict[str, dict] = {}  # side -> its own choices and readings when the search last left it
        self.given: dict = {}  # what the line's last task handed on (`carried`): its reading, the map side's choices
        self.caches: dict[str, dict] = {}
        self.cached = BOSS  # whose caches are on the build now
        self.guard = first is not None
        self.passes = passes and self.guard
        self.turn = first if self.passes else BOSS
        self.idle: set[str] = set()  # the sides whose last pass gained nothing (a kick needs both)
        self.now: dict | None = None  # the last reading of both sides: {"dps", "clear", "penalty", "score", "parts", "map_dps", ...}
        self.shape: tuple | None = None  # build_shape of the build `now` was read on
        self.last: dict | None = None  # the last state found good: {"snap", "now"}, on the side of the pass under way
        self.pass_score: float | None = None
        self.owed = 0.0  # the steps' seconds since the last reading
        self.since: list[str] = []  # their names
        self.cost: float | None = None  # a reading's seconds, the mean of the last ones
        self.reads, self.read_seconds = 0, 0.0
        self.undone: list[dict] = []
        self.side_work = {BOSS: [0.0, 0], MAP: [0.0, 0]}  # side -> [the steps' seconds, their what-ifs]
        self.open: tuple | None = None  # the step under way: (side, when it began, the what-ifs then)
        self.started = clock.now()
        self.build.enemy_side, self.build.enter_side = BOSS, self.enter

    # The two sides ------------------------------------------------------------------------------------------------------

    @property
    def side(self) -> str:
        return self.build.enemy_side

    def enter(self, side: str) -> None:
        """PoB's enemy, the request and the models' caches become `side`'s; the configuration is that enemy's bare one. (Also
        Build.restore's way back to the side a snapshot was taken on; a call cut half way leaves no side set, so the next
        restore enters again.)"""
        from builder.search.inner import boss_config, boss_stats

        build, ctx, request = self.build, self.search.ctx, self.requests[side]
        build.enemy_side = None
        self._swap_caches(side)
        ctx.request = request
        if side == MAP:
            setattr(ctx, OWN_REQUEST, self.requests[BOSS])
        else:
            ctx.__dict__.pop(OWN_REQUEST, None)
        build.boss_stats = boss_stats(request)
        # (the requirements are read beside the boss: a settle on the map leaves the floors' part-time changes as they stand.
        # POE2T38054: reading them there took 7.5 of a crossing's 9.1 s)
        self.search.floors_held = side == MAP
        # (`later`: a crossing and a restore change more after this and calculate at their end)
        self.base[side] = dict(build.call("resetConfig", later=True, **boss_config(request))["input"])
        build.enemy_side = side

    def _swap_caches(self, side: str) -> None:
        if side == self.cached:
            return
        owners = {"build": self.build, "assumptions": getattr(self.search, "assumptions", None)}
        mine: dict[str, dict] = {}
        theirs = self.caches.get(side) or {}
        for kind, names in SIDE_CACHES.items():
            held = getattr(owners[kind], "__dict__", None)
            if held is None:
                continue
            mine[kind] = {n: held[n] for n in names if n in held}
            for n in names:
                if n in theirs.get(kind, {}):
                    held[n] = theirs[kind][n]
                elif n == "minion_cache":  # (this side has none yet: as Assumptions.__init__ makes it)
                    held[n] = (None, {})
                elif isinstance(held.get(n), dict):
                    held[n] = {}
                else:  # (set when first filled: its reader asks for it with a default)
                    held.pop(n, None)
        self.caches[self.cached] = mine
        self.cached = side

    def _parts(self) -> dict:
        return {"config": dict(self.build.call("getConfig")["input"]), "state": self.search._scoring_state(),
                "calculated": self._calculated(), "carried": self._carried()}

    def _carried(self) -> dict:
        """What this side's models left on the Build object (Build.carried, and the recovery rates)."""
        read = getattr(self.build, "carried", None)
        if not callable(read):  # (a stand-in)
            return {}
        return {**read(), **{k: dict(getattr(self.build, k, None) or {}) for k in RECOVERY}}

    def _put_carried(self, own: dict, live: dict) -> None:
        """This side's own values back on the Build object; the build's (BUILD_CARRIED) as they are now."""
        from builder.preview.master_at_arms import VIRTUAL_FIELDS

        ours = {*BUILD_CARRIED, *VIRTUAL_FIELDS}
        values = {**{k: v for k, v in own.items() if k not in ours}, **{k: v for k, v in live.items() if k in ours}}
        for k in RECOVERY:
            setattr(self.build, k, dict(values.pop(k, None) or {}))
        self.build.put_carried(values)

    def _calculated(self) -> tuple | None:
        """(the main group's skills, the one PoB calculates, its part, its stat set): each side chooses its own
        (Gems.choose_active_skill); it sits in the XML the two share."""
        main = getattr(self.build, "main_group", None)
        group = main() if callable(main) else None
        skills = (group or {}).get("skills") or []
        index = (group or {}).get("mainActiveSkill") or 1
        if not 0 < index <= len(skills):
            return None
        return [s.get("name") for s in skills], index, skills[index - 1].get("part"), skills[index - 1].get("statSet")

    def _put_calculated(self, own: Any) -> None:
        now = self._calculated()
        if not own or now is None or list(own[0]) != now[0] or tuple(own[1:]) == now[1:]:
            return
        self.build.set_group(index=self.build.main_group()["index"], mainActiveSkill=own[1], skillPart=own[2], statSet=own[3])

    def _light(self) -> dict:
        """The map side's own choices as a line's state can carry them to its next task (plain values: they cross to the
        workers): the configuration's, how it is played, the part-time ratios, the calculated skill."""
        from builder.search import inner, play_state

        search = self.search
        if getattr(search, "conditions", None) is None:  # (a stand-in)
            return {}
        return {"config": self._choices(self.build.call("getConfig")["input"], MAP), "play": play_state.read(search),
                "calculated": self._calculated(), **inner.carried_uptimes(search)}

    def _choices(self, config: dict, side: str) -> dict:
        """What `config` holds beyond `side`'s bare one, the enemy's own inputs left out: {input: value, False for one off}."""
        base, other = self.base[side], self.base[MAP if side == BOSS else BOSS]
        enemy = {k for k in base.keys() | other.keys() if base.get(k) != other.get(k)}
        out = {k: v for k, v in config.items() if k not in enemy and base.get(k) != v}
        out.update({k: False for k in base if k not in config and k not in enemy})
        return out

    def cross(self, side: str, weigh: bool = False) -> None:
        """The build as it is now, on the other side: that side's enemy, and its own choices when it has been there before,
        in this task or the line's last one (else this side's, which its own rounds then judge). `weigh`: the part-time
        effects measured there; without it they follow (Search.follow_uptimes: that side's uptimes, the last ratios known)."""
        build, search, here = self.build, self.search, self.side
        if here == side:
            return
        live = self._parts()
        self.kept[here] = live
        if here == MAP:
            self.given["map"] = self._light()
        if here not in self.base:  # (the first crossing: this side's bare configuration, to tell choices from the enemy)
            self.enter(here)
        self.enter(side)
        own = self.kept.get(side)
        if side == MAP and not own and (self.given.get("map") or {}).get("own"):  # (the line's last task's, whole)
            own = unpacked(self.given["map"]["own"], live)
        carried = (self.given.get("map") or None) if side == MAP and not own else None
        choices = dict(carried["config"]) if carried else self._choices((own or live)["config"], side if own else here)
        if own or carried:
            shared = self._choices(live["config"], here)
            choices = {k: v for k, v in choices.items() if not SHARED_INPUTS.match(k)}
            choices.update({k: v for k, v in shared.items() if SHARED_INPUTS.match(k)})
        base = self.base[side]
        moved = {k: v for k, v in choices.items() if base.get(k) != v}
        if moved:
            build.call("setConfig", vars=moved, fields=[], later=True)
        if own and own.get("carried"):  # (before the scoring state, as Build.restore: its fields then win)
            self._put_carried(own["carried"], live["carried"])
        search._put_scoring_state(side_state(live["state"], own["state"]) if own else live["state"])
        build.objective.half = None
        if carried:
            from builder.search import inner, play_state

            inner.load_carried_uptimes(search, carried)
            play_state.put(search, carried["play"])
        self._put_calculated((own or carried or {}).get("calculated"))
        for hook in build.after_load:
            hook()
        build.refresh()
        self._rest(weigh, known=bool(own or carried))

    def _rest(self, weigh: bool, known: bool = False) -> None:
        """The build settled against this side's enemy: the flasks' and charms' charges from its kills first. `known`: the
        side has its own calculated skill already, and settles only until its numbers stand still."""
        search = self.search
        if getattr(search, "gear", None) is not None:
            search.gear.sync_flasks()
        last = self._numbers() if known else None
        for _ in range(RESTS):
            if not (search.settle() if known else search.resolve()):
                break
            if known:
                last, before = self._numbers(), last
                if all(abs(a - b) <= AT_REST * max(abs(a), abs(b)) for a, b in zip(last, before)):
                    break
        if weigh:
            search.weigh_life()
            search.weigh_uptimes()

    @contextlib.contextmanager
    def _whole(self):
        """A crossing runs to its end: no stop, no cancel and no helper engine (those hold the boss side's request) inside;
        a stop that is due comes at the search's next evaluation."""
        from builder.search import side_engines

        build = self.build
        held = {k: getattr(build, k, None) for k in ("stop_at", "promise_end", "report")}
        helpers, side_engines.CURRENT = side_engines.CURRENT, None
        for k in held:
            setattr(build, k, None)
        try:
            yield
        finally:
            side_engines.CURRENT = helpers
            for k, v in held.items():
                setattr(build, k, v)

    def _go(self, side: str) -> None:
        """The search goes on, on `side`: what it ranked on the other one is forgotten."""
        if self.side != side:
            with self._whole():
                self.cross(side)
            self._forget()
        self._set_half()

    def _forget(self) -> None:
        tree = getattr(self.search, "tree", None)
        if tree is not None:  # (as Search.tree_rebuild after its restore: what-ifs ranked on another state)
            tree.candidates.clear()
            tree.round += 1

    # Reading both -------------------------------------------------------------------------------------------------------

    def _numbers(self) -> tuple[float, float]:
        objective, stats = self.build.objective, self.build.stats
        return objective.dps(stats), objective.clear(stats)["score"]

    def _read(self) -> dict:
        objective, stats = self.build.objective, self.build.stats
        estimate = objective.clear(stats)
        return {"dps": objective.dps(stats), "clear": estimate["score"], "estimate": estimate,
                "penalty": objective.penalty(stats) if self.side == BOSS else 0.0}

    def _set_half(self) -> None:
        now, objective = self.now, self.build.objective
        if now is None:
            return
        objective.half = ((1.0, ratio(now["clear"], now["boss_clear"])) if self.side == BOSS else
                          (ratio(now["dps"], now["map_dps"]), 1.0))
        self.build.score = objective.score(self.build.stats)

    def measure(self, weigh: bool = False, stay: bool = False) -> dict:
        """Both sides read: `now` and Objective.half. The build goes back to where it was, or with `stay` is left on the
        other side. Returns the snapshot of the state read."""
        build, here, started = self.build, self.side, clock.now()
        phase, build.phase = build.phase, "both halves"
        with self._whole():
            mine, snap = self._read(), build.snapshot()
            self.cross(MAP if here == BOSS else BOSS, weigh)
            theirs = self._read()
            boss, on_map = (mine, theirs) if here == BOSS else (theirs, mine)
            self.now = {"dps": boss["dps"], "clear": on_map["clear"], "penalty": boss["penalty"],
                        "boss_clear": boss["clear"], "map_dps": on_map["dps"], "estimate": on_map["estimate"],
                        "score": true_score(boss["dps"], on_map["clear"], boss["penalty"])}
            if not stay:
                self.kept[self.side] = self._parts()
                if self.side == MAP:
                    self.given["map"] = self._light()
                build.restore(snap)
            self._set_half()
            self.shape = build_shape(build) if self.side == BOSS else None
        build.phase = phase
        seconds = clock.now() - started
        self.reads, self.read_seconds = self.reads + 1, self.read_seconds + seconds
        self.cost = seconds if self.cost is None else (self.cost + seconds) / 2
        if not stay:
            snap["half"], snap["score"] = build.objective.half, build.score
        return snap

    def start(self) -> None:
        """Both halves known before the search compares anything (a floor, a start): once; a later call does nothing. A line's
        next task starts from its last task's reading while the build still is the one that read."""
        if not self.guard or self.now is not None:
            return
        given = self.given.pop("now", None)
        if given and self._same(given):
            self.now, self.shape = dict(given), build_shape(self.build)
            self._set_half()
            return
        self.measure()

    def _same(self, given: dict) -> bool:
        mine = self._read()
        pairs = ((mine["dps"], given["dps"]), (mine["clear"], given["boss_clear"]))
        return (all(abs(a - b) <= SAME * max(abs(a), abs(b)) for a, b in pairs)
                and abs(mine["penalty"] - given["penalty"]) <= SAME)

    def resume(self, given: Any) -> None:
        """What the line's last task handed on (`carried`), its build just loaded."""
        self.given = dict(given) if isinstance(given, dict) else {}

    def carried(self) -> dict:
        """For the line's next task, in its state: the last reading, and the map side's own choices and model values (185 KB on
        a finished 2b75d, twice the line's own state). With the choices alone that task's first look began again from the boss
        side's: 16.9 s of processor time, its DPS 1.7% off where the side comes to rest; now 11.2 s, then 7.4 s (POE2T38065)."""
        on_map = self.given.get("map")
        if on_map and self.kept.get(MAP):
            on_map = {**on_map, "own": packed(self.kept[MAP])}
        now = self.now and {**{k: self.now[k] for k in ("dps", "clear", "penalty", "boss_clear", "map_dps", "score")},
                            "estimate": {k: v for k, v in self.now["estimate"].items() if isinstance(v, (bool, int, float, str))}}
        return {k: v for k, v in (("now", now), ("map", on_map)) if v}

    def finish(self) -> None:
        """The task's end: on the boss side, both halves read, so its result ranks on the true pair. (Search.run's last steps can
        put another state back after the last reading: a better or a feasible one seen earlier. Or weigh the same build's
        part-time effects again, a floor's: then only this side's numbers moved, and the map's reading stands.)"""
        self.home()
        if self.now is not None and not self._same(self.now) and self.shape is not None and self.shape == build_shape(self.build):
            self._reweighed()
        elif self.now is None or not self._same(self.now):
            self.measure()

    def reserve(self) -> float:
        """The seconds a task keeps for its last reading and the way back to the boss side (0 before the first reading)."""
        return (2.0 if self.passes else 1.0) * (self.cost or 0.0)

    # The search's hooks -------------------------------------------------------------------------------------------------

    def before_pass(self) -> None:
        """The pass's side comes up, and the state it starts from is the one its steps are held to."""
        if not self.guard:
            return
        self.start()
        self._go(self.turn)
        self.last = {"snap": self.build.snapshot(), "now": self.now}
        self.pass_score, self.owed, self.since = self.now["score"], 0.0, []

    def before_step(self, phase: str) -> None:
        """A step that weighs the part-time effects again is about to run: what the steps before it did is judged first, at
        the weights they were chosen with."""
        if phase in WEIGHS and self.since and self.last is not None:
            self.check()
        self.open = (self.side or BOSS, clock.now(), self.build.evals)

    def _reweighed(self) -> None:
        """The part-time effects were weighed again on this side: its own numbers move, the build is the same, the other
        side's stand. The new numbers are what the next steps are held to; nothing is undone."""
        mine, before = self._read(), self.now
        moved = ({"dps": mine["dps"], "boss_clear": mine["clear"], "penalty": mine["penalty"]} if self.side == BOSS else
                 {"clear": mine["clear"], "map_dps": mine["dps"], "estimate": mine["estimate"]})
        self.now = {**before, **moved}
        self.now["score"] = true_score(self.now["dps"], self.now["clear"], self.now["penalty"])
        if self.pass_score is not None:
            self.pass_score += self.now["score"] - before["score"]
        self._set_half()
        self.last = {"snap": self.build.snapshot(), "now": self.now}

    def after_step(self, phase: str, seconds: float, evals: int, changed: bool) -> bool:
        """A step ended. True when the reading it was due undid it (with the steps since the last reading)."""
        self.open = None
        work = self.side_work[self.side or BOSS]
        work[0], work[1] = work[0] + seconds, work[1] + evals
        self.owed += seconds
        if phase in WEIGHS and not self.since and self.last is not None:
            self._reweighed()
            return False
        if changed:
            self.since.append(phase)
        if not self.since or self.last is None or self.owed * READ_SHARE < (self.cost or 0.0):
            return False
        return self.check()

    def check(self, stay: bool = False) -> bool:
        """Both sides read after the steps in `since`; the last good state comes back when the true score fell. `stay`: the
        search ends on the other side."""
        before, here = self.last, self.side
        snap = self.measure(stay=stay)
        self.owed, names = 0.0, list(self.since)
        fell = before["now"]["score"] - self.now["score"] if before is not None else 0.0
        if EPSILON < fell <= NOISE and not stay:  # (as good as before: kept, but still held to the best reading)
            return False
        self.since = []
        if fell > NOISE:
            self.undone.append({"side": here, "steps": names, "from": round(before["now"]["score"], 4),
                                "to": round(self.now["score"], 4), "dps": round(self.now["dps"], 1),
                                "clear": round(self.now["clear"], 1)})
            self.now = before["now"]
            with self._whole():
                self.build.restore(before["snap"])
            self._forget()
            if stay:
                self._go(MAP if here == BOSS else BOSS)
            self._set_half()
            return True
        if stay:
            self._forget()
        else:
            self.last = {"snap": snap, "now": self.now}
        return False

    def after_pass(self, improved: bool = False) -> bool:
        """The pass is over: home on the boss side with the true score. True while a pass on either side still gains (the
        search kicks once neither does). `improved`: the search's own word, passed on where nothing is held (no guard)."""
        if not self.guard:
            return improved
        side = self.side
        self.home()
        gained = self.pass_score is None or self.now["score"] > self.pass_score + EPSILON
        self.idle = set() if gained else self.idle | {side}
        if self.passes:
            self.turn = MAP if side == BOSS else BOSS
        return gained or (self.passes and len(self.idle) < 2)

    def home(self) -> None:
        """On the boss side, whatever ran since the last reading read and held to it."""
        if self.open is not None:  # (a step the deadline stopped)
            side, began, evals = self.open
            work, self.open = self.side_work[side], None
            work[0], work[1] = work[0] + clock.now() - began, work[1] + self.build.evals - evals
        if not self.guard:
            return
        if self.now is not None and self.since:
            self.check(stay=self.side == MAP)
        self._go(BOSS)
        if self.now is None:  # (nothing read yet, or the build was changed on purpose)
            self.measure()
        self.last = None

    def changed(self) -> None:
        """The build was made worse on purpose (a kick, raised requirements, a cleared tree): nothing to hold it to."""
        self.now = self.last = self.pass_score = None
        self.given.pop("now", None)
        self.idle, self.since, self.owed = set(), [], 0.0

    def snap_value(self, snap: dict) -> float:
        """Objective.value of a snapshot, with the half it was taken with."""
        objective = self.build.objective
        half, objective.half = objective.half, snap.get("half")
        try:
            return objective.value(snap["stats"])
        finally:
            objective.half = half

    def snap_score(self, snap: dict) -> float:
        objective = self.build.objective
        half, objective.half = objective.half, snap.get("half")
        try:
            return objective.score(snap["stats"])
        finally:
            objective.half = half

    def delivered(self, snap: dict, dps: float, clear: float, cut: bool = False) -> dict:
        """The finished build's own rows: its clear read on the map side from `snap`, the build as delivered (`dps`: its
        headline). The last thing done with the build: it is left on the map side (close puts the boss back). `cut` (the run's
        time is up) or a reading that failed: the last reading's ratio, `clear`, said in "read"."""
        from builder.search.objective import goal_value

        read = "the delivered build"
        if cut:
            read = "the run's time limit came first: the last reading's ratio on the delivered build"
        else:
            try:
                with self._whole():
                    self.build.restore(snap)
                self.measure(weigh=True, stay=True)
                clear = self.now["clear"]
            except Exception as error:  # noqa: BLE001 (a reading, never a reason to lose the finished build)
                read = f"the reading failed ({type(error).__name__}: {str(error)[:120]}): the last one's ratio"
        estimate = {**((self.now or {}).get("estimate") or {}), "score": clear}
        return {"clear": clear, "clear_estimate": estimate, "value": goal_value("balanced", dps, clear),
                "halves": {**self.report(), "read": read}}

    def close(self) -> None:
        """The task is over: the shared Context holds the given request again, and PoB the boss."""
        if self.side != BOSS:
            with self._whole():
                self.enter(BOSS)
        clean(self.search.ctx)

    def report(self) -> dict:
        """The result's row: both halves, and what reading them cost."""
        now = self.now or {}
        whole = max(clock.now() - self.started, 1e-9)
        return {"boss_dps": now.get("dps"), "map_clear": now.get("clear"), "boss_clear": now.get("boss_clear"),
                "map_dps": now.get("map_dps"), "estimate": now.get("estimate"), "reads": self.reads,
                "read_seconds": round(self.read_seconds, 2), "read_share": round(self.read_seconds / whole, 4),
                "undone": self.undone[-20:],
                "sides": {side: {"seconds": round(s, 2), "evals": n} for side, (s, n) in self.side_work.items()}}


def first_side(line: int, focus_round: int) -> str:
    """The side a balanced line's task starts on: neighbouring lines on different sides, and each line's next round on the
    other one (a task seldom finishes a pass, so a line's rounds take turns as its passes do)."""
    return MAP if (line + focus_round) % 2 else BOSS


def line_sides(goals: list, focus_round: int) -> list[str | None]:
    """first_side for each of a skeleton's searches (run.replica_goals): None for one on another goal than the request's."""
    out, line = [], 0
    for goal in goals:
        out.append(None if goal else first_side(line, focus_round))
        line += not goal
    return out


def begin(search: Any, first: str | None = BOSS, passes: bool = True) -> Halves | None:
    """The search's two sides, or None (the switch off, another goal asked): then nothing changes. A search on another goal
    than the request's (a balanced run's boss-DPS line) only has its map side read."""
    if not ON:  # (a stand-in search in a test has no ctx)
        return None
    clean(search.ctx)
    if not on(search.ctx.request):
        return None
    balanced = str(getattr(search.build.objective, "goal", "")) == "balanced"
    search.halves = Halves(search, first if balanced else None, passes)
    return search.halves
