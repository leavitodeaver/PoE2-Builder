"""(SEARCH71; THE USER's ruling 9 Dec 2026 ~12:45, memory note named-main-involvement) A main skill the request NAMES
must be INVOLVED IN THE MAJORITY OF THE BUILD'S DAMAGE. THE USER: "it's fine if the main skill actually triggers other
skills to go off (cast on crit, doedre's undoing, molten shower, etc.). your example where tornado being triggered by cast
on dodge isn't acceptable, since it's the dodge that's the impetus. cast on minion death would be fine, as an example,
since the skeletal warrior dying is what triggers anything else. if a main skill is chosen, it needs to be at least
involved in the majority of the damage, even if it's just in a support interaction (priming a payoff skill, for example)".

Each damage source (a PoB Full DPS entry, or damage our models add outside PoB) gets a weight 0-1, the part of it the
named main is involved in, with the reason:
- the main's OWN damage (its entry, its minions' entries: PoB names a minion's damage by the summoning skill, Calcs.lua
  373-380; an ailment entry whose source is the main): 1;
- a skill in the MAIN'S OWN GROUP (a support's triggered skill: Doedre's Undoing, Living Lightning, Elemental Discharge, a
  skill the main's group grants), when that group is not a meta gem's group the main merely sits in: 1;
- a skill a META GEM triggers (models.META_GEMS' Energy kinds), by what fills its Energy:
  - from your own hits / casts (Cast on Critical "crit", Cast on Elemental Ailment / Elemental Invocation "ailment",
    Thundergod's Wrath / Fire Spell on Hit "melee hit", Spellslinger "cast", Reaper's Invocation "melee kill"): the
    main's part of the skills that can feed it (models.feeder_fits), weighted by their own Full DPS (a proxy for their
    share of the hits / crits / casts: LOW-MEDIUM, said in the row); 0 when the main can't feed that kind;
  - from your minions dying (Cast on Minion Death): the main's part of the build's Persistent minions by their limits
    (models.minion_deaths counts those; LOW-MEDIUM: the deaths aren't read by source);
  - from anything else (Cast on Dodge: your rolls; Cast on Block; Cast on Charm Use; Barrier Invocation: Energy Shield
    lost; a meta kind not in META_GEMS): 0, its impetus isn't the main;
  - when the MAIN IS the meta gem (or a totem / the group's leader), its group's skills are the main's: 1;
- a PAYOFF the main PRIMES (complements.payoff_reads: a state the payoff reads by its stats or skill types, EXPLICIT,
  that the main's group builds, complements.main_builds: Leap Slam's Heavy Stun primed for Boneshatter): 1 when the main
  builds it EXPLICITLY (its stats / types name it), or GENERICALLY (any hit of its kind) where the payoff can't build it
  itself (MEDIUM: the main's part of the priming isn't split from other builders');
- anything else (side skills dealing damage on their own, an item's trigger): 0.

The involved share is the weighted sum over the sum of all sources. requirement(): a request floor (scored like one,
Objective._deficits) and a check row in the result (run.result): under INVOLVED_SHARE the build fails the request.
POE2_SEARCH_NAMED_MAIN_SHARE=0: old (no floor, no row).
"""
from __future__ import annotations

import os
import re
from typing import Any, Iterable

NAMED_MAIN_SHARE = os.environ.get("POE2_SEARCH_NAMED_MAIN_SHARE", "1") != "0"
INVOLVED_SHARE = 0.5  # THE USER's "the majority of the damage": over half
LABEL = "Named main skill's share of the damage"
# Energy kinds a meta gem fills from your own skills' hits / casts (models.META_GEMS "gain")
FROM_YOUR_SKILLS = frozenset({"crit", "ailment", "melee hit", "cast", "melee kill"})
MINION_DEATH = "minion death"
ADDED_SUFFIX = " (computed outside PoB)"
POOLED = frozenset({"Full DoT DPS", "Full Impale DPS", "Full Decay DPS"})  # (PoB's Full DPS entries with no skill)
# (SEARCHB31; bt42) PoB's culling entry: combinedDPS x (cullingMulti - 1), over every skill's damage PoB counts (Calcs.lua
# 472-476 / 479-483), so it is split by the PoB entries' own share, not counted against the main
CULLING = "Full Culling DPS"
_ROMAN = re.compile(r"\s+(?:I|II|III|IV|V)$")


