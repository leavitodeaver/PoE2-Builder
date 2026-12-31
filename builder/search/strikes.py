"""Your own melee skills that Hit several times in one use (MISSING6, U158 and the finds beside it; UNDERCOUNTS).

Path of Building scores one Hit a use of one stat set. The game's own animation files say how many Hits a use lands: each
player melee animation lists its damage areas (metadata/characters/timelines/*.atl, melee_data.damage_patterns, game 27643583,
read with tools/datamine/export.mjs; SQUIRE2 found the way, U145). One area is one Hit on an enemy inside it, with the stat
set the area names (damage_statset_index, 0 without one) and the hand it uses. A plain one-Hit Attack has one area, a dual
wield one two.

What makes the reading safe, over all 529 player timelines that aren't cosmetics (51 have damage areas):
- Rapid Assault: six areas, the first five on set 0 ("Normal Strikes"), the sixth on set 1 ("Final Strike"); its text: "a
  series of six rapid stabs. The final stab inflicts Bleeding".
- Bloodied Blade: two areas on set 0 (0.12 and 0.61 of the use), three with two swords; its text: "perform two slashing
  Strikes"; its stat display_hits_X_additional_times_while_dual_wielding 1.
- Charged Slash from Ready Stance: three areas on set 1 ("Readied Spin"), five with two swords; the same stat: 2.
- Shadow Extraction: two, three with two daggers; its text: "Hitting targets around you twice"; the same stat: 1
  (preview/skills.py counts these).
- Haemorrhage's first two slashes have two areas too, but the second says previous_patterns_to_exclude_from 1: it leaves out
  who the first one hit, so one Hit an enemy. An area with that mark isn't counted here.
- Whirling Assault: 17 areas, an "Hourglass" of 100 degrees, each a quarter turn on from the last, leaving out who the one
  before it hit; an enemy is in every second one: 8 Hits (9 in the slowest animation for some directions; the lower is used).
  Its text: "a series of spinning Strikes"; patch 0.5.0: "creates multiple damaging areas around you as you move". MEDIUM
  (poe2db gives no count). Read as one end of the staff only it would be 4 to 5: the row.

Each Hit deals its set's damage (the areas carry no share of their own; checked: every key of the 51 files' damage_patterns
for a damage scale: "increment_damage_stage" (false on the first of a pair, for skills whose damage grows by Stage) is the
one with "damage" in its name beside the stat set's and the prediction's; second source UNVERIFIED: poe2db shows a set's
percentage and no count).

You are taken to stand at the boss for the whole use (Whirling Assault walks 4.2 m while it spins; the boss is hit from
either side of you, its own move is usage.py's).
"""
from __future__ import annotations

import os
from typing import Any

ENTRY = "model-missing6-hits-a-use"
SWITCH = "POE2_HITS_A_USE"

WHIRLING, RAPID, BLOODIED, CHARGED = "Whirling Assault", "Rapid Assault", "Bloodied Blade", "Charged Slash"
SHADOW_ASSAULT, PERFORATE, HAEMORRHAGE = "Shadow Assault", "Perforate", "Haemorrhage"
SPIN = "Readied Spin"
# skill -> {stat set: Hits on one enemy a use}
PARTS: dict[str, dict[str, float]] = {
    WHIRLING: {WHIRLING: 8.0}, RAPID: {"Normal Strikes": 5.0, "Final Strike": 1.0}, BLOODIED: {"Strikes": 2.0},
    CHARGED: {SPIN: 3.0}, SHADOW_ASSAULT: {"Strikes": 1.0}}
# ... with two weapons, in PoB's Hits: Bloodied Blade's three (main, off, main) against the one PoB alternates; the Readied
# Spin's five (three main, two off) against the main + off pair PoB gives each use of a set that carries "less Damage while Dual
# Wielding" (doubleHitsWhenDualWielding, SkillStatMap)
# Shadow Assault: "First and third Attack Hit separately with both weapons while Dual Wielding", and PoB alternates its daggers:
# 2 + 1 + 2 Hits over the three uses of a series. SERIES below: Perforate and Haemorrhage.
DUAL: dict[str, dict[str, float]] = {BLOODIED: {"Strikes": 3.0}, CHARGED: {SPIN: 2.5}, SHADOW_ASSAULT: {"Strikes": 5.0 / 3.0},
                                     "Shadow Extraction": {"Shadow Extraction": 3.0}}  # (the last: preview/skills.py's)
