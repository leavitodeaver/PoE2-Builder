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

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass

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
CHILL_SIDE_SECONDS = 8.0  # (conditions.CHILL_SECONDS: the other groups' Chills)
TINY = 1e-6  # (a 0 duration reads as "none given" in the readers: the fallback, not 0)


def ailment_window(stats: dict, ailment: str) -> float:
    """The main skill's duration of `ailment` the readers use (PoB's, else the game's default)."""
    try:
        value = float(stats.get(f"{ailment}Duration") or 0.0)
    except (TypeError, ValueError):
        value = 0.0
    return value if value > 0 else AILMENT_FALLBACK[ailment]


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
    for var, ailment in AILMENT_BOXES.items():
        if var not in uptimes or var not in found or readers.get(var) is None:
            continue
        mean, steady = ailment_fight_share(readers[var], stats, ailment, seconds)
        if steady - mean < 1e-4:
            continue
        out[var] = mean
        owner.steady_uptimes[var] = (steady, mean)
        value, basis = found[var][:2]
        found[var] = (value, f"{basis}; over the real fight ({how}): up {mean:.0%} (nothing on the boss at the first "
                             f"hit, built at the build's own rate; {steady:.0%} held steady, a row)")
        alt = getattr(owner, "alt_uptimes", None)
        if isinstance(alt, dict) and var not in alt:
            alt[var] = (steady, "held at its steady share from the fight's first second (the sustained level, not "
                                "the real fight)")
    value_readers = {c.var: c.value_fn for c in conditions_mod.CONDITIONS if c.value_fn is not None}
    for var, window in HIT_WINDOW_BOXES.items():  # (family 4)
        if var not in uptimes or var not in found or value_readers.get(var) is None or lines is None:
            continue
        mean, steady = window_fight_share(value_readers[var], lines, stats, window, seconds)
        if steady - mean < 1e-4:
            continue
        out[var] = mean
        owner.steady_uptimes[var] = (steady, mean)
        value, basis = found[var][:2]
        found[var] = (value, f"{basis}; over the real fight ({how}): up {mean:.0%} (only the hits since its start "
                             f"count in the {window:g} s window; {steady:.0%} held steady, a row)")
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
    if SIGIL_VAR in found and (sigil := sigil_fight_stages(stats, seconds)) is not None:  # (family 2)
        mean, steady, staged, words = sigil
        if steady - mean > 1e-4:
            value, basis = found[SIGIL_VAR][:2]
            found[SIGIL_VAR] = (mean, f"{basis}; {words}")
            owner.steady_values[SIGIL_VAR] = (steady, mean, staged)
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Family 2: Sigil of Power's stages (conditions.sigil_stages, MECHC29). The steady reading averages one Sigil's life:
# placed, stage k at k x step (step = max(1 s, 50% of maximum Mana / Mana spent a second)), at most 4, recast as it ends
# (its duration), x 75% of the fight standing in it (the user's Leylines reasoning). In the real fight the first Sigil is
# placed at the fight's start with no stage (START: BANK1 gives Sigil stages no carried-in value, so 0, the manager's
# ruling: "what the build carries in, else 0"); each later Sigil restarts from 0 as in the steady reading. So the
# fight's mean is the same stage curve over [0, L] instead of over a whole Sigil. Caveats checked: a Sigil placed and
# staged during the walk-in (Mana spent on spells cast at nothing, a stage at most every second, the Sigil's own
# duration) would start the fight staged: a play the walk-in allows (BANK1's start rule (a): sources that need no
# target), NOT counted in the headline until BANK1 / the manager give Sigil stages a start value: a row (PRESTAGED);
# "Minimum 1 second between gaining Stages" (sigil_stages' SIGIL_GAP) and the 4-stage cap are the reader's own; Mana
# spent by other skills isn't counted (the reader's own undercount, kept).
SIGIL_VAR = "sigilOfPowerStages"


def sigil_curve(duration: float, step: float, stages: int, t: float, start: int = 0) -> float:
    """Stages held t seconds into the fight: the first Sigil from `start` stages at 0 (a stage every `step` s, at most
    `stages`), each later one from 0 every `duration` s."""
    if duration <= 0 or step <= 0:
        return 0.0
    n, into = divmod(max(t, 0.0), duration)
    first = start if n == 0 else 0
    return float(min(stages, first + math.floor(into / step)))