def _base(name: str) -> str:
    """A gem name without its tier (Living Lightning II -> living lightning), lower case."""
    return _ROMAN.sub("", str(name or "")).strip().lower()


def is_main(main: str, name: str | None) -> bool:
    """Whether a skill / entry name is the main's (its name holds the main's, either way: "Summon Skeletal Warrior" /
    "Skeletal Warrior")."""
    if not name or not main:
        return False
    a, b = main.lower(), str(name).lower()
    return a in b or b in a


def _attr(s: Any, key: str, default: Any = None) -> Any:
    return s.get(key, default) if isinstance(s, dict) else getattr(s, key, default)


def classify(main: str, skills: Iterable[Any], group_gems: dict[int, list[str]] | None = None,
             gems: dict[str, dict] | None = None, own_dps: dict[str, float] | None = None,
             meta_kinds: dict[str, str] | None = None) -> dict[str, tuple[float, str]]:
    """{skill name: (weight 0-1, why)} for every active skill in `skills` (models.Skill or the bridge's activeSkills
    rows: name, group, spell, attack, melee, triggered, energy, summon, by_totem). `group_gems`: {group index: every gem
    name in it, supports too}; `gems`: ctx.gems (for the payoff reads); `own_dps`: {skill: its Full DPS} (the feeder
    weights); `meta_kinds`: {meta gem: Energy kind} (models.META_GEMS' "gain")."""
    from builder.search import models

    skills = [s for s in skills if _attr(s, "name")]
    group_gems = group_gems or {}
    gems = gems or {}
    own_dps = own_dps or {}
    if meta_kinds is None:
        meta_kinds = {k: v.get("gain") for k, v in models.META_GEMS.items()}
    mains = [s for s in skills if is_main(main, _attr(s, "name"))]
    main_groups = {_attr(s, "group") for s in mains if _attr(s, "group") is not None}
    metas = {}  # {group: (meta name, kind)}
    for s in skills:
        if _attr(s, "energy") and _attr(s, "group") is not None:
            metas[_attr(s, "group")] = (_attr(s, "name"), meta_kinds.get(_attr(s, "name")))
    main_is_meta = any(_attr(s, "energy") for s in mains)

    def hitter(s: Any) -> bool:
        return bool((_attr(s, "attack") or _attr(s, "spell")) and _attr(s, "summon") is None and not _attr(s, "energy"))

    def fits(kind: str, s: Any) -> bool:
        return models.feeder_fits(kind, bool(_attr(s, "melee") and _attr(s, "attack")), bool(_attr(s, "spell")),
                                  hitter(s))

    # the skills that can feed a meta: used by you (not triggered, not a meta, not a totem's), outside every meta group
    users = [s for s in skills if _attr(s, "group") not in metas and not _attr(s, "triggered")
             and not _attr(s, "energy") and not _attr(s, "by_totem")]
    persistent: dict[str, float] = {}  # {minion skill: its Persistent minions' limit} (no duration: Killed, not expiring)
    for s in skills:
        summon = _attr(s, "summon")
        if isinstance(summon, dict) and summon.get("persistent", True) and not summon.get("duration"):
            persistent[_attr(s, "name")] = persistent.get(_attr(s, "name"), 0.0) + float(summon.get("limit") or 0.0)
    # the states the main's group builds, for its payoffs
    built: dict[str, tuple[int, str]] = {}
    main_gem_names = [g for grp in main_groups for g in group_gems.get(grp, [])] or [_attr(s, "name") for s in mains]
    if gems:
        try:
            from builder.search import complements
            built = complements.main_builds([gems[n] for n in main_gem_names if n in gems])
        except Exception:  # (no game tables in this checkout: no payoff reading, said in no row)
            built = {}

    out: dict[str, tuple[float, str]] = {}
    for s in skills:
        name, group = _attr(s, "name"), _attr(s, "group")
        if name in out and out[name][0] >= 1.0:
            continue
        found: tuple[float, str]
        if is_main(main, name):
            found = (1.0, "the main skill's own damage")
        elif group is not None and group in main_groups and (group not in metas or main_is_meta):
            found = (1.0, f"in {main}'s own group (a skill its group triggers or grants)")
        elif group is not None and group in metas:
            meta, kind = metas[group]
            if is_main(main, meta):
                found = (1.0, f"triggered by {meta}, the main skill")
            elif kind in FROM_YOUR_SKILLS:
                feeders = [f for f in users if fits(kind, f)]
                mine = [f for f in feeders if is_main(main, _attr(f, "name"))]
                if not mine:
                    found = (0.0, f"triggered by {meta}, whose Energy ({kind}) the main skill can't feed")
                else:
                    total = sum(max(own_dps.get(_attr(f, "name"), 0.0), 0.0) for f in feeders)
                    part = (sum(max(own_dps.get(_attr(f, "name"), 0.0), 0.0) for f in mine) / total if total > 0
                            else len(mine) / len(feeders))
                    found = (part, f"triggered by {meta}, its Energy ({kind}) from the main skill's part of the "
                                   f"{len(feeders)} skill{'s' if len(feeders) > 1 else ''} that feed it ({part:.0%}, "
                                   "by their own DPS: LOW-MEDIUM)")
            elif kind == MINION_DEATH:
                # (its Energy: your Persistent minions Killed, models.META_GEMS' note; models.minion_deaths counts the
                # reviving Persistent ones: the main's part of them by their limits)
                ours = [m for m in persistent if is_main(main, m)]
                total = sum(persistent.values())
                part = (sum(persistent[m] for m in ours) / total if total > 0 else len(ours) / len(persistent))                     if ours else 0.0
                found = (part, f"triggered by {meta} on minion deaths: the main skill's part of the build's "
                               f"{total:g} Persistent minions ({part:.0%}, by their limits; deaths aren't read by "
                               "source: LOW-MEDIUM)" if ours else
                               f"triggered by {meta} on minion deaths, and the main skill makes no Persistent minions")
            else:
                found = (0.0, f"triggered by {meta}: its impetus ({kind or 'not read'}) isn't the main skill")
        else:
            found = (0.0, "deals its damage on its own")
            if built and name in gems:
                from builder.search import complements
                # (the main builds it EXPLICITLY, or GENERICALLY (any hit of its kind) where the payoff can't build it
                # itself: else any hitting main would 'prime' a payoff that primes itself)
                own_builds = complements.builds(gems[name], set(built))
                reads = {st for st, (w, _) in complements.payoff_reads(gems[name]).items()
                         if w == complements.EXPLICIT and st in built
                         and (built[st][0] == complements.EXPLICIT or st not in own_builds)}
                if reads:
                    found = (1.0, f"a payoff the main skill primes ({', '.join(sorted(reads))})")
        if name not in out or found[0] > out[name][0]:
            out[name] = found
    return out


