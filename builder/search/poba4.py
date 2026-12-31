"""POBA4 (the PoB-readings audit, lane 4; 10 Dec 2026): models for PoB readings found wrong in that audit.

Low Life / Low Mana (POBA4_results.tsv, the LOWLIFE / LOWMANA rows: 25 templates, e.g. "#% increased Cast Speed when on
Low Life", "#% less damage taken while on Low Life", "#% increased Mana Cost Efficiency while on Low Mana", "#% of Damage
is taken from Mana before Life while not on Low Mana"). PoB parses "while / when on Low Life" to Condition:LowLife and
"on Low Mana" to Condition:LowMana (ModParser 1790-1797), which only its config boxes conditionLowLife (ConfigOptions
139) / conditionLowMana set: PoB has no automatic rule (checked: grep of CalcPerform / CalcDefence / CalcSetup for
LowLife / LowMana) and nothing in builder/ or engine/ sets either box (checked: grep conditionLowLife / conditionLowMana
over builder/, engine/, ledger/: only ledger/mechanics/catalog.yaml's prose). So every player Low Life / Low Mana line
counted 0 all fight, upsides (an UNDERCOUNT) and downsides alike, and every "while NOT on Low Mana" line counted all
fight (an OVERCOUNT for a build that sits on Low Mana).

(CORRECTED, AUDIT68 A67-60: PoB DOES set Low Life / Low Mana by itself for a RESERVED pool: CalcDefence 338-352 builds
"Low"..pool and turns it on when the unreserved part is at or below Low<pool>Percentage or 35%; a grep for the literal
missed it. So the reserved case is PoB's, and LOWLIFE1's lowlife.all_fight / lowlife.model own it with the cross-pool
thresholds and the 'instead' lines: the manager's 10 Dec 02:05 ruling.)

What this module counts, from the build (CLAUDE.md: no flat rates), split by what the state does to Life:
- SPENT (PoB's conditionLowLife / conditionLowMana box): a cost paid from the pool a use, refilled at recovery.refill_rate
  (PoB's ManaCost / ManaPerSecondCost, LifeCost / LifePerSecondCost and the refill): each use from the top (the
  unreserved part) is below the threshold for max(cost - (top - threshold), 0) / refill seconds of its 1 / Speed; spending
  at least the refill holds it at the bottom all fight (MEDIUM). Life really is low here, so the box's LifeRecoverable
  cap (CalcDefence 2863-2869) is right. KeywordPopups LowLife / LowMana "35% of its Maximum ... or less" (26650308); the
  build's "You are considered on Low Life / Mana while at N% ... instead" lines move the threshold (the highest, as
  LOWLIFE1's lowlife.thresholds; its Low<pool>Percentage correction isn't repeated here).
  (FIX3, U286 / U264) Mana goes by mana_curve.low_share where the cost cap has made this build's curve: what the boss's hits take
  from it counts there too, in time, and the casts it can't pay are read from the same curve. The rule above stays for Life, and for
  Mana without a curve (a minion main skill that you pay no Mana for).
- COUNT AS (the bridge's Condition flag, LIFE_FLAG_VAR / MANA_FLAG_VAR: never the box, whose cap cuts the hit pool to 35%
  of Life while Life isn't low: AUDIT69 A67-75):
  - "You count as on Low Life while not on Full Life" (you_count_as_low_life_while_not_on_full_life): 1 - the Full Life
    share (stats["_full_life"], recovery.full_life_share's, which the conditions round reads).
  - "You count as on Low Life while at N% of maximum Mana or below" (rank 950) / "...on Low Mana while at N% of maximum
    Life or below" (rank 951): the other pool SPENT down to N%. The other pool RESERVED there is LOWLIFE1's all-fight
    flag (its 10 Dec ~02:10 note: "your box only needs ... the cross-pool line while the other pool is SPENT down"); both
    are the one boolean Condition, so they never add.
- The boss's hits taking Life down to 35% are not counted (0, labelled: a build isn't played to sit there; RESEARCH if
  wanted). "...while affected by Vulnerability": not read (0, labelled).
Within each of the two, the largest share of the sources found is the state's share (overlapping ways there, MEDIUM).

Wired (the manager's 10 Dec 00:00 order 3; grant in scratch/manager/r10/shared_functions.tsv): conditions.CONDITIONS'
conditionLowLife / conditionLowMana entries call low_life_condition / low_mana_condition (SPENT), and its LIFE_FLAG_VAR /
MANA_FLAG_VAR entries low_life_flag_condition / low_mana_flag_condition (COUNT AS); each returns the Condition box
form: (0.0, how) off, (True, how) all fight, (True, how, share) part of it (Search.weigh_uptimes weighs a part-time box).
Conditions.evidence reads the pools into stats[POOLS_KEY] when a line of yours names Low Life / Low Mana. The Mana flask's
"N% more Recovery if used while on Low Mana" (flasks.low_mana_more) counts only when mana_falls_low says the build gets
there, the same reading.
"""