ONE_SIDED = {WHIRLING: 4.5}  # (the row: one end of the staff)
# when in a use the first and the last Hit land (shares of the use's time; the lists above)
SPAN = {WHIRLING: (0.12, 0.73), RAPID: (0.12, 0.76), BLOODIED: (0.12, 0.61)}
WHY = {
    WHIRLING: ("the game's own animation has 17 damage areas a spin, an enemy in every second one, and its text says \"a series of "
               "spinning Strikes\"", "MEDIUM"),
    RAPID: ("\"a series of six rapid stabs\": the game's own animation deals the first five as Normal Strikes and the sixth as the "
            "Final Strike", "MEDIUM-HIGH"),
    BLOODIED: ("\"perform two slashing Strikes\", three with two swords (the game's own animation and its dual-wield stat)",
               "MEDIUM-HIGH"),
    SHADOW_ASSAULT: ("\"First and third Attack Hit separately with both weapons while Dual Wielding\": five Hits every three uses",
                     "MEDIUM-HIGH"),
}
# The three-use series of two 1.0 Sword Attacks (a plain use was read as the one set the search scored). Each step: its stat set's
# place in the skill and PoB's Hits a use with one weapon and with two (PoB gives every set of both skills the main + off pair, for
# their "less Damage while Dual Wielding"; the game's text: Perforate "Second and third Attack Hit separately with both weapons",
# Haemorrhage "First Attack" and its Final Strike; the animations agree: one, off + main, both). Perforate's steps have a pace
# each: 1, 2.5 and 0.85 of its Attack Speed (supplementary_stat_container_attack_speed_+%_final 150, -15); Haemorrhage's last
# 0.75. Perforate's Final Strike Hits and drills: "causing rapid additional Hits": its own Hit and the "Drill" set's, ONE Hit of
# it (the drill Hits every 0.15 s, for a time no file gives: checked, the skill's sets and its animation: the lower reading).
SERIES: dict[str, tuple[tuple[int, float, float], ...]] = {
    PERFORATE: ((1, 1.0, 0.5), (2, 1.0, 1.0), (3, 1.0, 1.0)), HAEMORRHAGE: ((1, 1.0, 1.0), (1, 1.0, 0.5), (2, 1.0, 1.0))}
SERIES_ADDS = {PERFORATE: 4}  # (the set the Final Strike adds)
SERIES_SETS = {PERFORATE: ("Strikes", "Hidden", "Hidden", "Drill"), HAEMORRHAGE: ("Normal Strikes", "Final Strike")}


def on() -> bool:
    return os.environ.get(SWITCH, "1") != "0"


def parts(name: str | None, dual: bool = False) -> dict[str, float]:
    """{stat set: PoB Hits on one enemy a use} of `name`; {} for a skill of one Hit."""
    if not on():
        return {}
    return dict((DUAL.get(name or "") if dual else None) or PARTS.get(name or "") or {})


def count(name: str | None, label: str | None, dual: bool = False) -> float:
    """PoB's Hits on one enemy a use of `name`'s stat set `label` (1 where nothing says more)."""
    return parts(name, dual).get(label or "", 1.0)


def is_dual(row: dict | None) -> bool:
    """Whether the bridge's useRates row says the skill swings two weapons (its "weapons": "alternate" or "both")."""
    return (row or {}).get("weapons") in ("alternate", "both")


def main_dual(build: Any, name: str | None, group: dict | None = None) -> bool:
    """Whether the main skill (its `group`, else the build's main one) swings two weapons, asked only of a skill whose Hits a use
    depend on it."""
    if name not in DUAL or not on():
        return False
    group = group or (build.main_group() if hasattr(build, "main_group") else None)
    if not group:
        return False
    return is_dual(next(iter(build.call("useRates", indices=[group["index"]], actives=[group.get("mainActiveSkill") or 1])
                             ["rates"] or ()), None))


def held(mods: list[dict] | None, name: str) -> float:
    """What this module's own line in `mods` (the last pass's) multiplies `name`'s DPS by: for a reader that takes a side
    skill's damage a Hit as its DPS over its Speed."""
    factor = 1.0
    for m in mods or ():
        if m.get("tag") == ENTRY and m.get("name") == "DPS" and m.get("type") == "MORE" and m.get("skill") == name:
            factor *= 1.0 + float(m.get("value") or 0.0) / 100.0
    return factor if factor > 0 else 1.0


def total(name: str | None, dps: dict[str, float], dual: bool = False) -> float:
    """A use's DPS with every Hit in, from PoB's DPS a stat set (each scored at one Hit); 0 where a set is missing."""
    want = parts(name, dual)
    if not want or any(dps.get(k, 0.0) <= 0 for k in want):
        return 0.0
    return sum(n * dps[k] for k, n in want.items())


