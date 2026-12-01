"""Banked resources through a gap with no target (BANK1, MECH-C; AUDIT45 A45-1 / A45-19, RESEARCH75 R75-1, the
manager's 30 Nov 16:46 brief, THE USER's 30 Nov 16:30 "missed obvious caveats" concern).

ONE rule for every banked resource, instead of one start per model. A banked resource is one the game keeps between
fights and only takes away after a stretch without a gain:
- Rage: "lose 1 Rage every 0.2 seconds. Rage loss is paused for 4 seconds upon gaining Rage, or after taking damage"
  (KeywordPopups Rage; patch 0.4.0 "5 rage per second if you have not taken damage or gained rage in the past 4
  seconds"; "your rage will never decay while it is regenerating"); the build's own later / faster / slower lines
  through models.rage_loss.
- Glory: "Skills lose 2 Glory per second if they haven't gained Glory in the past 15 seconds" (KeywordPopups Glory;
  0.3.0: 15 s, was 30), per skill.
- Mountain's Teachings: "All Mountain's Teachings are lost if you go 20 seconds without gaining any" (KeywordPopups
  MountainsTeachings).
- Charges: "Charges last for 15 seconds by default, refreshing whenever you gain another charge of the same type"
  (KeywordPopups Charges): all of one kind go at once, the build's own duration per kind.

`through` carries a bank across a gap of `gap` seconds in which nothing can be hit (the walk into a pinnacle arena, a
boss's off-field phase), with the build's TIMED gains (sources that need no target: regeneration, "every N seconds"
lines, Thaumaturgical Dynamism) still running; `fight_start` reads the bank at the boss's first targetable moment:
- the HEADLINE until RESEARCH75's R75-6 answers whether a bank survives the zone change into the arena: nothing carried
  in from the map, only what the walk-in's timed gains build, plus the build's own presses at the boss's first
  targetable moment (Raging Cry on a unique boss's 20 Power, a Life flask's Rage);
- a labelled ROW: carried in from the map full, decayed over the walk-in (POE2_BANK_CARRY_IN=1 makes it the headline
  once R75-6 says a bank survives the load);
- the walk-in: WALK_IN s (R75-1's clips: the Arbiter of Ash's approach ~11 s to the sealed door, Xesht's intro ~17 s to
  its life bar; LOW-MEDIUM), with 0 s and WALK_IN_LONG rows.
A timed source's phase against a gap's start is unknown: its first gain is taken a full period in (the lower reading).
A source that picks its kind at random (Thaumaturgical Dynamism) is read as random arrivals at its mean rate.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

WALK_IN = float(os.environ.get("POE2_WALK_IN", "11"))  # s (R75-1: the Arbiter of Ash's ~11 s approach; LOW-MEDIUM)
WALK_IN_LONG = 17.0  # s (R75-1: Xesht's intro, ~17 s to its life bar)
CARRY_IN = os.environ.get("POE2_BANK_CARRY_IN", "0") == "1"  # (R75-6 open: the carried-in row as the headline)
WALK_WHY = (f"the walk-in {WALK_IN:g} s (R75-1's clips: the Arbiter of Ash's approach ~11 s, Xesht's intro ~17 s; "
            "LOW-MEDIUM)")
ZONE_WHY = ("whether a bank survives the zone change into a pinnacle arena is open (RESEARCH75 R75-6): the headline "
            "carries nothing in from the map, the carried-in reading is a row")


@dataclass(frozen=True)
class Decay:
    """A resource's own loss rule: `pause` s without a gain before any loss, then `rate` lost a second (None: all lost
    at once)."""
    name: str
    pause: float
    rate: float | None
    why: str


RAGE = Decay("Rage", 4.0, 5.0, "KeywordPopups Rage: the loss paused 4 s after a gain, then 1 every 0.2 s")
GLORY = Decay("Glory", 15.0, 2.0, "KeywordPopups Glory: 2 a second after 15 s without a gain, per skill")
MOUNTAIN = Decay("Mountain's Teachings", 20.0, None,
                 "KeywordPopups MountainsTeachings: all lost after 20 s without a gain")


def rage_rule(pause: float, rate: float) -> Decay:
    """RAGE with the build's own pause and loss a second (models.rage_loss)."""
    return Decay("Rage", pause, rate, f"Rage: the loss paused {pause:g} s after a gain, then {rate:g} a second "
                                      "(KeywordPopups Rage with the build's own lines)")


