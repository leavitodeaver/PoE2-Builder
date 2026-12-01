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

`through` carries a bank across a gap of `gap` seconds in which nothing can be hit (the boss's arrival, a boss's
off-field phase), with the build's TIMED gains (sources that need no target: regeneration, "every N seconds" lines,
Thaumaturgical Dynamism) still running; `fight_start` reads the bank at the boss's first targetable moment (BANK2, the
manager's 30 Nov rulings 1-4):
- the HEADLINE is CARRIED IN: the bank the build holds while mapping (from its own gains: the caller's `full`, never a
  flat number; 0 for a build with no source), through the load into the area (decaying, nothing gained: whether timers
  run during a load is UNVERIFIED, so the decay is counted and no gain) and then the boss's ARRIVAL GAP (bosses.ARRIVAL,
  per boss: R75-7 / R76-1), the build's self-driven timed gains running in it, plus its presses at the boss's first
  targetable moment. RESEARCH75's R75-6: charges survive the zone change with their timer running (MEDIUM, GGG forum
  threads 3884387 / 3671176); every other bank by analogy (MEDIUM after AUDIT45's A45-38: of all KeywordPopups only
  Runefather's Boast's says "lost when you ... change area"). 'Nothing carried in' is a labelled row
  (POE2_BANK_CARRY_IN=0 makes it the headline);
- the WORST CASE takes, per resource, its harshest gap (ruling 4): the start value at every real preset's game-paced gap,
  the lowest kept (the longest gap for what is carried in and decays, the shortest for what is built during it);