def weight_of(main: str, weights: dict[str, tuple[float, str]], name: str | None, source: str | None = None,
              main_gems: Iterable[str] = ()) -> tuple[float, str]:
    """(weight, why) of one damage source: its entry name, else the skill it came from (`source`: an ailment's), else
    the main's name in it, else a gem of the main's group it is named after (an added source: "Living Lightning" from
    the main's Living Lightning II); 0 otherwise."""
    for key in (name, source):
        if key and key in weights:
            return weights[key]
    if is_main(main, name) or is_main(main, source):
        return 1.0, "the main skill's own damage"
    base = _base(str(name or "").replace(ADDED_SUFFIX, ""))
    for gem in main_gems:
        g = _base(gem)
        if g and base and (g in base or base in g):
            return 1.0, f"from {gem} in the main skill's group"
    return 0.0, "deals its damage on its own"


def share(rows: list[dict]) -> float | None:
    """The involved share of rows [{dps, weight}] (None with no damage)."""
    total = sum(max(r["dps"], 0.0) for r in rows)
    if total <= 0:
        return None
    return sum(max(r["dps"], 0.0) * r["weight"] for r in rows) / total


def owned_weight(main: str, weights: dict[str, tuple[float, str]], parts: dict[str, float],
                 main_gems: Iterable[str] = ()) -> tuple[float, str] | None:
    """(SEARCHB31; BUILDTEST9 bt42 F16) (weight, why) of an added source several skills deal (`parts`: {skill: DPS},
    Objective.added_owners): each skill's part at its own weight (weight_of: the main's own djinn's Commands are the
    main's damage, 1). None with no parts."""
    parts = {k: max(float(v), 0.0) for k, v in (parts or {}).items()}
    total = sum(parts.values())
    if total <= 0:
        return None
    got = {k: weight_of(main, weights, k, None, main_gems)[0] for k in parts}
    w = sum(parts[k] * got[k] for k in parts) / total
    mine = [k for k in parts if got[k] >= 1.0]
    why = ("dealt by " + ", ".join(f"{k} {parts[k] / total:.0%}" for k in sorted(parts, key=lambda k: -parts[k]))
           + (f": {', '.join(mine)} the main skill's own ({w:.0%})" if mine else ": none of them the main skill"))
    return w, why


