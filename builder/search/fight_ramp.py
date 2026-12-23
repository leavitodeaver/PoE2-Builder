"""(RAMP1; AUDIT45 A45-31 / A45-32 / A45-2; the manager's ruling, 30 Nov ~17:00, after THE USER's 27 Nov rule "Real
fight, sustained row") Shared readers for states that BUILD UP during a fight, and for "Recently" windows.

1. The real fight. A boss fight starts with no debuff on the boss and with the player's stacks / charges / buffs at what
   the build carries in (BANK1's start values; 0 where it carries nothing). Every state then builds at the build's own
   rate. The headline is the DPS over the REAL fight (the boss's pool over the build's DPS), so each state counts at its
   AVERAGE OVER THAT FIGHT, the steady (sustained) value a labelled row. On a sub-second fight (example build 4: ~0.6 s)
   a debuff that needs 2 s to build is barely there; on a 60 s fight it is there for nearly all of it.
   - fight_mean(value_at, seconds): a state's mean over [0, seconds] from its value at each moment;
   - fight_seconds(pool, dps, factor_at): the real fight's length when the DPS at moment t is dps x factor_at(t) (the
     fight shortens as the states build: solved, never a flat length).

2. "Recently" (KeywordPopups: the past 4 seconds). The share of the fight with at least one event in the window, from the
   events' OWN timing (CLAUDE.md: "A player who takes the mechanic plays to feed it"):
   - PERIODIC (the build's own presses, cooldowns, timers, durations; a steady attacker's hits): evenly spaced, so a
     window W covers min(1, rate x W) of the fight (a source every 4 s or faster covers all of it);
   - RANDOM (chance-based events: the boss's hits, a chance on hit at a low rate): Poisson, 1 - e^(-rate x W).
   Several sources: covered unless every source leaves the moment uncovered, their phases taken as independent
   (MEDIUM). window_share gives the steady share; window_share_at the share t seconds into a fight that starts with
   nothing in the window (nothing is carried into a boss fight for boss-side events; player-side events from before the
   fight are BANK1's start rule, passed as `carried`).
"""
from __future__ import annotations

import bisect
import contextlib
import contextvars
import itertools
import math
import operator
import os
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace

RECENTLY = 4.0  # seconds (KeywordPopups "Recently": the past 4 seconds)
MEAN_STEPS = 256  # midpoint steps per piece of fight_mean (the pieces split at each state's own breakpoints)


@dataclass(frozen=True)
class Events:
    """One source of events: `rate` a second; `periodic` True for the build's own presses / cooldowns / timers /
    durations / a steady attacker's hits (evenly spaced), False for boss-decided or otherwise random events (random in
    time); `chance`: for periodic tries (hits) each of which makes the event with this chance (a "chance on hit"): the
    evenly spaced reading conditions.periodic_absent uses for ailments (MECH99), which is min(1, rate x W) at chance 1
    and tends to the random reading as the chance falls at a fixed event rate; `first`: seconds into the fight of a
    periodic source's first try (its first press / hit lands then); `how`: words."""
    rate: float
    periodic: bool
    first: float = 0.0
    how: str = ""
    chance: float = 1.0


def periodic_absent(chance: float, n: float) -> float:
    """conditions.periodic_absent (MECH99), here to keep this module free of conditions: the share of moments with no
    event from `n` evenly spaced tries in the window, `chance` each."""
    chance, n = min(max(chance, 0.0), 1.0), max(n, 0.0)
    k = math.floor(n)
    frac = n - k
    miss = 1.0 - chance
    return (1.0 - frac) * miss ** k + frac * miss ** (k + 1)


def window_share(events: Iterable[Events], window: float = RECENTLY) -> float:
    """The steady share of the fight with at least one event in the past `window` seconds (the module's note, 2)."""
    uncovered = 1.0
    for e in events:
        if e.rate <= 0 or window <= 0:
            continue
        if e.periodic:
            uncovered *= periodic_absent(e.chance, e.rate * window)
        else:
            uncovered *= math.exp(-e.rate * window)
    return 1.0 - uncovered


def window_share_at(events: Iterable[Events], window: float, t: float, carried: float = 0.0) -> float:
    """The share covered t seconds into the fight, with no event before the fight's start except `carried` (the share
    of the window still covered by events from before the fight, BANK1's start rule: 0 for boss-side events). A periodic
    source with its first event at `first` covers a moment t when its last event at or before t is within `window`; its
    phase across a fight's many readings is averaged as in window_share once t passes the first full window (exact for
    one source; several sources taken as independent, MEDIUM)."""
    if t < 0:
        return 0.0
    uncovered = 1.0 - min(max(carried, 0.0), 1.0) if t < window else 1.0
    for e in events:
        if e.rate <= 0 or window <= 0:
            continue
        if e.periodic:
            if t < e.first:
                continue
            if e.chance < 1.0:  # (tries since the first, inside the window: the evenly spaced chance reading)
                uncovered *= periodic_absent(e.chance, 1.0 + e.rate * min(t - e.first, window))
                continue
            period = 1.0 / e.rate
            last = e.first + math.floor((t - e.first) / period) * period
            uncovered *= 0.0 if t - last <= window else 1.0
        else:
            uncovered *= math.exp(-e.rate * min(t, window))
    return 1.0 - uncovered


def periodic_cover_mean(rate: float, window: float, seconds: float, first: float = 0.0) -> float:
    """The mean over [0, seconds] of a lone periodic source's window cover (window_share_at for one source), exact."""
    if seconds <= 0 or rate <= 0 or window <= 0:
        return 0.0
    period = 1.0 / rate
    covered, t = 0.0, max(first, 0.0)
    while t < seconds:
        covered += min(window, period, seconds - t)
        t += period
    return min(covered / seconds, 1.0)


def fight_mean(value_at: Callable[[float], float], seconds: float, breaks: Iterable[float] = (),
               steps: int = MEAN_STEPS) -> float:
    """The mean of value_at(t) over the fight [0, seconds] (midpoint rule, split at `breaks`: the moments a state's
    shape changes, such as a duration's end or a cap reached). seconds <= 0: the value at 0."""
    if seconds <= 0:
        return value_at(0.0)
    cuts = sorted({0.0, seconds, *(b for b in breaks if 0.0 < b < seconds)})
    total = 0.0
    for a, b in zip(cuts, cuts[1:]):
        step = (b - a) / steps
        total += sum(value_at(a + (k + 0.5) * step) for k in range(steps)) * step
    return total / seconds


def stacks_at(t: float, rate: float, duration: float, cap: float = math.inf, start: float = 0.0,
              start_lasts: float = 0.0) -> float:
    """Expected stacks t seconds into the fight for stacks gained at `rate` a second, each lasting `duration`, at most
    `cap`: rate x min(t, duration) of the fight's own, plus `start` carried in (BANK1's start value), kept for
    `start_lasts` seconds (their remaining duration). The steady value is min(cap, rate x duration)."""
    own = max(rate, 0.0) * min(max(t, 0.0), max(duration, 0.0))
    carried = max(start, 0.0) if t < start_lasts else 0.0
    return min(cap, own + carried)


def ramp_share(steady: float, mean: float) -> float:
    """A state's fight mean over its steady value (1 when it has no steady value)."""
    return min(max(mean / steady, 0.0), 1.0) if steady > 0 else 1.0


def fight_seconds(pool: float, dps: float, factor_at: Callable[[float], float], cap: float = 1800.0,
                  breaks: Iterable[float] = ()) -> float:
    """The real fight's length T: dps x the integral of factor_at over [0, T] = pool (the DPS at moment t is dps x
    factor_at(t), factor_at rising toward its steady value). Solved by doubling then bisection; `cap` seconds at most
    (flasks.FIGHT_CAP's 30 minutes); `breaks` as fight_mean's."""
    if pool <= 0 or dps <= 0:
        return 0.0
    breaks = tuple(breaks)
    done = lambda T: dps * fight_mean(factor_at, T, breaks) * T  # noqa: E731
    lo, hi = 0.0, min(pool / dps, cap)
    while done(hi) < pool and hi < cap:
        lo, hi = hi, min(hi * 2.0, cap)
    if done(hi) < pool:
        return cap
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if done(mid) < pool else (lo, mid)
    return hi


# ---------------------------------------------------------------------------------------------------------------------
# The real fight's length, and the switch.
# (RAMP1) POE2_FIGHT_RAMP=0: every state held at its steady value from the first second, as before.
import os  # noqa: E402

ON = os.environ.get("POE2_FIGHT_RAMP", "1") != "0"
MEAN_STEPS_READER = 24  # midpoint steps per piece where a reader is re-run at each step (readers cost more than a formula)


def real_fight(build) -> tuple[float, str]:
    """(seconds, how): the real fight, the boss preset's pool (conditions.boss_pool: all its bars) over the build's
    headline DPS (objective.dps on its last stats: the uptime factor of the last round in it, so the ramp's own cost
    lengthens the fight and the rounds settle on it). (0, why) when it can't be read: the states stay steady."""
    from builder.search import bosses
    from builder.search import conditions as conditions_mod

    request = getattr(getattr(build, "ctx", None), "request", None)
    name = bosses.of({"_boss": getattr(request, "boss", None) or bosses.DEFAULT}).name
    pool = conditions_mod.boss_pool(name)
    objective, stats = getattr(build, "objective", None), getattr(build, "stats", None)
    try:
        dps = float(objective.dps(stats)) if objective is not None and stats else 0.0
    except Exception:  # (a test double's partial objective: no fight read)
        dps = 0.0
    # (RAMP2; RAMP1's found gap) at the evidence step objective.dps holds no part-time weighing yet (2b75e: 184,496 read
    # vs its 140,630 headline): the search's last WEIGHED headline wins where it leaves one (build.weighed_dps, set after
    # Search.weigh_uptimes: SEARCH's line, asked in RAMP2's hand-back); a round behind, as every reader here
    weighed = getattr(build, "weighed_dps", None)
    if isinstance(weighed, (int, float)) and weighed > 0 and dps > 0:
        dps = float(weighed)
    if pool <= 0 or dps <= 0:
        return 0.0, "no fight length read (no DPS or no boss pool): every state held steady"
    seconds = min(pool / dps, 1800.0)
    return seconds, f"{name}'s {pool:,.0f} Life and Energy Shield / {dps:,.0f} DPS: {seconds:,.2f} s"


# ---------------------------------------------------------------------------------------------------------------------
# Family 1: the boss's ailments read by their duration (Shock, Ignite, Poison, Bleed, Chill: conditions' uptime_fn
# boxes). Nothing is on the boss at the fight's first moment (a boss debuff can't be carried in). At moment t only the
# applications since the fight's start can hold it, so the box's share at t is its own reader with each source's
# window cut to min(t, duration): the main skill's {Ailment}Duration, each other group's (conditions._ailment_others:
# (name, hits/s, chance, duration)), the other groups' Chill rows (side_chill_share's hits x min(1, t / 8 s)). Its
# headline value is the mean of that over the real fight. Caveats checked (what a build can bring that changes the
# build-up): grounds and auras that inflict it while the boss stands in them (Shocked / Chilled Ground, Heart of Ice,
# Radiant Grief: the readers' `ground` / `standing` parts) are NOT cut: taken as down from the first moment (the upper
# reading: a ground needs its first cast; LOW); a hit that applies it at once (100% chance) reads from its first hit
# through the main skill's own hit rate (periodic_absent's n = hits x t); consumers (Snap's consumes, side consumes)
# keep their own share model, re-run at each t.
AILMENT_BOXES = {"conditionEnemyShocked": "Shock", "conditionEnemyIgnited": "Ignite",
                 "conditionEnemyPoisoned": "Poison", "conditionEnemyBleeding": "Bleed", "conditionEnemyChilled": "Chill"}
AILMENT_FALLBACK = {"Shock": 8.0, "Ignite": 4.0, "Poison": 2.0, "Bleed": 5.0, "Chill": 8.0}  # (conditions' constants)
# (R10 MECH146, 1.0.0 lines 547 / 551 / 552: under 1.0 Poison 4 s, Bleed on a Monster 8 s, Ignite 5 s; conditions'
# AILMENT_DURATION_10, read through ailment_fallback)
AILMENT_FALLBACK_10 = {"Ignite": 5.0, "Poison": 4.0, "Bleed": 8.0}
CHILL_SIDE_SECONDS = 8.0  # (conditions.CHILL_SECONDS: the other groups' Chills)
TINY = 1e-6  # (a 0 duration reads as "none given" in the readers: the fallback, not 0)


def ailment_window(stats: dict, ailment: str) -> float:
    """The main skill's duration of `ailment` the readers use (PoB's, else the game's default)."""
    try:
        value = float(stats.get(f"{ailment}Duration") or 0.0)
    except (TypeError, ValueError):
        value = 0.0
    if value > 0:
        return value
    from builder import rules10  # (R10 MECH146)

    return AILMENT_FALLBACK_10[ailment] if rules10.on() and ailment in AILMENT_FALLBACK_10 else AILMENT_FALLBACK[ailment]


def cut_window(stats: dict, ailment: str, t: float) -> dict:
    """`stats` as they stand t seconds into the fight for `ailment` (family 1's note)."""
    s = dict(stats)
    s[f"{ailment}Duration"] = max(min(t, ailment_window(stats, ailment)), TINY)
    others = stats.get("_ailment_others")
    if others:
        s["_ailment_others"] = {a: [(n, h, c, max(min(t, d), TINY)) for n, h, c, d in rows]
                                for a, rows in others.items()}
    if ailment == "Chill" and stats.get("_side_rows"):
        scale = min(1.0, max(t, 0.0) / CHILL_SIDE_SECONDS)
        s["_side_rows"] = [{**r, "hits": float(r.get("hits") or 0.0) * scale} if isinstance(r, dict) else r
                           for r in stats["_side_rows"]]
    return s


def ailment_fight_share(uptime_fn: Callable[[dict], float], stats: dict, ailment: str,
                        seconds: float) -> tuple[float, float]:
    """(the box's mean over the real fight, its steady share) for an ailment box read by `uptime_fn`."""
    steady = float(uptime_fn(stats))
    if seconds <= 0 or steady <= 0:
        return steady, steady
    window = max([ailment_window(stats, ailment),
                  *(float(row[3]) for rows in (stats.get("_ailment_others") or {}).values() for row in rows),
                  *((CHILL_SIDE_SECONDS,) if ailment == "Chill" and stats.get("_side_rows") else ())])
    ramp = min(seconds, window)  # (past the window the reader reads its steady share: no call needed)
    built = fight_mean(lambda t: float(uptime_fn(cut_window(stats, ailment, t))), ramp, steps=MEAN_STEPS_READER)
    mean = (built * ramp + steady * max(seconds - window, 0.0)) / seconds
    return min(mean, steady), steady


def side_banks(build) -> dict[str, tuple[list[float], float, str]]:
    """(RAMP10; the manager's 4 Dec 07:24 ruling: Q2's non-damage side effects) {a spell an Invocation triggers: (its
    full bank's round times from the boss's first targetable moment (all at 0, or one each `cadence` s under Ritual
    Cadence), the Invocation's steady trigger rate, its name)} for the banks invocation_opener reads; {} with carry off
    or no bank. Only spells with a steady rate > 0 (a round's hits are read from the steady rows: hits a second / rate)."""
    if not meta_carry():
        return {}
    out = {}
    for bank in getattr(build, "invocation_banks", None) or []:
        k, rate, every = invocation_rounds(bank), float(bank.get("rate") or 0.0), float(bank.get("cadence") or 0.0)
        if k < 1 or rate <= 0:
            continue
        for spell in bank.get("spells") or []:
            out[spell] = ([j * every for j in range(k)] if every > 0 else [0.0] * k, rate, str(bank.get("meta")))
    return out


def bank_cover(sources: list[tuple[list[float], float, float, float]], t: float) -> float:
    """(RAMP10) the chance a bank's applications hold an ailment at t: each source (round times, hits a round, chance a
    hit, duration) applies it with its chance on each hit of each round landed within the last duration, the sources
    independent."""
    miss = 1.0
    for times, hits, chance, duration in sources:
        live = sum(1 for x in times if x <= t < x + duration)
        miss *= (1.0 - min(max(chance, 0.0), 1.0)) ** (hits * live)
    return 1.0 - miss


def ailment_bank_rows(stats: dict, ailment: str, banks: dict) -> tuple[list[tuple[list[float], float, float, float]],
                                                                       list[str]]:
    """(RAMP10) family 1's bank sources for `ailment` from the other groups' rows (stats["_ailment_others"]: (name,
    hits a second, chance a hit, duration)) whose skill an Invocation's bank triggers (side_banks), and their names."""
    sources, names = [], []
    for name, hits, chance, duration in (stats.get("_ailment_others") or {}).get(ailment) or ():
        if name in banks and float(hits) > 0 and float(chance) > 0 and float(duration) > 0:
            times, rate, meta = banks[name]
            sources.append((times, float(hits) / rate, float(chance), float(duration)))
            names.append(f"{name} ({meta}, {len(times)} round{'s' if len(times) != 1 else ''})")
    return sources, names


def ailment_bank_share(uptime_fn: Callable[[dict], float], stats: dict, ailment: str, seconds: float,
                       sources: list) -> float:
    """(RAMP10) the box's mean over the real fight with the side Invocations' banks applied at the opener (bank_cover),
    combined as independent with the built-up reading at each t (cut_window); capped at its steady share (the lower
    reading: the bank's burst may briefly hold more)."""
    steady = float(uptime_fn(stats))
    if seconds <= 0 or not sources:
        return steady
    window = max([ailment_window(stats, ailment),
                  *(float(row[3]) for rows in (stats.get("_ailment_others") or {}).values() for row in rows),
                  *(max(x for x in times) + d for times, _, _, d in sources),
                  *((CHILL_SIDE_SECONDS,) if ailment == "Chill" and stats.get("_side_rows") else ())])
    ramp = min(seconds, window)

    def at(t: float) -> float:
        u = float(uptime_fn(cut_window(stats, ailment, t)))
        return 1.0 - (1.0 - u) * (1.0 - bank_cover(sources, t))
    built = fight_mean(at, ramp, steps=MEAN_STEPS_READER)
    return min((built * ramp + steady * max(seconds - window, 0.0)) / seconds, steady)