def series(name: str | None, sets: list[dict], dual: bool = False, seconds: float = 5.0
           ) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
    """((the Hit damage, the ailments' damage and the seconds of an average use of a three-use series), (the same of its Final
    Strike)), from `sets` (the bridge's setRates, by place); None for another skill or a set without a speed. The series is
    taken as never broken (LOW, as models.COMBO_SEQUENCES). Its Bleed or Ignite: the strongest step's, at the share of the
    time it is on when the series brings it once each round (`seconds` a Bleeding's own 5); Poison and other damage over
    time by the use."""
    return None if (all_ := series_kinds(name, sets, dual, seconds)) is None else all_[:2]


def series_kinds(name: str | None, sets: list[dict], dual: bool = False, seconds: float = 5.0) -> tuple | None:
    """series' two tuples, and (FIX5, U500) the ailments' damage in each of them by its kind ({"BleedDPS": ...})."""
    from builder.search.models import number

    steps = SERIES.get(name or "")
    if not steps or not on():
        return None
    by = {int(s.get("index") or n): s for n, s in enumerate(sets or (), 1)}
    if any((by.get(at) or {}).get("label") != label for at, label in enumerate(SERIES_SETS[name], 1)):  # (another order: as before)
        return None
    if any(number((by.get(at) or {}).get("Speed")) <= 0 or number(by[at].get("TotalDPS")) <= 0 for at, _, _ in steps):
        return None

    def per_use(at: int, field: str) -> float:
        row = by.get(at) or {}
        return number(row.get(field)) / number(row.get("Speed")) if number(row.get("Speed")) > 0 else 0.0

    adds = SERIES_ADDS.get(name or "")
    hits, by_use, times, strongest = [], [], [], []
    for n, (at, one, two) in enumerate(steps):
        used = [(at, two if dual else one)] + ([(adds, 1.0)] if adds and n == len(steps) - 1 else [])
        hits.append(sum(k * per_use(a, "TotalDPS") for a, k in used))
        by_use.append(sum(k * per_use(a, f) for a, k in used for f in ("PoisonDPS", "TotalDot")))
        strongest.append(sum(max(number((by.get(a) or {}).get(f)) for a, _ in used) for f in ("BleedDPS", "IgniteDPS")))
        times.append(1.0 / number(by[at].get("Speed")))
    whole = sum(times)
    stays = max(strongest) * min(1.0, seconds / whole)  # (damage a second)
    average = (sum(hits) / len(steps), (sum(by_use) + stays * whole) / len(steps), whole / len(steps))
    top = strongest.index(max(strongest))
    kinds = ({}, {})
    for field in ("BleedDPS", "IgniteDPS"):
        each = [max(number((by.get(a) or {}).get(field)) for a in ((at,) if not adds or n < len(steps) - 1 else (at, adds)))
                for n, (at, _, _) in enumerate(steps)]
        kinds[0][field] = each[top] * min(1.0, seconds / whole) * whole / len(steps)
        kinds[1][field] = each[-1] * times[-1]
    for field in ("PoisonDPS", "TotalDot"):
        each = [(two if dual else one) * per_use(at, field) + (per_use(adds, field) if adds and n == len(steps) - 1 else 0.0)
                for n, (at, one, two) in enumerate(steps)]
        kinds[0][field], kinds[1][field] = sum(each) / len(steps), each[-1]
    return average, (hits[-1], by_use[-1] + strongest[-1] * times[-1], times[-1]), *kinds


def words(name: str, dual: bool = False) -> str:
    return " + ".join(f"{n:g} x {k}" if n != 1 else k for k, n in parts(name, dual).items())


def spread(name: str, factor: float, speed: float, dual: bool = False) -> list[dict]:
    """The Hits a use for the readers that count them (models.SPREAD_KEY): as many Hits of the scored set's size as the damage
    is worth, never more than the use lands (Rapid Assault's six stabs scored on its Final Strike are 2.25 of those: what
    counts Hits by number reads a little low). With the time they cover (models.SPREAD_LIFE_KEY)."""
    from builder.search import models

    k = min(factor, sum(parts(name, dual).values()))
    if k <= 1.0 + 1e-9:
        return []
    out = [{"kind": "SkillData", "skill": name, "key": models.SPREAD_KEY, "value": models._round(k)}]
    first, last = SPAN.get(name, (0.0, 0.0))
    if speed > 0 and last > first:
        out.append({"kind": "SkillData", "skill": name, "key": models.SPREAD_LIFE_KEY,
                    "value": models._round((last - first) / speed)})
    return out


