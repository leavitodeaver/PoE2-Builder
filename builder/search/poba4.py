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

The share of the fight on Low Life / Low Mana, from the build (CLAUDE.md: no flat rates):
- KeywordPopups LowLife "35% of its Maximum Life or less", LowMana "35% of your Maximum Mana or less" (26650308); the
  build's own "You are considered on Low Life / Mana while at N% ... instead" lines move the threshold.
- RESERVED: unreserved Life (PoB's LifeUnreserved) at or below the threshold x maximum Life: on Low Life all fight (the
  pool can't fill past its unreserved part); the same for Mana (ManaUnreserved). Sources: life_reservation stats,
  skill_reserve_life_instead_of_mana, "Reserves N% of Life", Blood Magic (Stats.json 26650308).
- SPENT: a cost paid from the pool a use, refilled at its regeneration (PoB's ManaCost / ManaPerSecondCost /
  ManaRegenRecovery, LifeCost / LifePerSecondCost / LifeRegenRecovery): each use from the top (the unreserved part) is
  below the threshold for max(cost - (top - threshold), 0) / regeneration seconds of its 1 / Speed; spending at least
  what regenerates holds it at the bottom: all fight (MEDIUM: flasks, leech and the other income not counted here, as
  conditions.mana_above_share).
- "You count as on Low Life while not on Full Life" (you_count_as_low_life_while_not_on_full_life): 1 - the Full Life
  share (stats["_full_life"], recovery.full_life_share's, which the conditions round reads).
- "You count as on Low Life while at N% of maximum Mana or below" (unique_you_count_as_on_low_life_while_at_%_of_maximum_
  mana_or_below; PoB parses it to a LIFE threshold, LowLifePercentage, a wrong reading: POBA4 rank 950): the Mana side's
  share at N%. "You count as on Low Mana while at N% of maximum Life or below" (rank 951): the Life side's at N%.
- The boss's hits taking Life down to 35% are not counted (0, labelled: a build isn't played to sit there; RESEARCH if
  wanted). "...while affected by Vulnerability": not read (0, labelled).
The largest share of the sources found is the state's share (they are all ways of being there; overlapping, MEDIUM).

Wired (the manager's 10 Dec 00:00 order 3; grant in scratch/manager/r10/shared_functions.tsv): conditions.CONDITIONS'
conditionLowLife / conditionLowMana entries call low_life_condition / low_mana_condition, which return the Condition box
form: (0.0, how) off, (True, how) all fight, (True, how, share) part of it (Search.weigh_uptimes weighs a part-time box).
Conditions.evidence reads the pools into stats[POOLS_KEY] when a line of yours names Low Life / Low Mana. The Mana flask's
"N% more Recovery if used while on Low Mana" (flasks.low_mana_more) counts only when mana_falls_low says the build gets
there, the same reading.
"""

from __future__ import annotations

import re

LOW_SHARE = 0.35  # KeywordPopups LowLife / LowMana (26650308)
MIN_SHARE = 0.01  # below this the box stays off (the conditions module's own floor is MIN_UPTIME; this module is pure)
LOW_FIELDS = ("Life", "LifeUnreserved", "LifeCost", "LifePerSecondCost", "LifeRegenRecovery",
              "Mana", "ManaUnreserved", "ManaCost", "ManaPerSecondCost", "ManaRegenRecovery", "Speed")
# (the manager's 10 Dec 00:00 order 3, wired) Conditions.evidence puts the round's read of the pools here: LOW_FIELDS and
# objective.RECOVERY_INPUTS from PoB with the search's added recovery (Build.added_stats: the Mana / Life flask recovery
# flasks.py works out, recoup ...), so the refill is recovery.refill_rate's (regeneration, leech, on-hit, flasks, recoup),
# the same refill conditions.leeching_shares reads. Without it (the pure tests): regeneration only.
POOLS_KEY = "_low_pools"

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
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _threshold(lines: list[str], pattern: re.Pattern) -> float:
    """The build's own threshold for the state (the highest "considered ... while at N%" line), else 35%."""
    return max((float(m.group(1)) / 100 for t in lines if (m := pattern.match(t.strip()))), default=LOW_SHARE)


def pool_low_share(stats: dict, pool: str, at: float) -> tuple[float, str]:
    """(share of the fight `pool` ("Life" / "Mana") is at or below `at` x its maximum, how): reserved, or spent."""
    pools = stats.get(POOLS_KEY) or None
    read = {**stats, **pools} if pools else stats
    top, unreserved = _num(read.get(pool)), read.get(f"{pool}Unreserved")
    if top <= 0:
        return 0.0, f"no {pool} pool"
    free = _num(unreserved) if unreserved is not None else top
    line = at * top
    if free <= line:
        return 1.0, (f"unreserved {pool} {free:,.0f} is at or below {at:.0%} of {top:,.0f}: there all fight "
                     f"(reservation)")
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
    """(share of the fight you are on Low Life, how), the largest of the build's ways there (module note)."""
    at = _threshold(lines, LIFE_AT)
    found = [pool_low_share(stats, "Life", at)]
    for t in lines:
        if m := LIFE_FROM_MANA.match(t.strip()):
            share, how = pool_low_share(stats, "Mana", float(m.group(1)) / 100)
            found.append((share, f"your line counts Mana at or below {m.group(1)}%: {how}"))
        elif LIFE_NOT_FULL.match(t.strip()):
            full = stats.get("_full_life")
            share = 1.0 - _num(full[0]) if full else 0.0
            found.append((share, f"your line counts any time below Full Life: {share:.0%} ("
                                 f"{full[1] if full else 'no Full Life share read: 0'})"))
    share, how = max(found, key=lambda x: x[0])
    return share, how + "; the boss's hits taking Life to Low Life not counted (0, labelled)"


def low_mana_share(lines: list[str], stats: dict) -> tuple[float, str]:
    """(share of the fight you are on Low Mana, how), the largest of the build's ways there (module note)."""
    at = _threshold(lines, MANA_AT)
    found = [pool_low_share(stats, "Mana", at)]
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
    """Condition value_fn for PoB's conditionLowLife box (module note); (0.0, "") without a Low Life line of yours."""
    if not _uses(lines, LOW_LIFE_USE):
        return 0.0, ""
    return _box(*low_life_share(lines, stats), "Low Life")


def low_mana_condition(lines: list[str], stats: dict) -> tuple:
    """Condition value_fn for PoB's conditionLowMana box (module note); (0.0, "") without a Low Mana line of yours."""
    if not _uses(lines, LOW_MANA_USE):
        return 0.0, ""
    return _box(*low_mana_share(lines, stats), "Low Mana")