def charges(kind: str, duration: float) -> Decay:
    """A charge kind's rule at the build's own duration."""
    return Decay(f"{kind} Charges", duration, None,
                 f"KeywordPopups Charges: all {kind} Charges lost {duration:g} s after the last gain of that kind")


@dataclass(frozen=True)
class Timed:
    """A gain that needs no target: `amount` each `every` s (None: continuous, `amount` a second, e.g. regeneration);
    `random`: arrivals at random at that mean spacing (Thaumaturgical Dynamism's random kind)."""
    amount: float
    every: float | None
    what: str
    random: bool = False


def _decayed(rule: Decay, bank: float, dt: float) -> float:
    if dt <= rule.pause + 1e-12:
        return bank
    return 0.0 if rule.rate is None else max(0.0, bank - rule.rate * (dt - rule.pause))


def through(rule: Decay, start: float, gap: float, timed: tuple[Timed, ...] | list[Timed] = (),
            cap: float = math.inf, keeps: bool = False) -> float:
    """The bank after `gap` s with no target, from `start` (its last gain at the gap's start), the `timed` gains running
    (each periodic one's first a full period in; random ones at their mean spacing), at most `cap`. `keeps`: no loss at
    all (no inherent loss, regeneration: a continuous source keeps the loss off too)."""
    gap = max(0.0, gap)
    bank = min(start, cap)
    flow = sum(t.amount for t in timed if t.every is None and t.amount > 0)
    beats = sorted((k * t.every, t.amount) for t in timed if t.every and t.every > 0 and t.amount > 0
                   for k in range(1, int(gap / t.every + 1e-9) + 1))
    if keeps or flow > 0:  # (nothing lost: Rage never decays while regenerating; "No inherent loss")
        return min(cap, bank + flow * gap + sum(a for _, a in beats))
    last = 0.0
    for when, amount in beats:
        bank = min(cap, _decayed(rule, bank, when - last) + amount)
        last = when
    return min(cap, _decayed(rule, bank, gap - last))


def lapse_chance(rule: Decay, gap: float, timed: tuple[Timed, ...] | list[Timed] = ()) -> float:
    """For an all-lost rule (charges, Mountain's Teachings): the chance the timed gains FAIL to bridge a gap of `gap` s,
    i.e. some `pause`-long stretch of it passes with no timed gain (the caller's own chance the last hit gain came long
    enough before stays its own). A periodic source at most `pause` apart always bridges; the rest are read as random
    arrivals: e^(-r min(gap, pause)) x (1 + r max(0, gap - pause)), at most 1 (MEDIUM)."""
    if any(t.every is None and t.amount > 0 for t in timed):
        return 0.0
    if any(t.every and not t.random and t.every <= rule.pause + 1e-9 and t.amount > 0 for t in timed):
        return 0.0
    r = sum(1.0 / t.every for t in timed if t.every and t.amount > 0)
    if r <= 0:
        return 1.0
    return min(1.0, math.exp(-r * min(gap, rule.pause)) * (1.0 + r * max(0.0, gap - rule.pause)))


def timed_text(timed: tuple[Timed, ...] | list[Timed]) -> str:
    return ", ".join(t.what for t in timed) if timed else "none"


@dataclass(frozen=True)
class Start:
    """The bank at the boss's first targetable moment: `value` (the headline), `empty` (nothing carried in), `carried`
    (carried in full from the map), the walk-in rows, and `how`."""
    value: float
    empty: float
    carried: float
    rows: tuple[tuple[str, float], ...]
    how: str