def lines(name: str | None, scored: str | None, sets: list[dict], dual: bool = False, main: bool = True,
          forbidden: Any = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a skill whose every use lands all its PARTS: a DPS MORE of their sum over the `scored` set's own, from
    `sets` (the bridge's setRates read without this line). `main`: with the Hits a use for its on-hit readers. Rapid Assault and
    Bloodied Blade as the main skill go through their own mixes (models.detonated_set_model, shock_set_model), which hold their
    Explosions too."""
    from builder.search import models

    if not parts(name, dual) or ENTRY in (forbidden or ()):
        return [], []
    dps = {s.get("label"): models.number(s.get("TotalDPS")) for s in sets or ()}
    whole = total(name, dps, dual)
    if whole <= 0 or dps.get(scored, 0.0) <= 0:
        return [], []
    factor = whole / dps[scored]
    if name == SHADOW_ASSAULT and factor <= 1.0 + 1e-9:  # (one dagger: every use one Hit, as PoB)
        return [], []
    speed = next((models.number(s.get("Speed")) for s in sets if s.get("label") == scored), 0.0)
    mods = ([models.with_hit_cut(models.raw_mod("DPS", "MORE", 100 * (factor - 1), name, tag=ENTRY), 1.0)]
            if abs(factor - 1) > 1e-9 else [])
    if main:
        mods += spread(name, factor, speed, dual)
    why, sure = WHY[name]
    one = ONE_SIDED.get(name)
    return mods, [{
        "label": f"{name}: every Hit of a use{'' if main else ' (a Full DPS group)'}*", "value": f"x{factor:.2f}",
        "confidence": sure, "entry": ENTRY,
        "basis": (f"PoB scores one {scored} Hit a use ({dps[scored]:,.0f} DPS); a use lands {words(name, dual)} = "
                  f"{whole:,.0f} DPS: {why}" + (f". Row, if only one end of the staff hit: x{one:g}" if one else "")
                  + ". You are taken to stay at the boss for the whole use. Combo: still one a use (the lower reading)"),
        "play": (f"Stay beside the boss for all of {name}'s use: one Hit alone is x1, all of them x{factor:.2f}.")}]


def side(assumptions: Any, main: Any, forbidden: Any = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the skills of PARTS in the Full DPS groups beside the main one (one line a name, as
    Assumptions.multi_set_side; none for the main skill's own name, whose lines carry its tag). Their Hits a use, for the
    readers of side Hits, go on build.side_strikes {group: (Hits, how)}, a round behind."""
    from builder.search import models, squire

    build = assumptions.build
    build.side_strikes = {}
    if not on():
        return [], []
    main_index = (build.main_group() or {}).get("index")
    mods: list[dict] = []
    notes: list[dict] = []
    done = {getattr(main, "name", None)}
    groups = build.groups()
    his = squire.companion_groups(groups)  # (SQUIRE2: the skills in his gem are his, and his rotation holds their Hits a use)
    for group in groups:
        if not group.get("enabled") or group.get("index") == main_index or group.get("index") in his:
            continue
        for at, skill in enumerate(group.get("skills") or [], start=1):
            name = skill.get("name")
            if name not in PARTS or name == CHARGED or name == getattr(main, "name", None) or skill.get("disabled"):
                continue
            row = next(iter(build.call("useRates", indices=[group["index"]], actives=[at])["rates"]), None) or {}
            dual = is_dual(row)
            answer = build.call("setRates", index=group["index"], active=at, without=models.clean_rows(ENTRY))
            got, said = lines(name, answer.get("chosen"), answer.get("sets") or [], dual, False, forbidden)
            if not got:
                continue
            factor = held(got, name)
            hits = min(factor, sum(parts(name, dual).values()))
            build.side_strikes[group["index"]] = (hits, f"{hits:.3g} Hits a use of {name} (missing6's strikes)")
            if name in done:  # (another group's copy: the line goes by the skill's name and reaches it already)
                continue
            done.add(name)
            shown = group.get("fullDPS") and at == (group.get("mainActiveSkill") or 1)
            mods, notes = mods + got, notes + (said if shown else [])
    return mods, notes


def side_hits(build: Any, index: Any, name: str) -> tuple[float, str]:
    """(Hits a use, how) of side group `index`'s skill `name` (strikes.side, a round behind); (1, "") without."""
    if name not in PARTS:
        return 1.0, ""
    return (getattr(build, "side_strikes", None) or {}).get(index, (1.0, ""))