from __future__ import annotations

import re

from builder.search import mana_curve
from builder.search.traced import Traced

LOW_SHARE = 0.35  # KeywordPopups LowLife / LowMana (26650308)
MIN_SHARE = 0.01  # below this the box stays off (the conditions module's own floor is MIN_UPTIME; this module is pure)
LOW_FIELDS = ("Life", "LifeUnreserved", "LifeCost", "LifePerSecondCost", "LifeRegenRecovery",
              "Mana", "ManaUnreserved", "ManaCost", "ManaPerSecondCost", "ManaRegenRecovery", "Speed")
# (the manager's 10 Dec 00:00 order 3, wired) Conditions.evidence puts the round's read of the pools here: LOW_FIELDS and
# objective.RECOVERY_INPUTS from PoB with the search's added recovery (Build.added_stats: the Mana / Life flask recovery
# flasks.py works out, recoup ...), so the refill is recovery.refill_rate's (regeneration, leech, on-hit, flasks, recoup),
# the same refill conditions.leeching_shares reads. Without it (the pure tests): regeneration only.
POOLS_KEY = "_low_pools"
# (the manager's 10 Dec 02:05 ruling, AUDIT69 A67-75) a "count as on Low Life / Mana" state sets the condition alone, through
# the bridge's bridgeCondition<Name> config input (engine/bridge.lua installBridgeConditions: Condition:<Name> FLAG, in
# combat), NEVER PoB's conditionLowLife box: that box also caps LifeRecoverable at Life x the threshold (CalcDefence
# 2863-2869, keyed on configInput.conditionLowLife only), a defence undercount while Life isn't low.
LIFE_FLAG_VAR = "bridgeConditionLowLife"
MANA_FLAG_VAR = "bridgeConditionLowMana"

# A line of yours that pays (or costs) on your own Low Life / Low Mana; the enemy's ("against enemies on Low Life",
# "Enemies in your Presence count as being on Low Life") are not.
LOW_LIFE_USE = re.compile(r"\b(?:on|reaching) low life\b", re.I)
LOW_MANA_USE = re.compile(r"\b(?:on|reaching) low mana\b", re.I)
ENEMY_SIDE = re.compile(r"\b(?:enemies|enemy|targets?|monsters?)\b[^.;]*\blow (?:life|mana)\b", re.I)
LIFE_AT = re.compile(r"^You are considered on Low Life while at (\d+(?:\.\d+)?)% of maximum Life or below instead$", re.I)
MANA_AT = re.compile(r"^You are considered on Low Mana while at (\d+(?:\.\d+)?)% of maximum Mana or below instead$", re.I)
LIFE_FROM_MANA = re.compile(r"^You count as on Low Life while at (\d+(?:\.\d+)?)% of maximum Mana or below$", re.I)
MANA_FROM_LIFE = re.compile(r"^You count as on Low Mana while at (\d+(?:\.\d+)?)% of maximum Life or below$", re.I)
LIFE_NOT_FULL = re.compile(r"^You count as on Low Life while not on Full Life$", re.I)


def _num(value) -> float:
    if value.__class__ is Traced:  # (MISSING11, U182)
        return value
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _threshold(lines: list[str], pattern: re.Pattern) -> float:
    """The build's own threshold for the state (the highest "considered ... while at N%" line), else 35%."""
    return max((float(m.group(1)) / 100 for t in lines if (m := pattern.match(t.strip()))), default=LOW_SHARE)