def ramp_boxes(owner, stats: dict, found: dict, uptimes: dict, lines: list[str] | None = None) -> dict:
    """(RAMP1, families 1-5) Conditions.evidence's box shares with the ailment boxes (AILMENT_BOXES) at their mean over the
    real fight (ailment_fight_share); `owner` (the Conditions) gets steady_uptimes {var: (steady, fight mean)}, the
    fight's words (fight_how), and a play-guide row per box (alt_uptimes: the steady share, where the box has no other
    row). `found`'s evidence words say both. Off (POE2_FIGHT_RAMP=0) or no fight read: `uptimes` as they are."""
    owner.steady_uptimes = {}
    owner.steady_values = {}  # (value boxes: var -> (steady, fight mean, other row's value))
    owner.fight_how = ""
    if not ON:
        return uptimes
    seconds, how = real_fight(owner.build)
    owner.fight_how = how
    if seconds <= 0:
        return uptimes
    from builder.search import conditions as conditions_mod

    readers = {c.var: c.uptime_fn for c in conditions_mod.CONDITIONS if c.uptime_fn is not None}
    out = dict(uptimes)
    banks = None  # (RAMP10: side_banks, read once when an ailment box needs it)
    for var, ailment in AILMENT_BOXES.items():
        if var not in uptimes or var not in found or readers.get(var) is None:
            continue
        mean, steady = ailment_fight_share(readers[var], stats, ailment, seconds)
        sources, names = ailment_bank_rows(stats, ailment, banks if banks is not None else
                                           (banks := side_banks(owner.build)))
        bank_words = ""
        if sources:
            # (RAMP10, Q2: a side Invocation's full bank at the opener applies it at once: the headline; the reading
            # built from nothing, 'nothing carried', a row)
            carried = ailment_bank_share(readers[var], stats, ailment, seconds, sources)
            if carried > mean + 1e-4:
                bank_words = (f"; with the full bank{'s' if len(names) != 1 else ''} of {', '.join(names)} released at "
                              f"the boss's first targetable moment (filled while clearing: a play strategy, {META_WHY}): "
                              f"up {carried:.0%}; nothing carried: up {mean:.0%}, a row")
                mean = carried
        if steady - mean < 1e-4:
            continue
        out[var] = mean
        owner.steady_uptimes[var] = (steady, mean)
        value, basis = found[var][:2]
        found[var] = (value, f"{basis}; over the real fight ({how}): up {mean:.0%} (nothing on the boss at the first "
                             f"hit, built at the build's own rate{bank_words}; {steady:.0%} held steady, a row)")
        alt = getattr(owner, "alt_uptimes", None)
        if isinstance(alt, dict) and var not in alt:
            alt[var] = (steady, "held at its steady share from the fight's first second (the sustained level, not "
                                "the real fight)")
    value_readers = {c.var: c.value_fn for c in conditions_mod.CONDITIONS if c.value_fn is not None}
    for var, window in HIT_WINDOW_BOXES.items():  # (family 4)
        if var not in uptimes or var not in found or value_readers.get(var) is None or lines is None:
            continue
        mean, steady = window_fight_share(value_readers[var], lines, stats, window, seconds)
        words = f"only the hits since its start count in the {window:g} s window"
        if var == FROZE_RECENTLY_VAR:  # (RAMP4, family 13: a Freeze comes after a whole bar, family 3's first_fill)
            got = froze_recently_mean(stats, window, seconds)
            if got is not None:
                mean, words = min(got[0], mean), got[1]
        if steady - mean < 1e-4:
            continue
        out[var] = mean
        owner.steady_uptimes[var] = (steady, mean)
        value, basis = found[var][:2]
        found[var] = (value, f"{basis}; over the real fight ({how}): up {mean:.0%} ({words}; {steady:.0%} held "
                             f"steady, a row)")
        alt = getattr(owner, "alt_uptimes", None)
        if isinstance(alt, dict) and var not in alt:
            alt[var] = (steady, "held at its steady share from the fight's first second (the sustained level, not "
                                "the real fight)")
    readers13 = {"conditionGainedPowerChargeRecently": conditions_mod.power_recent_events,
                 "conditionConsumedCorpseRecently": conditions_mod.corpse_recent_events,
                 "conditionMinionsDiedRecently": conditions_mod.minion_recent_events,
                 "conditionInfusionConsumedRecently": conditions_mod.infusion_recent_events}
    gap13 = None
    for var in PLAYER_RECENT_BOXES:  # (RAMP5, family 13's player side)
        if var not in uptimes or var not in found or lines is None:
            continue
        got = readers13[var](lines, stats)
        steady = float(uptimes[var])
        if got is None or steady <= 0:
            continue
        if gap13 is None:
            gap13 = build_gap(boss_name(owner.build))
        boss, own, words = got
        model_mean, model_steady = split_recent_mean(boss, own, RECENTLY, seconds, gap13[0])
        if model_steady <= 0:
            continue
        mean = min(steady, steady * model_mean / model_steady)  # (the reader's own shape, e.g. minion waves, kept)
        if steady - mean < 1e-4:
            continue
        out[var] = mean
        owner.steady_uptimes[var] = (steady, mean)
        value, basis = found[var][:2]
        found[var] = (value, f"{basis}; over the real fight ({how}): up {mean:.0%} ({words}; {gap13[1]}; {steady:.0%} "
                             f"held steady, a row)")
        alt = getattr(owner, "alt_uptimes", None)
        if isinstance(alt, dict) and var not in alt:
            alt[var] = (steady, "held at its steady share from the fight's first second (the sustained level, not "
                                "the real fight)")
    for var, ailment in IMMOBILISE_BOXES.items():  # (family 3)
        if var not in uptimes or var not in found:
            continue
        steady = float(uptimes[var])
        mean = immobilise_fight_share(stats, ailment, steady, seconds)
        if abs(steady - mean) < 1e-4:
            continue
        out[var] = mean
        owner.steady_uptimes[var] = (steady, mean)
        value, basis = found[var][:2]
        first = first_fill(stats, ailment)
        found[var] = (value, f"{basis}; over the real fight ({how}): up {mean:.0%} (the bar starts empty: the first "
                             f"after {first:.2f} s at the plain threshold; {steady:.0%} held steady, a row)")
        alt = getattr(owner, "alt_uptimes", None)
        if isinstance(alt, dict) and var not in alt:
            alt[var] = (steady, "held at its steady share from the fight's first second (the sustained level, not "
                                "the real fight)")
    if INTIMIDATED_VAR in uptimes and INTIMIDATED_VAR in found and stats.get("_her_declaration"):  # (family 9)
        steady = float(uptimes[INTIMIDATED_VAR])
        her_up, her_d = (float(x) for x in stats["_her_declaration"])
        mean = intimidate_fight_share(steady, her_up, her_d, seconds)
        if mean - steady > 1e-4:
            value, basis = found[INTIMIDATED_VAR][:2]
            alt = getattr(owner, "alt_uptimes", None)
            if first_entry_counted(boss_name(owner.build)):
                out[INTIMIDATED_VAR] = mean
                owner.steady_uptimes[INTIMIDATED_VAR] = (steady, mean)
                found[INTIMIDATED_VAR] = (value, f"{basis}; over the real fight ({how}): up {mean:.0%} (Her "
                                                 f"Declaration Intimidates the boss {her_d:g} s on its first entry into "
                                                 f"your Presence at the fight's start, MEDIUM-LOW; {steady:.0%} held "
                                                 f"steady, a row)")
                if isinstance(alt, dict) and INTIMIDATED_VAR not in alt:
                    alt[INTIMIDATED_VAR] = (steady, "the boss's first entry at the fight's start not counted (its "
                                                    "re-entries only)")
            else:  # (RAMP6, A46-36: the worst case takes the HARSHER reading; the first entry a row)
                found[INTIMIDATED_VAR] = (value, f"{basis}; over the real fight ({how}): the boss's first entry into "
                                                 f"your Presence NOT counted on the worst case (A46-36: it may be spent "
                                                 f"while the boss is untargetable, or the boss may appear where you "
                                                 f"stand; the harsher reading), re-entries only; counted it reads up "
                                                 f"{mean:.0%}, a row")
                if isinstance(alt, dict) and INTIMIDATED_VAR not in alt:
                    alt[INTIMIDATED_VAR] = (mean, f"Her Declaration Intimidates the boss {her_d:g} s on its first entry "
                                                  "into your Presence at the fight's start (the favourable reading, "
                                                  "UNVERIFIED)")
    for var in CYCLE_BOXES:  # (family 8, RAMP2)
        if var not in uptimes or var not in found:
            continue
        steady = float(uptimes[var])
        mean = cycle_box_share(var, stats, steady, seconds)
        if mean is None:
            continue
        bank_words = ""
        if var == "conditionEnemyArmourBroken":
            # (RAMP10, Q2: a side Invocation's full bank breaks Armour at the opener: the first Full Break sooner;
            # the whole Armour, 'nothing carried', a row)
            burst, names = break_bank_burst(stats, banks if banks is not None else (banks := side_banks(owner.build)))
            carried = cycle_box_share(var, stats, steady, seconds, burst) if burst > 0 else None
            if carried is not None and carried > mean + 1e-4:
                bank_words = (f"; {', '.join(names)} break {burst:,.0f} of its Armour at the boss's first targetable "
                              f"moment (a full bank, filled while clearing: a play strategy, {META_WHY}): up "
                              f"{carried:.0%}; nothing carried: up {mean:.0%}, a row")
                mean = carried
        if abs(steady - mean) < 1e-4:
            continue
        mean = min(mean, steady) if var == "conditionEnemyHeavyStunned" else mean
        out[var] = mean
        owner.steady_uptimes[var] = (steady, mean)
        value, basis = found[var][:2]
        found[var] = (value, f"{basis}; over the real fight ({how}): up {mean:.0%} (the boss's Armour whole / its stun "
                             f"bar empty at the start{bank_words}; {steady:.0%} held steady, a row)")
        alt = getattr(owner, "alt_uptimes", None)
        if isinstance(alt, dict) and var not in alt:
            alt[var] = (steady, "held at its steady share from the fight's first second (the sustained level, not "
                                "the real fight)")
    if WITHER_VAR in found and lines is not None and (wither := wither_fight_stacks(lines, stats, seconds)):  # (5)
        mean, steady = wither
        if abs(steady - mean) > 1e-4:
            # (PoB floors the count: the mean goes in as ceil(mean) for its fractional share of the fight, floor(mean)
            # the rest, through the box's on / off weighing, Search.weigh_uptimes, as Blackflame's share does)
            value, basis = found[WITHER_VAR][:2]
            low, high = math.floor(mean), math.ceil(mean)
            words = (f"{basis}; over the real fight ({how}): {mean:.2f} stacks on average (none on the boss at its "
                     f"first hit; {steady:.1f} held steady, a row)")
            if high > low:
                found[WITHER_VAR] = (float(high), words)
                out[WITHER_VAR] = mean - low
                off = getattr(owner, "off_values", None)
                if isinstance(off, dict):
                    off[WITHER_VAR] = float(low) if low > 0 else False
            else:
                found[WITHER_VAR] = (float(low), words)
                out.pop(WITHER_VAR, None)
            owner.steady_values[WITHER_VAR] = (steady, mean, None)
    if SIGIL_VAR not in found:
        gap_plays(owner.build, "sigil", ())
    if SIGIL_VAR in found:  # (family 2; RAMP2: staged during the boss's arrival gap, ruling 1)
        gap, gap_how = build_gap(boss_name(owner.build))
        gap_plays(owner.build, "sigil", sigil_plays(stats, seconds, gap))  # (RAMP7: the shared budget)
        if (plan := gap_plan(owner.build, gap)).binding:
            fed = 0.0
            for p in sorted((p for p in plan.plays if p.kind == "sigil"), key=lambda p: p.key):
                if not plan.whole(p.key):
                    break
                fed += plan.given[p.key]
            gap, gap_how = fed, f"{fed:.2f} s of {gap_how}, shared with the other walk-in plays (A51-9)"
        if (sigil := sigil_fight_stages(stats, seconds, gap, gap_how)) is not None:
            mean, steady, at_start, words = sigil
            if abs(steady - mean) > 1e-4 or abs(at_start - mean) > 1e-4:
                value, basis = found[SIGIL_VAR][:2]
                found[SIGIL_VAR] = (mean, f"{basis}; {words}")
                owner.steady_values[SIGIL_VAR] = (steady, mean, at_start)
    return out


# ---------------------------------------------------------------------------------------------------------------------
# The boss's arrival gap (RAMP2; the manager's ruling 1, 30 Nov ~20:45: "WALK-IN PLAYS COUNT as headline starts":
# anything SELF-driven the build can do between arriving in the boss's arena and the boss becoming targetable, each press
# within the button cap, with the play guide's 'without it / with it' rows). The gap is PER BOSS (RESEARCH75 R75-7,
# RESEARCH76 R76-1: arrival -> the boss's life bar, from clips). For the WORST CASE each resource takes ITS harshest gap:
# the SHORTEST for what is BUILT during the walk-in (least time to prepare: build_gap), the LONGEST for what is CARRIED
# in and decays (carry_gap). BANK1 owns the gaps (its per-preset field): this table stands in until it lands, and reads
# it first when it does (bank.arrival_gap). In-arena seconds only: the load screen (5 s, LOW) is no time to build in, but
# a carried timer runs through it (R75-6: the safe side), so carry_gap adds it.
ARRIVAL = {  # boss preset -> (in-arena seconds from arrival to the life bar, reading)
    "The King in the Mists": (2.0, "R75-7: ~2 s from arena arrival to its life bar (one clip, MEDIUM)"),
    "Zarokh, the Temporal": (8.5, "R76-1: ~8-9 s (two clips, MEDIUM-LOW)"),
    "The Aberration": (8.5, "R76-1: ~8-9 s from the meteor's trigger to the bar (two clips, MEDIUM)"),
    "Arbiter of Ash": (13.0, "R76-1: ~13 s from arena entry (two clips, MEDIUM)"),
    "The Bodach": (16.0, "R76-1: ~16 s (LOW-MEDIUM; 4 s for a player who walks straight to it)"),
    "Xesht, We That Are One": (17.0, "R75-7: >= 17 s to its life bar (MEDIUM)"),
    "Arbiter of Divinity": (20.0, "R75-7: ~20 s (MEDIUM-LOW)"),
    "Atziri, the Red Queen": (43.0, "R76-1: ~43 s of scripted dialogue (two clips, MEDIUM)"),
    "The Raven Trickster": (44.0, "R76-1: ~44 s, game-paced (one clip, MEDIUM-LOW)"),
    "Olroth, Origin of the Fall": (math.inf, "R75-7: player-paced (the player engages when ready)"),
    "Vessel of Kulemak": (math.inf, "R75-7: player-paced (the player engages when ready)"),
}
LOAD = 5.0  # s (R75-7 / R76-1: the King's ~5 s load screen; THE USER's PC decides it; LOW, rows 2 s / 20 s)


def boss_name(build) -> str:
    from builder.search import bosses

    request = getattr(getattr(build, "ctx", None), "request", None)
    return bosses.of({"_boss": getattr(request, "boss", None) or bosses.DEFAULT}).name


def _bank_gap(name: str, kind: str):
    """(seconds, why) from BANK's per-preset gaps once bank.py is in the folder, else None (this table). (RAMP3) BANK2's
    bank.arrival_gaps(stats) -> (Gap(load, walk, who, how[, usable]), ...) (fields read BY NAME; BANK4 adds `usable`):
    "build" takes the SHORTEST usable part of the walk (in-arena seconds with skills usable), "carry" the LONGEST
    load + walk. A player-paced boss (BANK: the load only, walk 0) keeps this table's unbounded build time (the player
    engages when ready). bank.arrival_gap(name, kind), if BANK ever adds it, wins."""
    try:  # (BANK's per-preset field, once it lands: it wins)
        from builder.search import bank  # noqa: PLC0415
    except ImportError:
        return None
    fn = getattr(bank, "arrival_gap", None)
    if fn is not None:
        try:
            got = fn(name, kind)
        except Exception:  # (a different signature: try arrival_gaps, then this table)
            got = None
        if isinstance(got, tuple) and len(got) == 2:
            return got
    gaps_fn = getattr(bank, "arrival_gaps", None)
    if gaps_fn is None:
        return None
    try:
        gaps = tuple(gaps_fn({"_boss": name}))
    except Exception:
        return None
    gaps = tuple(g for g in gaps if hasattr(g, "walk") and hasattr(g, "load"))
    if not gaps:
        return None
    text = getattr(bank, "gap_text", lambda g: getattr(g, "how", ""))
    if kind == "build":
        if name in ARRIVAL and not math.isfinite(ARRIVAL[name][0]):
            return None  # (player-paced: this table's unbounded build time)
        # (RAMP6: BANK4's Gap(load, walk, who, how, usable), read BY NAME: a built state takes the USABLE part of the
        # in-arena gap (the manager's ruling, 1 Dec 10:04: a walk-in play needs a skill use); a 4-field Gap: its walk)
        g = min(gaps, key=_usable)
        return _usable(g), f"BANK's arrival gap: {text(g)}" + (" (the SHORTEST of every real preset's: the worst "
                                                                    "case for a state built in the walk-in)"
                                                                    if len(gaps) > 1 else "")
    g = max(gaps, key=lambda g: g.load + g.walk)
    return float(g.load + g.walk), f"BANK's arrival gap: {text(g)}" + (" (the LONGEST of every real preset's: the "
                                                                         "worst case for a carried state)"
                                                                         if len(gaps) > 1 else "")


def _usable(g) -> float:
    """A BANK Gap's usable seconds (BANK4's fifth field `usable`, by name), else its whole walk (BANK2's four fields)."""
    usable = getattr(g, "usable", None)
    return float(g.walk if usable is None else usable)


def build_gap(name: str) -> tuple[float, str]:
    """(seconds, why) the build has in the boss's arena to BUILD a state before the boss is targetable (no load: nothing
    is done during a load). A preset with no reading (Atziri's second phase, a mid-fight change) and the worst case take
    the SHORTEST real gap (the harshest for a built state)."""
    if (got := _bank_gap(name, "build")) is not None:
        return got
    if name in ARRIVAL:
        seconds, why = ARRIVAL[name]
        return seconds, f"{name}'s arrival gap: {why}"
    low = min(ARRIVAL, key=lambda n: ARRIVAL[n][0])
    return ARRIVAL[low][0], (f"the SHORTEST arrival gap of the real presets, {low}'s ({ARRIVAL[low][1]}): the worst case "
                             "for a state built during the walk-in (the manager's ruling, 30 Nov)")


def carry_gap(name: str) -> tuple[float, str]:
    """(seconds, why) a state CARRIED in from before the arena must survive: the load plus the arrival gap; a
    player-paced boss is engaged at once (the player chooses); the worst case takes the LONGEST forced gap."""
    if (got := _bank_gap(name, "carry")) is not None:
        return got
    finite = {n: v for n, v in ARRIVAL.items() if math.isfinite(v[0])}
    if name in ARRIVAL:
        seconds, why = ARRIVAL[name]
        seconds = seconds if math.isfinite(seconds) else 0.0
        return LOAD + seconds, f"{name}: the load {LOAD:g} s (LOW) + its arrival gap ({why})"
    high = max(finite, key=lambda n: finite[n][0])
    return LOAD + finite[high][0], (f"the load {LOAD:g} s (LOW) + the LONGEST forced arrival gap of the real presets, "
                                    f"{high}'s ({finite[high][1]}): the worst case for a carried state")


# ---------------------------------------------------------------------------------------------------------------------
# ONE BUDGET for the usable arrival gap (RAMP7; AUDIT51 A51-9, the manager's Q2 of 1 Dec 17:08: an OVERCOUNT wherever the
# plays don't all fit, the worst case's ~2 s). The main's first wind-up (family 6, A46-33) or its totems' placing
# (RAMP3), the buffs and the Sigil's own cast (family 10), the walk-in Warcries (families 11 / 12), the curse zones
# (family 7, A46-34), the Sigil's feeding (family 2) and a ready side fuse press (grenade, Orb: new) each took the WHOLE
# gap; the player has it once. Each family registers what it would do (gap_plays: GapPlay, in player seconds) on the
# build, replaced each time its reader runs, and reads what it got (gap_plan), a pass behind for the families that run
# later (as every reader here). Nothing is taken out where the plays all fit (and against a player-paced boss).
# - The order, by what pays most on this build: `payoff` = seconds of the WHOLE damage gained per second of the gap,
#   with s the main skill's share of the damage (gap_main_share: family 6's share, a pass behind; 1 before it is read):
#   the main's wind-up or its totems' placing: s a second (its damage lands that much sooner); a press of the main's
#   time saved before the fight: s, less where the fight is shorter than the press's period; a fuse press: s + its own
#   share over its advance; a cry: s + its boost (once read); a curse zone: s where this fight holds no recast, + the
#   seconds it is on the boss sooner (its cast + delay) per second of its cast, its effect NOT read: weighed as the whole
#   damage (UNVERIFIED, the ORDER only: a zone goes before a time-only play; measured on 2b75b, POE2T4590, Despair's zone
#   paid ~2% where the main's lead paid 0.5%); a Sigil stage: the fight's seconds x the mean stages it adds x 10%, the
#   gem's LEAST more Spell Damage a stage (PoB act_int levels 1-40: 10-19%). Rounded to 0.01, ties in GAP_ORDER (an
#   effect before a time saving). A whole play that doesn't fit is skipped. `build.gap_first` (keys) goes first where
#   the search or the player picks the order; POE2_FIGHT_GAP_BUDGET=0 is the row with every play the whole gap.
# - One action at most runs over the fight's start: the main's wind-up, a zone's cast or the totems' placing (divisible:
#   the part the gap holds). A play's fuse / delay after its cast takes no player time: zones first, then buffs, the
#   Sigil, the fuse presses (the longest fuse first, none exploding before the boss is targetable), then the main's.
# - The plan is a note ("The boss's arrival gap": each play's seconds, asked and given).
# Caveats checked (what a build can bring that changes the player's time in the gap): each play's own cast time with
# the build's speed (castRate / press_action / PoB's use time; a curse zone's gem cast time, as family 7); a second
# caster (minions, triggered skills, meta gems) takes none of the player's time (none registered). GAPS (labelled): the
# main's own wind-up inside the Sigil feeds it (not counted: the lower reading); the Sigil is read as placed just before
# its feeding (the main's wind-up after it shortens its first life by at most that: LOW); BANK's walk-in Mana Rage casts
# (conditions._walk_in_mana_rage: one gain each M / spend s, held to the Mana Regeneration) and Demon Form's one press
# (assumptions' demon_form) are MECH-C's readers, not in the budget; a side fuse press's stored uses past the first
# take the fight's time; several skills of one name are one play.
GAP_ORDER = ("fuse", "cry", "zone", "press", "sigil", "main")
GAP_BUDGET = os.environ.get("POE2_FIGHT_GAP_BUDGET", "1") != "0"  # (=0: each play the whole gap, as before RAMP7)
SIGIL_STAGE_LEAST = 0.10  # (the order only: the note)


@dataclass(frozen=True)
class GapPlay:
    """One walk-in play: `seconds` of the player's time, `payoff` (the note), `after` its fuse / delay, `divisible` (it
    may run over the fight's start), `kind` (GAP_ORDER); `early` False: not to land before the fight (a fuse press)."""
    key: str
    kind: str
    seconds: float
    payoff: float = 1.0
    after: float = 0.0
    divisible: bool = False
    early: bool = True


@dataclass(frozen=True)
class GapPlan:
    """{key: player seconds given}, {key: seconds between the end of its cast and the fight's start}, whether something
    asked for didn't fit, the plays in the order taken."""
    given: dict
    after: dict
    binding: bool
    plays: tuple

    def whole(self, key: str) -> bool:
        p = next((p for p in self.plays if p.key == key), None)
        return p is not None and self.given.get(key, 0.0) >= p.seconds - 1e-9


def gap_main_share(build) -> float:
    """The main skill's share of the damage for the gap's order (main_uses_scale sets it; 1 before it is read)."""
    share = getattr(build, "gap_main_share", None)
    return float(share) if isinstance(share, (int, float)) and 0 < share <= 1 else 1.0


def gap_plays(build, family: str, plays: Iterable[GapPlay]) -> None:
    """Replace a family's walk-in plays on the build (the note). Not under the play guide's steady row (its pass keeps
    the headline's plays for the pass after it)."""
    if getattr(build, "press_fight_hold", False):
        return
    try:
        store = getattr(build, "gap_plays", None)
        if not isinstance(store, dict):
            store = build.gap_plays = {}
        store[family] = tuple(p for p in plays if p.seconds > 0)
    except AttributeError:  # (a test double without attributes)
        pass


def gap_plan(build, gap: float) -> GapPlan:
    """What each registered play gets of `gap` usable seconds (the note)."""
    store = getattr(build, "gap_plays", None)
    merged: dict[str, GapPlay] = {}
    for p in (p for plays in (store.values() if isinstance(store, dict) else ()) for p in plays):
        old = merged.get(p.key)  # (the same cast registered by two families: a cry: one cast, the better payoff)
        merged[p.key] = p if old is None else replace(p, seconds=max(p.seconds, old.seconds),
                                                      payoff=max(p.payoff, old.payoff))
    chosen = tuple(getattr(build, "gap_first", None) or ())
    plays = tuple(sorted(merged.values(), key=lambda p: (
        chosen.index(p.key) if p.key in chosen else len(chosen), -round(p.payoff, 2),
        GAP_ORDER.index(p.kind) if p.kind in GAP_ORDER else len(GAP_ORDER), p.key)))
    gap = max(gap, 0.0)
    if not GAP_BUDGET:
        return GapPlan({p.key: min(p.seconds, gap) if p.early else 0.0 for p in plays},
                       {p.key: min(p.after, max(0.0, gap - p.seconds)) for p in plays}, False, plays)
    left, given, ended = gap, {}, False
    for p in plays:
        ends = p.kind == "main"
        got = p.seconds if p.seconds <= left + 1e-9 else left if p.divisible and not ended else 0.0
        if got > 0 and (ends or got < p.seconds - 1e-9):
            ended = True  # (this play ends at the fight's start or runs over it: no other may run over it)
        given[p.key], left = got, max(0.0, left - got)
    lead_out = sum(given[p.key] for p in plays if p.kind == "main")
    after, spent = {}, 0.0
    quiet = [p for p in plays if p.early and p.kind != "main" and given[p.key] > 0]
    for p in sorted(quiet, key=lambda p: -p.after):  # (zones first: their delay runs while the rest is cast)
        spent += given[p.key]
        after[p.key] = min(p.after, max(0.0, gap - spent)) if given[p.key] >= p.seconds - 1e-9 else 0.0
    room = gap - spent
    for p in sorted((p for p in plays if not p.early and given[p.key] > 0), key=lambda p: (-p.after, p.key)):
        trail = min(p.after, room - given[p.key])
        if trail < lead_out - 1e-9:  # (it would go off before the boss is targetable: thrown in the fight)
            given[p.key] = 0.0
            continue
        after[p.key] = trail
        room = trail  # (the next one's cast fits inside this one's fuse)
    return GapPlan(given, after, any(given[p.key] < p.seconds - 1e-9 for p in plays if p.early), plays)


def gap_plan_note(build) -> list[dict]:
    """(Assumptions.models, after the families) the note: what the boss's arrival gap holds (two plays or more)."""
    if not ON or not GAP_BUDGET or getattr(build, "press_fight_hold", False):
        return []
    gap, how = build_gap(boss_name(build))
    plan = gap_plan(build, gap)
    if len(plan.plays) < 2:
        return []
    asked, given = sum(p.seconds for p in plan.plays), sum(plan.given.values())
    parts = "; ".join(f"{p.key}: {plan.given[p.key]:.2f} of {p.seconds:.2f} s" for p in plan.plays)
    size = "as long as you need" if not math.isfinite(gap) else f"{gap:.2f} s"
    short = asked - given > 1e-6
    done = [f"{p.key.split(':', 1)[-1] if p.kind != 'sigil' else 'Sigil stage ' + p.key.split(':')[-1]} "
            f"({plan.given[p.key]:.2f} s)" for p in plan.plays if plan.given[p.key] > 0]
    return [{
        "label": "The boss's arrival gap: what you do before it is targetable*", "value": f"{given:.2f} s of {size}",
        "basis": (f"one budget of your time in the usable gap ({how}): {parts}, in the order of what pays most on this "
                  f"build (seconds of the main skill's time saved per second of the gap, rounded; a tie: the plays that "
                  "also add an effect first)" + (f"; {asked - given:.2f} s of it isn't done there (done in the fight)"
                                                 if short else "; all of it fits")),
        "confidence": "LOW" if short else "MEDIUM",
        "play": "before the boss can be hit: " + (", ".join(done) or "nothing fits")}]