- rows: the load at 2 / 20 s (the 5 s headline THE USER's chosen guess, LOW; R76-1), the preset's own gap rows, the other end of the worst case's range.
A timed source's phase against a gap's start is unknown: its first gain is taken a full period in (the lower reading).
A source that picks its kind at random (Thaumaturgical Dynamism) is read as random arrivals at its mean rate.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

CARRY_IN = os.environ.get("POE2_BANK_CARRY_IN", "1") != "0"  # (ruling 1: carried in is the headline; =0 the row)
LOAD_ENV = os.environ.get("POE2_LOAD_S")  # (bosses.LOAD's note: 5 s, THE USER's chosen guess, LOW; rows 2 / 20 s)
# (BANK3, ruling 3's play-guide rows) the presses at the boss's first targetable moment (a Raging Cry, a "Gain N Rage when
# you use a Life Flask" drink: the callers' `press`) are counted; play_guide.bank_rows switches them off for its "without
# them" figure. RECORD: while a list, fight_start appends (resource, carried, nothing carried, press, boss) for each bank
# it reads, so the guide can name the banks a trial moved (None: nothing recorded).
PRESS_AT_START = True
RECORD: list | None = None
# (BANK3; RESEARCH76's R76-1) Monsters on a player-paced walk BEFORE the game-paced arrival gap: enemy-driven gains (kills,
# hits) can refill a bank there, so what is carried need only survive the gap after it, with no load between. The
# Aberration: "the walk to the meteor ... clip 1's path had monsters" (many small life bars, monsters or the player's
# minions: UNVERIFIED at 360p). A labelled ROW only (fight_start: "refilled on the walk's monsters"), never the headline,
# until it is settled; the worst case is untouched (its carried gap is the longest, the Raven's). No other preset's walk
# shows monsters before its bar (R75-7 / R76-1: two clips each; the arenas were empty) (checked: R75-7 and R76-1's
# tables; UNVERIFIED beyond those clips).
WALK_PACKS = {"The Aberration": "R76-1: monsters may line the walk to the meteor (clip dKeEomZhJqs; UNVERIFIED at 360p)"}
ZONE_WHY = ("carried in from the map: R75-6, charges survive the zone change into a boss area (MEDIUM, GGG forum "
            "threads), other banks by analogy (MEDIUM: only Runefather's Boast's text says 'lost when you change area')")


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
    `random`: arrivals at random at that mean spacing (Thaumaturgical Dynamism's random kind); `play`: it needs the player
    to USE A SKILL (casting at nothing for "Gain N Rage after Spending M Mana"), so it runs only in the USABLE part of an
    arrival gap (USABLE's note), where a passive one (regeneration, "every N seconds" lines) runs through all of it."""
    amount: float
    every: float | None
    what: str
    random: bool = False
    play: bool = False


def _decayed(rule: Decay, bank: float, dt: float) -> float:
    if dt <= rule.pause + 1e-12:
        return bank
    return 0.0 if rule.rate is None else max(0.0, bank - rule.rate * (dt - rule.pause))


def through(rule: Decay, start: float, gap: float, timed: tuple[Timed, ...] | list[Timed] = (),
            cap: float = math.inf, keeps: bool = False, quiet: float = 0.0, lock: float = 0.0) -> float:
    """The bank after `gap` s with no target, from `start` (its last gain at the gap's start), the `timed` gains running
    after the first `quiet` s (a load: nothing gained in it, BANK2) (each periodic one's first a full period after that;
    random ones: below), at most `cap`; a `play` gain only after a further `lock` s (BANK4: an intro that locks skills,
    USABLE's note). `keeps`: no loss at all (no inherent loss; a continuous source keeps the loss
    off too while it runs). An all-lost rule (charges) with a RANDOM source (Thaumaturgical Dynamism): the bank is kept
    with the chance the arrivals bridge every `pause`-long stretch (lapse_chance), else it holds what the arrivals of the
    last stretch built (their mean count, MEDIUM; BANK2: a random source read as clockwork bridged every gap it could)."""
    gap = max(0.0, gap)
    quiet = min(max(0.0, quiet), gap)
    lock = min(max(0.0, lock), gap - quiet)

    def begins(t: Timed) -> float:  # (when a source's gains start: after the load, and a play after the lock too)
        return quiet + (lock if t.play else 0.0)

    bank = min(start, cap)
    rnd = [t for t in timed if t.random and t.every and t.every > 0 and t.amount > 0]
    if rule.rate is None and rnd and not keeps and gap > rule.pause + 1e-12:
        sure = [t for t in timed if not t.random]
        alone = through(rule, start, gap, sure, cap, keeps, quiet, lock)
        bridged = through(rule, start, gap, [*sure, *(Timed(t.amount, t.every, t.what, play=t.play) for t in rnd)], cap,
                          keeps, quiet, lock)
        quiet = max(begins(t) for t in rnd)  # (the random sources' own start: a play one's after the lock)
        r = sum(t.amount / t.every for t in rnd)
        first = max(0.0, min(gap, rule.pause) - quiet)  # (the first stretch: gains only after the quiet one)
        p = min(1.0, math.exp(-r * first) * (1.0 + r * max(0.0, gap - rule.pause)))
        # (what the arrivals hold after the last empty stretch: from a stretch's start their count; past one whole stretch
        # the renewal mean e^(r x pause) - 1, the count since the last gap longer than the pause (BANK2; checked by a
        # simulation for 2b75c's 0.067/s against 15 s: 1.56 held at the cap of 5, the formula 1.73 uncapped))
        span = gap - quiet
        last = min(cap, r * span if span < rule.pause else math.expm1(r * rule.pause))
        kept = max(bridged, min(cap, bank + sum(t.amount * (gap - quiet) / t.every for t in rnd)))
        return (1.0 - p) * max(kept, alone) + p * max(alone, last)
    flows = [(begins(t), t.amount) for t in timed if t.every is None and t.amount > 0]
    flow = sum(a * (gap - b) for b, a in flows)
    beats = sorted((begins(t) + k * t.every, t.amount) for t in timed if t.every and t.every > 0 and t.amount > 0
                   for k in range(1, int((gap - begins(t)) / t.every + 1e-9) + 1))
    if keeps:  # ("No inherent loss": nothing lost at all)
        return min(cap, bank + flow + sum(a for _, a in beats))
    if flows:  # (Rage never decays while it is regenerating: the loss runs only until the first flow starts)
        return min(cap, _decayed(rule, bank, min(b for b, _ in flows)) + flow + sum(a for _, a in beats))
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


# (BANK4; RESEARCH78's R78-4, pinnacle-intro-skill-use-r78.md; the manager's 1 Dec 09:51 ruling, its Atziri part
# REVERSED 10:40 (AUDIT46 A46-106: never zero on an unverified claim)) The USABLE part of a
# boss's arrival gap: the in-arena seconds in which the player can USE SKILLS (casts at nothing, buffs, Sigils, totems,
# minions). R78-4 saw normal control during the intro (Mana spent, casts, minions acting) at Zarokh, the Arbiter of Ash
# (HIGH for those clips), the King, the Aberration, the Bodach and the Raven (MEDIUM / MEDIUM-LOW), Xesht leaning usable
# (LOW: the player didn't try): the whole arrival gap is usable there. The exceptions, {name: (usable seconds, (row
# seconds, ...), confidence, what)}:
# - the Arbiter of Divinity: a ~14 s full-screen cinematic with no HUD (the cutscene buff, skippable), then ~5 s usable;
# - Atziri, the Red Queen: ~43 s of a scripted scene (greyed screen, the camera moving by itself); the one clip read shows
#   no cast until the bar, but nothing shows a lock (no cutscene buff seen, HUD up; whether input is blocked UNVERIFIED):
#   the headline counts the WHOLE intro usable (the manager's 10:40 reversal), and R78-4's lean (LOW-MEDIUM: skills locked
#   through her scene, 0 s usable) is a ROW (the entry's row seconds; fight_start's "R78-4's leaned locks" row).
# Olroth / Kulemak are player-paced (free control: paced_waits). What this changes: only gains that need a skill use
# (Timed.play; arrival_gap "build"; a press in the walk-in such as Demon Form's start). A CARRIED bank still decays over
# the whole gap (load + intro: nothing shows timers stop in a cutscene), and PASSIVE timed gains (regeneration, "every N
# seconds" lines) still run through a lock: the game's only lock here is BuffDefinitions' cutscene_grace_period, whose
# stats stop damage dealt / taken and minion actions, not regeneration or timers (R78-4; whether they run inside it is
# UNVERIFIED in game). (checked, R78-4: every BuffDefinitions id matching cutscene / cinematic / intro / cannot_act /
# skill_lock / disable_skill / cannot_use / dialogue / pacify / input, and every Stats id matching cannot_(use|perform|
# cast|attack)_skill / cannot_act / skills_disabled / cutscene / grace_period: no stat disables all skill use; patch notes
# 0.1.1 / 0.2.0 / 0.4.0 / 0.5.0 / 0.5.5: no line adds a skill lock to a boss intro; clips per boss as above.)
USABLE: dict[str, tuple[float, tuple[float, ...], str, str]] = {
    "Arbiter of Divinity": (5.0, (), "MEDIUM-LOW", "a ~14 s cinematic locks skills (no HUD; skippable), then ~5 s usable "
                            "before the bar (R78-4, clip W10yPV-HmJQ)"),
    "Atziri, the Red Queen": (math.inf, (0.0,), "the headline: no lock shown (UNVERIFIED either way)",
                              "a ~43 s scripted scene, counted usable: no lock shown; R78-4 leans locked (no cast seen "
                              "until the bar, clip f4Ta-ek7EgY; LOW-MEDIUM): row, 0 s usable"),
}


@dataclass(frozen=True)
class Gap:
    """The stretch before the boss's first targetable moment: `load` s (decay only) then `walk` s (the arrival gap: the
    timed gains run, the presses ready at its end), against `who`; `usable` (BANK4, USABLE's note): the part of `walk`
    in which skills can be used, its LAST seconds (a lock comes first); None: all of it."""
    load: float
    walk: float
    who: str
    how: str
    usable: float | None = None

    def __post_init__(self):
        object.__setattr__(self, "usable", self.walk if self.usable is None else max(0.0, min(self.walk, self.usable)))

    @property
    def lock(self) -> float:
        """The seconds of `walk` in which skills can't be used (before the usable part)."""
        return self.walk - self.usable


def usable_seconds(name: str, walk: float) -> tuple[float, str]:
    """(the usable seconds of `name`'s `walk` s arrival gap, why) (USABLE's note): all of it but for USABLE's bosses."""
    entry = USABLE.get(name)
    if not entry:
        return walk, ("skills usable throughout (R78-4)" if name else "")
    seconds, _rows, conf, what = entry
    return min(walk, seconds), f"{min(walk, seconds):g} s usable: {what}; {conf}"


def leaned_seconds(name: str, walk: float) -> float | None:
    """The usable seconds of `name`'s gap in R78-4's LEANED reading (USABLE's row seconds: Atziri's 0 s), None where the
    headline already reads it (no row)."""
    entry = USABLE.get(name)
    return min(walk, entry[1][0]) if entry and entry[1] else None


def load_seconds() -> float:
    from builder.search import bosses

    return float(LOAD_ENV) if LOAD_ENV else bosses.LOAD


def arrival_gaps(stats: dict | None) -> tuple[Gap, ...]:
    """The gaps fight_start reads (the module note): the scored preset's own, or every real preset's game-paced one for the
    worst case (and a preset without an entry). A player-paced boss: the load only (the player engages when ready); a
    phase reached mid-fight: none."""
    from builder.search import bosses

    load = load_seconds()
    try:
        name = bosses.of(stats).name
    except (AttributeError, KeyError, TypeError):
        name = bosses.WORST
    if name in bosses.ARRIVAL:
        seconds, _rows, how = bosses.arrival(name)
        if seconds is None:
            return (Gap(0.0 if "a phase change" in how else load, 0.0, name, how),)
        return (Gap(load, seconds, name, how, usable_seconds(name, seconds)[0]),)
    out = []
    for other in bosses.ARRIVAL:
        seconds, _rows, how = bosses.arrival(other)
        if seconds is not None:
            out.append(Gap(load, seconds, other, how, usable_seconds(other, seconds)[0]))
    return tuple(out)


def gap_text(gap: Gap) -> str:
    if not gap.who:
        return gap.how
    usable = f", {usable_seconds(gap.who, gap.walk)[1]}" if gap.lock > 0 else ""
    return (f"{gap.who}'s arrival: a {gap.load:g} s load (THE USER's chosen guess, LOW) + {gap.walk:g} s to its first targetable moment "
            f"({gap.how}{usable})")


@dataclass(frozen=True)
class Start:
    """The bank at the boss's first targetable moment: `value` (the headline), `empty` (nothing carried in), `carried`
    (carried in from the map), the rows, `how`, and the headline's gap."""
    value: float
    empty: float
    carried: float
    rows: tuple[tuple[str, float], ...]
    how: str
    gap: Gap | None = None


def fight_start(rule: Decay, cap: float, timed: tuple[Timed, ...] | list[Timed] = (), press: float = 0.0,
                press_how: str = "", keeps: bool = False, full: float | None = None,
                walk: float | None = None, stats: dict | None = None) -> Start:
    """(the module note) `cap`: the bank's maximum; `full`: the bank the build holds while mapping (default `cap`; 0 for
    a build with no source); `press`: what the build's presses at the boss's first targetable moment add; `walk`: one gap
    of that many seconds with no load (tests, callers without a boss), else the boss's own (arrival_gaps(stats))."""
    full = cap if full is None else max(0.0, full)
    press = press if PRESS_AT_START else 0.0
    gaps = (Gap(0.0, walk, "", f"a {walk:g} s gap"),) if walk is not None else arrival_gaps(stats)

    def at(start: float, g: Gap, load: float | None = None) -> float:
        load = g.load if load is None else load
        # (BANK3: a player-paced boss (paced_waits' note): the better of engaging at once and waiting its clip's time;
        # BANK4: a play gain only in the gap's usable part, USABLE's note)
        walks = ((g.walk, g.lock), *((w, 0.0) for w in paced_waits(g.who))) if g.who else ((g.walk, g.lock),)
        return max(min(cap, through(rule, start, load + w, timed, cap, keeps, quiet=load, lock=lock) + max(0.0, press))
                   for w, lock in walks)

    def opened(g: Gap) -> Gap:  # (USABLE's rows: skills usable through the whole intro)
        return Gap(g.load, g.walk, g.who, g.how)

    g_empty = min(gaps, key=lambda g: at(0.0, g))
    g_carried = min(gaps, key=lambda g: at(full, g))
    empty, carried = at(0.0, g_empty), at(full, g_carried)
    head, g_head, base = (carried, g_carried, full) if CARRY_IN else (empty, g_empty, 0.0)
    rows = [("nothing carried in", empty) if CARRY_IN else ("carried in from the map", carried)]
    if g_head.load > 0:
        rows += [(f"a {load:g} s load", at(base, g_head, load)) for load in (2.0, 20.0) if abs(load - g_head.load) > 1e-9]
    if len(gaps) > 1:
        for g in (min(gaps, key=lambda g: g.load + g.walk), max(gaps, key=lambda g: g.load + g.walk)):
            if g is not g_head:
                rows.append((f"{g.who}'s {g.load + g.walk:g} s", at(base, g)))
    elif walk is None and g_head.who:
        from builder.search import bosses

        rows += [(f"a {r:g} s arrival", at(base, Gap(g_head.load, r, "", "", r - g_head.lock)))
                 for r in bosses.arrival(g_head.who)[1]]
        if g_head.who in WALK_PACKS and full > 0:  # (WALK_PACKS' note: refilled just before the gap, no load)
            rows.append((f"refilled on the walk's monsters ({WALK_PACKS[g_head.who]})",
                         at(full, Gap(0.0, g_head.walk, g_head.who, ""))))
    plays = any(t.play for t in timed)
    if plays and any(g.lock > 0 for g in gaps):  # (BANK4: USABLE's row, R78-4's locks not read)
        rows.append(("skills usable through every intro (R78-4's locks not read)",
                     min(at(base, opened(g)) for g in gaps)))
    if plays and any(leaned_seconds(g.who, g.walk) is not None for g in gaps):  # (the 10:40 reversal's row)
        def leaned(g: Gap) -> Gap:
            u = leaned_seconds(g.who, g.walk)
            return g if u is None else Gap(g.load, g.walk, g.who, g.how, u)
        rows.append(("R78-4's leaned locks read (skills locked through Atziri's scene, LOW-MEDIUM)",
                     min(at(base, leaned(g)) for g in gaps)))
    reading = (f"carried in from the map ({full:.1f} held while mapping, from the build's own gains; {ZONE_WHY})"
               if CARRY_IN else "nothing carried in from the map (POE2_BANK_CARRY_IN=0)")
    worst = " (the worst case: the harshest of every real preset's gap for this resource)" if len(gaps) > 1 else ""
    how = (f"{rule.name} at the boss's first targetable moment: {head:.1f}, {reading}, through {gap_text(g_head)}{worst}; "
           f"{rule.why}; timed gains in the arrival gap: {timed_text(timed)}"
           + (f"; presses at the boss's first targetable moment: {press_how}" if press > 0 else "")
           + "; rows: " + "; ".join(f"{label}: {v:.1f}" for label, v in rows))
    if RECORD is not None:
        RECORD.append((rule.name, carried, empty, max(0.0, press), g_head.who))
    return Start(head, empty, carried, tuple(rows), how, g_head)


def arrival_seconds(stats: dict | None) -> tuple[float, str]:
    """(the load + arrival gap in seconds, how) for a model that reads a carried buff's duration against it (a buff gained
    on the last kill before the arena): the longest of arrival_gaps (a carried buff's harshest)."""
    g = max(arrival_gaps(stats), key=lambda g: g.load + g.walk)
    return g.load + g.walk, gap_text(g)


def paced_waits(who: str) -> tuple[float, ...]:
    """(BANK3; part 7 of BANK2's / BANK3's open items) For a PLAYER-PACED boss (bosses.ARRIVAL's None: Olroth, Kulemak;
    not the Fell Serpent's phase) the player engages when ready, so fight_start takes the better of engaging at once
    (the load only: a carried bank at its fullest) and waiting the seconds its clip showed (ARRIVAL's rows: Olroth's
    <= 31 s, Kulemak's <= 38 s, R75-7, LOW) while the build's own timed gains run (a bank BUILT in the arena). A
    player can wait longer still; the clip's time is the data there is (the lower reading). () for any other boss."""
    from builder.search import bosses

    entry = bosses.ARRIVAL.get(who)
    if not entry or entry[0] is not None or "a phase change" in entry[3]:
        return ()
    return tuple(entry[1])


GAP_KINDS = {"carry": "carry", "carried": "carry", "build": "build", "built": "build", "arrival": "arrival",
             "walk": "arrival"}


def arrival_gap(name: str | None, kind: str) -> tuple[float, str]:
    """(seconds, why): the boss's arrival gap for one resource (BANK3, for RAMP3's fight_ramp.build_gap / carry_gap; the
    manager's 30 Nov rulings 2 and 4). `name`: a preset's name (bosses.ARRIVAL), the worst case (bosses.WORST) or None
    (the default boss). `kind`:
    - "carry" (or "carried"): what a bank CARRIED IN from the map must survive: the load (decay only, R76-1 LOW) + the
      arrival gap; the worst case and a preset with no entry take the LONGEST of every real preset's game-paced gap; a
      player-paced boss (Olroth, Kulemak) the load only (the player engages at once); a phase reached mid-fight (the Fell
      Serpent) 0 (what is banked comes from the fight before it, on the field).
    - "build" (or "built"): the in-arena seconds a self-driven walk-in play has to BUILD a state before the boss is
      targetable: the USABLE part of the gap (BANK4, USABLE's note: the Arbiter of Divinity ~5 s after its cinematic;
      Atziri her whole ~43 s, R78-4's lean of 0 s a row only: leaned_seconds; no load: nothing is pressed during a load
      screen); the worst case takes the SHORTEST (the King's 2 s); a
      player-paced boss math.inf (the player engages when ready: as long as the build needs), said; a mid-fight phase 0.
    - "arrival" (or "walk") (BANK4): the whole in-arena gap, locks included (what "build" returned before R78-4), for a
      PASSIVE state built by time alone (regeneration, a timer); the worst case the SHORTEST (the King's 2 s); otherwise
      as "build".
    Reads the same table as fight_start (arrival_gaps), so a caller's gap and BANK's start values agree. For a
    player-paced boss fight_start itself takes the better of engaging at once and waiting its clip's time (paced_waits:
    a bounded "build" reading, where this returns math.inf)."""
    from builder.search import bosses

    which = GAP_KINDS.get(str(kind).lower())
    if which is None:
        raise ValueError(f"arrival_gap kind {kind!r}: 'carry' or 'build'")
    name = name or bosses.DEFAULT
    gaps = arrival_gaps({"_boss": name})
    worst = len(gaps) > 1
    entry = bosses.ARRIVAL.get(name)
    if entry is not None and entry[0] is None:  # (not a game-paced gap: arrival_gaps' note)
        g = gaps[0]
        phase = g.load == 0.0
        if which == "carry":
            what = ("a phase reached mid-fight: nothing to carry through" if phase
                    else f"player-paced: the {g.load:g} s load only (the player engages at once)")
            return g.load, f"{name}: {what} ({g.how})"
        if phase:
            return 0.0, f"{name}: a phase reached mid-fight, no walk-in ({g.how})"
        return math.inf, f"{name}: player-paced, the player engages when ready: as long as the build needs ({g.how})"
    if which == "carry":
        g = max(gaps, key=lambda g: g.load + g.walk)
        return g.load + g.walk, gap_text(g) + (" (the LONGEST of every real preset's game-paced gap: the worst case for "
                                               "a carried bank)" if worst else "")
    if which == "arrival":
        g = min(gaps, key=lambda g: g.walk)
        return g.walk, (f"{g.who}'s arrival: {g.walk:g} s in the arena before its first targetable moment, locks "
                        f"included ({g.how})" + (" (the SHORTEST of every real preset's game-paced gap: the worst case "
                                                 "for a state built by time alone)" if worst else ""))
    g = min(gaps, key=lambda g: g.usable)
    return g.usable, (f"{g.who}'s arrival: {g.usable:g} s of its {g.walk:g} s in the arena with skills usable before its "
                      f"first targetable moment ({usable_seconds(g.who, g.walk)[1]}; {g.how})"
                      + (f"; row, R78-4's leaned lock: {lean:g} s" if (lean := leaned_seconds(g.who, g.walk)) is not None
                         else "")
                      + (" (the SHORTEST usable part of every real preset's game-paced gap: the worst case for a state "
                         "built in the walk-in)" if worst else ""))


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