def sigil_fight_stages(stats: dict, seconds: float) -> tuple[float, float, float, str] | None:
    """(the fight's mean stages x the standing share, the steady value conditions.sigil_stages gives, the pre-staged
    row's value, words), or None without a Sigil that gains stages."""
    from builder.search import conditions as conditions_mod

    got = stats.get("_sigil")
    if not got or seconds <= 0:
        return None
    steady = float(conditions_mod.sigil_stages([], stats)[0])
    duration, mana, spend = got[:3]
    duration = duration or conditions_mod.SIGIL_SECONDS
    per = conditions_mod.SIGIL_MANA_SHARE * float(mana or 0.0)
    if steady <= 0 or spend <= 0 or per <= 0:
        return None
    step = max(conditions_mod.SIGIL_GAP, per / spend)
    cap, share = conditions_mod.SIGIL_STAGES, conditions_mod.LEYLINE_UPTIME
    breaks = [n * duration + k * step for n in range(int(seconds // duration) + 1) for k in range(cap + 1)]
    mean = fight_mean(lambda t: sigil_curve(duration, step, cap, t), seconds, breaks=breaks, steps=4) * share
    staged = fight_mean(lambda t: sigil_curve(duration, step, cap, t, cap), seconds, breaks=breaks, steps=4) * share
    how = (f"over the real fight the first Sigil starts with no stage (a stage every {step:.2f} s, at most {cap}; "
           f"{duration:.1f} s each): {mean:.2f} on average x {share:.0%} standing in it (steady {steady:.2f}, a row; "
           f"placed and staged during the walk-in, {staged:.2f}: a row until the start rule gives it)")
    return min(mean, steady), steady, staged, how


# ---------------------------------------------------------------------------------------------------------------------
# The play guide's rows (THE USER's 27 Nov rule: the real fight is the headline, the sustained level a row).
def steady_rows(search, headline: float) -> list[dict]:
    """[the DPS with every ramped state held at its steady value from the first second; the Sigil placed and staged
    during the walk-in] (play_guide rows), from the boxes' weighed ratios (search.uptime_rows: the box's DPS off / on)
    and one recalculation with the value boxes at their steady values (put back after). [] with nothing ramped."""
    conditions = getattr(search, "conditions", None)
    boxes = dict(getattr(conditions, "steady_uptimes", None) or {})
    values = dict(getattr(conditions, "steady_values", None) or {})
    if headline <= 0 or not (boxes or values):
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
    if values:
        try:
            build.set_config({var: v[0] for var, v in values.items()})
            search.assumptions.apply()
            held_dps = build.objective.dps(build.stats)
            if SIGIL_VAR in values:
                build.set_config({SIGIL_VAR: values[SIGIL_VAR][2]})
                search.assumptions.apply()
                staged_dps = build.objective.dps(build.stats)
        finally:
            build.set_config({var: v[1] for var, v in values.items()})
            search.assumptions.apply()
        named += [f"{var} {v[1]:.2f} -> {v[0]:.2f}" for var, v in sorted(values.items())]
    held_dps *= scale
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
    if staged_dps is not None and abs(staged_dps - headline) >= 0.005 * headline:
        rows.append({"var": "fight:sigil_staged", "label": "Sigil of Power placed and staged during the walk-in*",
                     "kind": "player", "counted": False,
                     "play": (f"place your Sigil of Power and spend Mana in it before the boss can be hit (spells cast "
                              f"at nothing; a stage at most every second): {staged_dps:,.0f} DPS against the "
                              f"headline's {headline:,.0f} (stages from 0 at the fight's start). Not counted until a "
                              "start rule for Sigil stages is ruled (BANK1 / the manager)"),
                     "dps_with": staged_dps, "dps_without": headline,
                     "change": (staged_dps - headline) / headline, "confidence": "LOW (a walk-in play)"})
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
IMMOBILISE_BOXES = {"conditionEnemyFrozen": "Freeze", "conditionEnemyElectrocuted": "Electrocute",
                    "conditionEnemyPinned": "Pin"}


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
HIT_WINDOW_BOXES = {"conditionEnemyFireExposure": 4.0, "conditionEnemyColdExposure": 4.0,
                    "conditionEnemyLightningExposure": 4.0}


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