def entry_rows(objective: Any, stats: dict, added: dict[str, float], main: str, weights: dict[str, tuple[float, str]],
               main_gems: Iterable[str] = (), owners: dict[str, dict[str, float]] | None = None) -> list[dict]:
    """[{name, dps, weight, why}] of the boss DPS by source, as dps_sources reads them (Full DPS entries x their entry /
    press scales, on-death entries left out; outside Full DPS the main skill's own DPS) and the added sources (`owners`:
    {added source: {the skill dealing it: DPS}}, weighed by owned_weight)."""
    from builder.search.models import entry_count, number, press_key
    from builder.search.objective import busy_back, main_dps

    main_gems = list(main_gems)
    rows: list[dict] = []
    if getattr(objective, "full", False) and number(stats.get("FullDPS")) > 0:
        scales = getattr(objective, "entry_scales", None) or {}
        presses = getattr(objective, "press_scales", None) or {}
        on_death = getattr(objective, "on_death", None) or set()
        for e in stats.get("SkillDPS") or []:
            name, source = e.get("name"), e.get("source") or e.get("name")
            if name in on_death or source in on_death:
                continue
            dps = number(e.get("dps")) * entry_count(e.get("count")) * scales.get(name, 1.0) * presses.get(
                press_key(name, e.get("source")), 1.0) - busy_back(objective, e)  # (MECHR50 row 1: dps()'s busy)
            w, why = weight_of(main, weights, name, source, main_gems)
            rows.append({"name": name if source == name else f"{name} ({source})", "dps": dps, "weight": w, "why": why})
    else:
        w, why = 1.0, "the main skill's own damage"
        scale = objective.main_entry_scale() if hasattr(objective, "main_entry_scale") else 1.0  # (SEARCH73)
        rows.append({"name": str(stats.get("SkillName") or main), "dps": main_dps(stats) * scale, "weight": w, "why": why})
    pob_names = {r["name"] for r in rows}
    for name, dps in (added or {}).items():
        w, why = (owned_weight(main, weights, (owners or {}).get(name) or {}, main_gems)
                  or weight_of(main, weights, name, None, main_gems))
        rows.append({"name": f"{name}{ADDED_SUFFIX}", "dps": number(dps), "weight": w, "why": why})
    # PoB's combined entries name no skill (Calcs.lua 462-476: "Full DoT DPS" sums every skill's damage over time, "Full
    # Impale DPS", "Full Decay DPS"): split as the named entries are, never counted against the main (LOW)
    pooled = [r for r in rows if r["name"] in POOLED]
    if pooled:
        s = share([r for r in rows if r["name"] not in POOLED and r["name"] != CULLING])
        for r in pooled:
            r["weight"] = s if s is not None else 1.0
            r["why"] = (f"PoB's combined entry names no skill: split as the named entries are ({r['weight']:.0%}, "
                        "LOW)")
    culled = [r for r in rows if r["name"] == CULLING]
    if culled:  # (after the pooled ones: culling multiplies PoB's whole combined DPS, the DoT pool included)
        s = share([r for r in rows if r["name"] in pob_names and r["name"] != CULLING])
        for r in culled:
            r["weight"] = s if s is not None else 1.0
            r["why"] = (f"PoB's culling entry is a share of every PoB skill's damage: split as PoB's entries are "
                        f"({r['weight']:.0%}, MEDIUM)")
    return rows