# ---------------------------------------------------------------------------------------------------------------------
# Family 2: Sigil of Power's stages (conditions.sigil_stages, MECHC29). The steady reading averages one Sigil's life:
# placed, stage k at k x step (step = max(1 s, 50% of maximum Mana / Mana spent a second)), at most 4, recast as it ends
# (its duration), x 75% of the fight standing in it (the user's Leylines reasoning).
# (RAMP2, the manager's ruling 1) In the real fight the HEADLINE is the Sigil placed and staged during the boss's arrival
# gap (build_gap: the worst case's shortest, the King's ~2 s): the player places it where the boss will stand (LOW: a
# known spawn) and spends Mana in it on skills cast at nothing; the lead (placement -> the fight's start) is the player's
# choice within the gap less the Sigil's own cast, picked for the most stages over the fight (a long lead stages it
# fully but it expires sooner). Walk-in stages: one each max(1 s, 50% of maximum Mana / the walk-in spend), at most 4,
# and no more than the Mana pool plus its regeneration over the lead pays (50% of maximum each). From the fight's start
# it gains a stage every steady step; later Sigils restart from 0 as in the steady reading. ROWS: the Sigil placed at
# the fight's start (stages from 0: RAMP1's 3aec9be2 headline) and the steady value.
# Caveats checked (what a build can bring that changes it; checked: game 26650308 Stats ids with circle_of_power /
# sigil_of_power, looked up in Mods, PassiveSkills, SoulCoreStats and GrantedEffectStatSets: only the Sigil of Power and
# Sacred Ground skills use them, so nothing on an item, passive or Soul Core raises the 4 stages
# (circle_of_power_max_stages) or changes the 50% per stage; PoB's ModCache has no circle_of_power line): the walk-in
# spend is the build's fastest Mana spender that needs no target (the bridge's useRates rows: manaPerSecond, not
# triggered; a triggered main skill such as Cast on Critical's spends nothing with no enemy), not the steady spend; its
# Mana pool and regeneration (PoB's ManaRegenRecovery) bound it; the Sigil's cast time (its row's castRate, else 0.6 s
# castTime) comes off the gap; its duration and 10 s cooldown (1 use) are PoB's (a Sigil placed in the gap is recast at
# its end, as in the steady reading). Gaps: a Mana flask drunk in the gap and Mana spent by other skills during the
# fight aren't counted (the reader's own undercount, kept); an attack triggered by a meta gem isn't flagged by the
# bridge (only spells carry `triggered`): read as castable (LOW); a boss that spawns away from the Sigil is the standing
# share's (75%).
SIGIL_VAR = "sigilOfPowerStages"
SIGIL_CAST = 0.6  # s (PoB act_int SigilOfPowerPlayer castTime 0.6: the fallback where no row gives the Sigil's cast)