def pool_low_share(stats: dict, pool: str, at: float) -> tuple[float, str]:
    """(share of the fight `pool` ("Life" / "Mana") is SPENT down to or below `at` x its maximum, how). A pool RESERVED to
    the threshold is not counted here (0, said so): PoB sets Low<pool> by itself there (CalcDefence 338-352: unreserved at
    or below Low<pool>Percentage or 35%) and LOWLIFE1's lowlife.all_fight owns that case (the manager's 10 Dec 02:05
    ruling, AUDIT69 A67-60 / A67-75), so it is never counted twice; the unreserved part is still the top a use spends from."""
    pools = stats.get(POOLS_KEY) or None
    if pool == "Mana" and pools and (flow := pools.get(mana_curve.KEY)):  # (FIX3, U286: the curve that pays the casts)
        return mana_curve.low_share(flow, at)
    if pool == "Life" and pools and (flow := pools.get(mana_curve.LIFE_KEY)):  # (U820: the Life that your skills Sacrifice)
        return mana_curve.stand_low_share(flow, at)
    if pool == "Life" and pools and mana_curve.SPENT and (flow := pools.get(mana_curve.LIFE_COST_KEY)):
        return mana_curve.low_share(flow, at, "Life")  # (U425: the Life that your skills cost, over the fight's own length)
    read = {**stats, **pools} if pools else stats
    top, unreserved = _num(read.get(pool)), read.get(f"{pool}Unreserved")
    if top <= 0:
        return 0.0, f"no {pool} pool"
    free = _num(unreserved) if unreserved is not None else top
    line = at * top
    if free <= line:
        return 0.0, (f"unreserved {pool} {free:,.0f} is at or below {at:.0%} of {top:,.0f}: reserved there all fight, "
                     f"PoB's own Low{pool} (CalcDefence 338-352) and LOWLIFE1's (not counted here)")
    cost, speed = _num(read.get(f"{pool}Cost")), _num(read.get("Speed"))
    spend = _num(read.get(f"{pool}PerSecondCost")) or cost * speed
    if pools:
        from builder.search import recovery

        regen, refilled = recovery.refill_rate(read, pool)
    else:
        regen = _num(read.get(f"{pool}RegenRecovery"))
        refilled = f"regenerated {regen:,.1f}/s (flasks / leech / other income not read here)"
    if spend <= 0:
        return 0.0, f"nothing spends {pool} (unreserved {free:,.0f} > {at:.0%} of {top:,.0f})"
    if regen <= spend:
        return 1.0, f"spends {spend:,.1f} {pool}/s against {refilled}: held at the bottom all fight (MEDIUM)"
    below = max(cost - (free - line), 0.0) / regen
    share = min(1.0, below * speed) if speed > 0 else 0.0
    return share, (f"each {cost:,.1f}-{pool} use from {free:,.0f} is at or below {at:.0%} of {top:,.0f} for {below:.2f} s "
                   f"of its {1 / speed if speed > 0 else 0:.2f} s; {refilled}")


def mana_falls_low(spend: float, regen: float) -> bool:
    """Whether Mana falls to Low Mana when the build waits for it (flasks.low_mana_more's gate, so the flask's "more
    Recovery if used while on Low Mana" and conditionLowMana agree): the build spends at least the Mana it regenerates
    without the flask (`spend`, `regen` a second). A build whose casts outrun regeneration only per cast (one cast over
    65% of its Mana) is not read here (labelled; the lower reading for the flask)."""
    return spend > 0 and spend >= regen


def low_life_share(lines: list[str], stats: dict) -> tuple[float, str]:
    """(share of the fight your Life is SPENT down to Low Life, how): PoB's conditionLowLife box (module note)."""
    share, how = pool_low_share(stats, "Life", _threshold(lines, LIFE_AT))
    return share, how + "; the boss's hits taking Life to Low Life not counted (0, labelled)"


def low_mana_share(lines: list[str], stats: dict) -> tuple[float, str]:
    """(share of the fight your Mana is SPENT down to Low Mana, how): PoB's conditionLowMana box (module note)."""
    return pool_low_share(stats, "Mana", _threshold(lines, MANA_AT))