def fight_start(rule: Decay, cap: float, timed: tuple[Timed, ...] | list[Timed] = (), press: float = 0.0,
                press_how: str = "", keeps: bool = False, full: float | None = None,
                walk: float | None = None) -> Start:
    """(the module note) `cap`: the bank's maximum; `full`: what a full bank carried in is (default `cap`); `press`:
    what the build's presses at the boss's first targetable moment add (after the walk-in)."""
    walk = WALK_IN if walk is None else walk
    full = cap if full is None else full

    def at(start: float, w: float) -> float:
        return min(cap, through(rule, start, w, timed, cap, keeps) + max(0.0, press))

    empty, carried = at(0.0, walk), at(full, walk)
    rows = (("nothing carried in, a 0 s walk-in", at(0.0, 0.0)),
            (f"nothing carried in, a {WALK_IN_LONG:g} s walk-in", at(0.0, WALK_IN_LONG)),
            ("carried in full, a 0 s walk-in", at(full, 0.0)),
            (f"carried in full, a {WALK_IN_LONG:g} s walk-in", at(full, WALK_IN_LONG)))
    value = carried if CARRY_IN else empty
    how = (f"{rule.name} at the boss's first targetable moment: {value:.1f} ("
           + ("carried in full and decayed over the walk-in (POE2_BANK_CARRY_IN)" if CARRY_IN else
              "nothing carried in from the map") + f"; {WALK_WHY}; {rule.why}; timed gains during it: "
           + timed_text(timed) + (f"; presses at the boss's first targetable moment: {press_how}" if press > 0 else "")
           + f"); row, carried in full from the map: {carried:.1f} ({ZONE_WHY}); "
           + "; ".join(f"{label}: {v:.1f}" for label, v in rows))
    return Start(value, empty, carried, rows, how)


def fight_on(build, stats: dict) -> float:
    """The on-field fight in seconds: the boss preset's pool over the build's Full DPS (a round behind), as conditions
    sets stats["_fight_on"] for the charge lapse; 0 when not known."""
    known = stats.get("_fight_on")
    if known:
        return float(known)
    from builder.search import bosses, conditions

    found = getattr(build, "stats", None) or {}
    try:
        full = float(found.get("FullDPS") or found.get("CombinedDPS") or 0.0)
        return conditions.boss_pool(bosses.of(stats).name) / full if full > 0 else 0.0
    except (AttributeError, KeyError, TypeError, ValueError):
        return 0.0


def off_gaps(stats: dict, fight: float) -> list[tuple[float, float, str]]:
    """The boss's off-field gaps in a fight of `fight` s on the field: [(seconds, how many, where)] from the charge
    lapse's own reading (conditions.lapse_events: the preset's phase gates, else its bosses.ABSENT entries; the worst
    case the longest known pause, once a fight: the manager's 27 Nov 21:33 ruling); [] when none or no fight length."""
    if fight <= 0:
        return []
    from builder.search import bosses, conditions

    try:
        events, every, source = conditions.lapse_events(bosses.of(stats).name)
    except (AttributeError, KeyError, TypeError):
        return []
    count = conditions.events_by(fight, every) if every else 1.0
    return [(t, count, f"{what} ({source})") for t, what in events if t and count > 0]


def gap_change(rule: Decay, level: float, cap: float, gaps: list[tuple[float, float, str]],
               timed: tuple[Timed, ...] | list[Timed] = (), keeps: bool = False) -> tuple[float, str]:
    """(the bank's change summed over the fight's off-field `gaps`, how): each gap starts at `level` (the bank's mean
    when the boss leaves) and runs through `through` with the build's timed gains."""
    total, parts = 0.0, []
    for t, n, what in gaps:
        after = through(rule, level, t, timed, cap, keeps)
        total += n * (after - level)
        parts.append(f"{n:.2f} x {t:g} s ({what}): {level:.1f} -> {after:.1f}")
    return total, "; ".join(parts)