def added_named(mods: Iterable[dict]) -> list[tuple[str, float]]:
    """(SEARCH71; bt8 POE2T16957: Living Lightning's 997 DPS, a support in Spark's own group, read as "computed outside
    PoB" and not Spark's, so the share read 68.8% where it is 100%) Each added derived input among the assumption mods
    (models.ADDED_FNS: name "Added<Source>", value its DPS x 100) as (source name, DPS): what the result's added split
    (inner.added_parts_complete) names, so the share can weigh it by its source."""
    from builder.search.models import ADDED_FNS, number

    out = []
    for m in mods or []:
        if m.get("kind") != "Derived" or m.get("fn") not in ADDED_FNS:
            continue
        value = number(m.get("value")) / 100
        if value <= 0:
            continue
        raw = str(m.get("name") or "")
        raw = raw[len("Added"):] if raw.startswith("Added") else raw
        out.append((re.sub(r"(?<=[a-z])(?=[A-Z])", " ", raw) or "computed outside PoB", value))
    return out


def complete_parts(parts: dict[str, float], named: Iterable[tuple[str, float]], total: float) -> dict[str, float]:
    """(SEARCH70's added_parts_complete, shared) The named parts (Objective.added_parts), and when they fall short of
    the added total, each added derived input (added_named) no named part accounts for, under its own name."""
    from builder.search.models import number

    out = {k: float(v) for k, v in (parts or {}).items() if number(v) > 0}
    if total - sum(out.values()) <= max(0.5, 0.005 * total):
        return out
    listed = list(out.values())
    for name, value in named or []:
        hit = next((i for i, v in enumerate(listed) if abs(v - value) <= 1e-6 * max(1.0, value)), None)
        if hit is not None:
            listed.pop(hit)  # (a named part already counts it)
            continue
        out[name] = out.get(name, 0.0) + value
    return out


def report(rows: list[dict]) -> dict:
    """The result's view: {share, sources: [{name, dps, share, involved, why}]} largest first."""
    total = sum(max(r["dps"], 0.0) for r in rows)
    s = share(rows)
    return {"share": round(s, 4) if s is not None else None, "required": INVOLVED_SHARE,
            "sources": [{"name": r["name"], "dps": round(r["dps"], 1),
                         "share": round(r["dps"] / total, 4) if total > 0 else 0.0,
                         "involved": round(r["weight"], 4), "why": r["why"]}
                        for r in sorted(rows, key=lambda r: -r["dps"]) if r["dps"] > 0]}


def deficit(s: float | None) -> float:
    """The floor's normalized shortfall: (INVOLVED_SHARE - share) / INVOLVED_SHARE, 0 at or above it (or no damage)."""
    if s is None or s > INVOLVED_SHARE:
        return 0.0
    return max(INVOLVED_SHARE - s, 0.0) / INVOLVED_SHARE + 1e-3  # (exactly half isn't "the majority")


def check_row(main: str, rep: dict) -> dict:
    """The result's requirement row (run.result)."""
    s = rep.get("share")
    others = [x for x in rep.get("sources") or [] if x["involved"] < 1.0][:3]
    note = ("the damage the main skill deals, triggers (Cast on Critical from its crits, Cast on Minion Death from its "
            "minions, its own group's supports) or primes, over the boss DPS (THE USER, 9 Dec)")
    if others:
        note += "; not the main's: " + ", ".join(f"{x['name']} {x['dps']:,.0f} ({x['why']})" for x in others)
    return {"label": LABEL, "requested": f"> {INVOLVED_SHARE:.0%} from {main}",
            "delivered": "no damage" if s is None else f"{s:.1%}", "ok": s is not None and s > INVOLVED_SHARE,
            "note": note}


__all__ = ["classify", "weight_of", "share", "entry_rows", "report", "deficit", "check_row", "INVOLVED_SHARE",
           "NAMED_MAIN_SHARE", "LABEL"]