def low_life_count_as(lines: list[str], stats: dict) -> tuple[float, str]:
    """(share of the fight a line of yours COUNTS you as on Low Life while Life isn't low, how): the flag, not the box
    (module note). "...while not on Full Life": 1 - the Full Life share; "...while at N% of maximum Mana or below": the
    Mana side SPENT down to N% (reserved there: LOWLIFE1's lowlife.all_fight flag)."""
    from builder.search import missing3

    found = [(0.0, "no count-as line of yours")]
    for t in lines:
        if m := LIFE_FROM_MANA.match(t.strip()):
            share, how = pool_low_share(stats, "Mana", float(m.group(1)) / 100)
            found.append((share, f"your line counts Mana at or below {m.group(1)}%: {how}"))
        elif LIFE_NOT_FULL.match(t.strip()):
            full = stats.get("_full_life")
            share = 1.0 - _num(full[0]) if full else 0.0
            found.append((share, f"your line counts any time below Full Life: {share:.0%} ("
                                 f"{full[1] if full else 'no Full Life share read: 0'})"))
        elif m := missing3.LOW_LIFE_LINGERS.match(t.strip()):  # (MISSING3 U20: Redbeak)
            share, how = pool_low_share(stats, "Life", _threshold(lines, LIFE_AT))
            uses = _num({**stats, **(stats.get(POOLS_KEY) or {})}.get("Speed"))
            found.append(missing3.low_life_lingers(float(m.group(1)), share, how, uses))
    return max(found, key=lambda x: x[0])


def low_mana_count_as(lines: list[str], stats: dict) -> tuple[float, str]:
    """(share of the fight a line of yours COUNTS you as on Low Mana, how): "...while at N% of maximum Life or below",
    the Life side SPENT down to N% (reserved there: LOWLIFE1's)."""
    found = [(0.0, "no count-as line of yours")]
    for t in lines:
        if m := MANA_FROM_LIFE.match(t.strip()):
            share, how = pool_low_share(stats, "Life", float(m.group(1)) / 100)
            found.append((share, f"your line counts Life at or below {m.group(1)}%: {how}"))
    return max(found, key=lambda x: x[0])


def _uses(lines: list[str], use: re.Pattern) -> bool:
    return any(use.search(t) and not ENEMY_SIDE.search(t) for t in lines)


def _box(share: float, how: str, state: str) -> tuple:
    if share < MIN_SHARE:
        return 0.0, f"never on {state}: {how}"
    if share >= 1.0 - 1e-9:
        return True, f"on {state} all fight: {how}"
    return True, f"on {state} {share:.0%} of the fight: {how}", share


def low_life_condition(lines: list[str], stats: dict) -> tuple:
    """Condition value_fn for PoB's conditionLowLife box (Life SPENT down: the box's LifeRecoverable cap is right there);
    (0.0, "") without a Low Life line of yours."""
    if not _uses(lines, LOW_LIFE_USE):
        return 0.0, ""
    return _box(*low_life_share(lines, stats), "Low Life")


def low_mana_condition(lines: list[str], stats: dict) -> tuple:
    """Condition value_fn for PoB's conditionLowMana box (Mana SPENT down); (0.0, "") without a Low Mana line of yours."""
    if not _uses(lines, LOW_MANA_USE):
        return 0.0, ""
    return _box(*low_mana_share(lines, stats), "Low Mana")


def low_life_flag_condition(lines: list[str], stats: dict) -> tuple:
    """Condition value_fn for the bridge's LIFE_FLAG_VAR (Condition:LowLife alone, no LifeRecoverable cap): the count-as
    states (module note); (0.0, "") without a Low Life line of yours."""
    if not _uses(lines, LOW_LIFE_USE):
        return 0.0, ""
    return _box(*low_life_count_as(lines, stats), "Low Life (counted as; Life not low: a flag, PoB's box not set)")


def low_mana_flag_condition(lines: list[str], stats: dict) -> tuple:
    """Condition value_fn for the bridge's MANA_FLAG_VAR (Condition:LowMana alone): the count-as state."""
    if not _uses(lines, LOW_MANA_USE):
        return 0.0, ""
    return _box(*low_mana_count_as(lines, stats), "Low Mana (counted as; a flag)")