def sigil_walk_in_rows(build, sigil: str = "Sigil of Power") -> tuple[float, float]:
    """(the Sigil's own cast seconds, the most Mana a second the build can spend with no target): one useRates call
    over the enabled groups (conditions' Sigil evidence)."""
    from builder.search.objective import number

    groups = [g["index"] for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    rows = build.call("useRates", indices=groups)["rates"] if groups else []
    cast, spend = SIGIL_CAST, 0.0
    for row in rows:
        if row.get("name") == sigil:
            rate = number(row.get("castRate"))
            cast = 1.0 / rate if rate > 0 else (number(row.get("castTime")) or SIGIL_CAST)
        elif not row.get("triggered"):
            spend = max(spend, number(row.get("manaPerSecond")))
    return cast, spend


def sigil_curve(duration: float, step: float, stages: int, t: float, start: int = 0, lead: float = 0.0) -> float:
    """Stages held t seconds into the fight: the first Sigil, placed `lead` s before the fight's start, holds `start`
    stages at the start and gains one every `step` s from there (at most `stages`), until it ends (`duration` from its
    placement); each later one from 0 every `duration` s."""
    if duration <= 0 or step <= 0:
        return 0.0
    t = max(t, 0.0)
    first_end = duration - max(lead, 0.0)
    if t < first_end:
        return float(min(stages, start + math.floor(t / step)))
    into = (t - first_end) % duration
    return float(min(stages, math.floor(into / step)))


def sigil_walk_stages(lead: float, walk_step: float, per: float, mana: float, regen: float, stages: int) -> int:
    """Stages a Sigil placed `lead` s before the fight's start holds at the start (the module's family 2 note)."""
    if lead <= 0 or walk_step <= 0 or not math.isfinite(walk_step) or per <= 0:
        return 0
    paid = (max(mana, 0.0) + max(regen, 0.0) * lead) / per
    return int(max(0, min(stages, math.floor(lead / walk_step + 1e-9), math.floor(paid + 1e-9))))


def sigil_mean(duration: float, step: float, cap: int, share: float, seconds: float) -> Callable[[float, int], float]:
    """mean_at(lead, start): the fight's mean stages x the standing share (sigil_fight_stages)."""
    def mean_at(lead: float, start: int) -> float:
        first_end = duration - lead
        breaks = [k * step for k in range(cap + 1)] + [
            first_end + n * duration + k * step for n in range(int(seconds // duration) + 2) for k in range(cap + 1)]
        return fight_mean(lambda t: sigil_curve(duration, step, cap, t, start, lead), seconds, breaks=breaks,
                          steps=4) * share
    return mean_at


def sigil_plays(stats: dict, seconds: float, gap: float) -> list[GapPlay]:
    """(RAMP7, the shared gap budget) one play a walk-in stage: "sigil:1" its cast and the first stage's feeding, then
    one feeding step each, while the stage is paid for, fits the gap and adds to the fight's mean."""
    from builder.search import conditions as conditions_mod

    got = stats.get("_sigil")
    if not got or seconds <= 0 or len(got) <= 7 or not got[7]:
        return []
    duration, mana, spend = got[:3]
    cast, walk_spend, regen = (float(x or 0.0) for x in got[7])
    duration = duration or conditions_mod.SIGIL_SECONDS
    per = conditions_mod.SIGIL_MANA_SHARE * float(mana or 0.0)
    if spend <= 0 or per <= 0 or walk_spend <= 0 or float(conditions_mod.sigil_stages([], stats)[0]) <= 0:
        return []
    step, walk_step = max(conditions_mod.SIGIL_GAP, per / spend), max(conditions_mod.SIGIL_GAP, per / walk_spend)
    cap = conditions_mod.SIGIL_STAGES
    mean_at = sigil_mean(duration, step, cap, conditions_mod.LEYLINE_UPTIME, seconds)
    out, last, pays = [], mean_at(0.0, 0), math.inf
    for k in range(1, cap + 1):
        lead = k * walk_step
        if (cast + lead > gap + 1e-9 or lead > duration
                or sigil_walk_stages(lead, walk_step, per, float(mana or 0.0), regen, cap) < k):
            break
        value = mean_at(lead, k)
        if value <= last + 1e-12:
            break
        cost = walk_step + (cast if k == 1 else 0.0)
        pays = min(pays, seconds * (value - last) * SIGIL_STAGE_LEAST / cost)
        out.append(GapPlay(f"sigil:{k}", "sigil", cost, pays))
        last = value
    return out


def sigil_fight_stages(stats: dict, seconds: float, gap: float = 0.0,
                       gap_how: str = "") -> tuple[float, float, float, str] | None:
    """(the headline: the fight's mean stages x the standing share with the Sigil staged during the arrival gap `gap`,
    the steady value conditions.sigil_stages gives, the 'placed at the fight's start' row's value, words), or None
    without a Sigil that gains stages."""
    from builder.search import conditions as conditions_mod

    got = stats.get("_sigil")
    if not got or seconds <= 0:
        return None
    steady = float(conditions_mod.sigil_stages([], stats)[0])
    duration, mana, spend = got[:3]
    # (part 8 since RAMP4's rebase onto MECHC81: parts 5-7 are Rite of Restoration's flag and the side skills' spend)
    walk = got[7] if len(got) > 7 and got[7] else (SIGIL_CAST, 0.0, 0.0)
    cast, walk_spend, regen = (float(x or 0.0) for x in walk)
    duration = duration or conditions_mod.SIGIL_SECONDS
    per = conditions_mod.SIGIL_MANA_SHARE * float(mana or 0.0)
    if steady <= 0 or spend <= 0 or per <= 0:
        return None
    step = max(conditions_mod.SIGIL_GAP, per / spend)
    walk_step = max(conditions_mod.SIGIL_GAP, per / walk_spend) if walk_spend > 0 else math.inf
    cap, share = conditions_mod.SIGIL_STAGES, conditions_mod.LEYLINE_UPTIME
    mean_at = sigil_mean(duration, step, cap, share, seconds)
    at_start = mean_at(0.0, 0)
    room = max(0.0, gap - cast) if math.isfinite(gap) else math.inf
    leads = {0.0} | ({room} if math.isfinite(room) else set())
    if math.isfinite(walk_step):
        leads |= {k * walk_step for k in range(1, cap + 1) if k * walk_step <= room}
    leads = {min(lead, duration) for lead in leads}
    best, best_lead, best_start = at_start, 0.0, 0
    for lead in sorted(leads):
        start = sigil_walk_stages(lead, walk_step, per, float(mana or 0.0), regen, cap)
        if start <= 0:
            continue
        value = mean_at(lead, start)
        if value > best + 1e-12:
            best, best_lead, best_start = value, lead, start
    if best_start > 0:
        how = (f"over the real fight, the Sigil placed {best_lead:.1f} s before the boss can be hit and fed during its "
               f"arrival gap ({gap_how or f'{gap:g} s'}; the Sigil's cast {cast:.2f} s; {walk_spend:.0f} Mana/s spent "
               f"on skills cast at nothing, a stage every {walk_step:.2f} s): {best_start} stage(s) at the start, then "
               f"one every {step:.2f} s (at most {cap}; {duration:.1f} s each): {best:.2f} on average with {share:.0%} "
               f"standing in it (steady {steady:.2f}, a row; placed at the fight's start, {at_start:.2f}, a row)")
    else:
        why = ("no skill spends Mana with no target" if walk_spend <= 0 else
               f"the arrival gap ({gap_how or f'{gap:g} s'}) less the Sigil's {cast:.2f} s cast leaves no stage "
               f"(a stage every {walk_step:.2f} s)")
        how = (f"over the real fight the first Sigil starts with no stage ({why}; a stage every {step:.2f} s, at most "
               f"{cap}; {duration:.1f} s each): {best:.2f} on average x {share:.0%} standing in it (steady "
               f"{steady:.2f}, a row)")
    return best, steady, at_start, how


# ---------------------------------------------------------------------------------------------------------------------
# The play guide's rows (THE USER's 27 Nov rule: the real fight is the headline, the sustained level a row).
def steady_rows(search, headline: float) -> list[dict]:
    """[the DPS with every ramped state held at its steady value from the first second; the Sigil placed at the fight's
    start, stages from 0 (RAMP2: the headline stages it during the boss's arrival gap)] (play_guide rows), from the boxes' weighed ratios (search.uptime_rows: the box's DPS off / on)
    and one recalculation with the value boxes at their steady values (put back after). [] with nothing ramped."""
    conditions = getattr(search, "conditions", None)
    boxes = dict(getattr(conditions, "steady_uptimes", None) or {})
    values = dict(getattr(conditions, "steady_values", None) or {})
    uses_on = (getattr(getattr(getattr(search, "build", None), "objective", None), "whole_scales", None) or {}).get(
        "the real fight: the main skill's uses")
    presses = bool(getattr(getattr(search, "build", None), "press_fight_moved", False)  # (RAMP3, family 10)
                   or ((getattr(getattr(search, "build", None), "press_fight_ctx", None) or {}).get("moved"))  # (RAMP4)
                   or getattr(getattr(search, "build", None), "recent_fight_moved", False)  # (RAMP5: the Recently readers)
                   or getattr(getattr(search, "build", None), "cooldown_fight_moved", False))  # (RAMP4, family 12)
    cries_on = (getattr(getattr(getattr(search, "build", None), "objective", None), "whole_scales", None) or {}).get(
        "the real fight: warcries ready at the start")  # (RAMP3, family 11: WARCRY_KEY)
    if headline <= 0 or not (boxes or values or uses_on or presses or cries_on):
        return []
    ratios = {r["var"]: r["ratio"] for r in getattr(search, "uptime_rows", []) or []}
    scale, named = 1.0, []
    for var, (steady, mean) in sorted(boxes.items()):
        r = ratios.get(var)
        if r is None:  # (up all fight once averaged: not weighed, so no ratio; it moves nothing)
            continue
        now, held = mean + (1 - mean) * r, steady + (1 - steady) * r
        if now > 0:
            scale *= held / now
            named.append(f"{var} {mean:.0%} -> {steady:.0%}")
    build, rows = search.build, []
    held_dps, staged_dps = headline, None
    if values or presses:
        try:
            build.set_config({var: v[0] for var, v in values.items()})
            build.press_fight_hold = presses  # (RAMP3, family 10: the presses at their steady rates too)
            search.assumptions.apply()
            held_dps = build.objective.dps(build.stats)
            build.press_fight_hold = False
            if SIGIL_VAR in values:
                build.set_config({SIGIL_VAR: values[SIGIL_VAR][2]})
                search.assumptions.apply()
                staged_dps = build.objective.dps(build.stats)
        finally:
            build.press_fight_hold = False
            build.set_config({var: v[1] for var, v in values.items()})
            search.assumptions.apply()
        named += [f"{var} {v[1]:.2f} -> {v[0]:.2f}" for var, v in sorted(values.items())]
        if presses:
            named.append("the side presses at their steady rates (ready cooldowns and buffs cast in the arrival gap "
                         "not counted: also the 'cooldowns spent just before the fight' reading)")
    held_dps *= scale
    if uses_on:  # (RAMP2: the sustained level counts the main skill at its steady rate too, family 6)
        held_dps /= uses_on
        named.append(f"the main skill in whole uses x{uses_on:.3f} -> its steady rate")
    if cries_on:  # (RAMP3, family 11: the Warcries at PoB's steady average too)
        held_dps /= cries_on
        named.append(f"Warcries ready at the start x{cries_on:.3f} -> PoB's steady average")
    how = getattr(conditions, "fight_how", "")
    if abs(held_dps - headline) >= 0.005 * headline:
        rows.append({"var": "fight:steady", "label": "Every state held at its steady value from the first second "
                                                     "(the sustained level)*",
                     "kind": "fight", "counted": False,
                     "play": (f"{held_dps:,.0f} DPS were the boss already Shocked / Chilled / ... and your stacks "
                              f"built at the first second; the headline ({headline:,.0f}) is the real fight ({how}), "
                              f"each state built from the fight's start at the build's own rate: "
                              + "; ".join(named)),
                     "dps_with": held_dps, "dps_without": headline,
                     "change": (held_dps - headline) / headline, "confidence": "modelled"})
    uses = (getattr(getattr(search.build, "objective", None), "whole_scales", None) or {}).get(USES_KEY)
    if uses and abs(uses - 1.0) >= 0.005:  # (RAMP2, family 6: the steady rate from the first second, a row)
        rows.append({"var": "fight:uses", "label": "The main skill's damage as a steady rate from the first second "
                                                   "(not in whole uses)*",
                     "kind": "fight", "counted": False,
                     "play": (f"{headline / uses:,.0f} DPS at the steady rate; the headline ({headline:,.0f}) counts "
                              f"the real fight in whole uses: the first use's wait, the last use's overkill, a cooldown "
                              f"skill's stored uses at the start ({how or 'the real fight'})"),
                     "dps_with": headline / uses, "dps_without": headline, "change": 1.0 / uses - 1.0,
                     "confidence": "MEDIUM"})
    if cries_on and abs(cries_on - 1.0) >= 0.005:  # (RAMP3, family 11: its 'without it' row)
        rows.append({"var": "fight:warcries", "label": "Warcries at PoB's steady average (not saved for the boss)*",
                     "kind": "player", "counted": True,
                     "play": (f"the headline ({headline:,.0f}) saves your Warcries for the boss and opens with them; "
                              f"spent just before the fight, or read at PoB's steady average: {headline / cries_on:,.0f} "
                              "DPS"),
                     "dps_with": headline, "dps_without": headline / cries_on, "change": cries_on - 1.0,
                     "confidence": "MEDIUM (a play)"})
    if staged_dps is not None and abs(staged_dps - headline) >= 0.005 * headline:
        # (RAMP2, the manager's ruling 1, 30 Nov: walk-in plays count in the headline; this is its 'without it' row)
        rows.append({"var": "fight:sigil_walk_in", "label": "Sigil of Power placed and fed during the walk-in*",
                     "kind": "player", "counted": True,
                     "play": (f"the headline ({headline:,.0f}) places your Sigil of Power and spends Mana in it before "
                              f"the boss can be hit (skills cast at nothing; a stage at most every second; "
                              f"{values[SIGIL_VAR][1]:.2f} stages on average). Placed only once the fight starts, its "
                              f"stages start from 0: {staged_dps:,.0f} DPS ({values[SIGIL_VAR][2]:.2f} stages)"),
                     "dps_with": headline, "dps_without": staged_dps,
                     "change": (headline - staged_dps) / staged_dps if staged_dps > 0 else 0.0,
                     "confidence": "LOW (a walk-in play)"})
    return rows


# ---------------------------------------------------------------------------------------------------------------------
# Family 3: the boss immobilised from a buildup bar (Freeze, Electrocute, Pin: conditions._immobilised over
# models.immobilised_share). The steady share is one immobilise of d s every period P (the bar refilled at x6 for the
# rest of the 14 / 15 s window after each). In the real fight the bar starts EMPTY (nothing carries a boss's buildup in),
# so the first comes only after a whole bar at the PLAIN threshold, first_fill = 1 / fill (the reader's own fill: the
# main skill's hits x PoB's buildup a hit, Thorns, the other groups, the boss's own threshold), shortened by the same
# primed shortcuts the reader reads (Arctic Howl's Primed Freeze at 70%, Constricting Command's Primed Pin, Neural
# Overload / Voltaic Mark's Primed Electrocute), then one every P as in the steady reading, each up for its steady share
# of P. Caveats checked: a consumer (the main skill or a side skill consuming it) keeps the reader's own share of each
# period (on = steady x P); buildup paused while immobilised (the user, 11 Nov) is in P already; buildup decay between
# hits isn't modelled (the reader's own); Heavy Stun has its own threshold and model (models.heavy_stunned_share): not
# here (a gap, small on the measured builds).
# (R10 GEM12, AUDIT97 A67-325, an OVERCOUNT on short fights) "if you've Pinned an Enemy Recently" (conditions'
# conditionPinnedEnemyRecently, COV82) reads the same Pinned share as the Pinned box, so it takes the same ramp: before,
# a fight ending before the first Pin read Pinned 0% but Pinned-recently at the steady 10% (POE2T29407)
IMMOBILISE_BOXES = {"conditionEnemyFrozen": "Freeze", "conditionEnemyElectrocuted": "Electrocute",
                    "conditionEnemyPinned": "Pin", "conditionPinnedEnemyRecently": "Pin"}


def first_fill(stats: dict, ailment: str) -> float:
    """Seconds to the fight's first Freeze / Electrocute / Pin: the bar from empty at the plain threshold (models.
    immobilise_period's fill and primed shortcuts, without the x6 window); inf with no buildup."""
    from builder.search import models

    s = models.at_main_share(stats)
    fill = (models.hits_per_second(s) * models.number(s.get(f"{ailment}BuildupAvg")) / 100
            + models.thorns_fill(s, ailment) + models.others_fill(s, ailment)) * models.ailment_scale(s, ailment)
    if fill <= 0:
        return math.inf
    first = 1.0 / fill
    if ailment == "Freeze" and (primed := s.get("_primed_freeze")):
        first = models.primed_refill(first, models.number(primed[0]))
    if ailment == "Pin" and models.pins_primed(s):
        first = models.primed_hit_refill(first, models.hits_per_second(s))
    if ailment == "Electrocute" and models.electrocute_primed(s):
        first = models.primed_hit_refill(first, models.hits_per_second(s))
    return first


def immobilise_fight_share(stats: dict, ailment: str, steady: float, seconds: float) -> float:
    """The box's mean over the real fight (family 3's note): the first after first_fill, then one every period. It can
    read ABOVE the steady share: the first bar fills at the plain threshold, the steady ones at x6 inside the window."""
    from builder.search import models

    if seconds <= 0 or steady <= 0:
        return steady
    first = first_fill(stats, ailment)
    period = models.immobilise_period(stats, ailment)
    if not math.isfinite(first) or period <= 0:
        return steady
    on, up, t = min(steady * period, period), 0.0, first
    while t < seconds:
        up += min(on, seconds - t)
        t += period
    return min(up / seconds, 1.0)  # (above the steady share where the first bar, at the plain threshold, comes sooner)


# ---------------------------------------------------------------------------------------------------------------------
# Family 4: debuffs a reader counts from the build's hits in a fixed window (Exposure: conditions._exposure_uptime /
# _exposure_source, its applications in the past 4 s). At moment t of the fight only the hits since its start count,
# which is the reader's own count with every hit-driven rate scaled by min(1, t / W) (hits_scaled: the main skill's
# Speed, so its hits, crits, Shocks and Ignites; the other groups' rows and tuples; Full Armour Breaks). Caveats
# checked: positional sources ("N metres in front of you") and the shield's taps are not hit-driven: not scaled (up from
# the first moment); the Exposure supports' 8 s windows ramp over W = 4 s here (a smaller loss than theirs: the lower
# correction); a Mark or curse that applies Exposure isn't a source this reader has; nothing carries a debuff in.
# (RAMP4, family 13: RAMP1's list, the 'Recently' boxes' own fight-start ramp, an OVERCOUNT on short fights) the
# "You Froze / Chilled / Ignited / Shocked an Enemy Recently" boxes (conditions.APPLIED_RECENTLY, applied_recently:
# the boss's applications in the past 4 s) are the same shape: the boss can't be hit before it is there, so only the
# applications since the fight's start count. Caveats checked (what a build can bring that applies one before the
# first hit; checked: applied_recently's sources: the main skill's hits x its chance, the other groups'
# _ailment_others, a Freeze's buildup bars (models.buildup_rate: its hits), an aura / ground keeping it applied
# (_ailment_ground: Radiant Grief; grounds placed in the arrival gap)): the hit-driven ones ramp (hits_scaled); the aura
# / ground part isn't hit-driven: not scaled (up from the first moment: the upper reading, as family 1); enemies other
# than the boss in the arena (an add Ignited before the boss is targetable) aren't modelled (none taken: the lower
# reading, as the reader's own boss-only note). The player-side 'Recently' boxes (Power Charges, Infusions, minion
# deaths, corpses consumed: events the build can feed during the arrival gap) are NOT ramped here: each needs its own
# check of what the walk-in can feed (a labelled gap, RAMP4's hand-back).
HIT_WINDOW_BOXES = {"conditionEnemyFireExposure": 4.0, "conditionEnemyColdExposure": 4.0,
                    "conditionEnemyLightningExposure": 4.0,
                    "conditionFrozenEnemyRecently": RECENTLY, "conditionChilledEnemyRecently": RECENTLY,
                    "conditionIgnitedEnemyRecently": RECENTLY, "conditionShockedEnemyRecently": RECENTLY}


PLAYER_RECENT_BOXES = ("conditionGainedPowerChargeRecently", "conditionConsumedCorpseRecently",
                       "conditionMinionsDiedRecently", "conditionInfusionConsumedRecently")  # (RAMP5, family 13's player side: conditions.*_recent_events)


def split_recent_mean(boss: list, own: list, window: float, seconds: float, gap: float) -> tuple[float, float]:
    """(RAMP5) (the real fight's mean share with an event in the last `window` s, its steady share) for boss-driven
    events counted from the fight's start and self-driven ones fed from the arrival gap's start (`gap` s before it)."""
    steady = window_share(list(boss) + list(own), window)
    if seconds <= 0 or steady <= 0:
        return steady, steady
    gap = max(gap, 0.0)

    def at(t: float) -> float:
        return 1.0 - (1.0 - window_share_at(own, window, t + gap)) * (1.0 - window_share_at(boss, window, t))
    breaks = [window, window - gap] + [e.first for e in boss] + [e.first - gap for e in own]
    return min(fight_mean(at, seconds, breaks), steady), steady


def hits_scaled(stats: dict, k: float) -> dict:
    """`stats` with every hit-driven rate a reader reads x k (family 4's note)."""
    s = dict(stats)
    s["Speed"] = float(stats.get("Speed") or 0.0) * k
    if stats.get("_side_rows"):
        s["_side_rows"] = [{**r, "hits": float(r.get("hits") or 0.0) * k} if isinstance(r, dict) else r
                           for r in stats["_side_rows"]]
    if stats.get("_ailment_others"):
        s["_ailment_others"] = {a: [(n, h * k, c, d) for n, h, c, d in rows]
                                for a, rows in stats["_ailment_others"].items()}
    if "_full_break_rate" in stats:
        s["_full_break_rate"] = float(stats.get("_full_break_rate") or 0.0) * k
    return s


FROZE_RECENTLY_VAR = "conditionFrozenEnemyRecently"


def froze_recently_mean(stats: dict, window: float, seconds: float) -> tuple[float, str] | None:
    """(RAMP4, family 13) 'You Froze an Enemy Recently' over the real fight: the main skill's Freezes, the first after
    a whole bar at the plain threshold (first_fill), then one every steady period (models.immobilise_period), each
    covering `window` s; None without a Freeze from the main skill's buildup."""
    from builder.search import models

    first = first_fill(stats, "Freeze")
    period = models.immobilise_period(stats, "Freeze")
    if not math.isfinite(first) or period <= 0 or seconds <= 0:
        return None
    return (periodic_cover_mean(1.0 / period, window, seconds, first),
            f"the first Freeze after a whole bar, {first:.2f} s in, then one every {period:.2f} s")


def window_fight_share(reader: Callable, lines: list[str], stats: dict, window: float, seconds: float) -> tuple[float, float]:
    """(the box's mean over the real fight, its steady share) for a value_fn box counting hits in `window` s."""
    def share(got) -> float:
        return float(got[2]) if len(got) > 2 else (1.0 if got[0] not in (False, 0, 0.0) else 0.0)

    steady = share(reader(lines, stats))
    if seconds <= 0 or steady <= 0:
        return steady, steady
    ramp = min(seconds, window)
    built = fight_mean(lambda t: share(reader(lines, hits_scaled(stats, min(1.0, t / window)))), ramp,
                       steps=MEAN_STEPS_READER)
    return min((built * ramp + steady * max(seconds - window, 0.0)) / seconds, steady), steady


# ---------------------------------------------------------------------------------------------------------------------
# Family 5: Withered stacks on the boss (conditions._withered_stacks, the multiplierWitheredStackCount box; AUDIT45
# A45-31: "the build-up to 10 at the fight's start is taken as instant"). Each source holds stacks for its own duration
# (chance-on-hit lines, the skill's own Withered, Withering Touch, the other groups', Withering Presence's pulses,
# Withering Hex and the minions' 2 s, Archon of Chayula's); the reader caps each duration at the fight time it is given
# (stats["_fight_t"]; infinite Duration: the stacks applied so far), and the box's value is its mean over [0, L].
# Caveats checked: nothing carries Withered in (a boss debuff); Wither Away's entry stack and Blackflame's "never
# expires on the Ignited boss" keep the reader's steady reading (the latter returns its own share: skipped here, a gap);
# infinite Duration (Cospri's) now builds from 0 at the hit rate instead of 10 at once.
WITHER_VAR = "multiplierWitheredStackCount"
WITHER_HORIZON = 30.0  # s: past every finite source's duration (2-8 s in the game data), the stacks are steady


def wither_fight_stacks(lines: list[str], stats: dict, seconds: float) -> tuple[float, float] | None:
    """(the stacks over the real fight, the steady stacks the box holds), or None where the reader gives a share of its
    own. The reader floors its steady stacks (PoB floors a Multiplier); the ramp is taken on its unfloored count (the
    reader at a fight time: unfloored) and applied to that floored value: steady x mean / steady unfloored."""
    from builder.search import conditions as conditions_mod

    got = conditions_mod._withered_stacks(lines, stats)
    if len(got) > 2 or seconds <= 0:
        return None
    steady = float(got[0])
    if steady <= 0:
        return None
    at = lambda t: float(conditions_mod._withered_stacks(lines, {**stats, "_fight_t": max(t, TINY)})[0])  # noqa: E731
    raw = at(1e9)
    forever = any(conditions_mod.WITHER_FOREVER.search(t) for t in lines)
    horizon = seconds if forever else min(seconds, WITHER_HORIZON)
    built = fight_mean(at, horizon, steps=MEAN_STEPS_READER * 2)
    end = raw if not forever else at(seconds)
    mean = (built * horizon + end * max(seconds - horizon, 0.0)) / seconds
    return (steady * mean / raw if raw > 0 else 0.0), steady


# ---------------------------------------------------------------------------------------------------------------------
# Family 6 (RAMP2; the manager's ruling 3, 30 Nov ~20:45, "DISCRETE FIRST USES are yours"; AUDIT47 A47-2): the main
# skill's damage over the real fight from its DISCRETE uses. PoB's DPS is a rate; a real fight is a count of uses:
# - the first use lands only after one use's time (its cast / attack / trigger interval: 1 / its Speed), plus a fuse
#   where it has one (PoB's DetonationTime: grenades), so on a 0.6 s fight a skill at 7.6 uses a second has dealt 4.6 of
#   the 4.8 uses a steady rate would credit;
# - the kill lands on a WHOLE use: with the boss's pool at an unknown point inside a use's damage, the fight ends on
#   average half a use later than the rate says ((N + 0.5) / speed, not N / speed: the expected reading over that point,
#   MEDIUM);
# - a COOLDOWN-BOUND main (PoB's Speed at its cooldown cap) opens with EVERY stored use ready (A47-2; the player saves
#   them for the boss, the manager's ruling 1 and A45-40's 'ready at t = 0'), fired one use time apart, then one per
#   cooldown as they refill (refills start at the first use);
# - damage over time from the main skill (PoB's CombinedDPS less its hit TotalDPS): Poison stacks build over its
#   duration from the first use (PoisonDPS x min(1, t / PoisonDuration)); Ignite, Bleed and the skill's own DoT are at
#   their steady size from the first use (the lower correction: PoB's Ignite / Bleed is the strongest single instance);
# - everything else in the headline (side skills, minions besides a minion main, Full DPS's other entries) deals its
#   damage at its rate from the first moment (its own uses' granularity not counted: the upper reading).
# The kill time T solves damage(T) = the boss's pool; the headline is pool / T, so the whole build's DPS takes x
# (pool / X) / T (X: the steady headline), in Objective.whole_scales[USES_KEY]; the steady rate a play-guide row.
# Caveats checked (what changes when uses land; checked: PoB CalcOffence 1686-1696 StoredUses = storedUses +
# AdditionalCooldownUses, which SkillStatMap fills from base_added_cooldown_count, support_added_cooldown_count_if_not_
# instant, base_limit_+ and ModParser's "+N Cooldown Uses"; game 26650308 Stats ids with cooldown_count /
# number_of_cooldown_uses): read from the build: the main's Speed (cast / attack / trigger speed, the cooldown cap),
# Cooldown, StoredUses, CastRate (the use time when capped), DetonationTime (Short / Long Fuse in it), Repeats in PoB's
# per-use damage, the press model's busy share (fewer main uses), its hit / DoT split and PoisonDuration. GAPS: Second
# Wind's support_double / triple_number_of_cooldown_uses (PoB maps neither: StoredUses misses them, an UNDERCOUNT for
# those 2 groups, labelled); Seals: Unleash's read (unleash_burst: carried in full, A46-52; those gained in the arrival gap a row), Salvo's (more
# Projectiles) and Expand's (area) not (A47-2's second half, in part); meta-gem Energy carried in (RAMP10, RULING 4 REVISED: a Cast-on-X main's carried part-filled bar, an Invocation's full bank at the opener: the note above invocation_opener; ruling 4's first trigger after one interval a row);
# projectile travel time (not read); a channel's ticks taken as its uses; a TOTEM main reads its totems as one wave
# (RAMP3: placed in the arrival gap, the placing past it a delay); a MINION main too (RAMP3: its Minion.* fields, the
# minions on the field before the fight starting together; their walk to the boss not read, the upper reading; a
# temporary minion taken as summoned in the walk-in, LOW where its duration is short); in Full DPS scoring the
# main's own press_scales cut isn't taken off its Speed (fewer, larger uses: the loss read a little small).
USES_KEY = "the real fight: the main skill's uses"
TOTEM_WAVES = os.environ.get("POE2_FIGHT_TOTEM", "1") != "0"  # (RAMP3: a totem main in waves; 0: skipped, as RAMP2)
MINION_WAVES = os.environ.get("POE2_FIGHT_MINION", "1") != "0"  # (RAMP3: a minion main in waves; 0: skipped, as RAMP2)
USES_FIELDS = ("Speed", "Cooldown", "StoredUses", "CastRate", "DetonationTime", "CombinedDPS", "TotalDPS", "PoisonDPS",
               "PoisonDuration", "TotemsSummoned", "SealMax", "SealCooldown")
UNLEASH_STAT = "support_spell_rapid_fire_repeat_use_damage_+%_final"  # (SkillStatMap: PoB's SealRepeatPenalty, Unleash)
# (RAMP15; COVU4 family 1's death_from_above_volley_delay_ms, an OVERCOUNT of a short fight before) Supporting Fire's
# artillery minions (TacticianMinion, whose only skill is DeathFromAboveDaemonMinion: PoB Minions.lua skillList) fire a
# flare that "attaches to an enemy if it lands on one, then launches a series of arrow volleys centred around the flare"
# (PoB minion.lua's description): death_from_above_number_of_volleys 6 (PoB's dpsMultiplier: all six in one use's
# damage), death_from_above_volley_delay_ms 750 ("{0} seconds between each Volley", death_from_above.csd),
# explosion_delay_ms 250. PoB scores a use's six volleys as landing at once; in the game they land 0.75 s apart, so a
# use's last volley lands 3.75 s after its first. The steady DPS is unchanged (each use's volleys all land, however the
# uses overlap: the flare is attached to the boss), but a short fight is longer: the uses' damage is placed volley by
# volley (one sixth each), the first volley at PoB's moment (the use), the kill inside a volley (half a volley late, not
# half a use). Rows: each volley 0.25 s later still (explosion_delay_ms read as the volley's landing delay: UNVERIFIED,
# the stat has no text), and PoB's all-at-once. Stats checked (game 26650308): the two death_from_above stats sit on
# DeathFromAboveDaemonMinion alone (GrantedEffectStatSets; no Mods / PassiveSkills / SoulCoreStats row; no PoB ModCache /
# ModParser line), so no line changes the count or the delay. Size: tests/test_ramp15_coverage.py (b06's shape).
VOLLEY_SKILLS = {"Supporting Fire": (6, 0.75, 0.25)}  # (main gem: volleys, s between volleys, explosion delay s)
VOLLEY_ENTRY = "model-ramp15-death-from-above-volleys"


def main_volleys(build) -> tuple[str, int, float, float] | None:
    """(gem, volleys, delay s, explosion delay s) when the main group's active gem fires its use as spread volleys."""
    try:
        group = build.main_group() or {}
    except Exception:  # (a test double without groups)
        return None
    for g in group.get("gems") or []:
        if g.get("enabled", True) and not g.get("support") and g.get("name") in VOLLEY_SKILLS:
            return (g["name"], *VOLLEY_SKILLS[g["name"]])
    return None


def volley_times(times: list[float], volleys: int, delay: float, after: float = 0.0) -> list[float]:
    """Each use's `volleys` landing moments (the first at the use + `after`, then one each `delay`), in order."""
    return sorted(t + after + k * delay for t in times for k in range(max(int(volleys), 1)))


def use_times(n: int, speed: float, cooldown: float = 0.0, stored: float = 0.0, use_time: float = 0.0,
              fuse: float = 0.0) -> list[float]:
    """The moments the first `n` uses LAND: every 1 / speed from the first (at 1 / speed); a cooldown-bound skill's
    `stored` uses one `use_time` apart, then one each `cooldown` from the first use (refills); + `fuse`."""
    if n <= 0 or speed <= 0:
        return []
    if cooldown > 0 and stored >= 1:
        c = use_time if use_time > 0 else 1.0 / speed
        out, last = [], 0.0
        for k in range(1, n + 1):
            ready = c + (k - int(stored)) * cooldown if k > stored else 0.0
            last = max(last + c, ready)
            out.append(last + fuse)
        return out
    return [k / speed + fuse for k in range(1, n + 1)]


def _landed(times: list[float], t: float, rising: bool = False) -> float:
    """Uses landed by t on the line through (0, 0) and each (times[k], k + 1), less half a use (the expected point the
    pool falls inside a use), at least 0. rising: the times are known to be in order, so the use t falls in is found by
    halving, not by walking the list (PERF193: up to 4,002 uses, ~60 times per solve: 3 of 63 processor seconds)."""
    if t <= 0 or not times:
        return 0.0
    if rising and t <= times[-1]:
        k = bisect.bisect_left(times, t)  # (the first use at or after t: the walk's own stop)
        before = times[k - 1] if k else 0.0
        span = times[k] - before
        return max(0.0, (float(k) + (t - before) / span if span > 0 else float(k + 1)) - 0.5)
    prev_t, prev_k = 0.0, 0.0
    for k, when in enumerate(() if rising else times, start=1):  # (rising: t is past the last use)
        if t <= when:
            span = when - prev_t
            line = prev_k + (t - prev_t) / span if span > 0 else float(k)
            return max(0.0, line - 0.5)
        prev_t, prev_k = when, float(k)
    if len(times) >= 2:  # (past the listed uses: the last spacing goes on)
        last = times[-1] - times[-2]
        return max(0.0, len(times) + (t - times[-1]) / last - 0.5) if last > 0 else float(len(times))
    return float(len(times))


def uses_kill_time(pool: float, per_use: float, times: list[float], dot: float, poison: float, poison_for: float,
                   other: float, cap: float = 1800.0, burst: float = 0.0,
                   opener: "float | Callable[[float], float]" = 0.0) -> float:
    """The real fight's length: per_use x uses landed (_landed) + the main's DoT (`dot` a second from the first use,
    `poison` built over `poison_for` s from it) + `other` a second from the start + `burst` at the first use (Seals
    banked on the walk-in) + `opener` (RAMP10: side Invocations' banks; a function of t, or an amount from the fight's
    first moment) reaches `pool`."""
    first = times[0] if times else 0.0
    rising = all(map(operator.le, times, itertools.islice(times, 1, None)))

    def done(t: float) -> float:
        on = max(0.0, t - first)
        poisoned = poison * (on - on * on / (2 * poison_for) if on < poison_for else on - poison_for / 2) \
            if poison_for > 0 else poison * on
        # (RAMP8, TIME4's 68b6d904a1: no use's damage before that use LANDS: _landed's line through (0, 0) credited part
        # of the first use before it landed, so a use worth twice the pool killed at half its landing time, and one
        # landing at t <= 0 (the arrival gap's lead) killed at t = 0+: the solve's floor, 8.9e-16 s, and the factor
        # pool / steady / T at 2 x 10^14)
        main = per_use * _landed(times, t, rising) if times and t >= first else 0.0
        return (main + dot * on + poisoned + other * t + (burst if times and t >= first else 0.0)
                + (opener(t) if callable(opener) else opener if t > 0 else 0.0))

    if times and first <= 0 and done(1e-9) >= pool:  # (killed by the uses landing at the fight's first moment)
        return 0.0
    lo, hi = 0.0, 1.0
    while done(hi) < pool and hi < cap:
        lo, hi = hi, min(hi * 2.0, cap)
    if done(hi) < pool:
        return cap
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if done(mid) < pool else (lo, mid)
    return hi


# (RAMP10; the manager's RULING 4 REVISED, 3 Dec 18:19 (LANE_RULES 'META-GEM ENERGY INTO A BOSS FIGHT'), from RESEARCH88
# R88-4, research\meta-energy-into-fight-r88.md) META-GEM ENERGY CARRIED INTO THE FIGHT. Whether Energy survives the zone
# change into the arena is UNVERIFIED (no source; the game's wording leans kept: "own Energy count", only two stated
# resets), so every carried reading below is MEDIUM-LOW; no idle decay but Cast While Channelling's (HIGH, R88-4).
# - A Cast-on-X meta gem fires the moment its bar fills (overflow lost: HIGH, R88-4: all 22), so it never ARRIVES full:
#   the bar it carries in is part-filled, uniformly 0 .. just short of full, and its first trigger comes a uniform share
#   of one interval (1 / its trigger rate) in. HEADLINE: that carried bar, i.e. the expected uses in a T s fight = T /
#   interval (the steady rate): main_uses_scale puts a triggered main's first use half an interval in (the mean of the
#   uniform phase; with the half-use kill that reads the steady rate), curse_fight averages a triggered curse's cover
#   over the phase. ROW 'reset or just triggered' (the 30 Nov ruling 4: the first trigger one full interval in), the
#   worst case.
# - An Invocation fires only when pressed: HEADLINE a FULL bank at the opener as a PLAY STRATEGY ("fill it while clearing,
#   hold it for the boss": THE USER's rule that a player who takes a mechanic plays to feed it; the 30 Nov 22:12 ruling's
#   carried-in resources, R75-6): one press at the boss's first targetable moment releases floor(store / a round's Energy)
#   rounds (models.invocation_release's whole rounds), then rounds come at the steady rate. ROW 'nothing carried' (the
#   first round one interval in). Under Ritual Cadence (models.cadence_rate: one press triggers a round each 2 s until
#   the store runs out, no Energy gained meanwhile) the bank's rounds come one each 2 s from the opener.
# A meta-triggered main's first use isn't begun in the arrival gap (first_use_lead): its Energy comes from hits on the
# boss (no target before the bar); the carried bar is its head start. The store and a round's Energy are
# models.energy_model's (MECH-B's: build.invocation_banks). Off with bank.CARRY_IN (POE2_BANK_CARRY_IN=0: nothing
# carried in is the headline for every banked resource, BANK's switch, on loan) or POE2_META_CARRY=0: the rows above
# become the headline.
META_CARRY = os.environ.get("POE2_META_CARRY", "1") != "0"
META_WHY = ("whether a meta gem's Energy survives the zone change into the arena is UNVERIFIED (RESEARCH88 R88-4: the "
            "game's wording leans kept), MEDIUM-LOW")


def meta_carry() -> bool:
    """(RAMP10) carried meta-gem Energy is the headline: POE2_META_CARRY and BANK's bank.CARRY_IN."""
    from builder.search import bank

    return META_CARRY and bank.CARRY_IN


def main_meta(build) -> tuple[str, dict | None] | None:
    """(RAMP10) (the Energy meta gem whose trigger the main skill is, its Invocation bank (build.invocation_banks) or None
    for a Cast-on-X gem) or None: the main isn't meta-triggered (its name has no trigger rate in its group's meta gem)."""
    from builder.search import models

    try:
        group = build.main_group() or {}
    except Exception:  # (a test double)
        return None
    skills = group.get("skills") or []
    if not skills:
        return None
    main = skills[min(max(int(group.get("mainActiveSkill") or 1), 1), len(skills)) - 1].get("name")
    if main in models.META_GEMS or main not in (getattr(build, "trigger_rates", None) or {}):
        return None
    metas = [g.get("name") for g in group.get("gems") or []
             if not g.get("support") and g.get("enabled", True) and g.get("name") in models.META_GEMS]
    if not metas:
        return None
    bank = next((b for b in getattr(build, "invocation_banks", None) or []
                 if b.get("group") == group.get("index") and main in (b.get("spells") or [])), None)
    return metas[0], bank


def meta_gem_names() -> list[str]:
    """(RAMP10) the Energy meta gems' names (models.META_GEMS)."""
    from builder.search import models

    return list(models.META_GEMS)


def few_uses_row(seconds: float, speed: float, triggered: bool) -> str:
    """(RAMP10; MECH131's note 2, the manager 3 Dec 18:04) the play-guide row for a main used only a few times in the
    real fight (fewer than 5 uses): the fight moves a whole use at a time as the boss's pool or the build's DPS changes
    (a step), so a small change of build can read as a jump. The headline reads the EXPECTED uses (each use's landing
    read on the line between uses, the kill half a use late on average; a meta-triggered main's carried bar at the mean
    of its phase), so it moves smoothly; the row names the step a player sees in one fight."""
    uses = seconds * speed
    if seconds <= 0 or speed <= 0 or uses >= 5:
        return ""
    return (f"; about {uses:.1f} uses of the main skill in this fight (one each {1 / speed:.1f} s"
            + (", as its meta gem's Energy fills" if triggered else "") + f"): one fight kills on a whole use, so it "
            f"ends up to {0.5 / speed:.1f} s either side of the headline's expected {seconds:.1f} s (a step, "
            "not a change of build: the headline reads the expected uses)")


def models_meta_invocation(name: str) -> bool:
    """(RAMP10) whether the meta gem `name` is an Invocation (models.META_GEMS)."""
    from builder.search import models

    return bool(models.META_GEMS.get(name, {}).get("invocation"))


TRIGGER_UNBUSY = os.environ.get("POE2_TRIGGER_UNBUSY", "1") != "0"  # (=0: the busy share cut a triggered main too)
CHANNEL_TRIGGERS = ("Cast While Channelling",)  # (a trigger fed by the player's own channel: the busy share applies)
# (GEMR21) matched case-blind: the 1.0 gem is "Cast while Channelling" (the 1.0 overlay act_int.lua
# MetaCastWhileChannellingPlayer; vendor PoB 0.x has no such gem), so the exact name never matched it and a main it fed
# read as triggered, its uses not cut by the busy share (an OVERCOUNT where other presses take the player's time)


def main_triggered(build) -> tuple[bool, str]:
    """(RAMP10) (whether the main skill is triggered, not pressed: a meta gem's trigger (main_meta) or PoB's useRates row
    `triggered` for its group; False where its group holds a CHANNEL_TRIGGERS gem, words)."""
    try:
        group = build.main_group() or {}
    except Exception:  # (a test double)
        return False, ""
    names = {str(g.get("name") or "").lower() for g in group.get("gems") or [] if g.get("enabled", True)}
    if names & {t.lower() for t in CHANNEL_TRIGGERS}:
        return False, "fed by your own channel"
    if main_meta(build) is not None:
        return True, "triggered by its meta gem"
    try:
        row = next(iter(build.call("useRates", indices=[group["index"]])["rates"]), None) or {}
    except Exception:  # (a test double)
        row = {}
    return (True, "triggered (PoB)") if row.get("triggered") else (False, "")


def invocation_rounds(bank: dict) -> int:
    """(RAMP10) the whole rounds a full Invocation store releases on one press (at once, or under Ritual Cadence one
    each `cadence` s): floor(store / a round's Energy) (models.invocation_release's whole rounds)."""
    spent = float(bank.get("round") or 0.0)
    if spent <= 0:
        return 0
    return int(math.floor(float(bank.get("store") or 0.0) / spent + 1e-9))


# (RAMP10; the manager's 4 Dec 05:16 ruling on question 2) A side Invocation NOT in Full DPS gets no damage opener (its
# damage isn't in the headline, by design). What it triggers that is NOT damage gets the full bank like any carrier. Found
# (checked: every Invocation / Spellslinger group of NINJA1's 305 cached codes, all decoded, 4 Dec): Despair (a curse:
# Spellslinger, f372f4ce68): curse_fight's Invocation path (the bank at the delay; 'nothing carried' a row) since
# f5f6875d; Blind II (9cbace2f01), Shock / Lasting Shock (2757eb475c), Armour Demolisher II (4f4fed5f2c), Creeping
# Chill's ground (c4d2a585af), all Spellslinger-triggered at a steady rate. Since RAMP10's second commit: family 1 adds a
# side Invocation's bank applications at the opener (ailment_bank_share: each round's hits x chance, held its duration;
# Shock / Lasting Shock, any side ailment row in stats["_ailment_others"]) and family 8 its Armour Break at the opener
# (break_bank_burst: the first Full Break sooner; Armour Demolisher's side Break in stats["_break_others"]), each with
# 'nothing carried' (the reading built from nothing) a row. Creeping Chill's ground is a ground: family 1 reads grounds
# as down from the first moment already (the upper reading), so a bank adds nothing there. Blind has no real-fight
# reader (held at its steady share from the first second, at or above the carried reading): no row. A rate-0 Invocation
# curse (a bank only: Reaper's on a lone boss) isn't read (curse_fight keeps a 0 share): none in the cache (checked as
# above).
# (RAMP11, an UNDERCOUNT of the opener) {a triggered spell: its stat sets ONE use performs} where it has several:
# invocation_opener reads each listed set's hit and damage over time on every round. Not listed: the group's calculated set
# alone (a skill's other sets may be alternatives: summing them would overcount). Essence Drain: "Fire a Projectile that
# applies a powerful Chaos damage over time debuff to enemies it hits" (PoB's act_int.lua EssenceDrainPlayer description,
# its sets Projectile + Damage over Time): the hit and the debuff both land (POE2T10627, f6513fc2a1's level-3 gem: the
# Projectile set's 35 a hit was left out, its 42 a second Damage over Time read).
BANK_USE_SETS = {"Essence Drain": ("Projectile", "Damage over Time")}


def invocation_opener(build, scale: float) -> tuple[Callable[[float], float] | None, float, str]:
    """(RAMP10) (the damage dealt by t from the SIDE Invocations' full banks pressed at the boss's first targetable moment,
    that damage in all, words); (None, 0, "") with nothing to read. Per Invocation counted in Full DPS (its group's
    fullDPS; not the main skill's group): its whole rounds (invocation_rounds), all at t = 0, or under Ritual Cadence one
    each `cadence` s from t = 0 (models.cadence_rate's note: one press triggers a round every 2 s until the store runs
    out); each round each triggered spell's hit (PoB's AverageDamage on the set it calculates, setRates; RAMP11: on each set BANK_USE_SETS lists for it) and its damage
    over time (TotalDot) held from the first round to the last round + its Duration (the rounds refresh it: a DoT that
    stacks would give more, the lower reading); under Cadence with no Energy gained while it triggers, the steady rate's
    rounds (bank["rate"]) are taken off for those seconds. x `scale` (the headline's life / uptime / whole factors).
    Ailments from the opener: not read (lower)."""
    from builder.search.objective import number

    objective = getattr(build, "objective", None)
    if not getattr(build, "invocation_banks", None) or not getattr(objective, "full", False):
        return None, 0.0, ""
    try:
        skip_group = (build.main_group() or {}).get("index")
        groups = {g["index"]: g for g in build.groups()}
    except Exception:  # (a test double)
        return None, 0.0, ""
    pieces, parts = [], []  # (round times, hit a round, DoT a second, DoT duration, steady rounds lost a second, seconds)
    for bank in (b for b in build.invocation_banks if b.get("group") != skip_group):
        g = groups.get(bank.get("group")) or {}
        if not g or g.get("enabled") is False or not g.get("fullDPS"):
            continue  # (its damage isn't in the headline)
        k = invocation_rounds(bank)
        if k < 1:
            continue
        names = [s.get("name") for s in g.get("skills") or []]
        hit = dot = duration = 0.0
        for spell in bank.get("spells") or []:
            if spell not in names:
                continue
            position = names.index(spell) + 1
            chosen = (g["skills"][position - 1].get("statSet") or 1)
            try:
                sets = build.call("setRates", index=g["index"], active=position)["sets"]
            except Exception:  # (a test double)
                sets = []
            row = next((s for s in sets if s.get("index") == chosen), sets[0] if sets else {})
            # (RAMP11) a spell whose one use performs several sets (BANK_USE_SETS): each listed set's hit and damage
            # over time; any other spell: the set its group calculates only (other sets may be alternatives)
            rows = [s for s in sets if s.get("label") in BANK_USE_SETS.get(spell, ())] or [row]
            for row in rows:
                hit += number(row.get("AverageDamage"))
                dot += number(row.get("TotalDot"))
                if number(row.get("TotalDot")) > 0:
                    duration = max(duration, number(row.get("Duration")))
        if hit <= 0 and dot <= 0:
            continue
        cadence = float(bank.get("cadence") or 0.0)
        times = [j * cadence for j in range(k)]
        lost = float(bank.get("rate") or 0.0) * (hit + dot * duration) if cadence > 0 and bank.get("no_gain") else 0.0
        pieces.append((times, hit * scale, dot * scale, duration, lost * scale, k * cadence))
        span = (f"one each {cadence:g} s from the boss's first targetable moment (Ritual Cadence: {times[-1]:g} s to the "
                f"last)" if cadence > 0 else "all at the boss's first targetable moment")
        parts.append((bank, k, span, hit * scale, dot * scale, (times[-1] + duration) if dot > 0 else 0.0))

    if not pieces:
        return None, 0.0, ""

    def dealt(t: float) -> float:
        if t <= 0:
            return 0.0
        out = 0.0
        for times, hit, dot, duration, lost, busy in pieces:
            out += hit * sum(1 for x in times if x < t) + dot * min(t, times[-1] + duration) - lost * min(t, busy)
        return max(out, 0.0)

    total = dealt(max(times[-1] + duration for times, _, _, duration, _, _ in pieces) + 1e-6)
    words = "; ".join(
        f"{bank['meta']}'s full bank ({bank['store']:.0f} Energy, {bank['round']:.0f} a round: {k} round"
        f"{'s' if k != 1 else ''} of {', '.join(bank['spells'])}, {span}): {k} x {hit:,.0f} hit"
        + (f" + {dot:,.0f} a second over {held:.1f} s of its damage over time" if dot > 0 else "")
        for bank, k, span, hit, dot, held in parts)
    return dealt, total, ("; " + words + " (an Invocation's bank filled while clearing and held for the boss: a play "
                          f"strategy, {META_WHY}; its damage over time refreshed, not stacked, and no ailments: the lower "
                          "reading)")


def main_uses_scale(build) -> list[dict]:
    """(Assumptions.wanted, after rate_presses) Objective.whole_scales[USES_KEY] = the real fight's DPS over the steady
    headline from the main skill's discrete uses (family 6's note); notes. Off (POE2_FIGHT_RAMP=0) or nothing to read:
    no scale."""
    from builder.search import conditions as conditions_mod
    from builder.search.objective import main_dps, number

    objective = getattr(build, "objective", None)
    if not ON or objective is None or getattr(objective, "whole_scales", None) is None:
        return []
    objective.whole_scales.pop(USES_KEY, None)
    gap_plays(build, "main", ())
    try:
        steady = float(objective.dps(build.stats))
    except Exception:  # (a test double's partial objective)
        return []
    name = boss_name(build)
    pool = conditions_mod.boss_pool(name)
    if steady <= 0 or pool <= 0:
        return []
    fields = [*USES_FIELDS, *(f"Minion.{f}" for f in USES_FIELDS), "Minion.UseTime"]  # (RAMP6: MECHB84's field)
    st = build.call("stats", fields=fields) if hasattr(build, "call") else {}
    st = st or {}
    # (RAMP3; RAMP2 skipped MINION mains) a minion main's numbers are its minion's (PoB's Minion.* fields; the count is in
    # the headline: PoB's / MECH-B's minion counts): its minions are on the field before the fight (summoned while
    # mapping or during the walk-in) and start on the boss together when it becomes targetable, so a use here is one
    # WAVE of them at 1 / Minion.Speed, as a totem main's. Their walk to the boss isn't read (the upper reading, LOW).
    minion = number(st.get("Minion.CombinedDPS")) > number(st.get("CombinedDPS"))
    if minion and not MINION_WAVES:
        return []  # (POE2_FIGHT_MINION=0: RAMP2's skip, the steady rate)
    prefix = "Minion." if minion else ""
    get = lambda f: number(st.get(prefix + f))  # noqa: E731
    # (RAMP3; RAMP2 skipped TOTEM mains) PoB scores one totem (Speed: one totem's) and the count is in the headline
    # (PoB's / MECH-B's totem models), so a use here is one WAVE of the totems: placed together during the boss's
    # arrival gap (a walk-in play, the manager's ruling 1: a totem needs no target to be placed) they open in step at
    # 1 / Speed, as a single skill does. What the gap can't hold of their placing (TotemsSummoned x the row's
    # totemPlacementTime past build_gap) delays the first wave.
    place_delay, totem_words = 0.0, ""
    totems = get("TotemsSummoned")
    if totems > 0 and not TOTEM_WAVES:
        return []  # (POE2_FIGHT_TOTEM=0: RAMP2's skip, the steady rate)
    if totems > 0:
        try:
            group = build.main_group() or {}
            row = next(iter(build.call("useRates", indices=[group["index"]])["rates"]), None) or {}
        except Exception:  # (a test double)
            row = {}
        place = number(row.get("totemPlacementTime"))
        gap, gap_how = build_gap(boss_name(build))
        gap_plays(build, "main", [GapPlay("main:totems placed", "main", min(totems * place, gap), gap_main_share(build),
                                          divisible=True)])
        plan = gap_plan(build, gap)  # (RAMP7: the shared budget)
        place_delay = max(0.0, totems * place - (plan.given.get("main:totems placed", 0.0) if plan.binding else gap))
        totem_words = (f"; a totem main: {totems:g} totem(s) placed during the boss's arrival gap ({place:.2f} s each; "
                       f"{gap_how}), opening in step" + (f", the first wave {place_delay:.2f} s late (placing past the "
                                                        "gap)" if place_delay > 0 else ""))
    busy = objective.busy() if hasattr(objective, "busy") else 0.0
    # (RAMP10; the manager's ruling of 4 Dec 05:16 on RAMP10's question 1) a TRIGGERED main's uses come from its
    # trigger's events, not from the player's presses: the busy share isn't taken off them (37c4038d1c's settle read 100%
    # busy and its Comet at 0 uses, so no real-fight reading at all). Its damage weight (`main`, below) keeps the
    # headline's own (1 - busy), so nothing is cut twice here; the trigger's rate is its source's (PoB's, the energy
    # model's: energy_feed already takes the Warcries' share off its feeders). A trigger fed by the player's own channel
    # (Cast While Channelling) stays cut; a press main stays cut (busy 100%: 0 uses).
    trig, trig_how = (main_triggered(build) if TRIGGER_UNBUSY and busy > 0 and not minion and totems <= 0
                      else (False, ""))
    speed = get("Speed") * (1.0 if trig else 1.0 - busy)
    combined = get("CombinedDPS")
    scale = (objective.life_factor * objective.uptime_factor * objective.whole()) if hasattr(objective, "whole") else 1.0
    main = main_dps(build.stats) * (1.0 - busy) * scale
    if trig and main <= 0 < main_dps(build.stats) and busy >= 1.0:
        # (RAMP10: the headline itself counts none of a triggered main's damage at 100% busy: the objective's busy
        # reading (TIME's), not this one's; said, so it isn't silent)
        return [{"label": "The real fight counted in whole uses of the main skill*", "value": "not read",
                 "basis": (f"the main skill is {trig_how}, so its uses don't wait on your presses, but the headline counts "
                           "none of its damage (the player's time reads 100% busy: Objective.busy, TIME's), so there is "
                           "nothing of it to place in the real fight"), "confidence": "MEDIUM"}]
    if speed <= 0 or combined <= 0 or main <= 0:
        return []
    share = min(main / steady, 1.0)
    try:
        build.gap_main_share = share  # (RAMP7: the gap's order)
    except AttributeError:
        pass
    hit_share = min(max(get("TotalDPS") / combined, 0.0), 1.0)
    poison_share = min(max(get("PoisonDPS") / combined, 0.0), 1.0 - hit_share)
    per_use = steady * share * hit_share / speed
    cooldown, stored = get("Cooldown"), get("StoredUses")
    capped = cooldown > 0 and get("Speed") >= (1.0 / cooldown) * (1 - 1e-6)
    use_time = 1.0 / get("CastRate") if get("CastRate") > 0 else 0.0
    if minion and use_time <= 0:
        # (RAMP6: MECHB84's f31186bd bridge field Minion.UseTime, on main since TRAIN 164: the minion's counted skill's
        # own use time, 1 / PoB's CastRate before the cooldown cap (an attack's per-hand CastRate); nil where PoB sets
        # none (a triggered or time-overridden skill): then the steady rate is kept below, as before)
        use_time = number(st.get("Minion.UseTime"))
    if capped and stored >= 1 and use_time <= 0:
        # (RAMP3, an UNDERCOUNT fix of 4003fbb6, POE2T4553 / 4555: a cooldown-bound main with stored uses and no use time
        # read (PoB's CastRate: the bridge gives none for a minion's skill: b06's Supporting Fire, Minion.Time = its
        # 3.27 s cooldown) put its READY first use one cooldown in (use_times' 1 / speed fallback): x0.72 on b06. With
        # no use time the first uses can't be placed: the steady rate is kept (a labelled gap, the upper reading; RAMP6:
        # a minion main now reads Minion.UseTime above, so this holds only where PoB gives none)
        return []
    fuse = get("DetonationTime") + place_delay
    n = int(min(pool / per_use, 4000.0)) + 2 if per_use > 0 else 1
    times = use_times(n, speed, cooldown if capped else 0.0, stored if capped else 0.0, use_time, fuse)
    volley_words = ""
    vol = main_volleys(build) if minion and times and per_use > 0 else None
    if vol is not None:  # (RAMP15: Supporting Fire's volleys, the note above VOLLEY_SKILLS)
        gem, count, gap_s, blast = vol
        whole, per_use = times, per_use / count
        times = volley_times(whole, count, gap_s)
        volley_words = (f"; {gem}'s use is {count} volleys {gap_s:g} s apart (PoB lands all {count} at once): each "
                        f"volley a 1/{count} share, the last {gap_s * (count - 1):g} s after the first")
    burst, seals, burst_row = 0.0, "", 0.0
    if get("SealMax") > 0 and get("SealCooldown") > 0 and get("CastRate") > 0 and per_use > 0:
        burst, seals, burst_row = unleash_burst(build, per_use, get("SealMax"), get("SealCooldown"), get("CastRate"))
    # (RAMP10, RULING 4 REVISED: the note above invocation_opener) a meta-triggered main: the carried Energy as the
    # headline, ruling 4's reading (`worst`) a row; no first use begun in the arrival gap
    meta = main_meta(build) if not minion and totems <= 0 and times else None
    worst, meta_words = None, ""
    if meta is not None and not (capped and stored >= 1):
        meta_name, bank = meta
        interval = 1.0 / speed
        worst = list(times)
        rounds = invocation_rounds(bank) if bank is not None else 0
        if bank is not None and rounds >= 1:
            every = float(bank.get("cadence") or 0.0)
            # (all at once; under Ritual Cadence one each `every` s, and with no Energy gained while it triggers the
            # steady rounds start after the bank)
            opened = [fuse + (j * every if every > 0 else 1e-6 * (j + 1)) for j in range(rounds)]
            after = rounds * every if every > 0 and bank.get("no_gain") else 0.0
            carried = opened + [t + after for t in times]
            meta_words = (f"; {meta_name}'s full bank at the opener ({bank['store']:.0f} Energy, {bank['round']:.0f} a "
                          f"round: {rounds} use{'s' if rounds != 1 else ''} "
                          + (f"one each {every:g} s (Ritual Cadence) from" if every > 0 else "as")
                          + f" the boss becomes targetable, then one each {interval:.2f} s; filled while clearing and "
                          f"held for the boss: a play strategy, {META_WHY})")
            row_name = "nothing carried (the first round one interval in)"
        elif bank is None and not models_meta_invocation(meta_name):
            carried = [t - 0.5 * interval for t in times]
            meta_words = (f"; {meta_name}'s carried part-filled Energy bar (it fires at full, so it never arrives full: "
                          f"its first trigger a uniform share of one {interval:.2f} s interval in, {0.5 * interval:.2f} s "
                          f"on average: the steady rate's expected uses; {META_WHY})")
            row_name = "reset or just triggered (the first trigger one full interval in), the worst case"
        else:  # (an Invocation whose bank isn't read: the steady reading kept, ruling 4's row)
            carried, row_name = times, ""
            meta_words = f"; {meta_name}'s opener not read (no bank read): the first round one interval in"
        if not meta_carry() and row_name:
            carried, worst = worst, carried
            meta_words += f" (POE2_META_CARRY=0 / POE2_BANK_CARRY_IN=0: {row_name} is the headline, the carried a row)"
            row_name = "the carried Energy"
        times = carried
    opener, opened, opener_words = invocation_opener(build, scale) if meta_carry() else (None, 0.0, "")
    if opened >= pool:  # (the banks alone would kill the boss: not read, never a fight of the banks alone)
        opener, opener_words = None, "; the side Invocations' banks alone would kill the boss: not read"
    lead, lead_words = ((0.0, "") if minion or totems > 0 or not times or meta is not None
                        else first_use_lead(build, times[0], name, lambda lead: lead if not (capped and stored >= 1)
                                            else main_gap_busy(times, use_time, fuse, lead)))

    def kill(ts: list[float], extra: float = burst, opening=opener) -> float:
        return uses_kill_time(pool, per_use, ts, steady * share * (1.0 - hit_share - poison_share),
                              steady * share * poison_share, get("PoisonDuration"), steady * (1.0 - share),
                              burst=extra, opener=opening or 0.0, cap=max(1800.0, 4.0 * pool / steady + 60.0))  # (never the cap)
    T = kill([t - lead for t in times])
    if vol is not None:  # (RAMP15: the volleys' rows; lead is 0 for a minion main)
        def kill_as(each: float, ts: list[float]) -> float:
            nonlocal per_use
            keep, per_use = per_use, each
            try:
                return kill(ts)
            finally:
                per_use = keep
        later, pob_way = kill(volley_times(whole, count, gap_s, blast)), kill_as(per_use * count, whole)
        volley_words += ((f"; rows: each volley {blast:g} s later still (explosion_delay_ms, UNVERIFIED): "
                          f"x{(pool / steady) / later:.3f}" if later > 0 else "")
                         + (f"; all at once (PoB's): x{(pool / steady) / pob_way:.3f}" if pob_way > 0 else ""))
    if worst is not None and row_name:
        T_worst = kill(worst)
        meta_words += f"; {row_name}: x{(pool / steady) / T_worst:.3f}, a row" if T_worst > 0 else ""
    if opener is not None:
        T_none = kill([t - lead for t in times], opening=None)
        opener_words += f"; nothing carried in the side Invocations: x{(pool / steady) / T_none:.3f}, a row" \
            if T_none > 0 else ""
    plain = pool / steady
    instant = ""
    if T <= 0 and lead > 0:
        # (RAMP8, TIME4's 68b6d904a1; the manager 3 Dec: "a real fight can't give more uses than its length allows")
        # the uses begun in the arrival gap kill the boss at its first targetable moment: a fight of 0 s has no DPS, so
        # it is read over those uses' OWN time (their wind-up and fuse, begun in the gap), the timeline without the lead:
        # each use the length allows, no more (before: T at the solve's floor and a factor of 2 x 10^14)
        T = kill(times)
        instant = (f"; the uses begun in the arrival gap kill the boss at its first targetable moment, so the fight is "
                   f"read over their own {T:.2f} s (a 0 s fight has no DPS)")
    factor = plain / T if T > 0 else 1.0
    if seals and burst_row < burst:  # (A46-52's row: only the Seals gained in the arrival gap)
        T_row = kill([t - lead for t in times], burst_row)
        seals += f": x{plain / T_row:.3f}, a row" if T_row > 0 else ""
    if lead > 0:
        T_after = kill(times)
        lead_words += (f"; started after the boss is targetable (the first use {times[0]:.2f} s in): "
                       f"x{plain / T_after:.3f}, a row" if T_after > 0 else "")
        times = [t - lead for t in times]
    if abs(factor - 1.0) < 1e-4 and not meta_words and not opener_words:
        return []
    objective.whole_scales[USES_KEY] = factor
    store = (f"; a cooldown-bound main: {stored:g} stored use(s) ready at the start, {use_time:.2f} s apart, then one "
             f"each {cooldown:.2f} s" if capped and stored >= 1 else "")
    return [{
        "label": "The real fight counted in whole uses of the main skill*", "value": f"x{factor:.3f}",
        "basis": (f"{name}'s {pool:,.0f} Life and Energy Shield at {steady:,.0f} DPS is {plain:,.2f} s at a steady "
                  f"rate; in uses: the main skill{' (its minions, together)' if minion else ''} ({share:.0%} of the damage, {hit_share:.0%} of it hits) lands its "
                  f"first use {times[0]:.2f} s in ({speed:.2f} uses a second"
                  + (f", a {fuse:.2f} s fuse" if fuse > 0 else "")
                  + (f"; {trig_how}: its uses at its trigger's rate, the {busy:.0%} of your time spent elsewhere not taken "
                     "off them (its damage keeps the headline's share)" if trig and busy > 0 else "")
                  + f"){store}{volley_words}{lead_words}{meta_words}{opener_words}{instant}{seals}{totem_words}, the kill on a whole use (half a use "
                  f"late on average, MEDIUM), its Poison built over its duration: {T:,.2f} s"),
        "confidence": "MEDIUM-LOW" if meta_words or opener_words else "MEDIUM",
        "play": ("the headline is the real fight: on a short fight the first use's wait and the last use's overkill "
                 + ("count, and the stored uses open it" if capped and stored > 1 else "count")
                 + f"; at the steady rate from the first second: {steady:,.0f} DPS"
                 + (("; fill your Invocation while clearing the map and hold it (an Invocation fires only when you "
                     "press it): press it as the boss becomes targetable to release the full bank")
                    if "full bank" in meta_words + opener_words else "")
                 + few_uses_row(T, speed, meta is not None))}]


# (RAMP6; AUDIT46 A46-33 / A46-64, the manager's ruling 2 of 1 Dec 10:40; AUDIT50 A50-1) The main skill's FIRST use may be
# started in the arrival gap's last moment so it LANDS as the boss becomes targetable (t = 0): the player sees the bar
# appear. A walk-in play, so only within the USABLE gap (build_gap). A cast or a throw and its fuse: the part of the
# first use's wind-up the gap holds comes off every use's landing (the timeline starts that much before the fight); a
# CHANNELLED or charged first use (skill type Channel: Plasma Blast's charge) only whole, its whole charge inside the
# usable gap (A50-1), else none. "Started after the boss is targetable" is a row. Not for a minion or totem main (their
# own AI starts on the boss when it is targetable: RAMP3's waves). RAMP's timeline OWNS the opener (A50-1): MECH-B's
# plasma_charge_model's pre-charged opening shot (its `opening` = base / fight, fed by fight_move_parts' "fight") is
# retired with this (MECHB89). (RAMP7: the gap's time is shared with the other walk-in plays: gap_plan.)
FIRST_LEAD = os.environ.get("POE2_FIGHT_LEAD", "1") != "0"  # (POE2_FIGHT_LEAD=0: the first use started at t = 0)


def main_gap_busy(times: list[float], use_time: float, fuse: float, lead: float) -> float:
    """The player's seconds in the gap a cooldown-bound main's first uses take when started `lead` s before the fight:
    each use's own use time begun in it (a fuse's wait is free)."""
    if not times or use_time <= 0:
        return lead
    start = lambda t: t - times[0]  # noqa: E731
    return sum(min(use_time, lead - start(t)) for t in times if start(t) < lead - 1e-9)


def first_use_lead(build, first: float, name: str, busy: Callable[[float], float] | None = None) -> tuple[float, str]:
    """(seconds the main's first use is started before the fight, words) (the note above). `busy`: the player's seconds
    in the gap that lead takes (all of it: a fuse main that isn't cooldown-bound throws on through its fuse)."""
    if not FIRST_LEAD or first <= 0:
        return 0.0, ""
    gap, gap_how = build_gap(name)
    if gap <= 0:
        return 0.0, ""
    from builder.search.context import skill_types_of

    channel = False
    try:
        group = build.main_group() or {}
        gem = next((g for g in group.get("gems") or [] if g.get("enabled", True) and not g.get("support")), None)
        channel = gem is not None and "Channel" in set(skill_types_of(getattr(build, "ctx", None), gem.get("name")))
    except Exception:  # (a test double)
        channel = False
    if channel:
        if first > gap + 1e-9:
            return 0.0, (f"; a channelled first use's whole {first:.2f} s charge doesn't fit the usable arrival gap "
                         f"({gap_how}): started at the fight's start")
        lead = first
    else:
        lead = min(first, gap)
    asked = busy(lead) if busy is not None else lead  # (RAMP7: the shared gap budget)
    gap_plays(build, "main", [GapPlay("main:first use", "main", asked, gap_main_share(build), divisible=not channel)])
    plan = gap_plan(build, gap)
    if plan.binding and (got := plan.given.get("main:first use", 0.0)) < asked - 1e-9:
        if got <= 0:
            return 0.0, (f"; its first use started at the fight's start: the usable arrival gap ({gap_how}) goes to the "
                         "other walk-in plays (A51-9)")
        lead = min(got, lead)
    return lead, (f"; its first use started {lead:.2f} s before the boss is targetable (the usable arrival gap: "
                  f"{gap_how}; A46-33), so it lands {first - lead:.2f} s in")


def unleash_burst(build, per_use: float, seal_max: float, seal_cooldown: float,
                  cast_rate: float) -> tuple[float, str, float]:
    """(RAMP2, family 6; AUDIT47 A47-2's Seals) (the extra damage of an Unleash main's first cast with its Seals full,
    words, the burst of the "nothing carried in" row). The Seals are carried in full from the map (RAMP6, A46-52: no
    loss rule but use), so the first cast repeats SealMax times x (1 + penalty), where PoB's steady reading gives each
    cast m = 1 / SealCooldown / (cast rate x 1.1) x (1 + penalty) (CalcOffence 1139-1160): the burst is (S x (1 +
    penalty) - m) x one cast's own damage (per_use / (1 + m)), S = SealMax; the row's S the Seals gained in the boss's
    arrival gap (RAMP3: floor(build_gap / SealCooldown), at most SealMax).
    Unleash only (the support stat PoB maps to SealRepeatPenalty on damage): Salvo's Seals add Projectiles and Expand's
    area (gaps, labelled). After the burst the Seals refill at the steady rate (the steady reading's own)."""
    from builder.search.objective import number

    try:
        skills = build.call("activeSkills", supportStats=[UNLEASH_STAT])["skills"]
        group = build.main_group()
    except Exception:  # (a test double)
        return 0.0, "", 0.0
    main = next((s for s in skills if not s.get("disabled") and group and s.get("group") == group.get("index")
                 and number((s.get("supportStats") or {}).get(UNLEASH_STAT)) != 0), None)
    if main is None:
        return 0.0, "", 0.0
    penalty = 1.0 + number(main["supportStats"][UNLEASH_STAT]) / 100.0
    m = (1.0 / seal_cooldown) / (cast_rate * 1.1) * penalty
    # (RAMP3, an OVERCOUNT fix: RAMP2 took the Seals full "inside every preset's arrival gap", but Unleash gains one each
    # 200% of the spell's base cast time (SealCooldown: 1.5 s at a 0.75 s cast, 3 s for its 2 Seals), past the King's
    # ~2 s, the worst case's shortest gap for a state BUILT in the walk-in (the manager's ruling 1). The Seals gained in
    # the arena's gap: floor(gap / SealCooldown), at most SealMax. Seals kept through the load screen from the map
    # before: UNVERIFIED (no source says a skill's Seals survive a zone change): not counted, the lower reading)
    # (RAMP6, AUDIT46 A46-52, the manager's ruling: Seals carry in FULL. KeywordPopups Seal gives them no loss rule but
    # use ("When you use a Sealed Skill, its Seals are broken"), and the 30 Nov carry-in ruling (R75-6 / R75-7) heads
    # every bank with no loss rule carried in from the map (BANK2: Glory, Souls, Rage, charges): Seals likewise. RAMP3's
    # count of those gained in the arena's gap (floor(gap / SealCooldown), at most SealMax) is the "nothing carried in"
    # row.)
    gap, gap_how = build_gap(boss_name(build))
    built = min(seal_max, math.floor(gap / seal_cooldown + 1e-9)) if seal_cooldown > 0 else seal_max
    extra = max(0.0, seal_max * penalty - m)
    extra_row = max(0.0, built * penalty - m)
    if extra <= 0:
        return 0.0, "", 0.0
    return extra * per_use / (1.0 + m), (f"; Unleash's Seals carried in full from the map ({seal_max:g}; a Seal has no "
                                         f"loss rule but use, A46-52): its first cast repeats {seal_max:g} times "
                                         f"(x{penalty:.2f} each) where the steady reading gives every cast {m:.2f}; "
                                         f"nothing carried in, the {built:g} of {seal_max:g} gained in the arrival gap "
                                         f"(one each {seal_cooldown:.2f} s in {gap:g} s: {gap_how})"),         extra_row * per_use / (1.0 + m)


# ---------------------------------------------------------------------------------------------------------------------
# Family 7 (RAMP2; RAMP1's next family "hand-cast curses' first application"; A45-40 (c): "a cast that needs the boss
# present costs its WHOLE cast at t = 0"): the boss's curses over the real fight (models.curse_uses' CurseUse shares).
# A curse can't be put on a boss before it is targetable (it needs a target), so a curse CAST at the boss lands only
# after its own cast and its activation delay (PoB's, with the build's modifiers: CurseUse.delay), and the first cast's
# time comes out of the real fight, not its steady share (models.curse_model reads CurseUse.fight). Per kind:
# - cast by hand (each duration, let run out (Withering Hex), detonated by Hexblast, infinite Duration): on from t0 =
#   cast + delay for its first duration, then its steady share;
# - triggered by a meta gem at a rate (Energy, minion deaths): the first trigger after the carried Energy's share of one
#   interval (RAMP10, RULING 4 REVISED: a Cast-on-X bar's uniform phase averaged; an Invocation's full bank at the
#   delay; one full interval (1 / rate) a row) + the delay, each up its duration (periodic_cover_mean), then steady;
# - "Curse Enemies with X on Hit" lines: from the main skill's first hit (1 / its hits a second) + the delay;
# - a Blasphemy aura: on the boss from its first moment in reach (the aura is up before the fight: the upper reading,
#   unchanged); a meta-triggered curse with no rate (flat), a Spell Totem's (its own model), Repulsion (held until the
#   next hit): unchanged (gaps).
# Caveats checked (what changes how soon a curse lands): the curse's cast time (the gem's castTime with the build's
# cast speed not read: the gem's base, else curse_model's 0.7 s; a faster cast lands it sooner: the lower reading),
# its activation delay (PoB's, read: Curse delay modifiers in it), its duration (PoB's, read), the trigger rate (the
# energy model's), the main skill's hits; nothing carries a curse onto a boss (a boss debuff: R75-6's arena has no
# target before the bar).
def curse_fight(uses: list, seconds: float, gems: dict, rates: dict | None = None, hits: float = 0.0,
                gap: tuple[float, str] | None = None, zones: dict[str, float] | None = None) -> list:
    """`uses` (models.CurseUse) with each share at its mean over a real fight of `seconds` (the family 7 note) and
    `fight` set (the real fight's length) on the casts by hand; unchanged when off or with no fight read. `gap`: the
    usable arrival gap (build_gap) in which a cursed area cast by hand is laid (RAMP6, A46-34). `zones`: the lead each
    one gets of the shared gap budget (RAMP7, zone_leads; None: the whole gap)."""
    if not ON or seconds <= 0:
        return uses
    out = []
    for use in uses:
        how, steady, d = str(use.how), float(use.share), float(use.duration or 0.0)
        delay = max(float(getattr(use, "delay", 0.0) or 0.0), 0.0)
        if steady <= 0 or "Blasphemy" in how or getattr(use, "flat", False) or use.name == "Repulsion":
            out.append(use)
            continue
        if use.by_hand or how.startswith("cast by hand once"):
            cast = float((gems.get(use.name) or {}).get("castTime") or 0.0) or 0.7
            t0 = cast + delay
            first = math.inf if how.startswith("cast by hand once") else (d if d > 0 else math.inf)

            def fight_mean_from(t0: float) -> float:
                on = max(0.0, min(seconds, t0 + first) - t0) + steady * max(0.0, seconds - (t0 + first))
                return min(on / seconds, steady if math.isinf(first) else 1.0)
            mean = fight_mean_from(t0)
            words = (f"; over the real fight ({seconds:.2f} s) the first cast lands {t0:.2f} s in (its {cast:.2f} s "
                     f"cast + {delay:.2f} s delay; a curse needs the boss targetable): {mean:.0%}")
            lead = (0.0 if not getattr(use, "zone", "") or gap is None else
                    min(gap[0], t0) if zones is None else min(zones.get(use.name, 0.0), t0))
            if lead > 0:
                # (RAMP6, AUDIT46 A46-34; the manager's ruling 1: walk-in plays count) a cursed AREA (Cursed Ground,
                # Doedre's Undoing, Hayoxi's Fulmination: models.CURSE_ZONE_SUPPORTS) is cast at a location, not at a
                # target: laid during the usable arrival gap where the boss appears, it curses it from its first
                # targetable moment (as much of its cast + delay as the gap holds); the boss's walk-out share (stay)
                # is kept; laid at the fight's start, a row
                zoned = fight_mean_from(t0 - lead)
                words = (f"; over the real fight ({seconds:.2f} s): {use.zone}'s cursed area laid during the boss's "
                         f"arrival gap where it appears ({gap[1]}; a walk-in play, A46-34), on {t0 - lead:.2f} s in: "
                         f"{zoned:.0%} (laid at the fight's start, on {t0:.2f} s in: {mean:.0%}, a row)")
                if lead >= cast and (math.isinf(first) or seconds <= t0 - lead + first):
                    # (its one cast in this fight was made in the gap: none of the fight's time charged)
                    out.append(replace(use, share=zoned, by_hand=False, how=how + words + " (its cast made in the "
                                                                                   "gap: no recast in this fight)"))
                    continue
                # (its recasts at the steady charge; a cast that runs into the fight: RAMP2's whole cast of it, RAMP7)
                out.append(replace(use, share=zoned, how=how + words,
                                   **({"fight": seconds} if lead < cast and hasattr(use, "fight") else {})))
                continue
            if mean <= 0:  # (the fight ends before it could land: the player doesn't cast it, no time charged)
                out.append(replace(use, share=0.0, by_hand=False, how=how + words + " (not cast in this fight)"))
                continue
            out.append(replace(use, share=mean, how=how + words, fight=seconds) if hasattr(use, "fight")
                       else replace(use, share=mean, how=how + words))
            continue
        if how.startswith("triggered by"):
            rate = float((rates or {}).get(use.name) or 0.0) or (steady / d if d > 0 and steady < 1.0 else 0.0)
            if rate <= 0 or d <= 0:
                out.append(use)
                continue
            first = 1.0 / rate + delay
            worst = min(periodic_cover_mean(rate, d, seconds, first), steady)
            # (RAMP10, RULING 4 REVISED: the note above invocation_opener) the carried Energy is the headline: a
            # Cast-on-X gem's part-filled bar (its first trigger a uniform share of one interval in: the cover averaged
            # over that phase), an Invocation's full bank pressed at the boss's first targetable moment (the first
            # trigger at the delay); ruling 4's first trigger one full interval in, a row
            meta = next((m for m in sorted(meta_gem_names(), key=len, reverse=True)
                         if how.startswith(f"triggered by {m}")), "")
            if meta and models_meta_invocation(meta):
                carried, words = (min(periodic_cover_mean(rate, d, seconds, delay), steady),
                                  f"{meta}'s full bank pressed as the boss becomes targetable (filled while clearing: "
                                  "a play strategy), the first trigger at the delay")
                row = "nothing carried"
            elif meta:
                phases = [(k + 0.5) / (8 * rate) for k in range(8)]
                carried = sum(min(periodic_cover_mean(rate, d, seconds, u + delay), steady) for u in phases) / 8
                words = (f"{meta}'s carried part-filled Energy bar, the first trigger a uniform share of one "
                         f"{1.0 / rate:.2f} s interval + the delay in (averaged over it)")
                row = "reset or just triggered (one full interval), the worst case"
            else:
                carried, words, row = worst, "", ""
            if row and meta_carry():
                mean = carried
                text = (f"; over the real fight ({seconds:.2f} s): {words}: {mean:.0%} ({META_WHY}); {row}: the "
                        f"first trigger after {first:.2f} s: {worst:.0%}, a row")
            else:
                mean = worst
                text = (f"; over the real fight ({seconds:.2f} s) the first trigger after {first:.2f} s (one interval "
                        f"+ the delay): {mean:.0%}" + (f" (POE2_META_CARRY=0 / POE2_BANK_CARRY_IN=0; {words}: "
                                                       f"{carried:.0%}, a row)" if row else ""))
            out.append(replace(use, share=mean, how=how + text))
            continue
        if how.startswith("'") and hits > 0:  # (a "Curse Enemies with X on Hit" line)
            t0 = 1.0 / hits + delay
            mean = steady * max(0.0, seconds - t0) / seconds
            out.append(replace(use, share=mean, how=how + f"; over the real fight from the main skill's first hit "
                                                        f"+ the delay ({t0:.2f} s): {mean:.0%}"))
            continue
        out.append(use)
    return out


def zone_leads(build, uses: list, seconds: float, gems: dict, gap: float) -> dict[str, float]:
    """(RAMP7) {curse: the seconds before the fight its cursed area is begun} from the shared gap budget: one play a
    zone (its cast; its delay runs on after), worth its cast's time where this fight needs no recast (else 0: it is
    recast at the steady charge anyway; its earlier start still counts, after the plays that save time)."""
    plays = {}
    for use in uses:
        if not (getattr(use, "zone", "") and (use.by_hand or str(use.how).startswith("cast by hand once"))
                and float(use.share) > 0):
            continue
        cast = float((gems.get(use.name) or {}).get("castTime") or 0.0) or 0.7
        delay, d = max(float(getattr(use, "delay", 0.0) or 0.0), 0.0), float(use.duration or 0.0)
        once = str(use.how).startswith("cast by hand once") or d <= 0 or seconds <= d
        pays = (gap_main_share(build) if once else 0.0) + (cast + delay) / cast  # (ONE BUDGET's note: the order only)
        plays[use.name] = GapPlay(f"zone:{use.name}", "zone", cast, pays, after=delay, divisible=True)
    gap_plays(build, "zones", plays.values())
    plan = gap_plan(build, gap)
    return {name: plan.given.get(p.key, 0.0) + plan.after.get(p.key, 0.0) for name, p in plays.items()}


# ---------------------------------------------------------------------------------------------------------------------
# Family 8 (RAMP2; RAMP1's list: Armour Broken, Heavy Stun): boss states from a bar that starts EMPTY / an Armour that
# starts whole at the fight's start (nothing carries a boss's Break or stun bar in: R75-6, no target before the bar).
# - Armour Broken (conditionEnemyArmourBroken; conditions._armour_broken): steady held / (held + to_break) with the
#   Full Break chance lines (full a second x held) combined; in the real fight the first Full Break comes only after
#   to_break s (the boss's whole Armour at the build's Break rate), then held s on, to_break off, ...; the full-break
#   chances build as min(1, full x min(t, held)). Riven Armour's and Battershout's / Runeforged's Consume cycles keep
#   their steady readings (a gap: stats["_break_cycle"] None).
# - Heavy Stunned (conditionEnemyHeavyStunned; models.heavy_stunned_share): one stun of d s every 1 / rate; the first
#   only after the first fill (every - d: the steady refill, the lower reading: the very first bar at the plain
#   threshold may fill sooner, not read), then one each period.
# Caveats checked: the Break rate, the boss's Armour (PoB's enemyArmour), the Full Break duration lines, the Full Break
# chances, the stun rate and the boss's stun duration are the readers' own (read from the build); a Heavy Stun primed
# by Crushing Blow / Primed for Stun is in heavy_stun_rate's period (steady); nothing is carried in.
CYCLE_BOXES = ("conditionEnemyArmourBroken", "conditionEnemyHeavyStunned")


def cycle_fight_share(first: float, period: float, on: float, seconds: float, chance_rate: float = 0.0,
                      chance_hold: float = 0.0) -> float:
    """The mean over [0, seconds] of a state off until `first`, then on `on` s of each `period` s, combined (as
    independent) with a chance-made state min(1, chance_rate x min(t, chance_hold))."""
    if seconds <= 0:
        return 0.0

    def at(t: float) -> float:
        a = 0.0 if t < first or period <= 0 else (1.0 if (t - first) % period < on else 0.0)
        b = min(1.0, max(chance_rate, 0.0) * min(t, max(chance_hold, 0.0)))
        return 1.0 - (1.0 - a) * (1.0 - b)

    breaks = []
    if math.isfinite(first) and period > 0:
        k, t = 0, first
        while t < seconds and k < 4000:
            breaks += [t, t + on]
            t, k = t + period, k + 1
    if chance_hold > 0:
        breaks.append(chance_hold)
    return fight_mean(at, seconds, breaks=breaks, steps=8)


def break_bank_burst(stats: dict, banks: dict) -> tuple[float, list[str]]:
    """(RAMP10) (the Armour the side Invocations' full banks break at the opener, their names): each other group's Break
    a second (stats["_break_others"]: (name, Armour a second, how), at its steady trigger rate) / that rate x the bank's
    rounds, x the build's Break lines' scale for side Breaks (stats["_break_side_scale"]). Under Ritual Cadence the
    rounds come one each 2 s: taken all at the opener here (the upper reading for at most 2 s x rounds; said)."""
    total, names = 0.0, []
    scale = float(stats.get("_break_side_scale") or 1.0)
    for row in stats.get("_break_others") or ():
        name, per_second = row[0], float(row[1] or 0.0)
        if name in banks and per_second > 0:
            times, rate, meta = banks[name]
            total += per_second / rate * len(times) * scale
            names.append(f"{name} ({meta}'s {len(times)} round{'s' if len(times) != 1 else ''}"
                         + (", one each 2 s under Ritual Cadence, taken at once" if len(set(times)) > 1 else "") + ")")
    return total, names


def cycle_box_share(var: str, stats: dict, steady: float, seconds: float, burst: float = 0.0) -> float | None:
    """The real fight's mean of an Armour Broken / Heavy Stunned box (family 8's note), or None (steady kept). `burst`
    (RAMP10): Armour broken at the fight's first moment (a side Invocation's bank): the first Full Break that much
    sooner."""
    from builder.search import models

    if var == "conditionEnemyArmourBroken":
        cycle = stats.get("_break_cycle")
        if not cycle:
            return None
        to_break, held, full = (float(x) for x in cycle)
        armour = float(stats.get("_enemy_armour") or 0.0)
        if burst > 0 and armour > 0 and math.isfinite(to_break):
            to_break_first = to_break * max(0.0, 1.0 - burst / armour)
            return min(cycle_fight_share(to_break_first, held + to_break, held, seconds, full, held), 1.0)
        first = to_break if to_break > 0 else 0.0
        return min(cycle_fight_share(first if math.isfinite(first) else math.inf, held + to_break, held, seconds,
                                     full, held), 1.0)
    if var == "conditionEnemyHeavyStunned":
        rate, _ = models.heavy_stun_rate(stats)
        if rate <= 0:
            return None
        held = models.map_stun_held(models.map_stun_life(stats))  # (R10 MAP4, A67-258: a map monster's own life, its stuns cut at its death)
        if held is not None:
            return held
        d = models.bosses.heavy_stun_base(stats)  # (R10 MAP3: a map monster's on mapping stats)
        every = 1.0 / rate
        return cycle_fight_share(max(every - d, 0.0), every, min(d, every), seconds)
    return None


# ---------------------------------------------------------------------------------------------------------------------
# Family 9 (RAMP2; RAMP1's list: "Her Declaration's Intimidate on the boss's first entry (an UNDERCOUNT at the
# start)"): Her Declaration Intimidates "enemies that enter your Presence" for 4 s (x its duration lines) while its
# Persistent Buff is active (conditions.her_declaration; its steady share counts only the build's re-entries, random in
# time). The boss comes into your Presence when the fight starts (it appears in the arena, or walks in), which is an
# ENTRY: Intimidated for its first D s, then the steady share. The box's other Intimidate sources (Shattering Roar, ...)
# keep their steady share, combined as independent as the box does. MEDIUM-LOW: a boss already standing in your
# Presence before it becomes targetable (Atziri rising ~30 s before her bar, R76-1) may count its entry then, when an
# untargetable boss's Intimidate (UNVERIFIED whether it can be) would run out before the fight; no source decides it.
INTIMIDATED_VAR = "conditionEnemyIntimidated"


def first_entry_counted(name: str) -> bool:
    """(RAMP6; AUDIT46 A46-36, the manager's ruling: the WORST case takes the HARSHEST reading) Whether the boss's first
    entry into your Presence at the fight's start heads the real fight: not on the worst case (bosses.WORST, and a
    preset with no arrival entry, which falls back to it), where the entry may be spent while the boss is untargetable
    (Atziri's rise, R76-1) or the boss appears where the player stands (no entry until it leaves and comes back); the
    counted reading is a row there. A named preset keeps it (MEDIUM-LOW, said)."""
    from builder.search import bosses

    return name != bosses.WORST and name in ARRIVAL


def intimidate_fight_share(steady_total: float, her_up: float, duration: float, seconds: float) -> float:
    """The Intimidated box's mean over the real fight with Her Declaration's first entry at the start (family 9)."""
    if seconds <= 0 or duration <= 0:
        return steady_total
    other = 1.0 - (1.0 - steady_total) / (1.0 - her_up) if her_up < 1.0 else 0.0
    her = (min(seconds, duration) + max(0.0, seconds - duration) * her_up) / seconds
    return min(1.0, 1.0 - (1.0 - max(other, 0.0)) * (1.0 - her))


# ---------------------------------------------------------------------------------------------------------------------
# Family 10 (RAMP3; AUDIT45 A45-40, the press model's start of the fight): models.press_model rates each pressed side
# skill at its steady rate (its cooldown, its duration, the search's chosen rate) and charges the main skill its time
# at that rate from the fight's first second. A player SAVES cooldowns for the boss and casts what needs no target
# before it is targetable (the manager's ruling 1, 30 Nov: walk-in plays count), so in the real fight of L s:
# - a pressed skill bound by its cooldown (PoB's Cooldown; its rate at repeats / cooldown, not held lower by a pace or
#   a cap) that needs the boss (it deals damage, or is an attack) is READY at the fight's start: its first use lands
#   one use time `a` in (press_action), then one each cooldown, so it gets n(L) = L / a (L < a) or 1 + (L - a) x rate
#   uses where the steady rate gives rate x L: its uses AND its time x n(L) / (rate x L) (both ways: on a fight shorter
#   than its cooldown it costs the main skill its whole cast and deals its whole first use);
# - a pressed skill that needs no target (a Buff without Damage or Attack types, not a meta gem, not channelled: its
#   game skill types; or Sigil of Power, which family 2 places during the gap) is CAST DURING THE BOSS'S ARRIVAL GAP
#   (build_gap: the worst case's shortest, when that gap holds its use time): its in-fight presses start one period
#   (1 / its rate) in, so its TIME takes x max(0, L - period) / L; its uses are kept (readers of press_scales count
#   them as events: the pre-cast one happened, just before the fight).
# A grenade's / detonating Orb's damage lands its fuse later (the row's detonationTime; Frost Bomb's duration, skill type
# DetonatesAfterTime): its uses land at a + fuse while its time counts the casts started.
# Everything else keeps its steady rate. ROWS: the play guide's steady row ('every state held at its steady value')
# rates the presses steady too: it is also the 'cooldowns spent on trash just before the fight' reading (A45-40's row).
# Caveats checked (what a build can bring that changes when a press is ready; checked: PoB CalcOffence's Cooldown with
# the build's Cooldown Recovery, and press_use_rate's branches): the cooldown with recovery is PoB's (read: the row's
# cooldown); the use time is press_action's (castRate / cast time with the build's speed); a press held to Cadence's
# pace or a press cap isn't cooldown-bound (unchanged); a TRIGGERED skill is never a press (rate_presses drops it);
# curses and Marks are charged by curse_model / mark_model (family 7 there), not here. (RAMP5, R77-2: a side
# press's stored uses are its OPENING STOCK: the useRates row's storedUses, PoB's StoredUses = the level's storedUses +
# AdditionalCooldownUses ('+N Cooldown Uses' lines, base_added_cooldown_count, base_limit_+ ...), all ready at the start
# one use time apart, then refilled one at a time: ready_uses' stored.) GAPS: Second Wind's double / triple Cooldown
# Uses (PoB maps neither stat, so StoredUses misses them: an UNDERCOUNT, as family 6's main); the 'used Recently'
# readers' timeline (record_first_use) keeps one use at the start (their cover reads the stock as one use); a pre-cast buff's own uptime in the real fight (warcry
# Empowers, PoB's own WarcryUptimeRatio from its steady cooldown; Mana Tempest; the Archon cycle) keeps its steady
# reader (A45-40's buff side: next); Banners' first placement is BANK's carried Glory (models.glory_start, on branch
# bank1: its carried use spread over the fight); a skill that needs the boss but takes no damage type (Infernal Cry's
# Combust, a Mark) is read as needing the boss (the lower reading for its time).
PRESS_ON = os.environ.get("POE2_FIGHT_PRESS", "1") != "0"  # (POE2_FIGHT_PRESS=0: the presses at their steady rates)
PRECAST_PLACED = ("Sigil of Power",)  # (family 2: placed and fed during the boss's arrival gap, the headline)
PRECAST_BLOCK = ("Damage", "Attack", "Meta", "Channel", "Triggered", "AppliesCurse")


def precast_ok(types: Iterable[str], name: str = "") -> bool:
    """Whether a pressed skill can be cast before the boss is targetable (family 10's note): a Buff without the
    blocking types, or a placement family 2 stages in the gap."""
    kinds = set(types or ())
    if name in PRECAST_PLACED:
        return True
    return "Buff" in kinds and not kinds & set(PRECAST_BLOCK)


def press_fight(build, rates: list[dict], main: int | None, pressed: set[int]) -> dict | None:
    """(Assumptions.rate_presses) press_model's `fight`: {"seconds", "precast": {group}, "gap", "gap_how", "how"}, or
    None (off, or no fight read: the steady rates)."""
    gap_plays(build, "presses", ())
    if not ON or not PRESS_ON or getattr(build, "press_fight_hold", False):
        return None
    seconds, how = real_fight(build)
    if seconds <= 0:
        return None
    from builder.search import models as models_mod
    from builder.search.context import skill_types_of

    ctx = getattr(build, "ctx", None)
    gap, gap_how = build_gap(boss_name(build))
    types = {r["index"]: set(skill_types_of(ctx, str(r.get("name"))) if ctx is not None else ()) for r in rates}
    # (RAMP7, an OVERCOUNT fix after 6cd0181a: a Warcry is cast at an ABSENT boss, not in the gap (R78-7,
    # warcry_fight_scale), so its cast takes the fight's time there; a VISIBLE one's walk-in cry keeps its free cast)
    at_boss = not walk_in_power(boss_name(build))[0]
    ready = [r for r in rates if r["index"] in pressed and r["index"] != main
             and precast_ok(types[r["index"]], str(r.get("name"))) and not (at_boss and "Warcry" in types[r["index"]])]
    # (RAMP3, an OVERCOUNT fix before measuring: a grenade's damage lands after its fuse (PoB's DetonationTime), Frost
    # Bomb's when its duration ends (skill type DetonatesAfterTime: "When the Orb's duration ends, it Detonates"))
    from builder.search.objective import number

    delay = {}
    for r in rates:
        d = number(r.get("detonationTime"))
        if d <= 0 and ctx is not None and "DetonatesAfterTime" in skill_types_of(ctx, str(r.get("name"))):
            d = number(r.get("duration"))
        if d > 0:
            delay[r["index"]] = d
    # (RAMP7) the shared gap budget: the buffs' casts (the Sigil's inside family 2's own plays where it is staged) and
    # the ready fuse presses (Q2 of 1 Dec 17:08: a grenade or Orb thrown where the boss appears, so its first one goes
    # off at t = 0, or as much sooner as the gap holds)
    staged = bool((getattr(build, "gap_plays", None) or {}).get("sigil"))
    entries = {str(e.get("name")): number(e.get("dps")) * models_mod.entry_count(e.get("count"))
               for e in (getattr(build, "stats", None) or {}).get("SkillDPS") or [] if isinstance(e, dict)}
    total, s_main = sum(entries.values()), gap_main_share(build)
    plays, fused = [], []
    for r in ready:
        if str(r.get("name")) in PRECAST_PLACED and staged:
            continue
        cooldown = number(r.get("cooldown")) + models_mod.buff_wait(r)  # (MECHR52: models.BUFF_WAIT)
        plays.append(GapPlay(f"press:{r.get('name')}", "cry" if "Warcry" in types[r["index"]] else "press",
                             models_mod.press_action(r), s_main * (min(1.0, seconds / cooldown) if cooldown > 0
                                                                   else 1.0)))
    for r in rates:
        cooldown, action = number(r.get("cooldown")), models_mod.press_action(r)
        if (r["index"] not in pressed or r["index"] == main or r["index"] not in delay or r.get("triggered")
                or cooldown <= 0 or action <= 0 or r in ready or "Channel" in types[r["index"]]):
            continue
        worth = entries.get(str(r.get("name")), 0.0) / total * (action + delay[r["index"]]) / action if total > 0 else 0.0
        plays.append(GapPlay(f"fuse:{r.get('name')}", "fuse", action, s_main + worth, after=delay[r["index"]],
                             early=False))
        fused.append((r, action))
    gap_plays(build, "presses", plays)
    plan = gap_plan(build, gap)
    precast = {r["index"] for r in ready
               if plan.whole("sigil:1" if staged and str(r.get("name")) in PRECAST_PLACED else f"press:{r.get('name')}")}
    lead = {r["index"]: action + plan.after.get(f"fuse:{r.get('name')}", 0.0) for r, action in fused
            if plan.whole(f"fuse:{r.get('name')}")}
    # (RAMP4, ruling 3) every row with a cooldown gets a first use on the same rule (press_fight_factor refines a pressed
    # one with its press use time): 0 where it needs no target and the gap holds its cast (cast during the arrival gap),
    # else its cast time (castRate; castTime), then one each cooldown: the 'used Recently' readers' timeline
    first = {}
    for r in rates:
        cooldown = number(r.get("cooldown")) + models_mod.buff_wait(r)  # (MECHR52: models.BUFF_WAIT, the use cycle)
        if cooldown <= 0 or not r.get("name") or r.get("triggered"):
            continue
        cast = 1.0 / number(r.get("castRate")) if number(r.get("castRate")) > 0 else number(r.get("castTime"))
        pre = gap >= cast and (r["index"] in precast or r["index"] not in pressed
                               and ctx is not None and precast_ok(types[r["index"]], str(r.get("name"))))
        first[str(r["name"])] = (0.0 if pre else max(cast, 0.0), cooldown)
    return {"seconds": seconds, "precast": precast, "gap": gap, "gap_how": gap_how, "how": how, "delay": delay,
            "first": first, "lead": lead}


def press_fight_factor(rate: dict, real: float, action: float, fight: dict) -> tuple[float, float, str]:
    """(x on its uses, x on its time per use, words) for one pressed row at `real` uses a second (family 10's note):
    its time in the fight is uses x use time x both."""
    from builder.search import models as models_mod  # noqa: PLC0415  (MECHR52: models.buff_wait)
    from builder.search.objective import number

    seconds = float(fight.get("seconds") or 0.0)
    if seconds <= 0 or real <= 0:
        return 1.0, 1.0, ""
    record_first_use(rate, real, action, fight)  # (RAMP4: the 'used Recently' readers read the same timeline)
    if rate.get("index") in (fight.get("precast") or ()) and float(fight.get("gap") or 0.0) >= action:
        period = 1.0 / real
        k = max(0.0, seconds - period) / seconds
        if k >= 1.0 - 1e-9:
            return 1.0, 1.0, ""
        fight["moved"] = True  # (read by rate_presses: build.press_fight_moved, for the play guide's steady row)
        return 1.0, k, (f"; in the real fight ({seconds:.2f} s) its first use is cast during the boss's arrival gap (it "
                        f"needs no target; {fight.get('gap_how', '')}), so its presses in the fight start one period "
                        f"({period:.2f} s) in: its time x{k:.3f} (the steady charge, as if pressed in the fight, a row)")
    cooldown, repeats = number(rate.get("cooldown")), number(rate.get("repeats")) or 1.0
    cooldown += models_mod.buff_wait(rate) if cooldown > 0 else 0.0  # (MECHR52: models.BUFF_WAIT, the use cycle)
    if cooldown > 0 and action > 0 and real >= repeats / cooldown * (1 - 1e-6) and real * action < 1.0:
        fuse = float((fight.get("delay") or {}).get(rate.get("index"), 0.0))
        land = action + fuse
        stored = max(number(rate.get("storedUses")), 1.0)  # (RAMP5, R77-2: the opening stock, one use apart)
        # (RAMP7) a fuse press thrown in the arrival gap: its timeline starts `lead` s before the fight (the shared gap
        # budget), its first cast outside the fight's time
        lead = min(float((fight.get("lead") or {}).get(rate.get("index"), 0.0)), land) if fuse > 0 else 0.0
        span = seconds + lead
        n = ready_uses(land, real, span, stored=stored, use_time=action)  # (uses landed by the kill, whole: its damage)
        part = ready_uses(land, real, span, whole=False, stored=stored, use_time=action)  # (the partial count: a row)
        casts = ready_uses(action, real, span, whole=False, stored=stored,
                           use_time=action)  # (its time: casting runs on through an unfinished cast)
        casts = max(0.0, casts - 1.0) if lead > 0 else casts
        unled = ready_uses(land, real, seconds, stored=stored, use_time=action) if lead > 0 else n
        n = max(n, 1e-9)  # (none landed: ~0 uses, and its time still counts, casts x its use time)
        k = n / (real * seconds)
        if abs(k - 1.0) < 1e-6 and abs(casts - n) < 1e-9:
            return 1.0, 1.0, ""
        fight["moved"] = True
        return k, casts / n, (f"; ready at the fight's start (saved for the boss): its first use lands {land - lead:.2f} s in"
                              + (f" (thrown {lead:.2f} s before the boss is targetable, where it appears: "
                                 f"{fight.get('gap_how', '')}; thrown once it is: {unled:.2f} uses, a row)"
                                 if lead > 0 else "")
                              + (f" (all {stored:g} stored uses ready, {action:.2f} s apart, then refilled one at a "
                                 "time: R77-2)" if stored > 1 else "")
                              + (f" (a {fuse:.2f} s fuse / detonation)" if fuse > 0 else "")
                              + f", then one each {1.0 / real:.2f} s: {n:.2f} uses land in the real fight ({seconds:.2f} "
                              f"s) where the steady rate gives {real * seconds:.2f} (x{k:.3f} on its uses; its time "
                              f"{casts:.2f} casts; counting a part of the next use: {part:.2f}, a row; spent just before the fight, the "
                              f"steady rate, a row)")
    return 1.0, 1.0, ""


def record_first_use(rate: dict, real: float, action: float, fight: dict) -> None:
    """(RAMP4, the manager's ruling 3) fight["first"][name] = (seconds into the real fight of its first use, seconds
    between its uses) for a pressed row with a cooldown: 0 for a buff cast during the arrival gap (family 10's pre-cast:
    its use is just before the fight), else its use time (ready at the start, its first use one use time in), then one
    each 1 / `real`. The 'used Recently' readers (cooldown_recent_share) read this, so no reader counts a use family 10
    hasn't made yet."""
    from builder.search.objective import number

    if number(rate.get("cooldown")) <= 0 or real <= 0 or not rate.get("name"):
        return
    pre = rate.get("index") in (fight.get("precast") or ()) and float(fight.get("gap") or 0.0) >= action
    fight.setdefault("first", {})[str(rate["name"])] = (0.0 if pre else max(action, 0.0), 1.0 / real)


def cooldown_recent_share(fight: dict | None, name: str, every: float, window: float,
                          at: list[float] | None = None) -> tuple[float, str] | None:
    """(RAMP4, the manager's ruling 3: AUDIT45 A45-40's interaction RAMP3 found) the share of the real fight in which a
    cooldown skill `name` (used every `every` s) has been used within `window` s, on family 10's timeline (its first
    use from fight["first"]: press_fight's rule for every row with a cooldown, refined by press_fight_factor for a
    pressed one; a skill no row reads: first use at 0, the upper reading, said), as a mean over the fight's time, or over the moments `at` (another skill's uses, the
    supported skill's own: covered at t when its last use at or before t is within `window`; `at[0]` is the supported
    skill's first use, and the player opens with the other cooldown skills before it (the play that feeds the line), so
    every other skill whose first use lands inside the fight counts there). None without a fight read (family 10 off,
    no fight length, or the steady row's hold: the steady share)."""
    if not fight or every <= 0 or window <= 0:
        return None
    seconds = float(fight.get("seconds") or 0.0)
    if seconds <= 0:
        return None
    known = (fight.get("first") or {}).get(name)
    first = float(known[0]) if known else 0.0  # (a skill no row reads: used at the start, the upper reading, said)
    if at is None:
        share = periodic_cover_mean(1.0 / every, window, seconds, first)
        return share, (f"first used {first:.2f} s into the real fight ({seconds:.2f} s), then each {every:.2f} s: "
                       f"within {window:g} s of a use {share:.0%} of it" + ("" if known else " (no use row read: taken "
                                                                             "as used at the start, the upper reading)"))
    if not at:
        return 0.0, "no use of the supported skill in the real fight"
    hits = 0.0
    for k, t in enumerate(at):
        if k == 0:
            hits += 1.0 if first < seconds else 0.0  # (opened with before the supported skill's first use)
        elif t >= first:
            hits += 1.0 if (t - first) % every <= window + 1e-9 else 0.0  # (its last use within the window)
    share = hits / len(at)
    return share, (f"first used {first:.2f} s into the real fight ({seconds:.2f} s), then each {every:.2f} s: within "
                   f"{window:g} s at {share:.0%} of the supported skill's {len(at)} use(s) (pressed before its first)")


# (RAMP5, RAMP4's (5) 2: the other steady 'used in the last N s' readers, an OVERCOUNT on short fights) Assumptions.
# warcries_recently (Escalation's 'different Warcries used Recently'), warcries_used_recently (Deafening Cries' 'each
# time you've Warcried Recently') and models' 'Different Non-Instant Spells / Attacks used per 8 s' (Emboldening Casts,
# Enhancing Attacks, Casting Cascade / Effervescent) held every cooldown skill at its steady share from the first second;
# in the real fight a cooldown skill is first used where family 10's timeline puts it (fight["first"]). They read it
# here, ONLY for a skill the timeline knows (a row with a cooldown in the press model's rates): a skill it doesn't know
# keeps its steady reading (said in the words). The context is read through recent_fight(build): None while the play
# guide's steady row holds the presses (fight_ramp.steady_rows' press_fight_hold), so that row reads the steady
# shares (before, a reader running before rate_presses in the same pass read the previous pass's real context there:
# Uhtred's, Emergency Reload's). A reader that moves a number sets build.recent_fight_moved (reset each pass in
# Assumptions.models), which steady_rows reads: a flag on the context itself was lost when rate_presses replaced it.
def recent_fight(build) -> dict | None:
    """Family 10's fight context for the 'used Recently' readers (build.press_fight_ctx), None under the steady row's
    hold or without one."""
    if build is None or getattr(build, "press_fight_hold", False):
        return None
    fight = getattr(build, "press_fight_ctx", None)
    return fight if isinstance(fight, dict) and float(fight.get("seconds") or 0.0) > 0 else None


def periodic_count_mean(rate: float, window: float, seconds: float, first: float = 0.0) -> float:
    """The mean over [0, seconds] of how many of a periodic source's uses (first at `first`, then `rate` a second, each
    one landing) fall within the last `window` s: each use counts for min(window, seconds - its time). Steady: window x
    rate."""
    if seconds <= 0 or rate <= 0 or window <= 0:
        return 0.0
    period = 1.0 / rate
    total, t = 0.0, max(first, 0.0)
    while t < seconds - 1e-12:
        total += min(window, seconds - t)
        t += period
    return total / seconds


def cooldown_recent_count(fight: dict | None, name: str, every: float, window: float
                          ) -> tuple[float, float, str] | None:
    """(RAMP5) (the real fight's mean count of `name`'s uses within the last `window` s, the same as a cover share
    (at most 1), words) on family 10's timeline, for a skill the timeline knows (fight["first"]); None otherwise (the
    steady reading stands)."""
    if not fight or every <= 0 or window <= 0:
        return None
    seconds = float(fight.get("seconds") or 0.0)
    known = (fight.get("first") or {}).get(name)
    if seconds <= 0 or not known:
        return None
    first = float(known[0])
    count = periodic_count_mean(1.0 / every, window, seconds, first)
    share = periodic_cover_mean(1.0 / every, window, seconds, first)
    return count, share, (f"first used {first:.2f} s into the real fight ({seconds:.2f} s), then each {every:.2f} s: "
                          f"{count:.2f} uses within {window:g} s on average, within {window:g} s of a use {share:.0%} "
                          f"of it")


def ready_uses(first: float, rate: float, seconds: float, whole: bool = True, stored: float = 1.0,
               use_time: float = 0.0) -> float:
    """Uses of a skill READY at the fight's start in `seconds`: its first at `first`, then `rate` a second. WHOLE (the
    manager's ruling, 1 Dec 07:37: a use that lands after the kill doesn't happen; family 6 counts the main skill in whole
    uses): the uses that LAND by the fight's end, 1 + floor((L - first) x rate), 0 before the first lands. `whole` False:
    the partial count (a part of the next use; the time spent casting, which runs on through an unfinished cast, and
    the row in the words). One formula for families 10 and 12.
    (RAMP5, R77-2 / the manager 1 Dec 04:04: stored uses are an OPENING STOCK) `stored` > 1: all of them ready at the
    start, used one `use_time` apart from `first`, the spent ones refilling ONE AT A TIME (each 1 / `rate` after the
    one before, from the first use: the steady rate stays 1 / cooldown), as stock_times."""
    if seconds <= 0:
        return 0.0
    first = max(first, 0.0)
    if seconds < first:
        return 0.0 if whole else seconds / first
    if stored >= 2 - 1e-9:
        times = stock_times(first, rate, seconds, int(stored + 1e-9), use_time)
        n = float(sum(1 for t in times if t <= seconds + 1e-9))
        if whole:
            return n
        later = [t for t in times if t > seconds + 1e-9]
        prev = max([t for t in times if t <= seconds + 1e-9], default=first)
        return n + ((seconds - prev) / (later[0] - prev) if later and later[0] > prev else 0.0)
    if not whole:
        return 1.0 + (seconds - first) * max(rate, 0.0)
    return 1.0 + math.floor((seconds - first) * max(rate, 0.0) + 1e-9)


def stock_times(first: float, rate: float, seconds: float, stored: int, use_time: float = 0.0) -> list[float]:
    """(RAMP5, R77-2) The moments a cooldown skill's uses land with `stored` uses ready at the fight's start: the stock
    one `use_time` apart from `first`, then each refill (one at a time, 1 / `rate` apart from the first use) as soon as
    it is back and the previous use is done; listed up to the first past `seconds`."""
    c = max(use_time, 0.0)
    period = 1.0 / rate if rate > 0 else math.inf
    out: list[float] = []
    k = 0
    while True:
        k += 1
        if k <= stored:
            t = first + (k - 1) * c
        else:
            t = max(out[-1] + c, first + (k - stored) * period)
        out.append(t)
        if t > seconds + 1e-9 or not math.isfinite(t) or k > 100000:
            return out


# ---------------------------------------------------------------------------------------------------------------------
# Family 12 (RAMP4; the manager's ruling 2, 1 Dec: an UNDERCOUNT on short fights, RAMP3's (7) 2): conditions.skill_use_rate
# gave every non-main skill on its cooldown the steady 1 / cooldown (x its repeats), so a Warcry saved for the boss read
# 1.19 uses in b13's 7.34 s fight where ~2.1 land (its cast time, its cry-driven damage, Corrupting Cry's stacks ...).
# Now, in the real fight, skill_use_rate's COOLDOWN branch (only it) counts the uses a skill READY at the start makes:
# ready_uses(first, 1 / cooldown, L) / L, its first use at its cast time (the row's castRate, else castTime) plus any
# wait its reader needs (a use that needs a state built first waits for it: Earthshatter's spikes exist only after its
# first slam, so a cry sets them off from then; a Detonator needs the main skill's first use). ONLY FOR READERS THAT
# COUNT USES (counting_uses: each use adds its own amount): a reader that turns the rate into a window or a duration
# share (min(1, 4 s x rate) 'used Recently', rate x duration uptimes, 1 - e^(-W x rate)) would OVERCOUNT with the
# fight's mean rate (b13-like: a 6.17 s cry in a 7.34 s fight is within 4 s of a use 64% of it; min(1, 4 x 2.1 / 7.34)
# reads 100%), so it keeps the steady rate (its old reading, close to the real cover: 65% there) until it reads the
# timeline itself (cooldown_recent_share, as Uhtred's). Counting now: Assumptions.warcry_presses (the main skill's
# time casting Warcries), the Earthshatter Warcry detonations (conditions.event_rates in Assumptions' DETONATED_BY
# branch, waiting the main skill's use time), Assumptions.detonator_rate (waiting the same). Its
# first use is NEVER taken as cast during the arrival gap here (a reader may count an effect on the boss: the lower
# reading; family 10 / Uhtred's timeline keeps its pre-cast buffs).
# The fight is ONE per-build context (scoring(build), set in Assumptions.apply and Conditions.evidence, where the build
# is scored; nested calls reuse it), read only on the cooldown branch: no caller passes anything. ONE PLACE per path: a
# PRESSED side skill's own damage and time are family 10's (models.press_model -> press_fight_factor, which never calls
# skill_use_rate); skill_use_rate's readers count events (cries, Rage spent, Shocks, Detonations ...). The two readers
# that could take both (checked: every function holding a skill_use_rate call and press_scales / press_fight,
# Assumptions.detonator_rate and savage_fury_sources) take one OR the other per group. Both use ready_uses.
# The steady row (fight_ramp.steady_rows' press_fight_hold) reads no context: the steady rates. POE2_FIGHT_COOLDOWN=0:
# off (the steady rates in the headline too). A triggered row keeps its steady rate (not a use the player saves).
# Caveats checked (what a build can bring that changes when a cooldown skill's uses land): the cooldown with Cooldown
# Recovery (PoB's row cooldown), its repeats, its cast time with the build's speed (castRate: a Warcry's 1 /
# WarcryCastTime; castTime), the speed ceiling (use_ceiling, applied after). GAPS (labelled): (RAMP5: stored uses are
# now the opening stock, the row's storedUses, as family 10) Second Wind's double / triple Cooldown Uses (PoB maps
# neither: StoredUses misses them, the lower reading); several
# ready skills aren't sequenced (each at its own cast time, as family 10); every other skill_use_rate reader keeps the
# steady rate (an UNDERCOUNT left where it counts uses: to be opted in reader by reader, each checked for a state it
# needs first); readers that don't call skill_use_rate (Assumptions.empowered_uses: use_ceiling; GROUP_SHARES' _press) keep theirs.
# (RAMP4: off 07:20-07:37 because ready_uses counted a PART of the next use (b13 +51%, POE2T4568); the manager's
# ruling 1 Dec 07:37: WHOLE uses landed by the kill, for families 10 and 12, the partial count a row in the words;
# ON again. POE2_FIGHT_COOLDOWN=0: off.)
COOLDOWN_ON = os.environ.get("POE2_FIGHT_COOLDOWN", "1") != "0"  # (ON again with whole uses: the manager, 1 Dec 07:37)
_USE_FIGHT: contextvars.ContextVar = contextvars.ContextVar("ramp_use_fight", default=None)
_USE_WAIT: contextvars.ContextVar = contextvars.ContextVar("ramp_use_wait", default=None)  # (None: not counting)


def use_fight(build) -> dict | None:
    """Family 12's per-build context {"seconds", "how", "moved", "build"}, or None (off, the steady row's hold, no
    fight length)."""
    if not ON or not COOLDOWN_ON or getattr(build, "press_fight_hold", False):
        return None
    try:
        seconds, how = real_fight(build)
    except Exception:  # (a test double without a request / objective: no fight read)
        return None
    if seconds <= 0:
        return None
    return {"seconds": seconds, "how": how, "moved": False, "build": id(build)}


@contextlib.contextmanager
def scoring(build) -> Iterator[dict | None]:
    """Set family 12's context for one scoring pass of `build` (reused when one is already set for it); on leaving the
    outermost, build.cooldown_fight_moved says whether a rate moved (steady_rows' recalculation)."""
    current = _USE_FIGHT.get()
    if current is not None and current.get("build") == id(build):
        yield current
        return
    ctx = use_fight(build)
    token = _USE_FIGHT.set(ctx)
    try:
        yield ctx
    finally:
        _USE_FIGHT.reset(token)
        try:
            build.cooldown_fight_moved = bool(ctx and ctx.get("moved"))
        except AttributeError:
            pass


@contextlib.contextmanager
def counting_uses(wait: float = 0.0) -> Iterator[None]:
    """A reader that COUNTS a cooldown skill's uses (each use adds its own amount: cast time, Detonations, explosions)
    reads them over the real fight inside this (family 12's note); `wait`: a use that needs a state built first waits
    for it (its first use `wait` s later)."""
    token = _USE_WAIT.set(max(float(wait or 0.0), 0.0))
    try:
        yield
    finally:
        _USE_WAIT.reset(token)


def scored(method):
    """Family 12: a scoring method of an object with `.build` (Assumptions.apply, Conditions.evidence) runs inside
    scoring(self.build)."""
    import functools

    @functools.wraps(method)
    def run(self, *args, **kwargs):
        with scoring(self.build):
            return method(self, *args, **kwargs)
    return run


def cooldown_fight_rate(row: dict, each: float, cooldown: float) -> tuple[float, str]:
    """(uses a second over the real fight, words) for a useRates row on its cooldown at `each` a second steady (family
    12's note); (each, "") without a context or for a triggered row."""
    ctx, wait = _USE_FIGHT.get(), _USE_WAIT.get()
    if ctx is None or wait is None or row.get("triggered") or each <= 0 or cooldown <= 0:
        return each, ""
    from builder.search.objective import number

    seconds = float(ctx["seconds"])
    cast_rate = number(row.get("castRate"))
    cast = 1.0 / cast_rate if cast_rate > 0 else number(row.get("castTime"))
    wait = float(wait)
    first = max(cast, 0.0) + wait
    stored = max(number(row.get("storedUses")), 1.0)  # (RAMP5, R77-2: the opening stock, one cast apart)
    n = ready_uses(first, 1.0 / cooldown, seconds, stored=stored, use_time=cast)  # (whole uses landed by the kill)
    part = ready_uses(first, 1.0 / cooldown, seconds, whole=False, stored=stored, use_time=cast)
    k = n / (seconds / cooldown)
    if abs(k - 1.0) < 1e-6:
        return each, ""
    ctx["moved"] = True
    return each * k, (f"; in the real fight ({seconds:.2f} s) ready at the start (saved for the boss): its first use "
                      f"{first:.2f} s in" + (f" (after {wait:.2f} s for what it needs first)" if wait > 0 else "")
                      + (f" (all {stored:g} stored uses ready, one cast apart, refilled one at a time: R77-2)"
                         if stored > 1 else "")
                      + f", then one each {cooldown:.2f} s: {n:.2f} uses where the steady rate gives "
                      f"{seconds / cooldown:.2f} (x{k:.3f}; counting a part of the next use: {part:.2f}, a row; steady, a row)")


# ---------------------------------------------------------------------------------------------------------------------
# Family 11 (RAMP3; AUDIT45 A45-40, the warcry side): PoB averages every Warcry's boost over its steady cycle
# (CalcOffence 1627-1645: the buff's effect x min(1, duration / cooldown); 3449-3570: each Exert / Empower share
# min(1, (Empowers / Speed) / (cooldown + cast time)); the Ancestral boosts; Infernal Cry's gain as Fire x its uptime),
# and puts all of them at 100% under its 'Boosted calc mode: Max Hit' (warcryMode MAX: Condition:WarcryMaxHit). A player
# saves the cry for the boss (the manager's ruling 1 / A45-40), so in the real fight of L s the first cry lands at its
# cast time c (or at 0 where it needs no target and is cast during the arrival gap: precast_ok, as family 10), then one
# each cycle: each part's real share u' = cycle_fight_share(first, cycle, on, L) against PoB's steady u. Each part is
# linear in its share in PoB's formulas, so the real fight's DPS = AVERAGE + w x (MAX - AVERAGE), w = sum(u' - u) /
# sum(1 - u) over the parts below 100% (exact for one part; several cries share PoB's one switch: their shares pooled,
# LOW); w can be below 0 (a fight that ends before the first cry lands: less than the steady share). Read with two PoB
# recalculations (setConfig warcryMode AVERAGE / MAX, put back after, as conditions' _trinity reads physMode) only for a
# build with a Warcry and a fight short enough to move it; in Objective.whole_scales[WARCRY_KEY]; the steady reading a
# row (also 'the cry spent just before the fight').
# Caveats checked (what a build can bring that changes a cry's real share; checked: PoB CalcOffence 1627-1645 and
# 3449-3570, ConfigOptions' warcryMode; the bridge's useRates warcry fields): read from the build: the cooldown with
# recovery (row cooldown), the cry's cast time (row castRate = 1 / WarcryCastTime with warcry speed), the buff duration
# (row duration), the Empowers (row warcryEmpowers: PoB's count from Power, its extra Empowers), the main skill's
# Speed, whether it needs a target (precast_ok on its skill types). GAPS: stored uses (PoB's own storedUses term is
# taken as 1, as its parse reads for a cry with storedUses set); a cry TRIGGERED by a meta gem (Ferocious Roar, Cast on
# ...: no ready press; skipped, steady); Echoing Cry's echoes (PoB's count kept); several cries pooled (LOW).
WARCRY_KEY = "the real fight: warcries ready at the start"
WARCRY_ON = os.environ.get("POE2_FIGHT_WARCRY", "1") != "0"
WARCRY_FIELDS = ("FullDPS", "CombinedDPS")


# (RAMP6; RESEARCH78 R78-7, AUDIT46 A46-63; the manager's ruling, 1 Dec 10:42) Whether the boss's Power counts for a
# Warcry cast during its arrival gap. KeywordPopups Warcry: "count enemy Power within their area"; Power: "Unique
# monsters always have 20 Power"; no warcry stat names targetability (checked: R78-7's Stats / KeywordPopups sweep). Per
# boss: ABSENT during the gap in the clips (the Raven, the Bodach, the King, Xesht): no entity, no Power (MEDIUM, from
# clips); VISIBLE but emerging or present (the Arbiter of Ash, the Aberration, Zarokh; Atziri rising, the Arbiter of
# Divinity after its cinematic, the player-paced Olroth / Kulemak): UNVERIFIED, the 20 Power kept with 0 as a row. The
# WORST case (and a preset with no arrival entry: the Fell Serpent's phase) takes the harsher, absent reading.
POWER_ABSENT = ("The Raven Trickster", "The Bodach", "The King in the Mists", "Xesht, We That Are One")


def walk_in_power(name: str) -> tuple[bool, str]:
    """(whether a walk-in Warcry counts the boss's Power, why) (the note above)."""
    from builder.search import bosses

    if name in POWER_ABSENT:
        return False, f"{name} is absent during its arrival gap (R78-7, MEDIUM): a walk-in Warcry counts no boss Power"
    if name == bosses.WORST or name not in ARRIVAL:
        return False, ("the worst case takes the harsher reading (R78-7: the boss absent during the gap): a walk-in "
                       "Warcry counts no boss Power")
    return True, (f"{name} is visible during its arrival gap: a walk-in Warcry counts its 20 Power (UNVERIFIED whether an "
                  "emerging boss counts, R78-7; never zeroed on an unverified claim)")


def cry_walked(build, name: str, uses: float) -> tuple[float, str]:
    """(RAMP7) (a Warcry's uses a second that cost the fight its cast, words): one use less over the real fight where
    the gap's plan gives its cast the arrival gap (warcry_fight_scale's walk-in cries, a pass behind)."""
    if not ON or not WARCRY_ON or not GAP_BUDGET or uses <= 0 or getattr(build, "press_fight_hold", False):
        return uses, ""
    store = getattr(build, "gap_plays", None)
    if not isinstance(store, dict) or not any(p.key == f"press:{name}" for p in store.get("cries") or ()):
        return uses, ""
    if not gap_plan(build, build_gap(boss_name(build))[0]).whole(f"press:{name}"):
        return uses, ""
    seconds = real_fight(build)[0]
    if seconds <= 0:
        return uses, ""
    return max(0.0, uses - 1.0 / seconds), "; its first cast made in the boss's arrival gap (no fight time)"


def warcry_parts(rows: list[dict], speed: float, seconds: float, precast: set[int],
                 no_power: bool = False) -> list[tuple[str, float, float]]:
    """[(words, PoB's steady share u, the real fight's share u')] for each Warcry part (family 11's note); `no_power`: a
    pre-cast cry counts no Power, so its Empowered uses start with the next cry."""
    from builder.search.objective import number

    out = []
    for r in rows:
        cooldown = number(r.get("cooldown"))
        if cooldown <= 0:
            continue
        cast = 1.0 / number(r["castRate"]) if number(r.get("castRate")) > 0 else 0.0
        first = 0.0 if r.get("index") in precast else cast
        name, duration, empowers = str(r.get("name")), number(r.get("duration")), number(r.get("warcryEmpowers"))
        if duration > 0:
            u = min(duration / cooldown, 1.0)
            if u < 1.0:
                out.append((f"{name}'s buff ({duration:.2f} s of each {cooldown:.2f} s)", u,
                            cycle_fight_share(first, cooldown, duration, seconds)))
        if empowers > 0 and speed > 0:
            cycle, on = cooldown + cast, empowers / speed
            u = min(on / cycle, 1.0)
            if u < 1.0:
                out.append((f"{name}'s {empowers:g} Empowered uses ({on:.2f} s of the main skill's each {cycle:.2f} s)",
                            u, cycle_fight_share(cooldown if no_power and r.get("index") in precast else first, cycle,
                                                 on, seconds)))
    return out


def warcry_weight(parts: list[tuple[str, float, float]]) -> float:
    """w for AVERAGE + w x (MAX - AVERAGE) (family 11's note); 0 with no part below 100%."""
    den = sum(1.0 - u for _, u, _ in parts)
    return sum(real - u for _, u, real in parts) / den if den > 0 else 0.0


def warcry_fight_scale(build) -> list[dict]:
    """(Assumptions.models, after rate_presses) Objective.whole_scales[WARCRY_KEY] (family 11); notes."""
    from builder.search.context import skill_types_of
    from builder.search.objective import number

    objective = getattr(build, "objective", None)
    scales = getattr(objective, "whole_scales", None)
    if scales is None:
        return []
    scales.pop(WARCRY_KEY, None)
    gap_plays(build, "cries", ())
    if not ON or not WARCRY_ON or getattr(build, "press_fight_hold", False) or not hasattr(build, "call"):
        return []
    ctx = getattr(build, "ctx", None)
    try:
        groups = [g for g in build.groups() if g.get("enabled") is not False]
    except Exception:  # (a test double)
        return []
    cries = {}
    for g in groups:
        for n in g.get("gems") or []:
            if n.get("enabled", True) and not n.get("support"):
                types = set(skill_types_of(ctx, n.get("name")))
                if "Warcry" in types and not types & {"Meta", "Triggered"}:
                    cries[g["index"]] = (n["name"], types)
    if not cries:
        return []
    seconds, how = real_fight(build)
    if seconds <= 0:
        return []
    rows = [r for r in build.call("useRates", indices=sorted(cries))["rates"] if not r.get("triggered")]
    speed = number((build.call("stats", fields=["Speed"]) or {}).get("Speed"))
    gap, gap_how = build_gap(boss_name(build))

    def cast_of(r: dict) -> float:
        return 1.0 / number(r["castRate"]) if number(r.get("castRate")) > 0 else 0.0
    walk_in = {r["index"] for r in rows if r.get("index") in cries and gap >= cast_of(r)
               and precast_ok(cries[r["index"]][1], cries[r["index"]][0])}
    # (RAMP6, R78-7 / A46-63, the manager's ruling per boss: a Warcry counts enemy Power within its area; a boss ABSENT
    # during the gap gives none, so a walk-in cry there is cast at the boss instead (its cast time from 0) and the
    # walk-in cast with the boss's 20 Power counted is a row; a VISIBLE emerging boss keeps the counted walk-in cry
    # (UNVERIFIED either way: never zeroed), the cry cast at the boss a row)
    power, power_how = walk_in_power(boss_name(build))

    def cry_plays() -> list[GapPlay]:  # (RAMP7: the shared gap budget; the walk-in cries' casts: the cast + its boost)
        boost = getattr(build, "gap_cry_boost", None) or {}
        return [GapPlay(f"press:{r.get('name')}", "cry", cast_of(r),
                        gap_main_share(build) + float(boost.get(str(r.get("name")), 0.0)))
                for r in rows if r.get("index") in walk_in]
    precast = set()
    if power:
        gap_plays(build, "cries", cry_plays())
        plan = gap_plan(build, gap)
        precast = {r["index"] for r in rows if r.get("index") in walk_in
                   and (cast_of(r) <= 0 or plan.whole(f"press:{r.get('name')}"))}
    parts = warcry_parts(rows, speed, seconds, precast)
    w = warcry_weight(parts)
    w_row = warcry_weight(warcry_parts(rows, speed, seconds, set() if power else walk_in)) if walk_in else None
    # (RAMP7; the manager's Q3 of 1 Dec 17:08) an absent boss: the cry cast in the walk-in for its buff alone (Empowers
    # count Power: none until the next cry, a cooldown later), a row
    w_buff = (warcry_weight(warcry_parts(rows, speed, seconds, walk_in, no_power=True))
              if walk_in and not power else None)
    if abs(w) < 1e-3 and all(x is None or abs(x) < 1e-3 for x in (w_row, w_buff)):
        return []
    before = (build.call("getConfig").get("input") or {}).get("warcryMode")
    try:
        avg = build.call("setConfig", vars={"warcryMode": "AVERAGE"}, fields=list(WARCRY_FIELDS))["stats"]
        top = build.call("setConfig", vars={"warcryMode": "MAX"}, fields=list(WARCRY_FIELDS))["stats"]
    finally:
        build.call("setConfig", vars={"warcryMode": before if before is not None else "AVERAGE"}, fields=[])

    def metric(st: dict) -> float:
        return number(st.get("FullDPS")) if number(st.get("FullDPS")) > 0 else number(st.get("CombinedDPS"))
    a, m = metric(avg), metric(top)
    if a <= 0 or m <= 0:
        return []
    now = m if before == "MAX" else a
    real = max(0.0, a + w * (m - a))
    factor = real / now
    row = ""
    if w_row is not None:
        alt = max(0.0, a + w_row * (m - a)) / now
        row = (f"; {power_how}: " + ("the cry cast at the boss instead (its cast time from 0, no Power counted in the "
                                     f"walk-in): x{alt:.3f}, a row" if power else
                                     f"the walk-in cry with the boss's 20 Power counted: x{alt:.3f}, a row"))
    if w_buff is not None:
        row += (f"; cast in the walk-in for its buff alone (its Empowers count Power: none until the next cry): "
                f"x{max(0.0, a + w_buff * (m - a)) / now:.3f}, a row")
    if power and walk_in:  # (RAMP7: what the walk-in cries add, for the gap's order in the passes after)
        gain = max(0.0, warcry_weight(warcry_parts(rows, speed, seconds, walk_in))
                   - warcry_weight(warcry_parts(rows, speed, seconds, set()))) * (m - a) / now * seconds
        spent = sum(cast_of(r) for r in rows if r.get("index") in walk_in)
        try:
            build.gap_cry_boost = {str(r.get("name")): gain / spent for r in rows
                                   if r.get("index") in walk_in} if spent > 0 else {}
        except AttributeError:
            pass
        gap_plays(build, "cries", cry_plays())
    if abs(factor - 1.0) < 1e-4:
        return []
    scales[WARCRY_KEY] = factor
    words = "; ".join(f"{label}: {u:.0%} steady, {real_u:.0%} in the real fight" for label, u, real_u in parts) + row
    return [{
        "label": "Warcries saved for the boss: ready at the fight's start*", "value": f"x{factor:.3f}",
        "basis": (f"PoB averages each cry over its steady cycle ({a:,.0f}) and puts every boost at 100% under Max Hit "
                  f"({m:,.0f}); in the real fight ({how}) the first cry lands at its cast time (at 0 where it needs no "
                  f"target and is cast in the arrival gap: {gap_how}), then one each cycle: {words}; pooled, "
                  f"{w:.2f} of the way from the average to the maximum"
                  + (" (several cries share PoB's one switch: pooled, LOW)" if len(parts) > 1 else "")),
        "confidence": "MEDIUM" if len(parts) == 1 else "LOW",
        "play": (f"save your Warcries for the boss and open with them (x{factor:.3f}); spent just before the fight, "
                 "or read at PoB's steady average: x1.000")}]
