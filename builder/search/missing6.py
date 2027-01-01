"""(MISSING6, 24 Dec 2026) The open rows of scratch/manager/MISSING_LIST.md that only pay when something else dies or stands
beside the target: on a boss's adds and in map packs. THE USER, 24 Dec: "some bosses spawn adds ... having more marks would
help with mapping"; "don't ignore anything". Every number is the game's own, named by its stat id and read from the newest
export (live_stats); the typed value beside it is game 27491293's (1.0.0), the same on 27643583 (1.0.1) unless said.

U85: what a skill does when an enemy dies (Contagion's spread, Blood Boil's boils)."""

from __future__ import annotations

import heapq
import itertools
import math
import os
import random
import re
from types import SimpleNamespace
from typing import Any

from builder import rules10
from builder.search import live_stats
from builder.search.traced import number_cache

# --- A pack's fight, monster by monster (what a death does to the monsters beside it) --------------------------------------
# The clear score (objective.clear_estimate) knows one damage a target and how many of the pack one use reaches. A Contagion
# that jumps from monster to monster, or a boil that bursts on a death, is neither: each death changes what the others take.
# pack_seconds plays the score's OWN pack (PACK_SIZE monsters in a circle of PACK_RADIUS, five Normal, two Magic at x2 and one
# Rare at x5 Life: MONSTER_LIFE's note) death by death over fixed layouts, and pack_credit turns the shorter fight back into
# what the score reads: more of the pack reached (as conditional chains are, build.cond_chains), then damage
# (objective.CLEAR_ADDED_NOTE). Nothing here reaches a boss's DPS.
LAYOUTS = 10  # fixed positions (seeded), averaged: the same build always reads the same
PACK_LIVES = (1.0,) * 5 + (2.0,) * 2 + (5.0,)  # (objective.MONSTER_LIFE's note; its mean is 1.75)
SPAN_CAP = 0.95  # the most of the pack a spread may count as reached (the score's curve never gets to all of it)
EVENTS = 400


def _spots(radius: float) -> list[list[tuple[float, float]]]:
    """LAYOUTS packs' positions, even over the circle."""
    out = []
    for seed in range(LAYOUTS):
        rnd = random.Random(1000 + seed)
        spots = []
        for _ in PACK_LIVES:
            r, a = radius * math.sqrt(rnd.random()), 2 * math.pi * rnd.random()
            spots.append((r * math.cos(a), r * math.sin(a)))
        out.append(spots)
    return out


@number_cache(maxsize=4)
def _layouts(radius: float) -> tuple:
    """LAYOUTS packs: each monster's neighbours as (distance, index), nearest first."""
    return tuple(tuple(tuple(sorted((math.dist(p, q), j) for j, q in enumerate(spots) if j != i)) for i, p in enumerate(spots))
                 for spots in _spots(radius))


FAN_ANGLE = 90.0  # (LOW: the game's files give Fan the Flames' cone no angle)


@number_cache(maxsize=4)
def _cones(radius: float) -> tuple:
    """_layouts with only the neighbours in a cone behind each monster, as you see it from the pack's edge."""
    you, out = (-radius, 0.0), []
    for spots, near in zip(_spots(radius), _layouts(radius)):
        rows = []
        for i, p in enumerate(spots):
            away = math.atan2(p[1] - you[1], p[0] - you[0])
            rows.append(tuple((metres, j) for metres, j in near[i] if abs(math.remainder(
                math.atan2(spots[j][1] - p[1], spots[j][0] - p[0]) - away, 2 * math.pi)) <= math.radians(FAN_ANGLE / 2)))
        out.append(tuple(rows))
    return tuple(out)


def uses_to_shock(monsters: int, chance: float) -> float:
    """Uses until RIFT_NEEDS of the `monsters` one use hits are Shocked on average, `chance` each hit; inf when never."""
    if monsters < RIFT_NEEDS or chance <= 0:
        return math.inf
    return float(next((k for k in range(1, 200) if monsters * (1 - (1 - min(chance, 1.0)) ** k) >= RIFT_NEEDS - 0.05), math.inf))


def _one_fight(near: tuple, life: float, damage: float, targets: int, uses: float, spread: tuple, boil: tuple,
               again: bool = True, rift: tuple = (), fire: tuple = (), behind: tuple | None = None) -> float:
    """Seconds one pack takes. `spread` (Contagion): (its DPS, s it lasts, radius m, more a spread, the most, s its cast
    takes, the main's own Chaos debuff's DPS and s, the main's Poison DPS and s, enemies a Poison spreads to); () without.
    `boil` (Blood Boil): (s between boils, more damage on a carrier, corrupted blood a boil as a share of the slain's Life,
    radius m, more area a boil, share of the Corrupted Blood dealt a boil); () without. `damage` 0: Contagion is the main. `again`: Contagion is cast
    anew each time no monster carries one, not only on the pack's first. `rift` (Shocking Rift, once a pack): (the main's chance
    to Shock a hit, s between pulses, each pulse's damage, radius m, the main's damage while the Shock it ate is gone, s of
    that); () without. `fire` (an Ignite that spreads): (its DPS on a monster, s it lasts, ((radius m, s a monster must stay in
    it), ...), the main's chance to Ignite with a hit, m behind a burning monster its next hit throws the Ignite, and where another
    skill of yours lights it, that skill's uses a second, the first with the main's first, and whether the throw goes all round the
    burning monster); () without. A
    monster you are hitting burns inside `damage` already, so `fire` burns the others. `behind`: _cones' row for `near`.

    `damage` runs evenly from `start`, so a monster that takes K hits dies K uses after it, though its K-th hit lands K - 1 uses
    after the first. An Ignite is timed on the same clock: hit h's begins h uses after `start`, and what it does before the monster
    dies it does until the killing hit, a whole one, has landed (`until`). (A67-611, AUDIT112: begun h - 1 uses after, it had a use too
    long to spread: up to x1.60 too fast. Against 144 packs played hit by hit, burn7.py: x1.12 too fast at worst, x0.90 too slow,
    x1.007 on average.)"""
    full = [life * x for x in PACK_LIVES]
    left, n = list(full), len(full)
    alive = set(range(n))
    times, ends, debuff, venom, venom_end = [0] * n, [0.0] * n, [0.0] * n, [0.0] * n, [0.0] * n
    boils, blood = [0] * n, [0.0] * n
    dps, lasts, reach, each, most, cast, own, own_s, poison, poison_s, copies, besides = (*(spread or ()), *(0.0,) * 12)[:12]
    gap, carrier, share, burst, wider, seep = boil or (0.0,) * 6
    chance, beat, pulses, room, calmer, calm_s = rift or (0.0, 0.0, (), 0.0, 1.0, 0.0)
    opens, calm, beats, inside = math.inf, -1.0, [], set()
    t, start, batch = 0.0, math.inf, set()
    throw = (1.0 / uses if damage <= 0 else math.inf) if dps > 0 else math.inf
    pulse, first, thrown = (gap / 2 if gap > 0 else math.inf), -1, False
    glow, burn, hops, light, fan, pace, around = (tuple(fire) or (0.0, 0.0, (), 0.0, 0.0)) + (0.0, False)[max(len(fire) - 5, 0):]
    own_pace, pace = pace > 0, pace or uses
    lit, due, strikes = [-math.inf] * n, [], []  # when each one's Ignite began; (when, from, begun, m, a throw?); (when, who)
    renew = max(1.0 / (pace * light), burn / 2) if light > 0 else math.inf
    until = [0.0] * n  # when the hit that killed each one landed

    def burns(i: int, begun: float, when: float) -> None:
        """Monster i takes, at `when`, a copy of the Ignite you began at `begun`: a copy lasts as long as the first (the lower
        reading), and no monster gets a second copy from one chain (the game's own rule)."""
        if begun <= lit[i] + 1e-9:
            return
        lit[i] = begun
        for metres, stay in hops:
            heapq.heappush(due, (when + stay, i, begun, metres, False))
        if fan > 0 and i in batch:
            heapq.heappush(due, (when + 1.0 / pace, i, begun, fan, True))

    def weak(i: int) -> tuple:  # the weakest monster; with Contagion, of those the one with the most monsters in its reach
        return (round(left[i] / life, 3), -sum(1 for metres, j in near[i] if metres <= reach and j in alive), i)

    for _ in range(EVENTS):
        if not alive:
            break
        batch &= alive
        if damage > 0 and not batch:  # the main turns to the weakest monster and what stands nearest it
            first = min(alive, key=weak)
            batch = {first, *[j for _, j in near[first] if j in alive][: targets - 1]}
            start = t + 1.0 / uses
            if pulses and not inside:
                opens = start + uses_to_shock(len(batch), chance) / uses
            if dps > 0 and (again or not thrown) and not any(times[i] for i in alive):  # Contagion on it first
                throw, start, thrown = t + cast, start + cast, True
            if light > 0:  # (the k-th of the batch burns from the first hit that leaves k of them Ignited on average)
                strikes, order = [], [first, *[j for _, j in near[first] if j in batch]]
                before = start  # (the lighting skill's first hit on this batch lands one of its uses after this)
                if own_pace:  # (its hits come on their own clock, the first with the main's first on this pack, at 2 / uses)
                    gone = max(math.ceil((start - 1.0 / uses) * pace - 1e-6), 0)
                    before = 2.0 / uses + (gone - 1) / pace
                for k, i in enumerate(order, 1):
                    hit = next((h for h in range(1, 400) if len(order) * (1 - (1 - light) ** h) >= k - 0.5), None)
                    if hit is not None:
                        heapq.heappush(strikes, (before + hit / pace, i))
                    if fan > 0 and lit[i] + burn > start:  # (it burns already: your first hit throws that Ignite on)
                        heapq.heappush(due, (before + 1.0 / pace, i, lit[i], fan, True))
        rate = []
        for i in range(n):
            if i not in alive:
                rate.append(0.0)
                continue
            r = damage * (calmer if t < calm - 1e-9 else 1.0) if i in batch and t >= start - 1e-9 else 0.0
            if own > 0 and r <= 0 and debuff[i] > t + 1e-9:
                r += own
            if venom_end[i] > t + 1e-9:
                r += venom[i]
            if times[i]:
                r += dps * (1 + min(each * (times[i] - 1), most))
            if lit[i] + burn > t + 1e-9 and not (i in batch and t >= start - 1e-9):
                r += glow
            if boils[i]:
                r = r * (1 + carrier) + (blood[i] * seep / gap if gap > 0 else 0.0)
            rate.append(r)
        step = min(throw, pulse, start if start > t + 1e-9 else math.inf, opens, calm if calm > t + 1e-9 else math.inf,
                   beats[0][0] if beats else math.inf, strikes[0][0] if strikes else math.inf,
                   due[0][0] if due else math.inf) - t
        for i in alive:
            if rate[i] > 0:
                step = min(step, blood[i] / rate[i] if blood[i] > 1e-6 else left[i] / rate[i],
                           left[i] / (2 * rate[i]) if blood[i] > 1e-6 else math.inf)
            for end in (ends[i] if times[i] else 0.0, debuff[i], venom_end[i], lit[i] + burn):
                if end > t + 1e-9:
                    step = min(step, end - t)
        if step == math.inf:
            return math.inf
        step = max(step, 0.0)
        t += step
        struck = 0.0
        while beats and beats[0][0] <= t + 1e-9:
            struck += beats.pop(0)[1]
        dead = []
        for i in sorted(alive):
            lost = rate[i] * step + (struck if i in inside else 0.0)
            if blood[i] > 1e-6:
                left[i] -= 2 * lost
                blood[i] = max(blood[i] - lost, 0.0)
            else:
                left[i] -= lost
            if left[i] <= 1e-6 * full[i]:
                dead.append(i)
        alive.difference_update(dead)
        for i in dead:
            until[i] = start + math.ceil((t - start) * uses - 1e-6) / uses if i in batch and t > start else t
        while strikes and strikes[0][0] <= t + 1e-9:
            when, i = heapq.heappop(strikes)
            if i in alive and i in batch:
                burns(i, when, when)
                heapq.heappush(strikes, (when + renew, i))
        while due and due[0][0] <= t + 1e-9:
            when, i, begun, metres, throw_on = heapq.heappop(due)
            # (the killing hit still throws the Ignite on; one that passes on by itself must do so before it)
            if (i in alive or when < until[i] + (1e-9 if throw_on else -1e-9)) and begun + burn > when:
                for gone, j in (behind or near)[i] if throw_on and not around else near[i]:
                    if gone > metres:
                        break
                    if j in alive:
                        burns(j, begun, when)
        if opens <= t + 1e-9:  # (the next hit finds three Shocked: the rift opens round the one it lands on)
            opens, calm = math.inf, t + calm_s
            inside = {first, *[j for metres, j in near[first] if metres <= room]}
            beats = [(t + beat * (k + 1), d) for k, d in enumerate(pulses)]
        for i in dead:
            for metres, j in near[i]:
                if j not in alive:
                    continue
                if times[i] and metres <= reach:
                    times[j], ends[j] = max(times[j], times[i] + 1), t + lasts
                    if own > 0 and (i in batch or debuff[i] > t - step):
                        debuff[j] = t + own_s
                if boils[i] and metres <= burst * math.sqrt(1 + wider * boils[i]):
                    blood[j] = min(blood[j] + share * boils[i] * full[i], full[j] / 2)
            if times[i] and poison > 0 and i in batch and t > start:
                held = poison * min((t - start) / poison_s, 1.0) if poison_s > 0 else poison
                for j in [j for metres, j in near[i] if j in alive and metres <= reach][: int(copies)]:
                    venom[j], venom_end[j] = max(held, venom[j] if venom_end[j] > t else 0.0), t + poison_s
        for i in alive:
            if times[i] and ends[i] <= t + 1e-9:
                if damage > 0 and i == first:
                    ends[i] = t + lasts  # (you cast it again on the one you are fighting)
                else:
                    times[i] = 0
        if throw <= t + 1e-9:
            bare = [i for i in alive if not times[i]]
            if damage > 0:
                bare, throw = [first] if first in bare else [], math.inf
            else:
                throw = t + 1.0 / uses
            if bare:
                hit = min(bare, key=weak)
                times[hit], ends[hit] = 1, t + lasts
                for j in [j for _, j in near[hit] if j in alive and not times[j]][: int(besides)]:  # (MISSING11, U179)
                    times[j], ends[j] = 1, t + lasts
        if pulse <= t + 1e-9:
            pulse = t + gap
            for i in alive:
                boils[i] += 1
    if alive:  # (too long to play to its end: what is left goes as fast as what is gone)
        done = 1 - sum(max(left[i], 0.0) for i in alive) / sum(full)
        return t / done if done > 1e-9 else math.inf
    return t


@number_cache(maxsize=64)
def burn_reach(radius: float, metres: float) -> float:
    """How many of a pack one Ignite burns in the end, the first included, when it passes to each monster within `metres` of
    a burning one: the mean over the layouts and the monster it starts on."""
    total = 0
    for near in _layouts(radius):
        for i in range(len(near)):
            seen, left = {i}, [i]
            while left:
                for gone, j in near[left.pop()]:
                    if gone <= metres and j not in seen:
                        seen.add(j)
                        left.append(j)
            total += len(seen)
    return total / (LAYOUTS * len(PACK_LIVES))


@number_cache(maxsize=512)
def _pack_seconds(life: float, radius: float, damage: float, targets: float, uses: float, spread: tuple, boil: tuple,
                  rift: tuple = (), fire: tuple = ()) -> float:
    low = int(math.floor(targets))
    part = targets - low

    def mean(with_it: tuple, again: bool) -> float:
        total = 0.0
        for near, behind in zip(_layouts(radius), _cones(radius)):
            total += (1 - part) * _one_fight(near, life, damage, max(low, 1), uses, with_it, boil, again, rift, fire, behind)
            if part > 1e-6:
                total += part * _one_fight(near, life, damage, low + 1, uses, with_it, boil, again, rift, fire, behind)
        return total / LAYOUTS

    if not spread or damage <= 0:
        return mean(spread, True)
    return min(mean(spread, True), mean(spread, False), mean((), True))  # (you cast it as often as pays: anew, once, never)


def pack_seconds(life: float, radius: float, damage: float, targets: float, uses: float, spread: tuple = (),
                 boil: tuple = (), rift: tuple = (), fire: tuple = ()) -> float:
    """Seconds a pack takes on average (see above): `life` a Normal monster's, `radius` the pack's in metres, `damage` the
    main's to each of the `targets` one use reaches, `uses` a second. Inputs held to 3 figures, so near builds share it."""
    def short(x):
        return tuple(map(short, x)) if isinstance(x, tuple) else float(f"{x:.3g}") if math.isfinite(x) else x
    return _pack_seconds(short(life), short(radius), short(max(damage, 0.0)), round(min(max(targets, 1.0), 8.0), 1),
                         short(max(uses, 1e-3)), short(spread), short(boil), short(rift), short(fire))


def pack_credit(seconds: float, damage: float, targets: float, uses: float, reach: bool, room: float = 1.0
                ) -> tuple[float, float, float]:
    """(chains to add to the main's, damage a target to add, targets then) that make the clear score's own fight,
    PACK_SIZE / targets x (MONSTER_LIFE / damage + 1 / uses), last `seconds`. `reach`: the pack is reached first (a spread),
    damage makes up the rest; `room` = projectiles x area, what one more chain is worth. (0, 0, targets) when the score's
    fight is that short already."""
    from builder.search import objective

    size, life = objective.PACK_SIZE, objective.MONSTER_LIFE
    if seconds <= 0 or damage <= 0 or uses <= 0:
        return 0.0, 0.0, targets
    now = size / targets * (life / damage + 1 / uses)
    if seconds >= now * (1 - 1e-6):
        return 0.0, 0.0, targets
    chains, got = 0.0, targets
    span = size - 1
    if reach and room > 0:
        got = min(targets * now / seconds, 1 + span * SPAN_CAP)
        if got > targets:
            need = -span * (math.log1p(-(got - 1) / span) - math.log1p(-min((targets - 1) / span, SPAN_CAP)))
            chains = max(need, 0.0) / room
        got = max(got, targets)
    left = max(seconds * got / size - 1 / uses, 0.1 / uses)  # what each batch may take to die (at least a tenth of a use)
    more = life / left - damage
    return chains, max(more, 0.0), got


# --- U85: Contagion (an UNDERCOUNT on a map, and beside a boss's adds) -------------------------------------------------------
# ContagionPlayer: "If the enemy dies while affected by Contagion, it spreads itself, Curses, and other Chaos damage over time
# Debuffs on the target to nearby enemies. Each Poison Spread this way is Spread to a fixed number of targets in range";
# contagion_spread_magnitude_+%_final 100 ("More Damage per spread"), contagion_maximum_spread_magnitude_+%_final 300,
# base_skill_effect_duration 5000, radius 1.7 m. Poisons: "to one enemy in range" each (1.0.0 line 981); from 1.0.1 on
# skill_spreads_each_poison_X_times_across_available_targets_when_spreading_poisons 3 to 5 by level (1.0.0's files lack it).
# PoB scores its damage on its one target and no spread, and models.death_spread_notes said "0 on a lone boss" on a map too.
# (checked: git grep on both stat ids and the name over builder, engine, ledger at missing-4 9a0c3404f, missing-1 to -3 and
# items-30: two rows that say "not added"; PoB act_int.lua has no statMap for them; poe2db not read.)
# Main's own Chaos debuff that spreads with it: Essence Drain and Soulrend (the enemy carries it). Profane Ritual's sits on the
# ground round a corpse, so it isn't spread (MEDIUM). What a recast on a carrier of a stronger one does isn't known: the
# stronger stays (LOW). Curses spread too: not counted (an UNDERCOUNT for a Curse that doesn't reach the pack).
# Its quality (MISSING11, U179; an UNDERCOUNT): "Contagion targets {0} additional Enemies when Cast" (skill_stat_descriptions.csd;
# GrantedEffectQualityStats 0.1 a point, so 2 at 20%, 27643583): the cast takes the nearest two beside its target.
CONTAGION, CONTAGION_SET, CONTAGION_ENTRY = "Contagion", "ContagionPlayer", "model-missing6-contagion-spread"
SPREAD_BESIDES = "contagion_number_of_additional_targets"
SPREAD_EACH, SPREAD_MOST, SPREAD_SECONDS, SPREAD_RADIUS, SPREAD_POISONS = 100.0, 300.0, 5.0, 1.7, 1.0
CARRIED = ("Essence Drain", "Soulrend")
# --- U85: Blood Boil (Ritualist's Corrupted Lifeforce; an UNDERCOUNT on a map, and beside a boss's adds) ---------------------
# BloodBoilPlayer: a boil on each non-Unique enemy in your Presence every 2 to 1.525 s (level 1 to 20). On its death each boil
# inflicts Corrupted Blood equal to 2% of its Life on the enemies within 1.5 m (20% more area a boil); each boil applied deals
# 20% a minute of the Corrupted Blood held, over 1 s. The passive itself: 15% more Damage against Enemies affected by Blood
# Boils, which the ledger (no-effect-blood-boils) reads as 0 because a boss is Unique: a map's monsters aren't. Corrupted
# Blood (KeywordPopups): doubles the Life lost until it is used up, at most half the victim's Life.
BOIL, BOIL_SET, BOIL_ENTRY = "Blood Boil", "BloodBoilPlayer", "model-missing6-blood-boil"
BOIL_EVERY, BOIL_LIFE, BOIL_RADIUS, BOIL_AREA, BOIL_SEEP = 1525.0, 2.0, 15.0, 20.0, 20.0
BOIL_LINE = re.compile(r"^(\d+(?:\.\d+)?)% more Damage against (?:Enemies|Targets) affected by Blood Boils$", re.I)


def _level(build: Any, name: str) -> int | None:
    """The gem level of the build's `name` (None: not published, so the project's level 20)."""
    for g in build.groups():
        for gem in g.get("gems") or []:
            if gem.get("name") == name and gem.get("level"):
                return int(gem["level"])
    return None


def contagion_facts(build: Any, main: Any) -> dict | None:
    """The build's Contagion: {"dps" on one target, "seconds", "radius" m, "cast" s, "main", "group", "full": whether Full DPS
    holds it, "triggered", "each", "most", "poisons"}; None without one that deals damage."""
    from builder.search.models import number

    for g in build.groups():
        names = [s.get("name") for s in g.get("skills") or []]
        if not g.get("enabled", True) or CONTAGION not in names:
            continue
        at = names.index(CONTAGION) + 1
        sets = build.call("setRates", index=g["index"], active=at)["sets"]
        best = max(sets or [{}], key=lambda s: number(s.get("TotalDot")))
        if number(best.get("TotalDot")) <= 0:
            continue
        row = next(iter(build.call("useRates", indices=[g["index"]], actives=[at])["rates"] or []), None) or {}
        level, read = _level(build, CONTAGION), live_stats.value
        speed = number(best.get("Speed"))
        return {"dps": number(best["TotalDot"]), "seconds": number(best.get("Duration")) or SPREAD_SECONDS,
                "radius": number(best.get("AreaOfEffectRadius")) / 10 or SPREAD_RADIUS,
                "cast": 1 / speed if speed > 0 else 1.0, "triggered": bool(row.get("triggered")), "row": row,
                "main": bool(main is not None and main.name == CONTAGION and main.group in (None, g["index"])),
                "group": g["index"], "full": bool(g.get("fullDPS")),
                "each": read(CONTAGION_SET, "contagion_spread_magnitude_+%_final", SPREAD_EACH) / 100,
                "most": read(CONTAGION_SET, "contagion_maximum_spread_magnitude_+%_final", SPREAD_MOST) / 100,
                "poisons": read(CONTAGION_SET, "skill_spreads_each_poison_X_times_across_available_targets_when_"
                                "spreading_poisons", SPREAD_POISONS, level),
                "besides": own_stat(build, CONTAGION, SPREAD_BESIDES)}
    return None


def boil_facts(build: Any, texts: list[str], names: set[str]) -> dict | None:
    """The build's Blood Boil: {"every" s, "more" as a share, "life", "radius" m, "area", "seep"}; None without it."""
    if BOIL not in names:
        return None
    level, read = _level(build, BOIL), live_stats.value
    more = sum(float(m.group(1)) for t in texts if (m := BOIL_LINE.match(str(t).strip())))
    return {"every": read(BOIL_SET, "blood_boil_application_interval_ms", BOIL_EVERY, level) / 1000, "more": more / 100,
            "life": read(BOIL_SET, "blood_boil_%_health_as_corrupted_blood", BOIL_LIFE) / 100,
            "radius": read(BOIL_SET, "active_skill_base_area_of_effect_radius", BOIL_RADIUS) / 10,
            "area": read(BOIL_SET, "blood_boil_explosion_area_+%_final_per_boil", BOIL_AREA) / 100,
            "seep": read(BOIL_SET, "blood_boil_phys_damage_per_minute_%_corrupted_blood", BOIL_SEEP, level) / 6000}


# --- U87: Electromagnetism's Shocking Rift (an UNDERCOUNT on a map) ---------------------------------------------------------
# SupportShockingRiftPlayer, 27491293 and 27643583 alike: "On Hitting an enemy where there are at least 3 Shocked or
# Electrocuted enemies within 4 metres that are not already in a Shocking Rift, Supported Skills Consume Shock of all enemies
# within 4 metres to Trigger the Matching Shocking Rift skill". The rift: 5 pulses 0.85 s apart, 25% faster for each Shock eaten,
# 20% more damage each pulse, the last with its own stat set (twice the base as a spell, 131% against 58% of weapon damage as an
# attack; the 20% a pulse on it too), 2 m, pulling in what stands within 2.5 m, Limit 3 (poe2db's Electromagnetism, read 24 Dec:
# the same numbers, both radii named). PoB gives it castTime 0, so no uses: 0 DPS. A pack is the three enemies; the boss with
# adds almost never is (JEWEL16's models.shocking_rift_trigger_bound). RIFT_CALM: an enemy whose Shock was Consumed can't be
# Shocked for 1 s (R93-30).
RIFT, RIFT_SET, RIFT_ENTRY = "Shocking Rift", "TriggeredShockingRiftPlayer", "model-missing6-shocking-rift"
RIFT_NEAR, RIFT_NEEDS, RIFT_CALM = 4.0, 3, 1.0
RIFT_PULSES, RIFT_GAP, RIFT_MORE, RIFT_FASTER, RIFT_PULL = 5.0, 850.0, 20.0, 25.0, 25.0


def rift_facts(build: Any, main: Any) -> dict | None:
    """The rift the main skill opens: {"pulses": each one's damage, "gap" s, "radius" m it pulls in}; None when Electromagnetism doesn't
    support the main skill (a side skill's rift isn't counted: an undercount) or its hit isn't read."""
    from builder.search import models
    from builder.search.models import number

    group = next((g for g in build.groups() if main is not None and g.get("index") == main.group and g.get("enabled", True)), {})
    skills = group.get("skills") or []
    if not any(s.get("name") == RIFT for s in skills):
        return None
    at = models.split_variant(skills, RIFT, bool(main.attack))
    sets = build.call("setRates", index=main.group, active=at)["sets"] or []
    hits = sorted(h for s in sets if (h := number(s.get("AverageDamage"))) > 0)
    if not hits:
        return None
    read = live_stats.value
    n = int(read(RIFT_SET, "shocking_rift_number_of_pulses", RIFT_PULSES))
    more = read(RIFT_SET, "shocking_rift_damage_+%_final_per_pulse_performed", RIFT_MORE) / 100
    quick = 1 + RIFT_NEEDS * read(RIFT_SET, "shocking_rift_speed_+%_per_shock_consumed", RIFT_FASTER) / 100
    pulses = [(hits[-1] if k == n - 1 else hits[0]) * (1 + more * k) for k in range(n)]
    metres = max((number(s.get("AreaOfEffectRadiusSecondary")) for s in sets), default=0.0)
    return {"pulses": pulses, "gap": read(RIFT_SET, "shocking_rift_pulse_interval_ms", RIFT_GAP) / 1000 / quick,
            "radius": (metres or read(RIFT_SET, "active_skill_base_secondary_area_of_effect_radius", RIFT_PULL)) / 10}


# --- U132: Ignites that spread (THE USER, 24 Dec: does Wildfire pay on their build?) ----------------------------------------
# KeywordPopups AilmentSpread (27643583): "Spreading an ailment inflicts a new, matching ailment on another target, from the same
# source. The new ailment can potentially spread further, but never back to the same target twice." No Flammability roll on a copy
# (0.4.0 notes line 767); every 0.5 s since 1.0.0 (line 557). Who carries it (checked 24 Dec: every stat id with prolif or spread
# in 27643583's Stats, through Mods, PassiveSkills and GrantedEffectStatSets, and their texts in the csd files; poe2db's Ignite,
# Wildfire, Fan The Flames II, Phantasmal Arrow and Hex Bloom pages, 24 Dec: the same numbers, and two more, below):
#   Wildfire (support_ignite_proliferation_radius 15): the supported skill's Ignites, 1.5 m;
#   "Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds": Cracklecreep, Loreweave, The
#     Searing Touch, From the Ashes, a trap tool's implicit (its own Ignites); The Flame of Hope, a bow: "inflicted with this
#     Weapon", 2 m;
#   Phantasmal Arrow's explosion (active_skill_ignite_proliferation_radius 18), 1.8 m;
#   Fan the Flames II (triggered_fan_the_flames_spread_ignite_to_hit_enemies): your next hit on a burning enemy throws its Ignite on
#     what stands within 3.5 m "in a cone behind the target" (ActiveSkills), at once; FAN_ANGLE of it (LOW).
# Not read here: Solerai's Spite (its orb carries the Ignite it Consumed, 3 m; MISSING8). A side
# skill's Ignites (side_burns, U135) light the monsters the main skill is hitting, at the side skill's own pace; the best of them
# and the main's own counts (one Ignite burns at a time). Hex Bloom moves Curses, not Ignites. On a map request the item lines were read before by PARSE17's models.ignite_spread_model, with
# every monster of the pack taken as within the radius (an OVERCOUNT: at the clear score's own spacing 1.5 m reaches 1.9 of 8);
# Wildfire, Phantasmal Arrow and Fan the Flames II counted 0 (an UNDERCOUNT), and a Balanced search read none of them.
# How long a copy lasts is said neither in the game's text nor on those poe2db pages: as long as the Ignite it came from has left
# (the lower reading, LOW).
BURN_ENTRY, BURN_LABEL = "model-missing6-spreading-ignites", "Ignites spreading to the pack (mapping)*"
WILDFIRE, WILDFIRE_SET, WILDFIRE_STAY = "Wildfire", "SupportWildfirePlayer", 0.5
PHANTASMAL, PHANTASMAL_SET = "Phantasmal Arrow", "PhantasmalArrowExplosionPlayer"
FAN_TWO, FAN_SETS = "Fan The Flames II", ("TriggeredFanTheFlamesSpellPlayerTwo", "TriggeredFanTheFlamesPlayerTwo")
BURN_FIELDS = ("IgniteDPS", "IgniteDuration", "IgniteStackPotential", "IgniteChancePerHit", "HitChance", "Speed")


def own_lines(rows: list[dict], main: Any) -> list[str]:
    """The build's lines (bridge sourceLines) less those of a gem that isn't the main skill (a trap gem's own spread)."""
    return [r["text"] for r in rows if not str(r.get("source") or "").startswith("gem:")
            or (main is not None and str(r.get("source"))[4:] == main.name)]


def burn_carriers(build: Any, main: Any, lines: list[str], minion: bool = False) -> tuple[list[tuple], list[tuple], list[str]]:
    """What spreads the main skill's Ignites: ([(radius m, s a monster must stay, who)], [(radius m, who)] for a throw at the
    next hit, reasons why a line the build has doesn't count). `lines`: the build's lines, other gems' own left out."""
    from builder.search import models

    if main is None:
        return [], [], []
    read, hops, fans, why = live_stats.value, [], [], []
    texts = [str(x).strip() for x in lines or []]
    for text in texts:
        if not (m := models.IGNITE_SPREAD.match(text)):
            continue
        if minion:
            why.append(f"'{text}' means your own Ignites, and here your minions do the hitting")
        elif m.group(1).lower() != "you inflict" and not getattr(main, "attack", False):
            why.append(f"'{text}': {main.name} isn't an Attack with that weapon")
        else:
            hops.append((float(m.group(2)), float(m.group(3)), "a line of your gear, tree or gem"))
    group = next((g for g in build.groups() if g.get("index") == main.group and g.get("enabled", True)), {})
    gems = {x.get("name") for x in group.get("gems") or [] if x.get("enabled", True)}
    if WILDFIRE in gems:
        hops.append((read(WILDFIRE_SET, "support_ignite_proliferation_radius", 15.0) / 10, WILDFIRE_STAY, WILDFIRE))
    if main.name == PHANTASMAL and not minion:
        hops.append((read(PHANTASMAL_SET, "active_skill_ignite_proliferation_radius", 18.0) / 10, WILDFIRE_STAY, PHANTASMAL))
    if FAN_TWO in gems and any(s.get("name") == models.FAN_THE_FLAMES for s in group.get("skills") or []) and not minion:
        fans.append((read(FAN_SETS[bool(getattr(main, "attack", False))], "active_skill_base_area_of_effect_radius", 35.0) / 10, FAN_TWO))
    if hops and any(models.IGNITE_SPREAD_FASTER.match(x) for x in texts):
        quick = 1 + sum(float(m.group(1)) for x in texts if (m := models.IGNITE_FASTER_LINE.match(x))) / 100
        hops = [(metres, stay / quick, who) for metres, stay, who in hops]
    # (a carrier that asks as long or longer for a radius no wider than another's adds nothing)
    best = [a for k, a in enumerate(hops) if not any((b[0] >= a[0] and b[1] <= a[1]) and (b[:2] != a[:2] or j < k)
                                                     for j, b in enumerate(hops) if j != k)]
    return best, sorted(fans, reverse=True)[:1], why


def ignite_of(stats: dict, prefix: str = "") -> tuple[float, float, float]:
    """(DPS of the main's Ignite on an enemy while it burns, s it lasts, chance that one use Ignites what it hits). PoB's IgniteDPS is
    already spread over the time it isn't up (x min(1, IgniteStackPotential)), and IgniteStackPotential = hit chance x chance x
    duration x Speed."""
    from builder.search.models import number

    dps, lasts, potential, chance, hits, speed = (number(stats.get(prefix + f)) for f in BURN_FIELDS)
    if dps <= 0 or lasts <= 0:
        return 0.0, 0.0, 0.0
    if potential > 0 and speed > 0:
        light = potential / (lasts * speed)
    else:
        light, potential = chance / 100 * (hits / 100 if hits > 0 else 1.0), potential or 1.0
    return dps / min(potential, 1.0), lasts, min(max(light, 0.0), 1.0)


# Flamewalker (U133; Birth of Fury): its trail Ignites who stands on it (conditions' build.ground_life_ignite has the share and the
# damage), and "Ignites inflicted by this skill are able to Spread": flamewalker_ignite_proliferation_radius 20, 0.5 s. You walk from
# monster to monster, so the ones you hit are taken as standing on it (LOW). An Ignite lasts 4 s (KeywordPopups Ignite).
FLAMEWALKER, FLAMEWALKER_SET, IGNITE_LASTS = "Flamewalker", "FlamewalkerPlayer", 4.0
# Concussive Trap (U137): on "an ignited target" it fires 3 projectiles, and their explosions, one of them "on the ignited target's
# location" (1.0.1's notes), "Spread the Ignite as Ignited Ground": 1.5 m, 4 s. Counted: that one, all round the target, at the trap's
# own pace, with the strongest Ignite you light. Not counted: the 3 that fly off it (an UNDERCOUNT).
CONCUSSIVE_SET, CONCUSSIVE_GROUND, CONCUSSIVE_WHO = "ConcussiveTrapFireProjectilesPlayer", 15.0, "Concussive Trap's Ignited Ground"


def side_burns(build: Any, main: Any) -> list[tuple]:
    """(U135) Your other skills whose Ignites spread: [(`fire` for _one_fight, hops, fans, the skill)], at PoB's own Ignite of the
    skill and the uses a second the search gives it; with Flamewalker's trail (U133) and Concussive Trap's ground (U137). One lit by a
    triggered part of a group isn't read (an UNDERCOUNT)."""
    from builder.search import assumptions, models
    from builder.search.models import number

    press = getattr(getattr(build, "objective", None), "press_scales", None) or {}
    from builder.search.context import skill_types_of

    try:
        rows, groups = build.call("sourceLines")["lines"], build.groups()
    except Exception:  # (a stand-in build)
        return []
    spreads = any(models.IGNITE_SPREAD.match(str(r.get("text") or "").strip()) for r in rows)
    out = []
    trail = next((g for g in getattr(build, "ground_life_ignite", None) or () if FLAMEWALKER in str(g[0]) and g[1] > 0 and g[2] > 0), None)
    if trail is not None:
        resist = number(build.call("getConfig")["input"].get("enemyFireResist"))
        wide = live_stats.value(FLAMEWALKER_SET, "flamewalker_ignite_proliferation_radius", 20.0) / 10
        who = f"{FLAMEWALKER}'s trail"
        out.append(((models.ground_burn(trail, resist), IGNITE_LASTS, ((wide, WILDFIRE_STAY),), min(trail[1], 1.0), 0.0),
                    [(wide, WILDFIRE_STAY, who)], [], who))
    traps = [(g, k) for g in groups if g.get("enabled", True) for k, s in enumerate(g.get("skills") or [], 1)
             if s.get("name") == models.CONCUSSIVE_TRAP]
    lit = []  # (with a trap: every Ignite of yours)
    if traps and main is not None:
        lit = [(*ignite_of(build.call("stats", fields=list(BURN_FIELDS))), main.name)]
    for group in groups:
        skills, at = group.get("skills") or [], group.get("mainActiveSkill") or 1
        if not group.get("enabled", True) or (main is not None and group.get("index") == main.group) or not 0 < at <= len(skills):
            continue
        name = skills[at - 1].get("name")
        worn = {x.get("name") for x in group.get("gems") or [] if x.get("enabled", True)}
        if not name or not (traps or spreads or worn & {WILDFIRE, FAN_TWO} or name == PHANTASMAL):
            continue
        side = SimpleNamespace(name=name, group=group["index"], attack="Attack" in skill_types_of(getattr(build, "ctx", None), name))
        hops, fans, _ = burn_carriers(build, side, own_lines(rows, side))
        if not hops and not fans and not traps:
            continue
        sets = build.call("setRates", index=group["index"], active=at).get("sets") or []
        burning = max(sets, key=lambda s: number(s.get("IgniteDPS")), default={})
        glow, lasts, light = ignite_of(burning)
        if glow <= 0 or light <= 0:
            continue
        pace = assumptions._skill_hits(build, group, at, press, per_hit=False)[0]
        if pace > 0:
            lit.append((glow, lasts, light, name))
            if hops or fans:
                out.append(((glow, lasts, tuple(h[:2] for h in hops), light, fans[0][0] if fans else 0.0, pace), hops, fans, name))
    glow, lasts, light, name = max(lit, default=(0.0, 0.0, 0.0, ""))
    if traps and glow > 0 and light > 0:
        pace = max(assumptions._skill_hits(build, g, k, press, per_hit=False)[0] for g, k in traps)
        wide = live_stats.value(CONCUSSIVE_SET, "active_skill_base_area_of_effect_radius", CONCUSSIVE_GROUND) / 10
        if pace > 0:
            out.append(((glow, lasts, (), light, wide, pace, True), [], [(wide, CONCUSSIVE_WHO)], name))
    return out


def burn_beside_a_boss(build: Any, main: Any, lines: list[str], near: Any, boss_reach: float, add_life: float,
                       forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) with a boss's adds: an add that burns beside the boss passes it a copy. It counts for the time the build leaves
    the boss without an Ignite, any skill's (one burns at a time; another skill's weaker one is taken as good, the lower reading),
    and a copy ends with the first, as on a map (A67-614, AUDIT112: only the main's own Ignite was asked, and a copy lasted its
    whole time from when it came). `near`, `boss_reach` and `add_life` as in beside_a_boss."""
    from builder.search import models, objective, packs

    if not rules10.on() or packs.is_mapping_build(build) or BURN_ENTRY in forbidden or main is None:
        return [], []
    hops, fans, _ = burn_carriers(build, main, lines)
    if not hops and not fans:
        return [], []
    seen = build.call("stats", fields=list(BURN_FIELDS))
    glow, lasts, light = ignite_of(seen)
    mine = min(models.number(seen.get("IgniteStackPotential")) or 1.0, 1.0)
    up = max(mine, models.ailment_up_of(build)[0].get("Ignite", 0.0))
    dps, uses = objective.main_dps({**(getattr(build, "stats", None) or {})}), models.number(seen.get("Speed"))
    lives = add_life / dps if dps > 0 else 0.0
    ways = []  # (the share of the time an add's Ignite is on the boss, m, s it takes, adds a second, how, share of them that burn, who)
    for metres, stay, share, who in [(*h[:2], 1.0, h[2]) for h in hops] + [
            (m, 1 / max(uses, 1e-3), FAN_ANGLE / 360, name) for m, name in fans]:  # (a throw: the boss must stand in its cone)
        rate, _, how = near(metres + boss_reach)
        burning = 1 - (1 - light) ** max(uses * (lives - stay), 0.0) if light < 1 else float(lives > stay)
        ways.append((min(rate * share * burning * max(lasts - stay, 0.0), 1.0), metres, stay, rate * share, how, burning, who))
    kept, metres, stay, rate, how, burning, who = max(ways, key=lambda w: w[0])
    gain = glow * (1 - up) * kept
    mods = [models.added_input("IgniteSpreadBack", gain)] if gain > 0 else []
    if glow <= 0:
        why = f"{main.name} doesn't Ignite"
    else:
        why = (f"{rate:.3f} adds a second die within {metres + boss_reach:.1f} m of the boss ({how}); one lives {lives:.2f} s under your "
               f"damage, so {burning:.0%} of them burn for the {stay:.2f} s it takes; the boss burns {up:.0%} of the time by your own "
               f"{'skills' if up > mine else 'hits'} and a copy ({glow:,.0f} DPS, never more than your own) fills the rest")
    return mods, [{
        "label": "Ignites spreading from a boss's adds*", "value": f"{gain:,.1f} DPS", "confidence": "LOW", "entry": BURN_ENTRY,
        "basis": f"{who} spreads your Ignites to other enemies. {why}. The adds burn too: they die sooner, which this fight doesn't "
                 "score (its adds come at the boss's own pace)",
        "play": (f"Fight the adds beside the boss: +{gain:,.1f} DPS; without the spread 0." if gain > 0 else
                 "Spreading Ignites adds nothing to this boss fight. It pays in map packs.")}]


# (A support whose whole worth is what it does to the monsters beside your target: PoB's what-if reads 0 for it, so the search never gave
# it a real trial. gems.discover tries these where the build is scored on packs and can feed them.)
PACK_SUPPORTS = {WILDFIRE: "IgniteChancePerHit", FAN_TWO: "IgniteChancePerHit", "Electromagnetism": "ShockChancePerHit"}


def pack_scouts(build: Any) -> set[str]:
    """The supports of PACK_SUPPORTS worth a real trial on this build; none where only a boss is asked for."""
    from builder.search.models import number

    if not rules10.on() or not clears(build):
        return set()
    seen = build.call("stats", fields=[*dict.fromkeys(PACK_SUPPORTS.values())])
    return {name for name, chance in PACK_SUPPORTS.items() if number(seen.get(chance)) > 0}


def clears(build: Any) -> bool:
    """Whether the build is scored on map packs at all: a mapping request, or one that weighs a boss and clearing."""
    from builder.request.schema import Objective as Goal
    from builder.search import packs

    goal = getattr(getattr(build, "objective", None), "goal", None)
    return packs.is_mapping_build(build) or goal in (Goal.MAPPING, Goal.BALANCED)


def on_packs(build: Any, main: Any, texts: list[str], names: set[str], chains: float = 0.0, forbidden=frozenset(),
             lines: list[str] | None = None) -> tuple[float, list[dict]]:
    """(chains to add to build.cond_chains, notes) of Contagion's spread, Blood Boil, a Shocking Rift and spreading Ignites for the
    clear score; (0, []) when only a boss is asked for. `chains`: the conditional chains the build's other models already gave;
    `lines`: `texts` without the other gems' own lines (burn_carriers)."""
    from builder.search import objective, packs
    from builder.search.models import number

    if not rules10.on() or not clears(build):
        return 0.0, []
    plague = None if CONTAGION_ENTRY in forbidden or CONTAGION not in names else contagion_facts(build, main)
    boil = None if BOIL_ENTRY in forbidden else boil_facts(build, texts, names)
    rift = None if RIFT_ENTRY in forbidden or RIFT not in names else rift_facts(build, main)
    burning = burn_carriers(build, main, texts if lines is None else lines) if BURN_ENTRY not in forbidden else ([], [], [])
    others = side_burns(build, main) if BURN_ENTRY not in forbidden else []
    if plague is None and boil is None and rift is None and not any(burning) and not others:
        return 0.0, []
    fields = [p + f for p in ("", "Minion.") for f in (*packs.KILL_FIELDS, *objective.CLEAR_PARTS)]
    stats = {**build.call("stats", fields=[*dict.fromkeys(fields), "EffectiveMovementSpeedMod", packs.USE_SHARE, "TotalDot",
                                           "Duration", "PoisonDPS", "PoisonDuration", "ShockChancePerHit", "CurrentShock",
                                           *(p + f for p in ("", "Minion.") for f in BURN_FIELDS)]),
             "LedgerCondChains": chains}
    damage = objective.main_dps(stats)
    got = objective.clear_estimate(stats, damage)
    minion = objective.per_second(stats, "Minion.") > objective.per_second(stats)
    uses, targets = max(number(got["uses_per_second"]), 1e-3), got["targets"]
    size, radius = objective.PACK_SIZE, objective.PACK_RADIUS / 10
    life = objective.MONSTER_LIFE / (sum(PACK_LIVES) / len(PACK_LIVES))
    own_main = bool(plague and plague["main"])
    if damage <= 0:
        return 0.0, []
    timed = own_time(build, main) if own_main else 1.0  # (TRAIN193A, 24 Dec: it spread in full with 0% of your time)
    if timed < LEAST_TIME:
        return 0.0, [{"label": "Contagion: it spreads when a map monster dies*", "value": "0", "confidence": "LOW-MEDIUM",
                      "entry": CONTAGION_ENTRY, "basis": f"your other skills leave it {timed:.1%} of your time: it isn't cast, so "
                                                         "nothing spreads",
                      "play": f"Leave yourself time to cast {main.name}: with no cast on a pack nothing spreads"}]
    spread, carried, poison = (), 0.0, 0.0
    if plague:
        if not own_main and not minion and main is not None and main.name in CARRIED:
            sets = build.call("setRates", index=main.group, active=1)["sets"] if main.group else []
            dot = max([stats, *(sets or [])], key=lambda s: number(s.get("TotalDot")))
            carried, carried_s = number(dot.get("TotalDot")), number(dot.get("Duration")) or 4.0
        else:
            carried_s = 0.0
        poison = number(stats.get("PoisonDPS")) if not minion and not own_main else 0.0
        spread = (plague["dps"], plague["seconds"], plague["radius"], plague["each"], plague["most"],
                  0.0 if plague["triggered"] else plague["cast"] / timed, carried, carried_s, poison,
                  number(stats.get("PoisonDuration")) or 4.0, plague["poisons"], plague.get("besides") or 0.0)
    boiled = (boil["every"], boil["more"], boil["life"], boil["radius"], boil["area"], boil["seep"]) if boil else ()
    opened = ((min(number(stats.get("ShockChancePerHit")), 100.0) / 100, rift["gap"], tuple(rift["pulses"]), rift["radius"],
               1 / (1 + max(number(stats.get("CurrentShock")), 0.0) / 100), RIFT_CALM) if rift and not minion else ())
    hops, fans, off = burn_carriers(build, main, texts if lines is None else lines, True) if minion and any(burning) else burning
    glow, lasts, light = ignite_of(stats, "Minion." if minion else "")
    flames = ((glow, lasts, tuple(h[:2] for h in hops), light, fans[0][0] if fans else 0.0)
              if (hops or fans) and glow > 0 and light > 0 and not own_main else ())
    hit = 0.0 if own_main else damage
    score = size / targets * (objective.MONSTER_LIFE / damage + 1 / uses)  # the clear score's own fight now

    def fight(a, b, c=(), d=()) -> float:
        """The score's fight with these: its own x how much shorter the played pack gets."""
        if own_main:  # (one cast one monster: the score's area reach means nothing for it, so the played pack stands)
            return pack_seconds(life, radius, 0.0, 1.0, uses * timed, a, b, c)
        plain = pack_seconds(life, radius, hit, targets, uses)
        if not 0 < plain < math.inf:
            return score
        return score * min(pack_seconds(life, radius, hit, targets, uses, a, b, c, d) / plain, 1.0)

    burner, seconds = main.name if main is not None else "", fight(spread, boiled, opened, flames)
    if not own_main:
        for fire, side_hops, side_fans, name in others:  # (U135: the one that clears fastest; one Ignite burns at a time)
            if (got_s := fight(spread, boiled, opened, fire)) < seconds * (1 - 1e-6) or not (hops or fans):
                burner, seconds, flames, hops, fans, off = name, got_s, fire, side_hops, side_fans, []
                glow, lasts, _, light = fire[:4]
    in_score = damage + (plague["dps"] if plague and plague["full"] and not own_main and getattr(
        getattr(build, "objective", None), "full", False) else 0.0)
    area = 1 + (size - 1) * (max(number(stats.get("AreaOfEffectRadius")), 0.0) / objective.PACK_RADIUS) ** 2
    room = max(number(stats.get("ProjectileCount")), 1.0) * area
    extra, more, reached = pack_credit(seconds, in_score, targets, uses, bool(plague or flames) and not minion, room)
    notes = []
    if plague:
        bare = (pack_seconds(life, radius, 0.0, 1.0, uses * timed, (*spread[:2], 0.0, *spread[3:])) if own_main
                else fight((), boiled, opened, flames))
        with_it = fight(spread, (), opened, flames)
        bits = [f"{carried:,.0f} DPS of {main.name}'s own debuff" if carried > 0 else "",
                f"your Poisons ({poison:,.0f} DPS, to {plague['poisons']:g} monsters)" if poison > 0 else ""]
        notes.append({
            "label": "Contagion: it spreads when a map monster dies*",
            "value": f"a pack in {seconds:.2f} s, not {max(bare, seconds):.2f}", "confidence": "LOW-MEDIUM", "entry": CONTAGION_ENTRY,
            "basis": (f"PoB scores Contagion on its one target. Each death passes it to the monsters within {plague['radius']:.1f} m "
                      f"at {plague['each']:.0%} more damage a spread (up to {plague['most']:.0%}): {plague['dps']:,.0f} DPS becomes "
                      f"up to {plague['dps'] * (1 + plague['most']):,.0f} a monster"
                      + (f", with {' and '.join(b for b in bits if b)}" if any(bits) else "")
                      + f". Played death by death on the clear score's pack of {size:g}, {radius:g} m round (LOW: monsters that "
                      f"bunch up spread it further); counted as {reached:.1f} of {size:g} monsters reached (was {targets:.1f})"
                      + (f" and +{more:,.0f} damage a target" if more > 0 else "") + ". Curses it spreads aren't counted"),
            "play": (f"Put Contagion on a weak monster in the middle of the pack and kill it: a pack takes {with_it:.2f} s. "
                     f"Without the spread: {bare:.2f} s.")})
    if boil:
        without = fight(spread, (), opened, flames)
        notes.append({
            "label": "Blood Boil: map monsters carry boils and burst*",
            "value": f"a pack in {seconds:.2f} s, not {without:.2f}", "confidence": "LOW-MEDIUM", "entry": BOIL_ENTRY,
            "basis": (f"a boil on every monster in your Presence each {boil['every']:.2f} s: {boil['more']:.0%} more Damage against "
                      f"a monster with one, and on its death each boil gives those within {boil['radius']:g} m Corrupted Blood "
                      f"worth {boil['life']:.0%} of its Life. Played death by death on the clear score's pack (LOW: every monster "
                      "taken as inside your Presence). A Unique boss never gets one (the game's own text), so 0 there"),
            "play": f"Stand so the whole pack is in your Presence: a pack takes {seconds:.2f} s, {without:.2f} s without the boils"})
    if rift:
        without, needs = fight(spread, boiled, (), flames), uses_to_shock(int(math.ceil(targets)), opened[0] if opened else 0.0)
        gives = seconds < without * (1 - 1e-6)
        notes.append({
            "label": "Shocking Rift: a map pack is three Shocked enemies*",
            "value": f"a pack in {seconds:.2f} s, not {without:.2f}" if gives else "no faster", "confidence": "LOW", "entry": RIFT_ENTRY,
            "basis": ((f"{main.name} reaches {targets:.1f} monsters a use, {opened[0] if opened else 0:.0%} to Shock each: "
                       + (f"three are Shocked after {needs:.0f} use{'s' if needs != 1 else ''} and the next hit opens the rift"
                          if needs < math.inf else "never three Shocked at once by its own hits, so no rift"))
                      + f". {len(rift['pulses'])} pulses {rift['gap']:.2f} s apart ({RIFT_NEEDS:g} Shocks eaten) of "
                      f"{', '.join(f'{d:,.0f}' for d in rift['pulses'])} on what stood within {rift['radius']:.1f} m (pulled in); {main.name}'s "
                      f"own bonus from the eaten Shock is gone for {RIFT_CALM:g} s. LOW: one rift a pack, Electrocuted "
                      "monsters not counted (undercounts)"),
            "play": (f"Hit the middle of the pack with {main.name}: {seconds:.2f} s a pack, {without:.2f} s without Electromagnetism."
                     if gives else "Electromagnetism does nothing for clearing here.")})
    if hops or fans or off:
        without = fight(spread, boiled, opened)
        gives, who = seconds < without * (1 - 1e-6), " and ".join(dict.fromkeys(x[-1] for x in (*hops, *fans)))
        wide = max([h[0] for h in hops] + [f[0] for f in fans], default=0.0)
        dies = max(math.ceil(objective.MONSTER_LIFE / damage * uses), 1)  # (hits an average monster takes)
        burnt = burn_reach(radius, max((h[0] for h in hops), default=0.0))
        ways = [f"to each monster that stays within {metres:g} m of a burning one for {stay:.2g} s, and on from there: at the clear "
                f"score's spacing one Ignite burns {burn_reach(radius, metres):.1f} of {size:g} ({name})" for metres, stay, name in hops]
        ways += [f"to what stands within {metres:g} m of a burning monster your trap hits ({name})" if name == CONCUSSIVE_WHO else
                 f"to what stands within {metres:g} m behind a burning monster at your next hit on it, in a cone taken as {FAN_ANGLE:g} degrees "
                 f"wide (LOW) ({name})" for metres, name in fans]
        why = ("; ".join(dict.fromkeys(off)) if not hops and not fans else f"{burner} never Ignites" if glow <= 0 or light <= 0
               else "Contagion is what kills here, and it doesn't Ignite" if own_main else "")
        notes.append({
            "label": BURN_LABEL, "value": f"a pack in {seconds:.2f} s, not {without:.2f}" if gives else "no faster",
            "confidence": "LOW-MEDIUM", "entry": BURN_ENTRY,
            "basis": (why + ": 0") if why else (
                f"your Ignite{'' if main is None or burner == main.name else f' from {burner}' + (f' ({flames[5]:.2f} uses a second)' if len(flames) > 5 else '')} burns for "
                f"{glow:,.0f} DPS and {lasts:.1f} s, {light:.0%} a hit to start one. It passes " + "; ".join(ways)
                + f". Played monster by monster on the clear score's pack of {size:g}, {radius:g} m round (LOW: monsters that bunch up "
                "around you burn together, so more of them). A copy burns as hard as the first and ends with it; the ones you hit burn "
                "already in PoB's number" + (f"; counted as {reached:.1f} of {size:g} monsters reached (was {targets:.1f})"
                                             if reached > targets + 0.05 else "")
                + ("" if gives else ". No faster: " + (
                    f"a hit starts an Ignite too seldom, and what you hit dies in {dies:.0f} hits" if (1 - light) ** dies > 0.5 else
                    f"what you hit dies before its Ignite can pass on ({damage:,.0f} DPS a monster)"))),
            "play": ((f"Ignite a monster in the middle of the pack, then turn to one that doesn't burn yet: a pack takes {seconds:.2f} s, "
                      f"{without:.2f} s without {who}." + (" Let them come together first: at arm's length they all burn."
                                                           if burnt < size / 2 and wide < 3 else "")) if gives else
                     f"{who or 'The spread'} does nothing for clearing here.")})
    if more > 0 and notes:
        notes[0][objective.CLEAR_ADDED_NOTE] = more
    return extra, notes


def beside_a_boss(build: Any, main: Any, stats: dict, names: set[str], near: Any, boss_reach: float, add_life: float,
                  forbidden=frozenset(), boss: str = "") -> tuple[list[dict], list[dict]]:
    """(mods, notes) with a boss's adds: Contagion put on an add that dies beside the boss comes back at double damage; a
    boiled add bursts on the boss. `near(metres)`: (adds killed a second within that of the boss's centre, _, how);
    `boss_reach`: the boss's own radius in metres."""
    from builder.search import models, objective, packs

    if not rules10.on() or packs.is_mapping_build(build):
        return [], []
    mods, notes = [], []
    dps = objective.main_dps({**(getattr(build, "stats", None) or {})})
    plague = contagion_facts(build, main) if CONTAGION in names and CONTAGION_ENTRY not in forbidden else None
    if plague:
        rate, _, how = near(plague["radius"] + boss_reach)
        if plague["main"]:  # (no more adds than the casts it really gets)
            rate = min(rate, own_time(build, main) / max(plague["cast"], 1e-3))
        up = min(rate * plague["seconds"], 1.0)
        gain = plague["dps"] * min(plague["each"], plague["most"]) * up
        cost = 0.0 if plague["main"] or plague["triggered"] else min(rate * plague["cast"], 1.0) * dps
        net = max(gain - cost, 0.0)
        if net > 0:
            mods.append(models.added_input("ContagionSpread", net))
        notes.append({
            "label": "Contagion: an add dying beside the boss passes it on*", "value": f"{net:,.1f} DPS", "confidence": "LOW",
            "entry": CONTAGION_ENTRY,
            "basis": (f"{rate:.3f} adds a second die within {plague['radius'] + boss_reach:.1f} m of the boss ({how}); each passes "
                      f"it a Contagion at {plague['each']:.0%} more damage for {plague['seconds']:.1f} s ({up:.0%} of the fight): "
                      f"+{gain:,.1f} DPS" + (f", less {cost:,.1f} for the casts" if cost > 0 else "")
                      + ("; not worth its casts, so not done" if gain > 0 and net <= 0 else "")
                      + ". One spread counted: adds that die one after another would stack more (an undercount)"),
            "play": ("Put Contagion on an add standing next to the boss and kill it" if net > 0 else
                     "Contagion's spread adds nothing in this fight")
                    + f": with it +{net:,.1f} DPS, without it 0."})
    boil = boil_facts(build, [], names) if BOIL_ENTRY not in forbidden else None
    if boil:
        lives = add_life / dps if dps > 0 else 0.0
        count = lives / boil["every"]
        metres = boil["radius"] * math.sqrt(1 + boil["area"] * count) + boss_reach
        rate, _, how = near(metres)
        gain = rate * count * boil["life"] * add_life
        if gain > 0:
            mods.append(models.added_input("BloodBoilBurst", gain))
        notes.append({
            "label": "Blood Boil: boiled adds bursting beside the boss*", "value": f"{gain:,.1f} DPS", "confidence": "LOW",
            "entry": BOIL_ENTRY,
            "basis": (f"the boss itself is Unique and never gets a boil (the game's text). An add of {add_life:,.0f} Life lives "
                      f"{lives:.2f} s under your damage, so carries {count:.2f} boils, each {boil['life']:.0%} of its Life as "
                      f"Corrupted Blood on what stands within {metres:.1f} m; {rate:.3f} such adds a second ({how}): each point "
                      f"doubles a point of your damage, +{gain:,.1f} DPS"),
            "play": f"Kill the adds next to the boss: +{gain:,.1f} DPS; away from it 0. The longer an add lives, the more boils"})
    rift = rift_facts(build, main) if RIFT in names and RIFT_ENTRY not in forbidden else None
    if rift:
        rate, how = models.shocking_rift_trigger_bound(boss, RIFT_NEAR, RIFT_NEEDS)
        gain = rate * sum(rift["pulses"])
        if gain > 0:
            mods.append(models.added_input("ShockingRift", gain))
        notes.append({
            "label": "Shocking Rift: three Shocked enemies with the boss*", "value": f"{gain:,.1f} DPS", "confidence": "LOW",
            "entry": RIFT_ENTRY,
            "basis": (f"it opens on a hit with {RIFT_NEEDS:g} Shocked or Electrocuted enemies within {RIFT_NEAR:g} m: {how} (every "
                      f"add taken as Shocked: the most it can be). {sum(rift['pulses']):,.0f} damage a rift. It also eats the boss's "
                      "Shock (not charged, at this rate it moves nothing)"),
            "play": (f"Shock the adds beside the boss too: +{gain:,.1f} DPS, without them 0." if gain > 0 else
                     "Electromagnetism does nothing in this fight: it needs three Shocked enemies close together.")})
    return mods, notes


# --- O8: Mortar Cannon's cooldown, and one cannon firing several grenades --------------------------------------------------
# The game: "Socketed Skills' base Cooldown times are added to Mortar Cannon's Cooldown" (SupportMortarCannonPlayer
# skill_base_cooldown_is_added_to_mortar_cannon, games 27491293 and 27643583; poe2db's Mortar_Cannon says the same; 1.0.0 line
# 925: "Now has a Cooldown equal to the Cooldown of the socketed Grenade Skill"). MetaMortarCannonPlayer: its own 1 s, one
# stored use, 12 s, Limit 1. So a cannon with a 5 s grenade can be raised each 6 s, one with Cluster and Explosive Grenade
# each 16 s, 4 s after the last one expired. PoB lists the stat and reads it nowhere (checked: git grep over vendor, engine and
# builder), so the cannon read as raised each second. The grenades keep their own cooldowns, at 200% increased recovery.
# One cannon fires one grenade at a time: PoB scores each as if the cannon had nothing else to fire.
CANNON_SET = "SupportMortarCannonPlayer"
CANNON_ADDS = "skill_base_cooldown_is_added_to_mortar_cannon"
CANNON_ENTRY = "model-missing6-mortar-cannon"


def cannon_adds(skills: list, cannon: Any) -> float:
    """The seconds the socketed skills add to the cannon's cooldown: the BASE cooldown of each skill it uses."""
    if not rules10.on() or not live_stats.flag(CANNON_SET, CANNON_ADDS, True):
        return 0.0
    held = {s.name: float(s.cooldown or 0) for s in skills if s.by_totem and s.group == cannon.group}
    return sum(held.values())


def cannon_up(cooldown: float, duration: float, gone: float = 0.0) -> float:
    """The share of the fight one cannon stands where it reaches the boss: raised each time its `cooldown` (s from one
    raising to the next, at the soonest) lets you, lasting `duration` or until it is lost (`gone` times a second: destroyed,
    or the boss out of its reach)."""
    if duration <= 0 or cooldown <= 0:
        return 1.0
    if gone <= 1e-9:
        return duration / max(duration, cooldown)
    stands = (1 - math.exp(-gone * duration)) / gone
    cycle = cooldown + max(math.exp(-gone * cooldown) - math.exp(-gone * duration), 0.0) / gone
    return min(stands / cycle, 1.0)


def cannon_time(rows: list[dict]) -> float:
    """What is left of each grenade's rate when one cannon fires them all: 1 / the share of its time they ask together."""
    asked = 0.0
    for row in rows:
        speed, pace = float(row.get("speed") or 0), float(row.get("castRate") or 0)
        asked += min(speed / pace, 1.0) if pace > 0 else 0.0
    return 1.0 / max(asked, 1.0)


# --- O9: a totem main places its totems pack by pack ----------------------------------------------------------------------
# A totem can't move (KeywordPopups Totem names a construct; RESEARCH89 R89-3, HIGH), so while you clear, each pack out of its
# reach needs it raised again: PoB's TotemPlacementTime for each totem the build counts as up. The packs stand
# objective.TRAVEL_SECONDS at the base run speed apart (7.4 m, the clear score's own walk: LOW), so a totem that reaches r m
# serves r / 7.4 packs, and at least the one it stands in. Mortar Cannon must also wait for its cooldown.
PACKS_ENTRY = "model-missing6-totems-on-packs"


def totem_packs(name: str, up: float, reach: float, place: float, cooldown: float = 0.0, forbidden=frozenset()
                ) -> tuple[float, float, list[dict]]:
    """(seconds of placing a pack, the least seconds from pack to pack, notes) of a main skill `up` totems use."""
    from builder.search import objective, usage

    if not rules10.on() or place <= 0 or PACKS_ENTRY in forbidden:
        return 0.0, 0.0, []
    apart = objective.TRAVEL_SECONDS * usage.BASE_RUN
    n, serves = max(float(up or 1), 1.0), max(reach / apart, 1.0)
    each, every = n * place / serves, n * (cooldown + place) / serves if cooldown > 0 else 0.0
    return each, every, [{
        "label": f"{name}: raised again for each pack*", "value": f"+{each:.2f} s a pack", "confidence": "LOW",
        "entry": PACKS_ENTRY,
        "basis": (f"a totem can't move: {n:g} totem(s) x {place:.2f} s to place, each reaching {reach:.1f} m, so {serves:.1f} "
                  f"packs {apart:.1f} m apart (the clear score's own walk, LOW)"
                  + (f"; its {cooldown:.1f} s cooldown lets a pack start each {every:.1f} s at the soonest" if every else "")
                  + ". In the clear score only: a boss's DPS doesn't move"),
        "play": f"While clearing, raise {name} at each pack (or between two, where it reaches both)."}]


def cannon(main: Any, skills: list, summoner: Any, row: dict, fires: dict[str, dict], up: float, leaves: float,
           destroyed: float, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a main skill its Mortar Cannon fires. `skills`: the main group's; `row`: the cannon's useRates row;
    `fires`: {grenade: its useRates row}; `up`: cannons up; `leaves` / `destroyed`: times a second one cannon loses the boss
    or its Life (`leaves` None: a map, where totem_packs counts the wait for the cooldown pack by pack)."""
    from builder.search import models

    if summoner.name != models.MORTAR_CANNON or CANNON_ENTRY in forbidden or not main.by_totem:
        return [], []
    adds = cannon_adds(skills, summoner)
    if adds <= 0:
        return [], []
    own, recovery = float(summoner.cooldown or 0), float(row.get("cooldownRecoveryMod") or 1) or 1.0
    place, lasts = float(row.get("totemPlacementTime") or 0), float(row.get("totemDuration") or 0)
    cooldown = (own + adds) / recovery
    n = max(float(up or 1), 1.0)
    # (several cannons share the one cooldown: each gets every n-th raising)
    share = 1.0 if leaves is None else cannon_up(n * (cooldown + place), lasts, leaves + destroyed)
    leaves = leaves or 0.0
    split = cannon_time(list(fires.values()))
    factor = share * split
    names = [s.name for s in skills if s.by_totem and s.group == main.group]
    mods = [models.raw_mod("CooldownRecovery", "BASE", adds, summoner.name, tag="MortarCannonCooldown")]
    if factor < 1 - 1e-9:
        mods += [models.raw_mod("DPS", "MORE", 100 * (factor - 1), name) for name in dict.fromkeys(names)]
    lost = [f"{leaves * 60:.1f} times a minute the boss walks off"] if leaves > 0 else []
    lost += [f"{destroyed * 60:.1f} times a minute the boss destroys it"] if destroyed > 0 else []
    return mods, [{
        "label": f"{summoner.name}: how often you can raise it*",
        "value": f"each {cooldown:.1f} s: up {share:.0%} of the fight",
        "confidence": "MEDIUM", "entry": CANNON_ENTRY,
        "basis": (f"the socketed grenades' base cooldowns are added to its own: ({own:g} + {adds:g}) s / {recovery:.2f} recovery "
                  f"= {cooldown:.1f} s, + {place:.2f} s to raise it; it lasts {lasts:.1f} s"
                  + (f"; {n:g} cannons share that cooldown" if n > 1 else "")
                  + (f"; lost early {' and '.join(lost)}, and gone until the cooldown is back" if lost else "")
                  + (f". One cannon fires one grenade at a time: its {len(fires)} grenades ask more time than it has, so each "
                     f"fires {split:.0%} as often (LOW: shared evenly)" if split < 1 - 1e-9 else "")),
        "play": (f"Raise it again as soon as it is ready ({cooldown:.1f} s)" if share < 1 - 1e-9 else
                 f"Raise it again as it expires (each {lasts:.1f} s)")
                + ". A grenade with a short cooldown in it brings it back sooner."}]


# --- U91: a Marked monster that dies ---------------------------------------------------------------------------------------
# Two Marks Activate on the death of what carries them: Bloodhound's Mark ("or when they are killed if they suffered enough
# Blood Loss", hunters_mark_%_of_max_threshold_to_trigger_explosion_on_death 5) sets off its Blood Explosion (2.6 m), and
# Predator's Mark summons one wolf (the second is a Unique's: skill_cross_slash_triggered_summon_+_wolves_if_unique 1). On a
# lone boss that never helps (its death ends the fight). With adds you Mark one of each wave, on a map one monster of each
# pack: the lower reading, one cast each (LOW). An enemy carries one Mark, and each kind of Mark sits on one enemy
# (number_of_marks_allowed_per_type 1), so putting the boss's own Mark on an add costs a second cast to put it back, unless
# "Mark Skills have +N to Limit"; a second KIND of Mark can stay on the adds.
BLOODHOUND, PREDATOR, SNIPER = "Bloodhound's Mark", "Predator's Mark", "Sniper's Mark"
DEATH_MARK_ENTRY = "model-missing6-marked-deaths"
EXPLOSION_SET, EXPLOSION_RADIUS = "BloodhoundsMarkExplosionPlayer", 2.6


def mark_field(build: Any, stats: dict, boss: str, boss_reach: float = 0.0, forbidden=frozenset()) -> dict:
    """missing4.mark_adds' answer (the adds' waves, or the map's packs) with what a Marked death needs: {"dps": the main
    skill's, "entries": {PoB's Full DPS entry: its DPS}, "blast": (adds killed a second where a Blood Explosion reaches the
    boss, how), "deaths": whether they count}."""
    from builder.search import bosses, missing4, objective

    out = missing4.mark_adds(build, stats)
    seen = {**(getattr(build, "stats", None) or {}), **(getattr(build, "boss_stats", None) or {})}
    radius = live_stats.value(EXPLOSION_SET, "active_skill_base_area_of_effect_radius", 10 * EXPLOSION_RADIUS) / 10
    near = (0.0, "") if out.get("map") else bosses.adds_near(boss, radius + boss_reach)
    entries: dict[str, float] = {}
    for e in seen.get("SkillDPS") or []:
        entries[e.get("name")] = entries.get(e.get("name"), 0.0) + float(e.get("dps") or 0) * objective.entry_count(e.get("count"))
    return {**out, "dps": objective.main_dps(seen), "entries": entries, "blast": (near[0], near[-1]),
            "deaths": rules10.on() and DEATH_MARK_ENTRY not in forbidden}


def marked_deaths(field: dict | None, extra: int = 0, on_boss: bool = True) -> dict | None:
    """{"rate": Marked monsters dying a second, "casts": the Mark casts a second that takes beside the boss's own, "map",
    "every": s between two, "how"}; None with nothing to Mark but the boss. `extra`: "+N to Limit"; `on_boss`: whether this
    Mark also sits on the boss."""
    if not field or not field.get("deaths"):
        return None
    if field.get("map"):
        cycle = field.get("cycle") or 0.0
        if cycle <= 0:
            return None
        return {"rate": 1 / cycle, "casts": 1 / cycle, "map": True, "every": cycle,
                "how": f"one monster of each pack Marked and killed, a pack each {cycle:.1f} s"}
    rate, parts = 0.0, []
    for gap, _wave, share, _life, what in field.get("waves") or []:
        if gap > 0 and share > 0:
            rate += share / gap
            parts.append(f"{what} each {gap:g} s")
    if rate <= 0:
        return None
    casts = rate * (1 if extra > 0 or not on_boss else 2)
    return {"rate": rate, "casts": casts, "map": False, "every": 1 / rate,
            "how": f"one add of each wave Marked and killed ({'; '.join(parts)})"}


def blood_on_deaths(field: dict | None, extra: int, on_boss: bool, bleeds: bool, more: float, cast: float) -> dict | None:
    """What Bloodhound's Mark's Blood Explosion gives where a Marked monster dies: {"acts": explosions a second that hit
    something worth it, "casts", "map", "every", "basis", "play"}; "acts" 0 where the casts cost more. `more`: the
    explosion's own multiplier, `cast`: s a cast takes, `bleeds`: whether the build causes Blood Loss at all.
    On a map the explosion hits the pack beside the Marked monster, not your target: each of those within its radius loses at most
    its own Life. That part of the pack's Life is work your main skill no longer has, so "acts" is what adds the DPS that would
    shorten the pack's fight as much (TRAIN193A, 24 Dec: one whole explosion a pack was counted as damage on the target)."""
    from builder.search import objective

    got = marked_deaths(field, extra, on_boss)
    if got is None:
        return None
    if not bleeds:
        return {**got, "acts": 0.0, "casts": 0.0, "basis": "no Blood Loss from the build, so a Marked death sets nothing off",
                "play": ""}
    if got["map"]:
        size, dps, shares, lives = field.get("size") or 0.0, field.get("dps") or 0.0, field.get("shares") or {}, field.get("lives") or {}
        whole = sum(shares[r] * lives[r] for r in shares if r in lives)
        if size <= 1 or dps <= 0 or whole <= 0:
            return None
        each = field["entries"].get("Blood Explosion", 0.0) * more
        near = (size - 1) * min(EXPLOSION_RADIUS / (objective.PACK_RADIUS / 10), 1.0) ** 2
        part = min(near / size * sum(shares[r] * min(each, lives[r]) for r in shares if r in lives) / whole, 1 - 1 / size)
        gain, cost = dps * part / (1 - part), got["casts"] * cast * dps
        if gain <= cost:
            return {**got, "acts": 0.0, "casts": 0.0, "play": "", "basis": (
                f"on a map: not worth a cast on each pack, its Blood Explosion takes {part:.1%} of a pack's Life* (LOW)")}
        # (TRAIN193A, 24 Dec, an OVERCOUNT: "acts" is a DPS, not a rate, and PoB's Ignite of the explosion took it for one: up all the
        # time.) It burns on the monsters it reached, once a pack, for no more than the part of their Life it left them
        left = sum(shares[r] * max(1 - each / lives[r], 0.0) for r in shares if r in lives and lives[r] > 0)
        burns = near / size * left * more / got["every"]
        return {**got, "acts": gain / each, "burns": burns, "basis": (
            f"on a map: {got['how']}; its Blood Explosion ({each:,.0f}) takes the {near:.1f} monsters within {EXPLOSION_RADIUS:g} m down "
            f"by at most their Life, {part:.0%} of the pack's: as much as {gain:,.0f} more DPS* (LOW); its Ignite burns the {left:.0%} of "
            f"their Life it leaves, {burns:.3f} a second on the average monster"),
                "play": (f"While clearing, put {BLOODHOUND} on a monster in the middle of the pack and kill it first: with it "
                         f"+{gain - cost:,.0f} DPS' worth of clearing, without it 0.")}
    rate = min(got["rate"], field["blast"][0])
    each = field["entries"].get("Blood Explosion", 0.0) * more
    gain, cost = rate * each, got["casts"] * rate / got["rate"] * cast * field["dps"]
    if rate <= 0 or gain <= cost:
        why = (f"no add dies close enough to the boss ({field['blast'][1]})" if rate <= 0 else
               f"an explosion's {each:,.0f} is less than its casts cost ({cost / rate:,.0f})")
        return {**got, "acts": 0.0, "casts": 0.0, "basis": f"with adds: not worth Marking one, {why}", "play": ""}
    return {**got, "acts": rate, "casts": got["casts"] * rate / got["rate"],
            "basis": f"with adds: {got['how']}, those within reach of the boss ({field['blast'][1]}): {rate:.3f} explosions a second",
            "play": f"When adds come, put {BLOODHOUND} on one next to the boss and kill it: +{gain - cost:,.0f} DPS; without it 0."}


def wolves_on_deaths(field: dict | None, extra: int, on_boss: bool, cast: float, wolf: float) -> dict | None:
    """marked_deaths for Predator's Mark: {"rate": wolves summoned a second, "casts", "map", "how"}, None where Marking the
    adds costs more than the wolves give. `wolf`: the DPS one more wolf adds (its own hits + 3% damage taken)."""
    got = marked_deaths(field, extra, on_boss)
    if got is None or got["map"]:
        return got
    # (a wolf stays until it is killed: worth at least the wait for the next one)
    if wolf * got["every"] <= got["casts"] * got["every"] * cast * field["dps"]:
        return None
    return got


def others_to_mark(build: Any) -> bool:
    """Whether the fight brings anything to Mark beside the boss: adds that die, or a map's packs."""
    from builder.search import bosses, packs

    if not rules10.on():
        return False
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    return packs.is_mapping_build(build) or bool(getattr(bosses.PRESETS.get(boss), "kills", ()))


# --- U55 + U38: the monsters Dominate raises --------------------------------------------------------------------------------
# DominatePlayer (Dominion of Blood, Blood Mage): "Curse all targets in an area after a short delay, summoning any slain
# monsters under your control for a short duration": 1.5 s delay, 3.1 m at gem level 20, 15 s (base_secondary_skill_effect_
# duration), at 50% of their damage (base_dominate_minion_damage_%_to_apply), at most 12
# (base_number_of_dominated_spectres_allowed), and the hidden active_skill_hidden_minion_damage_+%_final 25 on top
# (SummonDominatedSpectrePlayer; the fix the bridge gives Spectres and tamed beasts names those two). The same on games
# 27491293 and 27643583. PoB lists the skill with no monster in it, so it deals nothing there. One raised monster is read as a
# Normal one, a hit each packs.MONSTER_HIT_EVERY s, against the enemy's Armour, of the skill's own Minion Level: twice its gem level, 40
# at 20, as every minion gem's (poe2db's Dominate page, "Minion Level" column, read 24 Dec; PoB's data.minionLevelTable), not of the
# area's 80 or 82, which an earlier reading took (an OVERCOUNT). HOW HARD it hits is open (UNVERIFIED: poe2db shows the 50 as a bare
# stat, and the 1.0.0 and 1.0.1 patch notes don't say; the skill's name, its hidden 25% and "minion damage" in the stat lean to the
# Spectre's). The manager, 24 Dec 17:25: the LOWER reading counts until it is settled, the higher one is a row: half of the monster's
# own damage (PoB's monsterDamageTable, 90 a hit at level 40), or half of a Spectre's (monsterAllyDamageTable, 204). Not read: your Minion damage lines, Magic and Rare monsters' extra damage (both undercounts), monsters that can't be
# Dominated, their walk to the next target (LOW).
DOMINATE_SET, DOMINATED_SET = "DominatePlayer", "SummonDominatedSpectrePlayer"
DOMINATE_ENTRY = "model-missing6-dominated-monsters"
DOMINATED_MOST, DOMINATED_SECONDS, DOMINATED_SHARE, DOMINATED_HIDDEN = 12.0, 15.0, 50.0, 25.0
DOMINATE_WAIT, DOMINATE_RADIUS = 1.5, 3.1
DOMINATE_OF = {"monsterDamageTable": "its own damage", "monsterAllyDamageTable": "what a Spectre of its level deals"}


def raises_fighters(kills: tuple) -> tuple:
    """A boss's adds that fight once Dominate raises them (AUDIT112 A67-604, an OVERCOUNT): not the King in the Mists' Affliction Totems,
    immobile constructs whose one skill is a pulse (GAVoodooKingDeathEffigyPulse), no Normal monster's hits."""
    return tuple(k for k in kills if "Totem" not in k.what)


def dominated_dps(level: float, armour: float, damage: str) -> float:
    """One raised monster's DPS against `armour`: half a Normal one's of `level` in PoB's table `damage` (DOMINATE_OF), x1.25."""
    from builder.pob import data10
    from builder.search import packs

    table = packs._table(str(data10.pob_data_file("Misc.lua")), damage)
    if not table:
        return 0.0
    hit = (table[int(min(max(round(level), 1), len(table))) - 1]
           * live_stats.value(DOMINATE_SET, "base_dominate_minion_damage_%_to_apply", DOMINATED_SHARE) / 100
           * (1 + live_stats.value(DOMINATED_SET, "active_skill_hidden_minion_damage_+%_final", DOMINATED_HIDDEN) / 100))
    return hit * hit * 10 / (hit * 10 + max(armour, 0.0)) / packs.MONSTER_HIT_EVERY if hit > 0 else 0.0


def dominated(raised: float, each: float, casts: float, cast: float, dps: float) -> tuple[float, float, float]:
    """(monsters fighting for you on average, their DPS, the share of your time the casts take) for `raised` Cursed monsters
    slain a second and `casts` a second made for them alone; all 0 where the casts cost more than they give."""
    up = min(raised * live_stats.value(DOMINATE_SET, "base_secondary_skill_effect_duration", 1000 * DOMINATED_SECONDS) / 1000,
             live_stats.value(DOMINATED_SET, "base_number_of_dominated_spectres_allowed", DOMINATED_MOST))
    cost = min(casts * cast, 1.0)
    return (up, up * each, cost) if up * each > cost * dps else (0.0, 0.0, 0.0)


def dominated_for(build: Any, main: Any, stats: dict, on_boss: bool, cast: float, forbidden=frozenset()
                  ) -> tuple[list[dict], dict | None, float]:
    """(mods, note, DPS to add) of Dominate's raised monsters. `on_boss`: whether the build already keeps its Curse on the
    boss (then the adds that die beside the boss die Cursed for no more casts)."""
    from builder.preview import new_nodes
    from builder.search import bosses, models, objective, packs
    from builder.search.granted_level import granted_skill_level
    from builder.search.models import number

    if not rules10.on() or DOMINATE_ENTRY in forbidden or main is None:
        return [], None, 0.0
    gem = granted_skill_level(int(number(getattr(getattr(build, "ctx", None), "level", 0))))
    seen = {**stats, **(getattr(build, "boss_stats", None) or {})}
    dps, targets = objective.main_dps({**seen, **(getattr(build, "stats", None) or {})}), 1.0
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    metres = live_stats.value(DOMINATE_SET, "active_skill_base_area_of_effect_radius", 10 * DOMINATE_RADIUS, 20) / 10
    if packs.is_mapping_build(build):
        from builder.search import recovery

        level = number(seen.get(recovery.MAPPING_KEY))
        kills = packs.kill_stats(build)
        fight, cycle = number(kills.get("_map_fight")), number(kills.get("_map_fight")) + number(kills.get("_map_travel"))
        if fight <= 0:
            return [], None, 0.0
        # (A67-604, an OVERCOUNT: the clear score takes added DPS times the monsters the main skill's use reaches, and a raised
        # monster hits one: what they give is divided by them, and what your casts cost is counted on all of them)
        targets = max(number(kills.get("_map_targets")), 1.0)
        caught = min((metres / (objective.PACK_RADIUS / 10)) ** 2, 1.0) * max(1 - DOMINATE_WAIT / fight, 0.0)
        raised, casts = number(kills.get(bosses.KILLS_STAT)) * caught, 1 / cycle
        armour = number((packs.map_enemy_config(level, seen.get(packs.JUICE_KEY)) or {}).get("enemyArmour"))
        how = (f"one cast a pack (each {cycle:.1f} s): {caught:.0%} of the pack is in its {metres:.1f} m and still alive after "
               f"the {DOMINATE_WAIT:g} s delay")
    else:
        level = 82.0
        fighters = raises_fighters(bosses.PRESETS[boss].kills) if gem >= new_nodes.DOMINATE_REACH else ()  # (its Curse's level cap)
        raised, _, near = (bosses.adds_near(boss, metres + bosses.hit_radius({"_boss": boss})[0]) if fighters else
                           (0.0, 0.0, "none that it can Curse and that fights: a raised totem stands still and hits nothing"))
        casts = 0.0 if on_boss else sum(k.share / k.every for k in fighters if k.every > 0)
        armour = number(bosses.defence_vars(boss).get("enemyArmour"))
        how = (f"the adds that die within its {metres:.1f} m of the boss ({near})"
               + (", Cursed by the casts you make for the boss" if on_boss else ", at one cast a wave"))
    own = models.pob_minion_level(gem)
    (each, low), (high, other) = sorted((dominated_dps(own, armour, t), t) for t in DOMINATE_OF)
    up, gain, cost = dominated(raised, each, casts, cast, dps * targets)
    gain /= targets
    if raised <= 0:
        return [], {"label": "Dominate: the monsters it raises*", "value": 0, "confidence": "MEDIUM", "entry": DOMINATE_ENTRY,
                    "basis": f"none: {how} (a boss that dies ends the fight)"}, 0.0
    note = {
        "label": "Dominate: the monsters it raises*", "value": f"{gain:,.0f} DPS", "confidence": "LOW", "entry": DOMINATE_ENTRY,
        "basis": (f"{how}: {raised:.3f} Cursed monsters slain a second, each yours for {DOMINATED_SECONDS:g} s (at most "
                  f"{DOMINATED_MOST:g}): {up:.1f} on average, {each:,.0f} DPS each (a Normal monster of Minion Level {own:.0f}, twice the gem's level {gem}, at half of "
                  f"{DOMINATE_OF[low]} x1.25, against {armour:,.0f} Armour; row, not counted: {high:,.0f} each if it is half of "
                  f"{DOMINATE_OF[other]}, UNVERIFIED which)"
                  + (f"; each hits one monster, where your main skill reaches {targets:.1f}: 1/{targets:.1f} of it counts beside "
                     "yours" if targets > 1 else "")
                  + (f"; the casts take {cost:.1%} of your time" if cost > 0 else "")
                  + ("" if gain > 0 else "; the casts would cost more than they give, so not done")
                  + ". Your Minion damage isn't read (an undercount)"),
        "play": (f"Cast Dominate on {'each pack' if packs.is_mapping_build(build) else 'the boss as its adds come close'} and kill "
                 f"what it Curses: +{gain:,.0f} DPS, without it 0." if gain > 0 else "")}
    mods = [{**models.raw_mod("DPS", "MORE", -100 * cost, main.name), models.PLAYER_TIME_KEY: "Dominate casts"}] if cost > 0 else []
    return mods, note, gain


# --- U53: Idle Hands' Puppets ------------------------------------------------------------------------------------------------
# IdleHandsPlayer (the unique gloves' granted skill): "periodically creating Puppets of yourself to cast one of your Spells from
# your first valid Weapon Set. For each different Spell your Puppets cast, you gain increased Skill Speed. Puppets can only cast
# damaging, non-Channelling, non-Buff Spells you could cast that have no cooldown". It is Align Fate's machine (the same stats:
# base_cooldown_modifiable_repeat_interval_ms, spellflux_frequency_+%_final_per_socketed_valid_spell) with its own numbers: a
# Puppet each 16 s at gem level 1, 14.1 s at 20, 20% more often a Spell, no Empower; and 3% increased Skill Speed for each
# different Spell cast in the past 20 s (poe2db's Idle_Hands, read 24 Dec: 3% in both texts, 4% in its buff template row; the
# files' 3 is used; the gloves grant level 8: 15.3 s). Which Spell a Puppet picks (at random) and whose damage it uses (yours) are Align
# Fate's readings (models.align_fate_model, R49-8: LOW). It pays on a lone boss, with adds and on a map alike.
IDLE_HANDS, IDLE_SET, IDLE_ENTRY = "Idle Hands", "IdleHandsPlayer", "model-missing6-idle-hands"
IDLE_INTERVAL, IDLE_PER_SPELL, IDLE_SPEED, IDLE_WINDOW = 14100.0, 20.0, 3.0, 20.0
IDLE_SPEED_STAT = "skill_speed_+%_from_idle_hands_per_number_of_different_spells_used_in_last_x_seconds_by_clone"
IDLE_WINDOW_STAT = "gain_idle_hands_per_number_of_different_spells_used_in_last_x_seconds_by_clone"


# (OLD1, U402, AUD1's find; mostly an OVERCOUNT) WHAT A COPY'S SPELL NEEDS. Both texts end "Puppets / Visages can only cast damaging
# ... Spells you could cast": each copy cast counted as a whole hit, whatever the Spell asks for.
# - A Spell that needs a Corpse (Decompose, Detonate Dead, Volatile Dead, Bitter Dead, Profane Ritual: Skill.corpses, the game's
#   own skill types, less models.CORPSE_OPTIONAL) is cast as often as a Corpse is left: models.corpse_supply less what your own
#   casts take (corpse_model's shares: the main skill's at its Speed, a side skill's in Full DPS whole). A lone boss leaves none.
# - A Glory skill (Skyfall) can't be cast before its Glory is full: the casts its Glory pays for, less your own (you press it, or
#   it is the main skill: none left). LOW: no source says whether a copy's cast spends the Glory (UNVERIFIED), named in the note.
# - A Spell with neither the type Damage nor DamageOverTime isn't "damaging": it isn't picked, and makes nothing come sooner (an
#   UNDERCOUNT of the others). The game's own type is the reading of "damaging" (MEDIUM: that the game asks this type is in no
#   data). Of the Spells of the 27643583 gem list that pass the other tests these have neither type: Conductivity, Consecrate,
#   Despair, Detonate, Dominate, Elemental Weakness, Enfeeble, Flammability, Hypothermia, Mana Drain, Reflection, Repulsion,
#   Temporal Chains, Vulnerability, Wardbound Minions. (Repulsion's Curse triggers an explosion when YOU hit; that isn't its cast.)
# A turn that finds its Spell short is lost: whether the copy picks another Spell then is in no source (UNVERIFIED); if it does, the
# other Spells are cast more often (an UNDERCOUNT of them). POE2_COPIES_NEEDS=0: as before.
COPIES_NEEDS = os.environ.get("POE2_COPIES_NEEDS", "1") != "0"


def idle_level(level: dict) -> dict:
    """Idle Hands' level stats, its own numbers where the skill's aren't read."""
    from builder.search import models

    return {models.ALIGN_INTERVAL_STAT: live_stats.value(IDLE_SET, models.ALIGN_INTERVAL_STAT, IDLE_INTERVAL, 20),
            models.ALIGN_PER_SPELL_STAT: live_stats.value(IDLE_SET, models.ALIGN_PER_SPELL_STAT, IDLE_PER_SPELL),
            **{k: v for k, v in level.items() if models.number(v)}}


def copies_share(search: Any, build: Any, main: Any, found: list, owner: str, valid: list[str], level: dict, recovery: float,
                 stats: dict, spent: dict[str, float] | None = None) -> dict[str, tuple[float, str]]:
    """{Spell: (the share of its turns one of `owner`'s copies really casts it, why)} for the `valid` Spells that need something at
    each cast (the note above); a Spell that isn't in it: every turn. `spent` {"corpses" / a Glory skill: a second}, filled here:
    what the other owner's copies took."""
    from builder.search import models

    if not COPIES_NEEDS or not valid:
        return {}
    spent = {} if spent is None else spent
    each = models.align_fate_rate(idle_level(level) if owner == IDLE_HANDS else level, len(valid), recovery)[0] / len(valid)
    needy = {s.name: s for s in found if s.name in valid and s.corpses and s.name not in models.CORPSE_OPTIONAL}
    glory = [name for name in valid if name in models.GLORY_SKILLS or name in models.GLORY_FROM_LIFE]
    if each <= 0 or not (needy or glory):
        return {}
    groups = {g["index"]: g for g in build.groups() or []}
    pressed = {s.name for s in found if s.group is not None and (groups.get(s.group) or {}).get("fullDPS")
               and (groups.get(s.group) or {}).get("enabled", True)} - {main.name if main is not None else None}
    out = {}
    if needy:
        users = {s.name for s in found if s.corpses and not s.wrong_weapon} - set(models.CORPSE_OPTIONAL)
        unearth = any(s.name == models.UNEARTH and s.corpses for s in found)
        supply = models.corpse_supply({s.name for s in found}, stats)
        part = supply / max(len(users) + unearth, 1)  # (corpse_model's even split)
        own = part * (len(users & pressed) + unearth)
        if main is not None and main.name in users:
            own += min(part, max(models.number(stats.get("Speed")), 1 / main.cast_time if main.cast_time > 0 else 0.0))
        spare = max(supply - own - spent.get("corpses", 0.0), 0.0)
        for name, skill in sorted(needy.items()):
            uses = spare / len(needy) * models.corpse_keep_support(stats, skill)
            share = min(1.0, uses / each)
            spent["corpses"] = spent.get("corpses", 0.0) + min(spare / len(needy), each)
            out[name] = (share, f"it needs a Corpse each time: {supply:.3g} a second here ({models.add_corpses_note(stats)}), "
                                f"{min(own, supply):.3g} of them for your own casts, so {share:.0%} of its turns")
    if glory:
        pays = search.glory_caps()
        for name in glory:
            uses = models.number((pays.get(name) or (0.0,))[0])
            mine = name in pressed or (main is not None and main.name == name)
            left = 0.0 if mine else max(uses - spent.get(name, 0.0), 0.0)
            spent[name] = spent.get(name, 0.0) + min(left, each)
            out[name] = (min(1.0, left / each), f"it needs full Glory each time: {uses:.3g} casts a second"
                         + (", which your own casts use" if mine else "") + f", so {min(1.0, left / each):.0%} of its turns (whether a "
                         "copy's cast spends the Glory isn't known; if it doesn't, up to every turn)")
    return out


def copies_cast(search: Any, build: Any, main: Any, found: list, owner: str) -> tuple[list[str], dict, dict[str, float], float]:
    """(the Spells `owner`'s copies of you may cast, `owner`'s level stats, each other Spell's hit, its cooldown recovery): a
    damaging Spell that isn't triggered, Channelling, a Buff or on a cooldown. Shared by Align Fate and Idle Hands (their texts
    agree). What a Spell needs at each cast: copies_share."""
    from builder.search.context import skill_types_of
    from builder.search.models import number

    def can(s: Any) -> bool:
        kinds = set(skill_types_of(build.ctx, s.name))
        return (s.spell and not s.triggered and not s.cooldown and s.group is not None and s.name != owner
                and not kinds & {"Channel", "Buff", "Cooldown"} and bool(kinds & {"Damage", "DamageOverTime"} or not COPIES_NEEDS))
    valid = sorted({s.name for s in found if can(s)})
    level = next((x.get("levelStats") or {} for x in build.call("activeSkills", levelStats=[owner])["skills"]
                  if x["name"] == owner), {})
    hits: dict[str, float] = {}
    for spell in found:
        if spell.name in valid and spell.name != main.name and spell.name not in hits:
            spot = (search.skill_spot(spell.group, spell.name) or (None, 1))[1]
            sets = build.call("setRates", index=spell.group, active=spot)["sets"]
            got = next((x for x in sets if x.get("label") == spell.stat_set), sets[0] if sets else {})
            hits[spell.name] = number(got.get("AverageDamage"))
    return valid, level, hits, next(s for s in found if s.name == owner).cooldown_recovery or 1.0


def different_spells(spells: int, casts: float) -> float:
    """How many different Spells `casts` random picks among `spells` hold on average."""
    return min(spells * (1 - (1 - 1 / spells) ** casts), casts) if spells > 0 and casts > 0 else 0.0


def idle_hands(main: Any, valid: list[str], level: dict, speed: float, hits: dict[str, float], recovery: float = 1.0,
               forbidden=frozenset(), shares: dict[str, tuple[float, str]] | None = None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of Idle Hands' Puppets: [the main Spell's free casts, a MORE that is also uses], each other Spell's free
    casts, then the Skill Speed. `shares`: copies_share."""
    from builder.search import models
    from builder.search.models import number

    if not rules10.on() or IDLE_ENTRY in forbidden or main is None:
        return [], []
    label, n = "Idle Hands: your Puppets*", len(valid)
    if n == 0:
        return [], [{"label": label, "value": "0", "confidence": "MEDIUM", "entry": IDLE_ENTRY,
                     "basis": "Puppets cast only damaging, non-Channelling, non-Buff Spells with no cooldown; the build has none",
                     "play": "Idle Hands needs a damaging Spell with no cooldown in the build to do anything."}]
    rate, interval = models.align_fate_rate(idle_level(level), n, recovery)
    each, shares = rate / n, shares or {}
    part = {name: shares.get(name, (1.0, ""))[0] for name in valid}
    window = live_stats.value(IDLE_SET, IDLE_WINDOW_STAT, IDLE_WINDOW)
    kinds = (different_spells(n, window * rate) if not shares else
             min(sum(1 - (1 - part[name] / n) ** (window * rate) for name in valid), window * each * sum(part.values())))
    quick = kinds * live_stats.value(IDLE_SET, IDLE_SPEED_STAT, IDLE_SPEED)
    mods, parts, added = [], [], 0.0
    own = bool(main.spell and main.name in valid and speed > 0)
    mine = each * part.get(main.name, 1.0)
    if own:
        mods.append({**models.raw_mod("DPS", "MORE", 100 * mine / speed, main.name, tag=IDLE_ENTRY),
                     models.USES_RAISE: 1 + mine / speed})
        parts.append(f"{main.name}: {mine:.3f} free casts a second beside your {speed:.2f} (x{1 + mine / speed:.3f})"
                     + (f" ({shares[main.name][1]})" if main.name in shares else ""))
    for name in valid:
        if own and name == main.name:
            continue
        dps = each * part[name] * number(hits.get(name))
        parts.append((f"{name}: {each * part[name]:.3f} a second x its {number(hits.get(name)):,.0f} hit = {dps:,.0f} DPS" if dps > 0 else
                      f"{name}: 0" if part[name] <= 0 else f"{name}: its hit not read, 0")
                     + (f" ({shares[name][1]})" if name in shares else ""))
        if dps > 0:
            added += dps
            mods.append(models.added_input(f"IdleHands{re.sub(r'[^A-Za-z]', '', name)}", dps))
    mods.append(models.line("1% increased Skill Speed", quick))
    return mods, [{
        "label": label, "confidence": "LOW", "entry": IDLE_ENTRY,
        "value": ((f"x{1 + mine / speed:.3f} + " if own else "") + (f"{added:,.0f} DPS + " if added else "")
                  + f"{quick:.1f}% Skill Speed"),
        "basis": (f"a Puppet every {interval:.1f} s ({n} Spell{'s' if n != 1 else ''} it may cast: {', '.join(valid)}; Cooldown "
                  f"Recovery Rate x{recovery:.2f}), casting one of them at random at your damage (both LOW). " + "; ".join(parts)
                  + f". {kinds:.2f} different Spells in the past {window:g} s: {quick:.1f}% increased Skill Speed. PoB counts "
                  "none of it"),
        "play": ("Nothing to press: keep your damaging Spells without a cooldown socketed in your first weapon set. Each different "
                 "one the Puppets cast speeds you up.")}]


# --- U90: four skills that give something for a kill -------------------------------------------------------------------------
# All four numbers are the same on 27491293 and 27643583, and on poe2db's pages (read 24 Dec). Monster Power (KeywordPopups 84):
# a Normal 1, a Magic 2, a Rare 5.
POWER = {"Normal": 1.0, "Magic": 2.0, "Rare": 5.0}


def mean_power(stats: dict | None) -> float:
    """An average map monster's Power at the request's juice."""
    from builder.search import packs

    shares = packs.mix(stats)[0]
    return sum(shares[k] * POWER[k] for k in POWER)


# Guillotine (Apron of Emiran): "5% chance per enemy Power to gain Executioner for 20 seconds on Killing Blow". Executioner:
# 100% increased Culling Strike Threshold and 100% increased Damage with Hits against Enemies on Low Life (KeywordPopups 1071).
# The blade falls 2.5 s after the use, 2.2 m round, each 10 s; the chance isn't a Surpassing one. mecha2.executioner_mods has the
# buff held by Myris Uxor; nothing read this skill's. A boss that dies ends the fight, so there only its adds count.
GUILLOTINE, GUILLOTINE_SET, GUILLOTINE_ENTRY = "Guillotine", "GuillotineDropPlayer", "model-missing6-guillotine-executioner"
GUILLOTINE_CHANCE, GUILLOTINE_FALL, GUILLOTINE_RADIUS, EXECUTIONER_SECONDS = 5.0, 2500.0, 22.0, 20.0


def executioner_up(kills: float, power: float, chance: float) -> float:
    """The share of the time Executioner is up at `kills` Killing Blows a second on enemies of mean `power`."""
    return 1 - math.exp(-max(kills, 0.0) * min(chance * power, 1.0) * EXECUTIONER_SECONDS)


def guillotine_executioner(build: Any, main: Any, stats: dict, texts: list[str], uses: float, how: str, blow: float,
                           forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the Executioner a Guillotine's kills give; `uses` a second, `blow` its hit."""
    from builder.search import bosses, mecha2, models, objective, packs
    from builder.search.models import number

    build.kill_executioner = 0.0  # (Search.weigh_life: Low Life is weighed while this is above 0)
    if not rules10.on() or GUILLOTINE_ENTRY in forbidden or any(mecha2.EXECUTIONER_LINE.search(t) for t in texts):
        return [], []
    level = _level(build, GUILLOTINE)
    metres = live_stats.value(GUILLOTINE_SET, "active_skill_base_area_of_effect_radius", GUILLOTINE_RADIUS, level) / 10
    fall = live_stats.value(GUILLOTINE_SET, "skill_unscalable_fall_time_ms", GUILLOTINE_FALL) / 1000
    chance = live_stats.value(GUILLOTINE_SET, "gain_executioner_buff_chance_%_per_monster_power_on_killing_blow",
                              GUILLOTINE_CHANCE) / 100
    if packs.is_mapping_build(build):
        seen = {**stats, **(getattr(build, "boss_stats", None) or {})}
        kills = packs.kill_stats(build)
        fight, size, life = (number(kills.get(k)) for k in ("_map_fight", "_map_size", bosses.ADD_LIFE_STAT))
        if fight <= 0 or uses <= 0:
            return [], []
        uses, power = min(uses, 1 / (fight + number(kills.get("_map_travel")))), mean_power(seen)
        under = size * min((metres / (objective.PACK_RADIUS / 10)) ** 2, 1.0) * max(1 - fall / fight, 0.0)
        dead = min(blow / (life / 2), 1.0) if life > 0 else 0.0
        rate = uses * under * dead
        told = (f"{uses:.3f} uses a second ({how}, one a pack at most), {under:.1f} monsters still under the blade after its "
                f"{fall:g} s fall in a fight of {fight:.1f} s, {dead:.0%} of them killed by it")
    else:
        boss = stats.get("_boss") or bosses.DEFAULT
        near, _, where = bosses.adds_near(boss, metres + bosses.hit_radius({"_boss": boss})[0])
        rate, power = min(near, uses), 1.0
        told = f"adds that die beside the boss ({where}), at most one a use ({uses:.3f} a second, {how}); a Normal one's Power"
    up = executioner_up(rate, power, chance)
    note = {"label": "Guillotine: Executioner from its Killing Blows*", "value": f"up {up:.0%}", "confidence": "LOW",
            "entry": GUILLOTINE_ENTRY,
            "basis": (f"{chance:.0%} a Power on a Killing Blow, 20 s: {told}: {rate:.3f} kills a second at Power {power:.1f}. "
                      "Executioner: 100% increased Culling Strike Threshold and 100% increased Damage with Hits against "
                      "enemies on Low Life, counted at that share of the time"),
            "play": (f"Drop Guillotine on the pack as you reach it, so it lands on living monsters: Executioner is up {up:.0%} of "
                     "the time, without it 0%." if up > 0 else "")}
    if up <= 0:
        return [], [note]
    build.kill_executioner = up
    return [models.raw_mod("CullPercent", "INC", mecha2.EXECUTIONER_CULL_INC * up, tag=GUILLOTINE_ENTRY),
            models.raw_mod("Damage", "INC", mecha2.EXECUTIONER_LOW_LIFE_INC * up, enemy_condition="LowLife", mod_flags=["Hit"],
                           tag=GUILLOTINE_ENTRY)], [note]


# Lightless Stalker (The Watcher in the Dark): "75% Surpassing chance per enemy Power to Trigger Foul Eye Minion when you or your
# Minions Kill an enemy under the Watcher's Gaze"; the 20% a Hit is against Rare and Unique enemies only. r10_gemr1.foul_eye_for
# read the 20% alone, on every Hit, on a map too (there an OVERCOUNT on what isn't Rare, and an UNDERCOUNT of the kills).
EYE_KILL, EYE_HIT = 0.75, 0.20
GAZED_A_SECOND = 5 / 2.0  # (its slowest attack, Haunting Bolt: 2 s, Chains 4 times: 5 enemies)


def eyes_on_kills(build: Any, stats: dict) -> tuple[float, float, str]:
    """(Foul Eyes a second from kills, the share of the Hits that land on Rares or a boss, how)."""
    from builder.search import bosses, objective, packs
    from builder.search.models import number

    kills = packs.kill_stats(build, stats.get("_boss") or bosses.DEFAULT)
    each = live_stats.value("LightlessStalkerPlayer", "phantasmal_eye_spawn_surpassing_chance_on_kill_%_per_monster_power",
                            100 * EYE_KILL) / 100
    rate = number(kills.get(bosses.KILLS_STAT))
    if packs.is_mapping_build(build):
        seen = {**stats, **(getattr(build, "boss_stats", None) or {})}
        fight, size = number(kills.get("_map_fight")), max(number(kills.get("_map_size")), 1.0)
        shares = packs.mix(seen)[0]
        life = sum(shares[r] * packs.RARITY_LIFE[r] for r in shares)
        on_rares = shares["Rare"] * packs.RARITY_LIFE["Rare"] / life
        gazed, power = min(GAZED_A_SECOND * fight / size, 1.0), mean_power(seen)
        return rate * gazed * power * each, on_rares, (
            f"{rate:.2f} kills a second, {gazed:.0%} of them under its Gaze, Power {power:.1f} on average, {each:.0%} a Power; the "
            f"20% a Hit only on Rares ({on_rares:.0%} of a pack's Life)")
    dps = objective.main_dps({**stats, **(getattr(build, "stats", None) or {})})
    lives = number(kills.get(bosses.ADD_LIFE_STAT)) / dps if dps > 0 else 0.0
    gazed = min(GAZED_A_SECOND * lives, 1.0)
    return rate * gazed * each, 1.0, (f"{rate:.3f} adds die a second, {gazed:.0%} of them under its Gaze: {each:.0%} each"
                                      if rate > 0 else "no adds die in this fight")


# Eviscerate (Sword): "Killing Blows grant Additional Strikes": eviscerate_additional_flickers_from_normal / magic / rare_and_
# unique_kills 1 / 2 / 3. r10_gemr1.eviscerate_for said "not counted". On a pack a use goes on as long as it kills. An add beside
# a boss takes at least the one Strike its death gives back, so there it stays 0.
EVISCERATE_SET, EVISCERATE_KILLS = "EvisceratePlayer", (1.0, 2.0, 3.0)
EVISCERATE_KILL_STATS = tuple(f"eviscerate_additional_flickers_from_{k}_kills" for k in ("normal", "magic", "rare_and_unique"))


def strikes_through_a_pack(base: float, hit: float, ramp: float, life: float, extra: tuple = EVISCERATE_KILLS) -> tuple[float, int]:
    """(Strikes one use can make with its `base` Strikes and what its kills add, monsters it kills) on a pack whose Normal
    monsters have `life`; each Strike `hit`, `ramp`% more for each one before it; the weakest monster first."""
    left = sorted((life * x, extra[0 if x == 1.0 else 1 if x == 2.0 else 2]) for x in PACK_LIVES)
    have, made, dead = base, 0, 0
    while have >= 1 - 1e-9 and left:
        need, gives = left[0]
        need -= hit * (1 + ramp / 100 * made)
        made, have = made + 1, have - 1
        left[0] = (need, gives)
        if need <= 0:
            left.pop(0)
            have, dead = have + gives, dead + 1
        if made > 5000:
            break
    return made + have, dead


def eviscerate_on_packs(build: Any, main: Any, base: float, ramp: float, tag: str) -> tuple[float, str]:
    """(how many times its `base` Strikes a use makes on a map pack, how); (1, "") off a map."""
    from builder.search import bosses, packs
    from builder.search.models import number

    if not packs.is_mapping_build(build):
        return 1.0, ""
    life = number(packs.kill_stats(build).get(bosses.ADD_LIFE_STAT)) / (sum(PACK_LIVES) / len(PACK_LIVES))
    group = next((g for g in build.groups() if g.get("index") == main.group), {})
    at = next((i for i, s in enumerate(group.get("skills") or [], 1) if s.get("name") == main.name), 1)
    sets = build.call("setRates", index=main.group, active=at, without=[tag])["sets"] or [{}]
    hit = number(sets[0].get("AverageDamage"))
    if life <= 0 or hit <= 0 or base <= 0:
        return 1.0, ""
    extra = tuple(live_stats.value(EVISCERATE_SET, s, v) for s, v in zip(EVISCERATE_KILL_STATS, EVISCERATE_KILLS))
    made, dead = strikes_through_a_pack(base, hit, ramp, life, extra)
    return max(made / base, 1.0), (f"on a map pack its kills add Strikes ({extra[0]:g} a Normal, {extra[1]:g} a Magic, {extra[2]:g} "
                                   f"a Rare): {base:g} become {made:.0f}, {dead} of {len(PACK_LIVES)} monsters dead in one use")


# Blood of the Arena: "35% of Blood Loss on enemies Leeched as Life on Killing Blow" (skill_grants_leech_%_blood_loss_of_target_
# on_kill, 25 to 35 by level) and "20% of Blood Loss Consumed is Leeched as Life" (11 to 20). The same Killing Blow line sits on two
# spears' implicit (15-20)% and on Master at Arms' Conviction (20%): nothing read any of them (checked: git grep "Blood Loss" x
# "Leech" over builder, engine and ledger). Blood Loss (KeywordPopups 445): all Physical damage over time a target takes, Bleeding
# included, plus the "causes Blood Loss" lines on Hits, never more than the Life it is missing: so of a monster that dies, that
# share of its Life. Leech recovers over 1 s, one instance at a time (recovery.R78_LEECH's note). It is Life, no damage.
ARENA_SET, ARENA_ENTRY = "WeaponmasterBloodLossReservationPlayer", "model-missing6-blood-loss-leech"
ARENA_KILL, ARENA_CONSUMED = 35.0, 20.0
BLOOD_LOSS_LEECH = re.compile(r"^(\d+(?:\.\d+)?)% of Blood Loss on enemies Leeched as Life on Killing Blow$", re.I)


def blood_loss_leech(percent: float, share: float, life: float, kills: float, batches: float) -> float:
    """Life a second from Killing Blows: `percent` of the Blood Loss a dying monster of `life` holds (`share` of it), at
    `kills` a second that come in `batches` a second (one instance recovers at a time)."""
    return max(percent, 0.0) / 100 * min(max(share, 0.0), 1.0) * max(life, 0.0) * min(kills, batches or kills, 1.0)


def blood_leech_income(build: Any, income: Any, stats: dict, texts: list[str], arena: bool, arena_hit: float, hit_dps: float,
                       phys: float, forbidden=frozenset()) -> None:
    """Adds the Life those lines give to `income`. `arena`: Blood of the Arena runs, `arena_hit` its share of Physical hit
    damage as Blood Loss; `hit_dps` your Hits' damage a second, `phys` the Physical part of a hit."""
    from builder.search import bosses, models, objective
    from builder.search.models import number

    if not rules10.on() or ARENA_ENTRY in forbidden:
        return
    level = _level(build, "Blood of the Arena")
    percent = sum(float(m.group(1)) for t in texts if (m := BLOOD_LOSS_LEECH.match(str(t).strip())))
    if arena:
        percent += live_stats.value(ARENA_SET, "skill_grants_leech_%_blood_loss_of_target_on_kill", ARENA_KILL, level)
    kills, life = number(stats.get(bosses.KILLS_STAT)), number(stats.get(bosses.ADD_LIFE_STAT))
    total = max(objective.main_dps(stats), hit_dps + number(stats.get("BleedDPS")))
    if percent > 0 and kills > 0 and total > 0:
        lines = sum(float(m.group(1)) / 100 for t in texts if (m := models.HIT_BLOOD_LOSS.match(str(t).strip()))) + arena_hit
        share = min((number(stats.get("BleedDPS")) + hit_dps * phys * lines) / total, 1.0)
        fight, targets = number(stats.get("_map_fight")), max(number(stats.get("_map_targets")), 1.0)
        batches = (number(stats.get("_map_size")) / targets / (fight + number(stats.get("_map_travel")))) if fight > 0 else kills
        income.add("LifeOnKillRecovery", blood_loss_leech(percent, share, life, kills, batches),
                   f"{percent:g}% of a slain enemy's Blood Loss Leeched as Life ({share:.0%} of its {life:,.0f} Life is Blood "
                   f"Loss) x {min(kills, batches, 1.0):.3f} Killing Blows a second that recover (one Leech at a time)")
    if arena:
        eaten = live_stats.value(ARENA_SET, "skill_grants_leech_life_equal_to_%_blood_loss_consumed", ARENA_CONSUMED, level)
        for name, (blood, uses) in (getattr(build, "blood_consumed", None) or {}).items():
            if blood > 0 and uses > 0:
                income.add("LifeOnConsumeRecovery", eaten / 100 * blood / uses * min(uses, 1.0),
                           f"Blood of the Arena: {eaten:g}% of the Blood Loss {name} Consumes ({blood:,.0f}/s) Leeched as Life, one "
                           "Leech at a time")


# --- U86: damage a projectile gains after a pierce or a fork ----------------------------------------------------------------
# Innocence's Ambition: "Projectiles from Supported Skills Pierce Ignited enemies an additional time" and "deal 20 to 30 added
# Fire Damage if they Pierce an Ignited enemy"; the skill itself can't Ignite. Sin's Lament: "Fork after hitting a Frozen enemy"
# and "deal 40 to 60 added Cold Damage after Forking"; the skill itself can't Freeze. Both the same on 27491293 and 27643583.
# assumptions.innocences_ambition_10 and r10_gem11.sins_lament_10 wrote 0: right for a boss alone and a projectile that never
# comes back, wrong in the other cases. bridge.setRates(flat) prices the added damage with the build's own modifiers.
AFTER = {
    "Innocence's Ambition": {"stats": ("flamepierce_minimum_added_fire_damage_if_pierced_ignited_enemy",
                                       "chance_to_pierce_ignited_enemy_%"),
                             "kind": "Fire", "low": 20.0, "high": 30.0, "ailment": "Ignite", "word": "Ignited", "forks": False},
    "Sin's Lament": {"stats": ("freezefork_minimum_added_cold_damage_if_forked_from_frozen_enemy",
                               "chance_to_fork_from_frozen_enemy_%"),
                     "kind": "Cold", "low": 40.0, "high": 60.0, "ailment": "Freeze", "word": "Frozen", "forks": True}}
AFTER_ENTRY = "model-missing6-after-a-pierce"
LINE_WIDTH, LINE_ROOM = 0.6, 2.0  # m (LOW): how far off your line an add still stops a projectile; how near the boss it stands


def after_share(up: float, pierce: float, fork: float, chain: float, forks: bool) -> tuple[float, float]:
    """(the share of a projectile's hits in a pack that come after the pierce, or the fork, off an enemy with the ailment; the
    further monsters that pierce or fork finds), at what the clear score says a pierce, a fork and a chain are worth. `up`: the
    chance the enemy has the ailment."""
    from builder.search import objective

    up, pierces = min(max(up, 0.0), 1.0), objective.PIERCE_VALUE * min(pierce, objective.PACK_SIZE)
    base = 1 + chain + pierces + objective.FORK_VALUE * fork
    if forks:  # (a projectile forks once: none more where the skill forks anyway)
        extra = 0.0 if fork >= 1 else objective.FORK_VALUE
        later = objective.FORK_VALUE * max(fork, 1.0) + chain
    else:
        extra = objective.PIERCE_VALUE if pierce < objective.PACK_SIZE else 0.0
        later = extra + pierces + objective.FORK_VALUE * fork + chain
    return up * later / (base + up * extra), up * extra


def in_the_way(alive: float, metres: float) -> float:
    """The chance that one of `alive` adds, spread around the boss at `metres` from its centre, stands on your line to it."""
    return min(max(alive, 0.0) * math.asin(min(LINE_WIDTH / max(metres, LINE_WIDTH), 1.0)) / math.pi, 1.0)


def after_rows(build: Any) -> list[dict]:
    """Each skill one of the two supports, with what the added damage is worth to it: `full` DPS if every hit had it, `hits` its
    own hit DPS, its flight, whether it is the main skill."""
    from builder.search import assumptions, models
    from builder.search.models import number

    asked = {stat: name for name, one in AFTER.items() for stat in one["stats"]}
    rows = build.call("activeSkills", supportStats=list(asked))["skills"]
    if not any(number((r.get("supportStats") or {}).get(s)) > 0 for r in rows for s in asked):
        return []
    main, press = build.call("groups")["mainSocketGroup"], getattr(build.objective, "press_scales", None) or {}
    groups, out, done = {g["index"]: g for g in build.groups() if g.get("enabled")}, [], set()
    for row in rows:
        group = groups.get(row.get("group"))
        names = [x["name"] for x in (group or {}).get("skills") or []]
        if row.get("disabled") or row.get("name") not in names:
            continue
        for stat, name in asked.items():
            key = (name, row["group"], row["name"])
            if number((row.get("supportStats") or {}).get(stat)) <= 0 or key in done:
                continue
            done.add(key)
            one, at = AFTER[name], names.index(row["name"]) + 1
            got = build.call("setRates", index=row["group"], active=at, flat={k: one[k] for k in ("kind", "low", "high")})
            sets = [s for s in got.get("sets") or [] if number(s.get("AverageDamage")) > 0]
            if not sets:
                continue
            best = next((s for s in sets if s.get("label") == got.get("chosen")), None) or max(
                sets, key=lambda s: number(s.get("AverageDamage")))
            hits, rate = assumptions._skill_hits(build, group, at, press, per_hit=False)
            uses, average = hits / max(models.hit_fraction(rate), 1e-6), number(best["AverageDamage"])
            out.append({"support": name, "skill": row["name"],
                        "main": row["group"] == main and at == (group.get("mainActiveSkill") or 1),
                        "full": uses * max(number(best.get("flatAverage")) - average, 0.0), "hits": uses * average,
                        "flight": tuple(number(best.get(k)) for k in ("PierceCount", "ForkCountMax", "ChainMax"))})
    return out


def after_on_packs(build: Any, forbidden=frozenset()) -> tuple[float, list[dict]]:
    """(chains to add to build.cond_chains, notes) of the two supports on a map's packs."""
    from builder.search import models, objective

    if not rules10.on() or models.pob_data_05() or not clears(build) or AFTER_ENTRY in forbidden:
        return 0.0, []
    extra, notes, ups = 0.0, [], models.ailment_up_of(build)[0]
    for r in after_rows(build):
        one = AFTER[r["support"]]
        up = ups.get(one["ailment"], 0.0)
        share, more = after_share(up, *r["flight"], one["forks"])
        gain, more = r["full"] * share, more if r["main"] else 0.0
        extra += more
        verb = "fork" if one["forks"] else "pierce"
        notes.append({
            "label": f"{r['support']}: {r['skill']} {verb}s through a map pack*", "value": f"+{gain:,.1f} damage a target",
            "confidence": "LOW", "entry": AFTER_ENTRY, objective.CLEAR_ADDED_NOTE: gain,
            "basis": (f"its projectiles {verb} off {one['word']} enemies and then deal {one['low']:g} to {one['high']:g} added "
                      f"{one['kind']} Damage: {share:.0%} of {r['skill']}'s hits in a pack come after that, with an enemy "
                      f"{one['word']} {up:.0%} of the time (your other skills'; read as on one long-lived enemy, LOW)"
                      + (f"; +{more:.2f} monsters a projectile" if more > 0 else "")),
            "play": (f"{one['ailment']} the pack with another skill first ({r['skill']} can't): +{gain:,.1f} damage a target, "
                     "without it 0")})
    return extra, notes


def after_on_a_boss(build: Any, near: Any, boss_reach: float, add_life: float, returns: float = 0.0, factor: float = 1.0,
                    forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the two supports on the boss: a projectile that comes back through it (`returns` of the main skill's, the
    returned hit at `factor`), or that went through an add on its way. `near(metres)`: as beside_a_boss."""
    from builder.search import models, objective, packs

    if not rules10.on() or models.pob_data_05() or AFTER_ENTRY in forbidden or packs.is_mapping_build(build):
        return [], []
    mods, notes, ups = [], [], models.ailment_up_of(build)[0]
    rows = after_rows(build)
    if not rows:
        return [], []
    dps = objective.main_dps({**(getattr(build, "stats", None) or {})})
    rate, _, how = near(boss_reach + LINE_ROOM)
    alive = rate * add_life / dps if dps > 0 else 0.0
    line = in_the_way(alive, boss_reach + LINE_ROOM)
    for r in rows:
        one = AFTER[r["support"]]
        up = ups.get(one["ailment"], 0.0)
        back = returns if r["main"] and not one["forks"] else 0.0
        again = r["hits"] * up * back * max(1 - r["flight"][0], 0.0) * factor  # (the pierce that lets it come back at all)
        gain = r["full"] * up * min(back * factor + line, 1.0) + again
        if gain > 0:
            mods.append(models.added_input("AfterAFork" if one["forks"] else "AfterAPierce", gain))
        verb = "fork" if one["forks"] else "pierce"
        notes.append({
            "label": f"{r['support']}: {r['skill']}'s hits on the boss after a {verb}*", "value": f"{gain:,.1f} DPS",
            "confidence": "LOW", "entry": AFTER_ENTRY,
            "basis": (f"added {one['kind']} Damage only on hits after a {verb} off an enemy that is {one['word']} ({up:.0%} of the "
                      f"time, your other skills'). An add stands in the way {line:.1%} of the time ({alive:.2f} alive near the boss: "
                      f"{how})" + (f"; {back:.0%} of the projectiles come back through the boss, {again:,.1f} DPS of it from hits "
                                   "that only its pierce allows" if back > 0 else "; none comes back through the boss")
                      + (". Whether a forked projectile that Returns hits the boss again is UNVERIFIED (0)" if one["forks"] else "")),
            "play": (f"{one['ailment']} the boss with another skill ({r['skill']} can't)" if gain > 0 else
                     f"{r['support']} does nothing here") + f": +{gain:,.1f} DPS, without it 0."})
    return mods, notes


# --- U88: Coursing Current with a second Drenched enemy ---------------------------------------------------------------------
# "Trigger ... when a Hit from Supported Skills Shocks": a projectile "from the Shocked enemy towards a nearby Drenched enemy",
# "Projectiles can only collide with Drenched targets", 6 chains, not back to a previous target; 0.2 s of cooldown, 6 stored uses
# (TriggeredDeadlyCurrentPlayer / ...AttackPlayer, 27643583; poe2db's page, read 24 Dec, says the same). models.coursing_current_
# note's 0 is a boss alone. "Nearby" has no number: a map pack is one, and beside a boss COURSING_NEAR (LOW).
COURSING_SET, COURSING_ENTRY = "TriggeredDeadlyCurrentPlayer", "model-missing6-coursing-current"
COURSING_COOLDOWN, COURSING_CHAINS, COURSING_NEAR = 0.2, 6.0, 4.0
STORM_SET, STORM_RADIUS = "ThunderstormPlayer", 23.0


def coursing_hits(others: float, wet: float, chains: float) -> float:
    """The enemies one projectile reaches among `others` alive, a share `wet` of them Drenched."""
    return min(max(others, 0.0) * min(max(wet, 0.0), 1.0), 1 + chains)


def coursing(build: Any, parts: list[dict], drenched: float, how: str, near: Any, boss_reach: float, add_life: float,
             main: Any = None, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of Coursing Current with adds beside the boss and, where the request clears, on packs. `parts`:
    assumptions.coursing_current_parts' ({"sources": [(skill, hits a second, Shock chance 0-1)], "hit"}); `drenched` the share
    of the time an enemy in your Thunderstorm is Drenched."""
    from builder.search import models, objective, packs

    if not parts or not rules10.on() or COURSING_ENTRY in forbidden:
        return [], []
    mods, notes = [], []
    chains = live_stats.value(COURSING_SET, "number_of_chains", COURSING_CHAINS)
    dry = "" if drenched > 0 else ". Nothing read here Drenches: Thunderstorm does (Tasalio's Charge too, not read here)"
    dps = objective.main_dps({**(getattr(build, "stats", None) or {})})
    if not packs.is_mapping_build(build):
        rate, _, where = near(boss_reach + COURSING_NEAR)
        lives, gain, made = (add_life / dps if dps > 0 else 0.0), 0.0, 0.0
        for part in parts:
            shocks = min(sum(rate * max(lives * h, 1.0) * c for _, h, c in part["sources"] if h > 0), 1 / COURSING_COOLDOWN)
            made, gain = made + shocks, gain + shocks * drenched * part["hit"]
        if gain > 0:
            mods.append(models.added_input("CoursingCurrent", gain))
        notes.append({
            "label": "Coursing Current: from a Shocked add to the boss*", "value": f"{gain:,.1f} DPS", "confidence": "LOW",
            # (TRAIN193A: PoB counts its Ignite as if it hit on its cooldown; these are its hits on the boss, as a share of that)
            "entry": COURSING_ENTRY, models.AILMENT_USES: {models.COURSING_CURRENT: min(made * drenched * COURSING_COOLDOWN, 1.0)},
            "basis": (f"its projectile leaves the Shocked enemy for another Drenched one near it, never back. {rate:.3f} adds a "
                      f"second die within {boss_reach + COURSING_NEAR:.1f} m of the boss ({where}), each living {lives:.2f} s under "
                      f"your damage: {made:.3f} Shocks a second on them, each a hit on the boss while it is Drenched ({drenched:.0%}: "
                      f"{how}). The boss's own Shocks send it to the adds: nothing on the boss" + dry),
            "play": (f"Shock the adds beside the boss with it standing in your Thunderstorm: +{gain:,.1f} DPS, a boss alone 0"
                     if gain > 0 else "Coursing Current does nothing for the boss's damage in this fight")})
    if clears(build):
        stats = {**(getattr(build, "stats", None) or {})}
        targets = objective.clear_estimate(stats, dps)["targets"] if dps > 0 else 1.0
        size, radius = objective.PACK_SIZE, objective.PACK_RADIUS / 10
        metres = live_stats.value(STORM_SET, "active_skill_base_area_of_effect_radius", STORM_RADIUS) / 10
        wet, others = drenched * min((metres / radius) ** 2, 1.0), (size - 1) / 2  # (half of the others alive, on average)
        reached, total, rates = coursing_hits(others, wet, chains), 0.0, []
        for part in parts:
            shocks = min(sum(h * c * (targets if main is not None and n == main.name else 1.0) for n, h, c in part["sources"]),
                         1 / COURSING_COOLDOWN)
            total += shocks * reached * part["hit"]
            rates.append(shocks)
        added = total / max(targets, 1.0)
        notes.append({
            "label": "Coursing Current: from monster to monster in a map pack*", "value": f"+{added:,.1f} damage a target",
            "confidence": "LOW", "entry": COURSING_ENTRY, objective.CLEAR_ADDED_NOTE: added,
            # (a mapping request's own: a balanced one's Full DPS is the boss's, the note above)
            **({models.AILMENT_USES: {models.COURSING_CURRENT: min(sum(rates) * reached / max(targets, 1.0) * COURSING_COOLDOWN, 1.0)}}
               if packs.is_mapping_build(build) else {}),
            "basis": (f"{' + '.join(f'{r:.2f}' for r in rates)} Shocks a second (5 at most, its cooldown) x {reached:.2f} Drenched "
                      f"monsters each (it can reach {1 + chains:g}): a Thunderstorm {metres:.1f} m round covers {wet:.0%} of a pack "
                      f"{radius:g} m round ({how}), {others:g} others alive on average (LOW: monsters that bunch up are more)" + dry),
            "play": f"Cast Thunderstorm on the pack, then Shock it: +{added:,.1f} damage a target, without the storm 0"})
    return mods, notes


# --- U89: a charm used "when you kill a Rare or Unique enemy", and the Spirit it puts in you ------------------------------------
# The Golden Charm's trigger read as "never" on a map too: flasks.Charges.rare_kills (packs.rare_kills) now feeds it. Rite of
# Passage is that charm with "Possessed by Spirit Of The <beast> for (10-20) seconds on use", which no reader had; and with
# Pragmatism it gives "You are Possessed by random Azmeri Spirits, changing every 20 seconds", on a boss as well (wildwood10 lists
# the line, nothing read it). The buffs: KeywordPopups SpiritOfThe<beast>PossessedPlayer, the same on 27491293 and 27643583 (the
# Fox's row is marked DNT-UNUSED there and no charm line names it); "Players can only be possessed by one Spirit at a time".
# NOT read, an UNDERCOUNT: the beasts each Spirit sends now and then, and the Wolf's Armour Break.
# PoB reads nothing of the Ox's Slowing Potency and the bridge stops on such a line (TRAIN193A, real PoB, 24 Dec: a CRASH of every build
# with Pragmatism and Rite of Passage), so it is no mod: ox_slow_texts hands it to our own readers, through assumptions.charm_slow_texts.
OX_SLOW = "1% reduced Slowing Potency of Debuffs on You"
_FAST = (("1% increased Skill Speed", 10.0), ("1% increased Movement Speed", 5.0))
SPIRITS: dict[str, tuple[tuple[str, float], ...]] = {
    "Owl": (("1% increased Energy Shield Recharge Rate", 25.0), ("1% increased Damage", 30.0),
            ("Gain 1% of Damage as Extra Cold Damage", 20.0)),
    "Serpent": (("Gain 1% of Damage as Extra Chaos Damage", 20.0), ("1% increased Magnitude of Poison you inflict", 50.0),
                ("1% increased Damage", 30.0)),
    "Primate": (("+1% to Chaos Resistance", 23.0), ("+1% to Maximum Chaos Resistance", 3.0),
                ("Minions deal 1% increased Damage", 30.0)),
    "Bear": (("1% increased Life Regeneration Rate", 30.0), ("1% increased Stun Threshold", 60.0),
             ("1% increased Stun Buildup", 60.0), ("1% reduced Damage taken", 8.0)),
    "Boar": (("Gain 1% of Damage as Extra Physical Damage", 20.0), ("1% increased Magnitude of Bleeding you inflict", 50.0),
             ("1% reduced Damage taken", 8.0)),
    "Ox": ((OX_SLOW, 50.0), ("1% increased Elemental Ailment Threshold", 60.0),
           ("1% increased Armour", 60.0), ("1% reduced Damage taken", 8.0)),
    "Wolf": _FAST,
    "Stag": (("+1% to all Maximum Elemental Resistances", 3.0), *_FAST, ("Gain 1% of Damage as Extra Lightning Damage", 20.0)),
    "Cat": (("1% increased Evasion Rating", 60.0), ("1% increased Critical Hit Chance", 30.0), *_FAST)}
POSSESSED = re.compile(r"^Possessed by (?:Spirit Of The (\w+)|a random Spirit) for (\d+(?:\.\d+)?) seconds on use$", re.I)
POSSESSED_ALWAYS = re.compile(r"^You are Possessed by random Azmeri Spirits, changing every \d+ seconds$", re.I)
POSSESSED_ENTRY = "model-missing6-possessed"


def spirit_shares(timed: list[tuple[str | None, float]], always: bool) -> dict[str, float]:
    """The share of the time each Spirit is in you: `timed` (its name, None for a random one, and that share), `always` a random
    one all the time. One Spirit at a time, so together at most 1."""
    out: dict[str, float] = {}
    for name, share in [(None, 1.0)] if always else timed:
        for one in [name] if name else SPIRITS:
            out[one] = out.get(one, 0.0) + max(share, 0.0) / (1 if name else len(SPIRITS))
    total = sum(out.values())
    return {k: v / max(total, 1.0) for k, v in out.items() if v > 0}


def possessed_by(build: Any, texts: list[str], forbidden=frozenset()) -> tuple[dict[str, float], bool, list[str]] | None:
    """({Spirit: its share of the time}, whether a random one is always in you, how); None with no such line."""
    from builder.search import flasks, models

    if not rules10.on() or POSSESSED_ENTRY in forbidden or any(models.BOAR_LINE.match(str(t).strip()) for t in texts):
        return None  # (Edyrn's Tusks holds the Boar all the time: parse15-spirit-of-the-boar-possessed)
    always = any(POSSESSED_ALWAYS.match(str(t).strip()) for t in texts)
    worn = [o for slot in flasks.CHARM_SLOTS if (o := (getattr(build, "equipped", None) or {}).get(slot)) is not None]
    lines = [(o, m) for o in worn for t in (o.raw or "").splitlines() if (m := POSSESSED.match(t.strip()))]
    timed, how = [], []
    if lines and not always:
        gain = flasks.Charges.of(build)
        infos = build.call("flaskData", raws=[o.raw for o, _ in lines])["results"]
        for (option, m), info in zip(lines, infos):
            uses, why = flasks.uses_per_second(info or {}, gain, option.raw, None)
            name = (m.group(1) or "").capitalize() or None
            if name is not None and name not in SPIRITS:
                continue
            timed.append((name, min(uses * float(m.group(2)), 1.0)))
            how.append(f"{option.name}: {uses:.3f} uses a second ({why}) x {float(m.group(2)):g} s")
    return (spirit_shares(timed, always), always, how) if always or timed else None


def ox_slow_texts(build: Any, texts: list[str], forbidden=frozenset()) -> list[str]:
    """The build's lines, with the Ox's Slowing Potency as a plain line at the Ox's share of the time (OX_SLOW)."""
    found = possessed_by(build, texts, forbidden)
    pct = dict(SPIRITS["Ox"])[OX_SLOW] * (found[0].get("Ox", 0.0) if found else 0.0)
    return [*texts, OX_SLOW.replace("1%", f"{pct:.2f}%", 1)] if pct >= 0.01 else texts


def possessed(build: Any, texts: list[str], forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the Spirits your charms put in you, each at its share of the time."""
    from builder.search import models

    found = possessed_by(build, texts, forbidden)
    if found is None:
        return [], []
    shares, always, how = found
    mods = [models.line(text, value * share) for name, share in shares.items() for text, value in SPIRITS[name] if text != OX_SLOW]
    said = ", ".join(f"{k} {v:.0%}" for k, v in sorted(shares.items(), key=lambda kv: -kv[1])) or "never"
    beasts = "; ".join(f"the {k}: " + ", ".join(t.replace("1%", f"{v:g}%", 1) for t, v in SPIRITS[k]) for k in shares)
    return mods, [{
        "label": "Possessed by an Azmeri Spirit*", "value": said, "confidence": "LOW", "entry": POSSESSED_ENTRY,
        "basis": (("Pragmatism with Rite of Passage: a random Spirit each 20 s, all the time, each of the nine as likely (LOW)"
                   if always else "; ".join(how)) + (f". {beasts}" if beasts else "")
                  + ". Not counted: the beasts a Spirit sends, the Wolf's Armour Break"),
        "play": ("Always on" if always else "Kill Rare monsters: each kill puts the Spirit in you" if shares else
                 "Nothing Rare dies in this fight, so the Spirit never comes") + "; without it none of these."}]


# --- U92: projectiles that miss a lone boss and hit the rest of a pack -------------------------------------------------------------
# Five readers write 0 for them, on a map too: Wildshards' novas (models.wildshards_note), Primal Bounty's extra Projectiles
# (primal_bounty_model), Volcano's sprays that land beside the target (volcano_channel_model), Double Vision's blast behind a
# bolt that Pierces (double_vision_model) and Drillneck's return after 3 or 4 pierces (return_model). The first three say on
# their note what a use does beyond its target, and the clear score reaches that many more monsters (build.cond_chains); the last
# two ask how many monsters of the clear score's pack stand in one line. All LOW: the pack is the clear score's, spread evenly.
PACK_PROJECTILES, PACK_TARGETS = "pack_projectiles", "pack_targets"  # note keys: more projectiles a use; more monsters' worth of it
LINE_METRES = 1.0  # (LOW) how wide a line of monsters one projectile sweeps: a monster's body and its own
NOVA_FACING = 0.5  # (LOW) of a circle of projectiles, those that go into the pack: you stand at its edge


def pop_pack_extras(notes: Any) -> tuple[float, float]:
    """(more projectiles a use, more monsters' worth of a use) the notes carry; the keys come off."""
    dicts = [n for n in notes or () if isinstance(n, dict)]
    return (sum(float(n.pop(PACK_PROJECTILES, 0.0) or 0.0) for n in dicts), sum(float(n.pop(PACK_TARGETS, 0.0) or 0.0) for n in dicts))


def extra_chains(stats: dict, projectiles: float, targets: float, chains: float = 0.0) -> float:
    """What `projectiles` more a use, or `targets` more monsters' worth, are to the clear score in chains a projectile (its reach:
    projectiles x what one reaches x its area). `chains`: those the build's other models gave."""
    from builder.search import objective
    from builder.search.models import number

    count = max(number(stats.get("ProjectileCount")), 1.0)
    one = (1 + number(stats.get("ChainMax")) + chains + objective.FORK_VALUE * number(stats.get("ForkCountMax"))
           + objective.PIERCE_VALUE * min(number(stats.get("PierceCount")), objective.PACK_SIZE))
    area = 1 + (objective.PACK_SIZE - 1) * (number(stats.get("AreaOfEffectRadius")) / objective.PACK_RADIUS) ** 2
    return max(projectiles, 0.0) * one / count + max(targets, 0.0) / (count * area)


def behind_in_line(more: float) -> float:
    """The chance that at least `more` other monsters of a pack stand in the line of a projectile that hit one: the clear score's
    pack spread evenly, a line LINE_METRES wide across it (its mean chord)."""
    from builder.search import objective

    radius = objective.PACK_RADIUS / 10
    mean = (objective.PACK_SIZE - 1) * LINE_METRES * (math.pi * radius / 2) / (math.pi * radius ** 2)
    need = max(math.ceil(more - 1e-9), 0)
    return max(1 - sum(math.exp(-mean) * mean ** k / math.factorial(k) for k in range(need)), 0.0)


def pack_radius() -> float:
    """The clear score's pack, m from its middle to its edge."""
    from builder.search import objective

    return objective.PACK_RADIUS / 10


def in_the_blast(metres: float) -> float:
    """The monsters of a pack one blast `metres` round reaches, on average, landing anywhere in it."""
    from builder.search import objective

    return objective.PACK_SIZE * min(max(metres, 0.0) / (objective.PACK_RADIUS / 10), 1.0) ** 2


# --- U93: three lines of trap weapons -----------------------------------------------------------------------------------------------
# "Trap Rearm time is 4 seconds" (Lead / Heavy Trap, beside their 100% Surpassing Chance to Rearm; an OVERCOUNT): PoB's x2 took the
# second detonation as landing on whatever took the first. It comes 4 s later: on a boss only if it still stands there
# (bosses.still_there), in a map pack only if the pack is still being fought (the fight's length less 4 s). A Hazard whose rearm
# time no line gives: as before (UNVERIFIED how long it is).
# "Snares targets Hit" (Snare / Hook Trap; an UNDERCOUNT to 0): KeywordPopups Snare, the same on 27491293 and 27643583: "causes
# targets to take 20% increased Melee Damage", for as long as its Maim, 4 s. Nothing for the trap itself, which isn't Melee.
# "Ignites you inflict spread to other Enemies ..." (Brazier / Arsonist's Trap) is read on maps by burn_carriers (U132), with
# that trap as the main skill (own_lines).
TRAP_TYPES = frozenset({"ThrowsTrap", "TriggeredByTrap", "Hazard"})
REARM_TIME = re.compile(r"^Trap Rearm time is (\d+(?:\.\d+)?) seconds$", re.I)
TRAPS_REARM = re.compile(r"^Traps have (\d+(?:\.\d+)?)% Surpassing Chance to Rearm$", re.I)
SNARES = re.compile(r"^Snares targets Hit$", re.I | re.M)
REARM_WAIT_ENTRY, SNARE_ENTRY = "model-missing6-trap-rearm-time", "model-missing6-snare"
SNARE_TAKEN, SNARE_SECONDS = 20.0, 4.0


def rearm_wait(name: str, texts: list[str], extra: float, raw: float | None, there: float) -> tuple[float, float, float]:
    """(the factor on a trap skill's DPS, its rearm chance (1 = one detonation more), the rearm time) with `there` the chance
    that the target is still there for the detonation after a rearm. `extra`: the chance (0-1) Hazard lines and supports add, `raw`
    the bridge's uncapped sum in %, given past 100 only. (1, ..) without a rearm time or a chance."""
    times = [float(m.group(1)) for t in texts if (m := REARM_TIME.match(str(t).strip()))]
    own = sum(float(m.group(1)) for t in texts if (m := TRAPS_REARM.match(str(t).strip()))) / 100
    chance = raw / 100 if raw and raw > 100 else min(own + max(extra, 0.0), 1.0)
    if not times or chance <= 0:
        return 1.0, chance, 0.0
    return (1 + chance * min(max(there, 0.0), 1.0)) / (1 + chance), chance, min(times)


def trap_rearm(build: Any, main: Any, types: set[str], texts: list[str], stats: dict, extra: float, raw: float | None,
               forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the rearm time on a trap skill as the main one."""
    from builder.search import bosses, models, packs
    from builder.search.models import number

    if (not rules10.on() or main is None or not TRAP_TYPES & types or REARM_WAIT_ENTRY in forbidden
            or not any(REARM_TIME.match(str(t).strip()) for t in texts)):
        return [], []
    wait = rearm_wait(main.name, texts, extra, raw, 1.0)[2]
    if packs.is_mapping_build(build):
        fight = number(packs.kill_stats(build).get("_map_fight"))
        there = max(1 - wait / fight, 0.0) if fight > 0 else 0.0
        how = f"a map pack is fought for {fight:.1f} s, so {there:.0%} of the traps go off again in time"
    else:
        radius = number(build.call("stats", fields=["AreaOfEffectRadius"]).get("AreaOfEffectRadius")) / 10
        there, how = bosses.still_there(stats, radius, wait)
    factor, chance, _ = rearm_wait(main.name, texts, extra, raw, there)
    if factor >= 1 - 1e-9:
        return [], []
    return [models.raw_mod("DPS", "MORE", 100 * (factor - 1), main.name, tag=REARM_WAIT_ENTRY)], [{
        "label": f"{main.name}: its traps go off again {wait:g} s later*", "value": f"x{factor:.3f}", "confidence": "LOW",
        "entry": REARM_WAIT_ENTRY,
        "basis": (f"{chance:.0%} Chance to Rearm, but the trap needs {wait:g} s before it goes off again ({how}). PoB counted every "
                  "one of those detonations on the target"),
        "play": (f"Throw the traps where the target will still stand {wait:g} s later: all of them landing x1, none "
                 f"x{1 / (1 + chance):.3f}")}]


def snared(build: Any, main: Any, texts: list[str], stats: dict, press: dict, forbidden=frozenset()
           ) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of a trap weapon's Snare under a Melee main skill: the trap skills beside it Snare what they hit."""
    from builder.search import assumptions, models
    from builder.search.models import number

    if not rules10.on() or main is None or not main.melee or SNARE_ENTRY in forbidden:
        return [], []
    worn = [getattr(o, "raw", "") or "" for o in (getattr(build, "equipped", None) or {}).values() if o is not None]
    if not any(SNARES.search(t) for t in worn) and not any(SNARES.match(str(t).strip()) for t in texts):
        return [], []
    from builder.search.context import skill_types_of

    rate, names = 0.0, []
    for group in build.groups():
        if not group.get("enabled") or group["index"] == main.group:
            continue
        for at, skill in enumerate(group.get("skills") or [], 1):
            types = set(skill_types_of(build.ctx, skill["name"]))
            if skill.get("disabled") or not TRAP_TYPES & types:
                continue
            hits = assumptions._skill_hits(build, group, at, press)[0]
            if hits > 0:
                rate, names = rate + hits, [*names, f"{skill['name']} {hits:.2f} hits a second"]
    up = 1 - math.exp(-rate * SNARE_SECONDS)
    # (asked for here: the stats a model is handed hold no CurrentShock, so a Shocked boss read as unshocked: an OVERCOUNT)
    shock = stats.get("CurrentShock") if "CurrentShock" in stats else build.call("stats", fields=["CurrentShock"]).get("CurrentShock")
    more = SNARE_TAKEN * up / (1 + max(number(shock), 0.0) / 100)  # (for the note: PoB adds the two increases itself)
    # (TRAIN193A, real PoB, an OVERCOUNT) on the ENEMY, as the text says: "Damage MORE" on the skill also raised its Bleed, Poison
    # and Ignite, which PoB builds from the hit before the target's damage-taken modifiers (CalcOffence 4280, 5048), as the game does
    # (KeywordPopups Premitigation, 27643583: "modifiers to Damage taken apply after their mitigation, so Pre-mitigation Damage also
    # does not include the effects" of them)
    mods = [models.raw_mod("DamageTaken", "INC", SNARE_TAKEN * up, tag=SNARE_ENTRY, enemy=True, hit_only=True,
                           mod_flags=["Melee"])] if more > 0 else []
    return mods, [{
        "label": f"Snared by your traps: {main.name}'s Melee hits*", "value": f"{more:.1f}% more", "confidence": "LOW",
        "entry": SNARE_ENTRY,
        "basis": (f"your trap weapon Snares what it hits: {SNARE_TAKEN:g}% increased Melee Damage taken for {SNARE_SECONDS:g} s "
                  f"({', '.join(names) or 'no trap skill of yours hits'}: up {up:.0%} of the time), beside the Shock's increase"),
        "play": (f"Keep a trap under the target: +{more:.1f}% Melee damage, without it 0" if more > 0 else
                 "Add a trap skill to use the Snare")}]


# --- Covenant of K'Tash: Energy Shield and your minions' Souls on Kill (U94) --------------------------------------------------------
# CovenantOfKtashPlayer (game 27643583; 27491293's rows compared too), read through live_stats: skill_buff_grants_recover_energy_
# shield_%_on_kill 1 ("Covenant Buff grants Recover 1% of maximum Energy Shield on Kill") and skill_buff_grants_covenant_of_ktash_
# grants_soul_eater_to_minions_on_kill ("Covenant Buff grants a Soul to all Minions within the Covenant on Kill"); its Soul is the
# monsters' (KeywordPopups SoulEaterMonster: 1% increased Skill Speed and 2% less damage taken each, up to 50, one lost every 0.5 s
# after 4 s without one). missing4.covenant_kill left both out by name (an UNDERCOUNT): it reads Beidat's Mana and Ghorr's Life.
# - The Energy Shield goes in as PoB's flat EnergyShieldRecovery (CalcDefence 1749: resource.."Recovery"), as Bloodstalker's Life does.
# - The Souls: eaten at the build's kills a second while you stand within the Covenant, over its on and off cycle (assumptions.
#   soul_eater_average: the same decay), and written as "Minions have 1% increased Skill Speed" x the average. LOW: the kills taken
#   as even over the fight, and every minion that deals the damage as standing within the Covenant (covenant.reaches tests the boss's
#   distance).
# - Three cases: a lone boss gives none (nothing dies); a boss with adds at the preset's kills; a map at its packs' (build.kills).
# - Not counted: the 2% less damage taken a Soul (how long the minions live: an UNDERCOUNT for minions that die).
KTASH, KTASH_SET, KTASH_ENTRY = "Covenant of K'Tash", "CovenantOfKtashPlayer", "model-missing6-ktash-on-kill"
KTASH_CYCLES = 12  # (casts simulated: the Souls start at 0 in the first)


def ktash_souls(kills: float, stand: float, interval: float, seconds: float) -> float:
    """Average Souls on your minions: `kills` a second eaten at the share `stand` you're inside, `seconds` of every `interval`."""
    from builder.search import assumptions

    if kills <= 0 or stand <= 0 or interval <= 0:
        return 0.0
    inside = kills * min(stand, 1.0)
    on = [(k * interval, k * interval + min(seconds, interval)) for k in range(KTASH_CYCLES)]
    return assumptions.soul_eater_average(KTASH_CYCLES * interval, on, inside, 0.0)


def ktash_on_kill(level: int | None, up: float, stand: float, interval: float, seconds: float, kills: float,
                  shield: float) -> tuple[list[dict], str]:
    """(mods, how) of the Covenant's two on-Kill lines at `kills` a second; `shield` the build's maximum Energy Shield."""
    from builder.search import models

    if kills <= 0:
        return [], "Energy Shield and Souls on Kill: 0, no enemy dies before the boss in this fight"
    at = min(max(int(level or 20), 1), 20)
    each = live_stats.value(KTASH_SET, "skill_buff_grants_recover_energy_shield_%_on_kill", 1.0, at)
    gain = each / 100 * max(shield, 0.0) * kills * up * stand
    souls = ktash_souls(kills, stand, interval, seconds)
    mods = [models.raw_mod("EnergyShieldRecovery", "BASE", gain, tag=KTASH_ENTRY)] if gain > 0 else []
    if souls > 0:
        mods.append(models.line("Minions have 1% increased Skill Speed", souls))
    return mods, (f"on Kill, at your {kills:.2f} kills a second: {each:g}% of your {shield:,.0f} maximum Energy Shield on the "
                  f"{up * stand:.0%} of them inside the Covenant's time ({gain:,.1f} a second), and a Soul to each minion within it: "
                  f"{souls:.1f} held on average, {souls:.1f}% increased Skill Speed (up to 50, one lost every 0.5 s after 4 s "
                  "without a kill; LOW: kills taken as even; the 2% less damage a Soul takes off hits on your minions not counted)")


# --- Monsters on Full Life, on a map (U105, found on Flicker Strike's alternate quality, U96) -----------------------------------------
# "against enemies on Full Life" lines (the supports Ambush, First Blood, Heightened Accuracy II and Opening Move, the passives and
# uniques conditions.ENEMY_FULL_LIFE_TEXT lists) and Opening Blow lines were read at the BOSS's window in map mode too: about 0, though
# every monster of a pack is on Full Life for the first Hit it takes (an UNDERCOUNT). KeywordPopups OpeningBlow (27643583): a Hit on a
# Normal monster at 65% of its Life or higher, a Magic one at 80%, a Rare at 90%, a Unique at 95%, before that Hit's damage.
# - share = the part of the Hits a pack takes that find their monster on Full Life: one Hit a monster of the Life / (damage a Hit)
#   it needs, by the pack's own mix (packs.mix) and Lives (missing4.mark_adds); an Opening Blow line counts the Hits down to its
#   threshold. The box is then weighed as on a boss (weigh_uptimes).
# - What the first Hit leaves on a monster (Opening Move's Daze, an Opening Blow's Freeze) helps the Hits after it: at most the rest
#   of its Hits, and at most its own seconds of a pack's fight.
# - LOW: your minions, side skills and ailments also take a monster off Full Life before your main skill reaches it.
# - Intense Agony alone (more damage OVER TIME against a target on Full Life): its first tick ends Full Life, so 0 stays on a map.
OPENING_LIFE = {"Normal": 0.65, "Magic": 0.80, "Rare": 0.90}
FULL_LIFE_FIGHT = "_full_life_fight"  # stats key: s a map pack takes, set with a map's share (conditions)


def full_life_hits(hit: float, shares: dict, lives: dict, wider: float | None = None) -> float:
    """Share of a pack's Hits that find their monster on Full Life; with `wider` (the build's Opening Blow Threshold factor), that
    find it above its Opening Blow threshold."""
    taken = sum(shares[r] * lives[r] for r in shares)
    if hit <= 0 or taken <= 0:
        return 0.0
    got = 0.0
    for r, share in shares.items():
        count = 1.0
        if wider is not None:
            count = math.floor(min((1 - OPENING_LIFE.get(r, 0.95)) * max(wider, 0.0), 1.0) * lives[r] / hit + 1e-9) + 1.0
        got += share * min(count * hit, lives[r])
    return min(got / taken, 1.0)


def full_life_on_a_map(build: Any, opening: bool = False, wider: float = 1.0, only_over_time: bool = False
                       ) -> tuple[float, str, float] | None:
    """(share of the Hits on monsters on Full Life, how, s a pack takes) for a mapping build; None for a boss."""
    from builder.search import missing4, packs
    from builder.search.models import number

    if not packs.is_mapping_build(build):
        return None
    field = missing4.mark_adds(build, {})  # (its "per_hit" is read from PoB: missing4.damage_a_hit)
    fight = number(packs.kill_stats(build).get("_map_fight"))
    if only_over_time:
        return 0.0, "on a map: more damage over time against a target on Full Life ends with its first tick: 0", fight
    hit = number(field.get("per_hit"))
    if hit <= 0:
        return 0.0, "on a map: no damage a Hit read yet: 0", fight
    share = full_life_hits(hit, field["shares"], field["lives"], wider if opening else None)
    lives = ", ".join(f"{r} {field['lives'][r]:,.0f}" for r in field["shares"] if field["shares"][r] > 0)
    return share, (f"on a map each monster is {'above its Opening Blow threshold' if opening else 'on Full Life'} for its first "
                   f"Hit{'s' if opening else ''}: {hit:,.0f} damage a Hit against their Life ({lives}): {share:.0%} of a pack's Hits "
                   "(LOW: what else you have that hurts them first isn't taken off)"), fight


def after_the_first_hit(share: float, seconds: float, fight: float) -> float:
    """Share of a pack's Hits helped by what the first Hit on each monster leaves for `seconds`."""
    if seconds <= 0:
        return 0.0
    return min(1.0 - min(max(share, 0.0), 1.0), seconds / fight if fight > 0 else 1.0)


# --- Alternate qualities nothing read (U96) ----------------------------------------------------------------------------------------------
# Gemling Legionnaire's Advanced Thaumaturgy ("Gem Quality grants Socketed Skills an additional effect"): 13 of 1.0.1's 338 alternate
# quality stats went through no PoB map and no reader of ours (scratch/missing4/out/altq.py). The bridge's levelStats hold a gem's
# alternate stat exactly while that node is on, so each is read from there (values at quality 20):
# - Flicker Strike, 30% more Damage with Hits against enemies on Full Life: engine/data10_patch.lua maps it on PoB's own condition;
#   its share is full_life_on_a_map's on a map, the boss's Full Life window (its Energy Shield) on a boss.
# - Fire Trap, 30% of damage gained as Chaos against targets Engulfed in Darkness: at the share the target is Engulfed.
# - Ancestral Warrior Totem, 6% increased Attack Speed a Summoned Totem for its Attacks (models.ancestral_warrior_idle_model).
# - Molten Forge, 25% more of its Physical as extra Fire while the Anvil is Ignited (r10_gemr1's Anvil).
# - Haemorrhage, 20% more Ruptured a Hit (preview/rupture.rupture_limit).
# - Grim Bargain, 20% increased Critical Hit Chance while not at maximum Darkness: the share of an Ambush cycle below it
#   (preview/stealth); without Ambushes the Darkness its own Critical Hits bring fills up and stays, so 0 there.
# - Viper's Bite, 30% chance of a second serpent on a DIFFERENT target at least 2 m away: map packs; 0 on a lone boss.
# - Pestilent Volley, +0.6 m to an explosion on a Poisoned target. Its own +1 m there (every gem level) was read by nothing either
#   (an UNDERCOUNT on packs): both now, at the share of the pack that is Poisoned.
# - Detonate, 10% more damage for the Traps it triggers; its own up to 30% more area for them (by level) was unread too: counted with
#   Calculated Traps, whose traps wait for a Detonator (other traps go off when an enemy comes near: not counted, said).
# Read as 0, with the reason: Concussive Trap's 1 more stored use (its throws a second are its cooldown's; one more use is stored, not
# recovered faster). Not here: Eclipse's two (its model is missing-2's, U14: its grace and drain are to read levelStats at the merge),
# Blood Reservoir's 20% more stored from Leech (a Blood Mage's own skill; that a build can hold both nodes is UNVERIFIED).
ALT_ENTRY = "model-missing6-alternate-qualities"
FLICKER, FLICKER_ALT = "Flicker Strike", "active_skill_damage_+%_final_against_enemies_on_full_life"
FIRE_TRAP, FIRE_TRAP_ALT = "Fire Trap", "active_skill_base_all_damage_%_to_gain_as_chaos_vs_engulfed_enemies"
AWT_ALT = "totems_attack_speed_+%_per_active_totem"
ANVIL_ALT, ANVIL_BASE = "anvil_physical_damage_%_as_fire_if_ignited", 50.0
GRIM_ALT = "skill_buff_grants_critical_strike_chance_+%_while_not_at_maximum_darkness"
GRIM_CONSUME = "skill_buff_grants_skills_count_as_consuming_darkness_amount_+%"
VIPER_ALT = "viper_bite_%_chance_to_summon_additional_snake"
VOLLEY, VOLLEY_POISONED = "Pestilent Volley", "pestilent_volley_explosion_radius_+_if_target_poisoned"
DETONATE, CALCULATED = "Detonate", "Calculated Traps"
DETONATE_DAMAGE, DETONATE_AREA = "machinations_damage_+%_final", "machinations_area_of_effect_+%_final"


def own_stat(build: Any, name: str, stat: str) -> float:
    """The build's own value of one skill's `stat` (its alternate quality in it only while the node is on); 0 without the skill."""
    from builder.search.models import number

    try:
        rows = build.call("activeSkills", levelStats=[name])["skills"]
    except Exception:  # noqa: BLE001 (a stand-in build)
        return 0.0
    return max((number((r.get("levelStats") or {}).get(stat)) for r in rows if r.get("name") == name and not r.get("disabled")),
               default=0.0)


# --- Ancestral Warrior Totem's totems (TRAIN193A D and G, 24 Dec; an OVERCOUNT without charges, an UNDERCOUNT with them) -------------------
# AncestralWarriorTotemPlayer: "Consume 3 Endurance Charges to Raise a Totem" (active_skill_requires_X_endurance_charges 3), 8 s
# (base_totem_duration), at most 10 (non_modifiable_totem_limit); the same on games 27491293 and 27643583. PoB counts the attacks of ONE totem
# whatever charges the build makes, and its "per Summoned Totem" takes the limit, 10. Now: the totems the build keeps up, from the
# Endurance Charges that reach the totem (conditions.charges_reaching: every source, what other skills spend taken out), or the build's own
# lines before the charge model has run. With none: no totem, 0. Ancestral Bond's "No Charge requirement": the limit its Spirit pays for.
# A totem's own hits make you no charge (conditions.TOTEM_TYPES; R61-9), Boneshatter's Heavy Stuns included.
WARRIOR, WARRIOR_CHARGES, WARRIOR_ENTRY = "Ancestral Warrior Totem", 3, "model-missing6-warrior-totems"
AILMENT_USES = "ailment_uses"  # (models.AILMENT_USES once fix-193b is joined: a note's own share of PoB's uses for an ailment)


def warrior_asks(build: Any, uses: float) -> float:
    """Endurance Charges a second the totem asks for: 3 a placement, at the placements that keep its totems up (the last round's), or
    `uses` where they aren't known yet."""
    kept = getattr(build, "warrior_places", None)
    return WARRIOR_CHARGES * (kept if kept is not None else max(uses, 0.0))


def warrior_supply(build: Any, texts: list[str], stats: dict) -> tuple[float, str]:
    """(Endurance Charges a second that reach the totem, how)."""
    from builder.search import conditions, models

    if ((getattr(build, "charge_wanted", None) or {}).get("Endurance") or {}).get(WARRIOR):
        return conditions.charges_reaching(build, "Endurance", WARRIOR)
    return models.totem_charge_supply(stats, texts, "Endurance")


def warrior_kept(build: Any, found: list, main: Any, texts: list[str], totem: Any = None) -> dict | None:
    """{"up": totems kept up on average, "places": placements a second, "asks": placements a second at the limit, "how"} of one Ancestral
    Warrior Totem (`totem`; the main group's first); None without one. Beside another main skill it keeps one placed, as every side
    totem."""
    from builder.search import bank, models, packs
    from builder.search.models import number

    held = [s for s in found or [] if s.name == WARRIOR and s.group is not None and s.totem_limit > 0]
    at_main = getattr(main, "group", None)
    totem = totem or next((s for s in held if s.group == at_main), held[0] if held else None)
    if totem is None:
        return None
    own, group = totem.group == at_main, next((g for g in build.groups() if g["index"] == totem.group), {})
    at = next((i for i, x in enumerate(group.get("skills") or [], start=1) if x["name"] == WARRIOR), 1)
    row = next(iter(build.call("useRates", indices=[totem.group], actives=[at])["rates"]), None) or {}
    lasts, placing = number(row.get("totemDuration")), number(row.get("totemPlacementTime"))
    stats = build.call("stats", fields=["EnduranceChargesMax", "EnduranceCharges", "EnduranceChargesDuration", "SpiritUnreserved"])
    one = any(number(s.support_stats.get(models.TOTEM_ONE_STAT)) > 0 for s in found if s.group == totem.group)
    others = len({s.name for s in found if s.totem_limit > 0 and s.name != WARRIOR})
    most = 1.0 if one or not own else max(models.spirit_totem_limit(totem, texts)[0] - others, 1.0)
    free = any(models.ANCESTRAL_BOND_FREE.match(t.strip()) for t in texts)
    if free and (fits := models.bond_totem_spirit(stats, totem, texts)[0]) is not None:
        most = min(most, float(fits))
    up, _, how = models.totems_kept(most, 1 / placing if placing > 0 else 0.0, lasts,
                                    None if free else warrior_supply(build, texts, stats), WARRIOR_CHARGES)
    if own and lasts > 0 and not free and not packs.is_mapping_build(build):  # (the charges carried in from the map)
        add, add_how = models.spell_totem_start({**stats, "_fight_on": bank.fight_on(build, stats)}, int(most), up, lasts,
                                                ("Endurance",), WARRIOR_CHARGES)
        up, how = min(most, up + add), how + add_how
    return {"up": up, "places": up / lasts if lasts > 0 else 0.0, "how": how,
            "asks": min(most / lasts, 1 / placing if placing > 0 else math.inf) if lasts > 0 else 0.0}


def warrior_totems(build: Any, found: list, main: Any, texts: list[str], forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the Attacks an Ancestral Warrior Totem uses, at the totems kept up in place of PoB's one, and its alternate
    quality for those totems in place of PoB's limit."""
    from builder.search import models
    from builder.search.models import number

    build.warrior_places, build.warrior_paid = None, {}  # (warrior_paid: group -> placements a second its charges pay for)
    if not rules10.on() or WARRIOR_ENTRY in forbidden:
        return [], []
    mods, notes = [], []
    for totem in (s for s in found or [] if s.name == WARRIOR and s.group is not None and s.totem_limit > 0):
        used = [s for s in found if s.group == totem.group and s.attack and s.name != WARRIOR]
        kept = warrior_kept(build, found, main, texts, totem) if used else None
        if kept is None:
            continue
        up = kept["up"]
        build.warrior_places = (build.warrior_places or 0.0) + kept["asks"]
        build.warrior_paid[totem.group] = kept["places"]
        haste = 0.0 if ALT_ENTRY in forbidden else number(totem.level_stats.get(AWT_ALT))
        for s in used:
            lines = []
            if up <= 0:
                lines.append(models.line("1% more Damage", -100.0, skill=s.name, tag=WARRIOR_ENTRY))
            elif abs(up - 1) > 1e-9:
                lines.append(models.line("1% more Attack and Cast Speed", 100 * (up - 1), skill=s.name, tag=WARRIOR_ENTRY))
            if haste * up > 0:
                lines.append(models.line("1% increased Attack Speed", haste * up, skill=s.name, tag=ALT_ENTRY))
            mods += [{**m, "group": totem.group} for m in lines]
        names = ", ".join(s.name for s in used)
        notes.append({
            "label": f"{WARRIOR}: totems up ({names})*", "value": round(up, 2), "confidence": "MEDIUM", "entry": WARRIOR_ENTRY,
            "basis": (f"PoB counts one totem's {names} whatever Endurance Charges the build makes; {kept['how']}. Counted as attack speed: "
                      "several totems' Ignites don't add up" + ("; no totem, no damage" if up <= 0 else "")),
            "play": (f"Raise a totem whenever you hold 3 Endurance Charges: {up:.2g} up on average. Without charges: none." if up > 0 else
                     f"{WARRIOR} needs 3 Endurance Charges a totem, and the build makes none: add a source of them.")})
        if haste > 0:
            notes.append({"label": f"{WARRIOR}: Attack Speed a Summoned Totem (alternate quality)*", "value": f"{haste * up:.1f}%",
                          "confidence": "MEDIUM", "entry": ALT_ENTRY,
                          "basis": f"{haste:g}% increased Attack Speed for {names} for each of the {up:.2f} totems up (not PoB's limit)"})
    return mods, notes


def anvil_alternate(anvil: dict) -> float:
    """More % of the Shockwave's Physical as extra Fire on an Ignited Anvil than the skill's own 50."""
    from builder.search.models import number

    return max(number((anvil.get("levelStats") or {}).get(ANVIL_ALT)) - ANVIL_BASE, 0.0)


def below_maximum(gained: float, most: float) -> float:
    """Share of an Ambush cycle spent below maximum Darkness when it brings `gained` evenly and the Ambush spends it all."""
    return 1.0 if gained <= most or gained <= 0 else max(most, 0.0) / gained


def grim_crit(build: Any, main_name: str, gained: float, most: float) -> list[dict]:
    """Grim Bargain's alternate quality on an Ambushing build's main skill."""
    from builder.search import models

    each = own_stat(build, "Grim Bargain", GRIM_ALT)
    return [models.raw_mod("CritChance", "INC", each * below_maximum(gained, most), main_name, tag=ALT_ENTRY)] if each > 0 else []


def volley_targets(radius: float, wider: float, poisoned: float, projectiles: float) -> float:
    """More monsters of a pack a use reaches when the explosions on Poisoned ones are `wider` m larger (metres)."""
    from builder.search import objective

    room = objective.PACK_RADIUS / 10
    more = min((radius + wider) / room, 1.0) ** 2 - min(radius / room, 1.0) ** 2
    return max(projectiles, 1.0) * (objective.PACK_SIZE - 1) * max(more, 0.0) * min(max(poisoned, 0.0), 1.0)


def alternates(build: Any, main: Any, stats: dict, engulfed: tuple | None, groups: list[dict], forbidden=frozenset()
               ) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Fire Trap's, Pestilent Volley's and Detonate's rows of the list above, for the main skill."""
    from builder.search import models, packs
    from builder.search.models import number

    if main is None or not rules10.on() or ALT_ENTRY in forbidden:
        return [], []
    mods, notes = [], []
    if main.name == FIRE_TRAP and (gain := own_stat(build, FIRE_TRAP, FIRE_TRAP_ALT)) > 0:
        share = min(max(number((engulfed or (0.0,))[0]), 0.0), 1.0)
        if share > 0:
            mods.append(models.raw_mod("DamageGainAsChaos", "BASE", gain * share, main.name, tag=ALT_ENTRY))
        notes.append({"label": "Fire Trap: extra Chaos damage on Engulfed targets (alternate quality)*",
                      "value": f"{gain * share:.1f}%", "confidence": "LOW-MEDIUM", "entry": ALT_ENTRY,
                      "basis": (f"{gain:g}% of its damage gained as Chaos while the target is Engulfed in Darkness: {share:.0%} of the "
                                f"fight ({(engulfed or (0, 'nothing of the build Engulfs it'))[1] or 'nothing of the build Engulfs it'})"),
                      "play": f"Engulf the target in Darkness before its Fire Traps go off: {gain:g}% more as Chaos then, 0 otherwise"})
    if main.name == VOLLEY and packs.is_mapping_build(build) and (wider := own_stat(build, VOLLEY, VOLLEY_POISONED) / 10) > 0:
        poisoned = number((getattr(build, "ailment_uptimes", None) or {}).get("Poisoned"))
        extra = volley_targets(number(stats.get("AreaOfEffectRadius")) / 10, wider, poisoned, number(stats.get("ProjectileCount")))
        notes.append({"label": "Pestilent Volley: wider explosions on Poisoned monsters*", "value": f"+{extra:.1f} monsters a use",
                      "confidence": "LOW", "entry": ALT_ENTRY, PACK_TARGETS: extra,
                      "basis": (f"a knife in a Poisoned target explodes {wider:g} m wider (its knives can't Poison: your other skills "
                                f"do, {poisoned:.0%} of the time); 0 on a lone boss, which one explosion hits anyway"),
                      "play": "Poison the pack with another skill first, then fire the volley into it: wider blasts; without Poison: 0"})
    if packs.is_mapping_build(build):
        notes += pack_alternates(build, main, groups)
    held = {x.get("name") for g in groups if g.get("enabled") is not False for x in g.get("gems") or [] if x.get("enabled", True)}
    own = next(({x.get("name") for x in g.get("gems") or [] if x.get("enabled", True)} for g in groups
                if g.get("index") == getattr(main, "group", None)), set())
    if DETONATE in held and CALCULATED in own:
        damage, area = own_stat(build, DETONATE, DETONATE_DAMAGE), own_stat(build, DETONATE, DETONATE_AREA)
        if damage > 0:
            mods.append(models.raw_mod("Damage", "MORE", damage, main.name, tag=ALT_ENTRY))
        if area > 0:
            mods.append(models.raw_mod("AreaOfEffect", "MORE", area, main.name, tag=ALT_ENTRY))
        if damage > 0 or area > 0:
            notes.append({"label": "Detonate: the Traps it triggers*", "value": f"{area:g}% more area, {damage:g}% more damage",
                          "confidence": "LOW", "entry": ALT_ENTRY,
                          "basis": (f"{main.name}'s traps wait for a Detonator ({CALCULATED}); the ones Detonate triggers get its {area:g}% "
                                    f"more area (its level) and {damage:g}% more damage (alternate quality). LOW: every trap as triggered "
                                    "by Detonate, not another Detonator"),
                          "play": "Place the traps, then Detonate them. Set off by another Detonator: neither bonus"})
    return mods, notes


# (U96, the second half) The 82 alternate qualities our code NAMES, each checked for a reader of the skill's own value: 54 read it
# (COVU4, COVU5 and COV76's sweep and later models), Conductivity's and the other Curses' through curse_alt_delays. Typed at the plain
# number before, read now: Ball Lightning's, Fireball's and Frostbolt's 10% chance of 8 more projectiles in a circle (packs; 0 on a
# lone boss, R32-2), Tempest Flurry's 2 more targets for its Final Strike (packs), Thrashing Vines' 20% more while Overgrown, Sunder's
# 10% stronger Sundered Armour, Sand Scour's and Gladiator's Prowess' 4th Sand Disk, Electrocution Trap's and Weaver Trap's Rearm
# chance, Ghost Dance's 4th Shroud, Jagged Edge's 4 s, Scrap Collector's 15%, Shock and Awe's Glory, a second Tornado, a hired
# companion's Life. Left, each with its reason: Blink's and Shield Charge's distance (no damage read from it), Entangle's 4 Fissures
# (its ledger entry: a boss holds 3 vines whatever the Fissures), Contingency Plan's 2 Trap Limit (no reader of a Trap Limit there),
# Tornado Shot's 2 (tornado_copy_model prices each vortex by itself), Spearfield's 20 spears (a use makes fewer than its 70: read only
# as the low side of Delayed Reaction), Frozen Locus' second crystal (read for a side one), Blade Vortex's 30% (only past one Impale an
# Extraction, which its model doesn't count: the older gap), the Demon Magus' 10% cheaper spells (its costs are an older gap).
NOVA_ALT, NOVA_ALT_SKILLS = "spell_skill_%_chance_to_fire_8_additional_projectiles_in_nova", ("Ball Lightning", "Fireball", "Frostbolt")
FLURRY, FLURRY_ALT = "Tempest Flurry", "final_strike_number_of_spirit_strikes"
WET_ALT, DISK_ALT = "plant_skill_damage_+%_final_when_wet", "sand_disk_base_number_of_disks_to_create"
SUNDER_ALT, SHARD_MS = "sunder_armor_break_extra_magnitude", "skill_buff_grants_jagged_edge_base_buff_duration_ms"
SCRAP_ALT = "surpassing_chance_%_to_gain_x_scrap_part_remnants_on_grenade_or_trap_detonation"
AWE_GLORY = "active_skill_hundred_times_generates_glory_per_shock"


def wet_more(build: Any) -> dict[str, float]:
    """{plant skill: its own % more damage while Overgrown} of the build's plant skills."""
    from builder.search import models

    held = {x.get("name") for g in build.groups() or [] for x in g.get("gems") or []} & set(models.OVERGROWN_MORE)
    return {name: own_stat(build, name, WET_ALT) for name in sorted(held)}


def more_disks(build: Any, name: str) -> float:
    """Sand Disks a Frenzy use of `name` makes past mechr1.FRENZY_DISKS' count."""
    from builder.search import mechr1

    base = mechr1.FRENZY_DISKS.get(name, (0.0,))[0]
    return max(own_stat(build, name, DISK_ALT) - base, 0.0) if base else 0.0


def final_strike_share(sets: list[dict], name: str = FLURRY) -> float:
    """The Final Strike's share of one combo's damage, from the bridge's setRates."""
    from builder.search import models
    from builder.search.models import number

    steps = models.COMBO_SEQUENCES.get(name) or ()
    use = {s.get("label"): number(s.get("TotalDPS")) / number(s.get("Speed")) for s in sets or () if number(s.get("Speed")) > 0}
    whole = sum(use.get(label, 0.0) * models.COMBO_STRIKES.get((name, label), 1) for label in steps)
    return use.get(steps[-1], 0.0) / whole if steps and whole > 0 else 0.0


def pack_alternates(build: Any, main: Any, groups: list[dict]) -> list[dict]:
    """Notes of the alternate qualities that reach more of a map pack: the circle of 8 projectiles, the Final Strike's targets."""
    if main.name in NOVA_ALT_SKILLS and (chance := own_stat(build, main.name, NOVA_ALT) / 100) > 0:
        extra = 8 * chance * NOVA_FACING
        return [{"label": f"{main.name}: 8 more projectiles in a circle (alternate quality)*", "value": f"+{extra:.2f} projectiles a cast",
                 "confidence": "LOW", "entry": ALT_ENTRY, PACK_PROJECTILES: extra,
                 "basis": (f"{chance:.0%} of the casts fire 8 more in a circle; {NOVA_FACING:.0%} of them go into the pack; 0 on a lone "
                           "boss, which a circle misses")}]
    if main.name == FLURRY and (targets := own_stat(build, FLURRY, FLURRY_ALT)) > 0:
        group = next((g for g in groups if g.get("index") == getattr(main, "group", None)), None) or {}
        share = final_strike_share(build.call("setRates", index=group.get("index"), active=group.get("mainActiveSkill") or 1).get("sets"))
        return [{"label": f"{FLURRY}: its Final Strike's {targets:g} more targets (alternate quality)*",
                 "value": f"+{targets * share:.2f} monsters a use", "confidence": "LOW", "entry": ALT_ENTRY, PACK_TARGETS: targets * share,
                 "basis": f"the Final Strike is {share:.0%} of a combo's damage; {targets:g} more nearby monsters take it; 0 on a lone boss"}]
    return []


# --- U107: a skill that needs a Corpse each use, as the main skill on a map ----------------------------------------------------------------
# (TRAIN193A on real PoB, 24 Dec; an UNDERCOUNT to 0, on main too) Detonate Dead, Volatile Dead and Bitter Dead scored 0 on a map: the
# kills came from the main skill's own damage, that damage needs Corpses, and Corpses need kills. The first kills are the build's other
# damage's (Full DPS less the main's own entries, and what is worked out outside PoB). Every kill leaves a Corpse, each Corpse is one use
# at PoB's damage a use, and that kills more. first_kills plays that round after round from the other damage alone, so it stops at the
# LEAST pace that keeps itself up; with no other damage and no Corpse source of its own it is 0, and the note says so. LOW: one Corpse a
# monster; the other damage hits one monster at a time; "Enemies killed by your Hits are destroyed" isn't taken off here (it is where the
# Corpses are shared out: models.corpse_supply).
FIRST_KILL_ROUNDS = 200


def corpse_user(main: Any, found: Any) -> tuple[Any, float] | None:
    """(the main skill, its share of the Corpses) where it needs one each use; None otherwise."""
    from builder.search import models

    if not rules10.on() or main is None or not main.corpses or main.name in models.CORPSE_OPTIONAL:
        return None
    users = {s.name for s in found if s.corpses and not s.wrong_weapon} - set(models.CORPSE_OPTIONAL)
    return main, 1 / max(len(users), 1)


def other_damage(build: Any, stats: dict, main_name: str) -> float:
    """Path of Building's Full DPS less the main skill's own entries, each at the scale the objective scores it at."""
    from builder.search import models, objective
    from builder.search.models import number

    goal = getattr(build, "objective", None)
    scales, press = getattr(goal, "entry_scales", None) or {}, getattr(goal, "press_scales", None) or {}
    rest = 0.0
    for e in build.call("stats", fields=["SkillDPS"]).get("SkillDPS") or []:
        name, source = e.get("name"), e.get("source")
        if main_name in (name, source):
            continue
        dps = number(e.get("dps")) * models.entry_count(e.get("count"))
        if not source and name == objective.POOLED_DOT:  # (pooled: every skill's, the main's own taken out)
            dps -= number(stats.get("TotalDotDPS"))
        rest += max(dps, 0.0) * number(scales.get(name, 1.0)) * number(press.get(models.press_key(name, source), 1.0))
    return rest


def first_kills(build: Any, stats: dict, main: Any, share: float) -> tuple[dict, str]:
    """(`stats` with the damage the kills are worked out from, how) for a main skill that needs a Corpse each use."""
    from builder.search import objective, packs
    from builder.search.models import number

    goal = getattr(build, "objective", None)
    rest = max(number(getattr(goal, "added_dps", 0.0)), 0.0) + other_damage(build, stats, main.name)
    each, most = number(stats.get("AverageDamage")), 1 / (main.cast_time or 1.0)
    own = max(number(getattr(build, "corpses_of_its_own", 0.0)), 0.0)  # (Sacrifice's: a round behind)
    seen = {**stats, "ShowAverage": 0, "Minion.CombinedDPS": 0.0, "Minion.ShowAverage": 0, packs.USE_SHARE: None}
    targets = objective.clear_estimate(seen, 1.0)["targets"]
    uses = min(own * share, most)
    for _ in range(FIRST_KILL_ROUNDS):
        seen = {**seen, "CombinedDPS": rest / targets + uses * each, "Speed": max(uses, 1.0)}
        cycle = packs.clear_cycle(seen)
        now = min(((cycle["kills"] if cycle else 0.0) + own) * share, most)
        if now - uses <= 1e-6 * most:
            break
        uses = now
    if seen["CombinedDPS"] <= 0:
        return seen, (f"; {main.name} needs a Corpse each use, and nothing else in the build kills the first monster: 0. Add a skill that "
                      "kills without a Corpse")
    return seen, (f"; {main.name} needs a Corpse each use: the first ones come from {rest:,.0f} DPS of your other damage"
                  + (f" and {own:.2f} a second of your own" if own > 0 else "")
                  + f", then each kill's Corpse is another use: {uses:.2f} a second (LOW)")


# --- What the real run found on this branch (TRAIN193A, 24 Dec) --------------------------------------------------------------------------
LEAST_TIME = 0.005  # (a main skill with less of your time than this isn't cast)


def own_time(build: Any, main: Any) -> float:
    """The share of your time the main skill gets beside the pressed ones (assumptions.main_time_share); 1 where nothing reads it."""
    from builder.search import assumptions

    try:
        return min(max(assumptions.main_time_share(build, main), 0.0), 1.0)
    except (AttributeError, TypeError, KeyError):  # (a stand-in build)
        return 1.0


def pack_in_presence(presence: float) -> tuple[float, str]:
    """(the share of a map pack inside your Presence of `presence` metres, how): you stand in the pack, as every one comes to you.
    No distance to a pack is modelled (checked: packs.py, missing4.py, this file), so a build that shoots packs from afar reads too
    high (LOW)."""
    from builder.search import objective

    room = objective.PACK_RADIUS / 10
    share = min(max(presence, 0.0) / room, 1.0) ** 2
    return share, f"your {presence:.1f} m Presence over a pack {room:g} m round that you stand in: LOW"


# --- U154, U155: the Shades your dodge rolls leave in a map pack ------------------------------------------------------------
# Void Illusion and Shadow Illusion (Gloomform): "creates a short-lived Shade whenever you dodge roll. Shades created this way have
# 1 Life, and Trigger an explosion if destroyed by an enemy Hit" (ActiveSkills, 27643583; poe2db, as the manager's
# EXPLODING_CLONES_25DEC.md read it): 2 s, a
# cooldown of 4 s with 3 stored uses, the explosion within 3 m. models.void_illusion_model reads a boss's uses alone, so on a map,
# where a pack hits several times a second, the blasts were a boss's, on one monster (an UNDERCOUNT). Here the clear score's pack is
# played monster by monster: you roll as you meet it, once for each use the cooldown gave back on the way, and again as it comes
# back; each roll takes its time off the main skill; every monster hits at its own pace (packs.MONSTER_HIT_EVERY; the melee ones
# after packs.APPROACH_S) and picks among you and the Shades that stand ("Enemies cannot distinguish between you and your Shades",
# KeywordPopups Shade; evenly: LOW); a Shade that is hit explodes on the monster that hit it and what stands near that one.
# Volatile Shades (U155; "causing them to Trigger an explosion on death", requires CreatesShades, which both spawn skills carry):
# its smaller blast for every Shade that ends, one that runs out too (the reading Shroud's already has: UNVERIFIED; the manager's
# EXPLODING_CLONES_25DEC.md, open point 2). Prospero's Due: its additional Shades explode as the one that made them (UNVERIFIED, open
# point 1; the row without). Not read: a Shade that draws hits off you.
MAP_SHADES_ENTRY = "model-missing6-map-shades"
SHADE_STORED, SHADE_DRAWS, SHADE_BLAST, VOLATILE_BLAST = 3.0, 4, 3.0, 1.6


def _shade_fight(near: tuple, seed: int, life: float, damage: float, targets: float, uses: float, plan: tuple, every: float,
                 shades: tuple, limit: int) -> tuple[float, int, int]:
    """One pack: (seconds until its last monster dies, Shades made, Shades an enemy destroyed). `plan`: (s until the first roll,
    rolls the cooldown has ready then, the cooldown, a roll's s, the s it takes off the main skill); () = you never roll.
    `shades`: what one roll leaves, each (blast, its m, s it stands, a second blast whenever it ends, its m, how many of it, and True
    where that second one needs an enemy's hit).
    Every monster has its own draws, so the same pack hits alike whatever the build does."""
    from builder.search import packs

    n = len(PACK_LIVES)
    left, alive = [life * x for x in PACK_LIVES], set(range(n))
    draws, aim, own = [random.Random(f"{seed}/{i}") for i in range(n)], random.Random(f"{seed}/aim"), random.Random(f"{seed}/you")
    queue, order, standing = [], itertools.count(), {}
    made = destroyed = 0
    cooldown = roll = busy = 0.0
    free = 1.0 / uses  # when the main's next use lands

    def at(when: float, what: str, item: int = 0) -> None:
        heapq.heappush(queue, (when, next(order), what, item))

    def hurt(j: int, worth: float) -> None:
        left[j] -= worth
        if left[j] <= 1e-9:
            alive.discard(j)

    def blast(i: int, worth: float, metres: float) -> None:
        for j in (i, *(j for gone, j in near[i] if gone <= metres)):
            if j in alive:
                hurt(j, worth)

    def ends(shade: int, by: int | None) -> None:
        worth, metres, _, second, second_m, _, *needs_hit = standing.pop(shade)
        if by is None and any(needs_hit):
            return
        beside = by if by is not None else min(alive, default=None)
        if by is not None:
            blast(by, worth, metres)
        if second > 0 and beside is not None:
            blast(beside, second, second_m)

    for i, d in enumerate(draws):
        at((0.0 if d.random() < packs.RANGED_SHARE else packs.APPROACH_S) + d.random() * every, "hit", i)
    at(free, "use")
    if plan:
        wait, ready, cooldown, roll, busy = plan
        first = int(ready) + (own.random() < ready % 1)
        for k in range(first):
            at(wait + k * roll, "roll")
        if cooldown > 0:
            at(max(wait + first * roll, own.random() * cooldown), "roll", 1)
    t = 0.0
    for _ in range(20 * EVENTS):
        if not alive:
            break
        t, _, what, item = heapq.heappop(queue)
        if what == "use":
            if t < free - 1e-9:
                at(free, "use")
                continue
            weakest = min(alive, key=lambda i: (left[i], i))
            reach = int(targets) + (aim.random() < targets % 1)
            for j in (weakest, *[j for _, j in near[weakest] if j in alive][: reach - 1]):
                hurt(j, damage / uses)
            free = t + 1.0 / uses
            at(free, "use")
        elif what == "roll":
            free += busy
            for sort in shades:
                for _ in range(int(sort[5]) + (own.random() < sort[5] % 1)):
                    made += 1
                    standing[made] = sort
                    if sort[2] < math.inf:
                        at(t + sort[2], "ends", made)
                    if len(standing) > limit:
                        ends(min(standing), None)
            if item:
                at(t + max(cooldown, roll), "roll", 1)
        elif what == "ends":
            if item in standing:
                ends(item, None)
        elif item in alive:  # (a hit)
            pick = int(draws[item].random() * (1 + len(standing)))
            if pick:
                destroyed += 1
                ends(list(standing)[pick - 1], item)
            at(t + every, "hit", item)
    if alive:  # (a build too weak to finish it in the events played: as fast on)
        done = 1 - sum(max(left[i], 0.0) for i in alive) / (life * sum(PACK_LIVES))
        t = t / done if done > 1e-9 else math.inf
    return t, made, destroyed


@number_cache(maxsize=512)
def _shade_packs(life: float, radius: float, damage: float, targets: float, uses: float, plan: tuple, every: float, shades: tuple,
                 limit: int) -> tuple[float, float, float]:
    """_shade_fight's mean over the layouts, SHADE_DRAWS packs each."""
    runs = [_shade_fight(near, LAYOUTS * k + i, life, damage, targets, uses, plan, every, shades, limit)
            for i, near in enumerate(_layouts(radius)) for k in range(SHADE_DRAWS)]
    return tuple(sum(r[x] for r in runs) / len(runs) for x in range(3))


def shade_packs(damage: float, targets: float, uses: float, walk: float, cooldown: float, roll: float, busy: float, every: float,
                shades: tuple, limit: int) -> tuple[float, float, float, float, float]:
    """(seconds a pack takes without a roll, with the rolls that pay, the s you wait before the first, Shades made, Shades
    destroyed a pack) on the clear score's pack; the first number twice, and no Shades, where no roll pays. `walk`: s from one
    pack to the next, on which the cooldown gives uses back."""
    from builder.search import objective, packs

    def short(x):
        return tuple(map(short, x)) if isinstance(x, tuple) else float(f"{x:.3g}") if math.isfinite(x) else x
    life = objective.MONSTER_LIFE / (sum(PACK_LIVES) / len(PACK_LIVES))
    fixed = (short(life), objective.PACK_RADIUS / 10, short(damage), round(min(max(targets, 1.0), 8.0), 1), short(max(uses, 1e-3)))
    ready = min(walk / cooldown, SHADE_STORED) if cooldown > 0 else SHADE_STORED
    bare = _shade_packs(*fixed, (), short(every), (), limit)[0]
    best = (bare, 0.0, 0.0, 0.0)
    for wait in (0.0, packs.APPROACH_S):
        got = _shade_packs(*fixed, short((wait, ready, cooldown, roll, busy)), short(every), short(shades), limit)
        if got[0] < best[0]:
            best = (got[0], wait, got[1], got[2])
    return (bare, *best)


def illusion_part(build: Any, group: dict, row: dict, blast: float, hit: dict, seconds: float, name: str) -> dict:
    """What one of models.ILLUSIONS leaves a roll: its blast and metres, its s, its cooldown, Volatile Shades' own blast."""
    from builder.preview import skills as preview_skills
    from builder.preview import supports
    from builder.search.models import number

    second, second_m = 0.0, 0.0
    if rules10.on() and any(g.get("name") == supports.VOLATILE and g.get("enabled", True) for g in group.get("gems") or ()):
        second = supports.shade_blast(build, group)
        try:
            own = preview_skills._rows(build, group, supports.SHADE_EXPLOSION) or {}
        except Exception:  # (a stand-in build)
            own = {}
        second_m = number(own.get("areaRadius")) / 10 or VOLATILE_BLAST
    return {"name": name, "blast": blast, "metres": number(hit.get("areaRadius")) / 10 or SHADE_BLAST, "seconds": seconds,
            "cooldown": number(row.get("cooldown")), "second": second, "second_m": second_m}


def additional_shades(build: Any) -> tuple[float, str]:
    """(Prospero's Due's additional Shades a creation, how): the charge model's, a round behind; (0, "") without it."""
    from builder.preview import stealth

    try:
        texts = [str(e.get("text") or "") for e in build.call("sourceLines")["lines"]]
    except Exception:  # (a stand-in build)
        return 0.0, ""
    return stealth.prospero_extra(build, texts) if rules10.on() else (0.0, "")


def shade_flow(build: Any) -> tuple[float, float, str] | None:
    """(Shades the build creates a second, those that end a second, how): the Stealth model's (build.shade_flow) and those of its
    dodge rolls (build.roll_shades); None with neither."""
    flows = [f for f in (getattr(build, "shade_flow", None), getattr(build, "roll_shades", None)) if f and f[0] > 0]
    return (sum(f[0] for f in flows), sum(f[1] for f in flows), "; ".join(f[2] for f in flows)) if flows else None


def lingering_on_packs(monsters: float, roll: float, every: float) -> float:
    """The share of Lingering Illusion's copies a map pack destroys: a copy draws no hits, so only a hit that was meant for you as
    you rolled lands on it (models.DODGED_ON_COPY of them), `monsters` around you each hitting every `every` s."""
    from builder.search import models

    return 1 - math.exp(-models.DODGED_ON_COPY * max(monsters, 0.0) * roll / every) if every > 0 else 0.0


def _slowed(stats: dict, build: Any) -> float:
    """How much longer your Slows make a monster's hits take (packs.landed's reading)."""
    from builder.search import bosses
    from builder.search.models import number

    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    scored = number(stats.get("enemySkillTime"))
    return max(scored / bosses.defence_hit_every(boss), 1e-9) if scored > 0 else 1.0


def shades_on_packs(build: Any, main: Any, chains: float = 0.0, forbidden=frozenset()) -> tuple[float, list[dict]]:
    """(chains to add to build.cond_chains, notes) of the Shades your dodge rolls leave in a map pack (build.shade_parts, what
    assumptions.void_illusion read). On a mapping request it sets build.roll_shades (shade_flow) and build.map_rolls: (rolls a
    second, the share of Lingering Illusion's copies destroyed, how), models.lingering_illusion_rate's."""
    from builder.preview import stealth
    from builder.search import assumptions, objective, packs
    from builder.search.models import number

    mapping = packs.is_mapping_build(build)
    build.map_rolls = None  # (off a map too: a Balanced search's other side may have left it)
    if mapping:
        build.roll_shades = None
    got = getattr(build, "shade_parts", None)
    if not got or not rules10.on() or not clears(build) or MAP_SHADES_ENTRY in forbidden or main is None:
        return 0.0, []
    parts, roll, charged, on_boss = got
    label, names = "Shades your dodge rolls leave in a map pack*", " and ".join(p["name"] for p in parts)
    fields = [p + f for p in ("", "Minion.") for f in (*packs.KILL_FIELDS, *objective.CLEAR_PARTS)]
    stats = {**build.call("stats", fields=[*dict.fromkeys(fields), "EffectiveMovementSpeedMod", packs.USE_SHARE, "enemySkillTime"]),
             "LedgerCondChains": chains}
    damage = objective.main_dps(stats)
    if damage <= 0:
        return 0.0, []
    if assumptions.no_rolls_chosen(build):
        return 0.0, [{"label": label, "value": 0, "confidence": "LOW", "entry": MAP_SHADES_ENTRY,
                      "basis": f"the build's own choice is not to dodge roll, so {names} leaves nothing: 0"}]
    score = objective.clear_estimate(stats, damage)
    uses, targets = max(number(score["uses_per_second"]), 1e-3), score["targets"]
    walk = objective.TRAVEL_SECONDS / max(number(score["movement_speed"]) or 1.0, 0.1)
    minion = objective.per_second(stats, "Minion.") > objective.per_second(stats)
    every, cooldown = packs.MONSTER_HIT_EVERY * _slowed(stats, build), max(p["cooldown"] for p in parts)
    limit, limit_how = stealth.shade_limit(build)
    extra, extra_how = additional_shades(build)
    busy = 0.0 if minion or charged else roll

    def played(more: float, second: bool = True, hits_alone: bool = False) -> tuple:
        shades = tuple((p["blast"], p["metres"], p["seconds"], p["second"] if second else 0.0, p["second_m"], 1.0 + more,
                        *((True,) if hits_alone else ())) for p in parts)
        return shade_packs(damage, targets, uses, walk, cooldown, roll, busy, every, shades, limit)

    bare, best, wait, made, destroyed = played(extra)
    size = objective.PACK_SIZE
    fight = size / targets * (objective.MONSTER_LIFE / damage + 1 / uses)
    seconds = fight * best / bare if 0 < bare < math.inf else fight
    what = "; ".join(f"{p['name']}'s {p['blast']:,.0f} within {p['metres']:.1f} m" + (
        f", Volatile Shades' {p['second']:,.0f} within {p['second_m']:.1f} m" if p["second"] > 0 else "") for p in parts)
    if best >= bare * (1 - 1e-6):
        return 0.0, [{"label": label, "value": "no faster", "confidence": "LOW", "entry": MAP_SHADES_ENTRY,
                      "basis": (f"{what}: every roll takes {roll:.2f} s off {main.name}, and a pack takes {fight:.2f} s without one; "
                                "no roll pays for its time"),
                      "play": f"Don't roll for {names} in map packs: {main.name} clears them faster alone."}]
    area = 1 + (size - 1) * (max(number(stats.get("AreaOfEffectRadius")), 0.0) / objective.PACK_RADIUS) ** 2
    # (a balanced search's clear score counts the boss's blasts, `on_boss`, already: as damage a target)
    counted = damage + (0.0 if mapping else on_boss)
    more_chains, more, reached = pack_credit(seconds, counted, targets, uses, not minion,
                                             max(number(stats.get("ProjectileCount")), 1.0) * area)
    rolls, cycle = made / (len(parts) * (1 + extra)), seconds + walk
    if mapping:
        build.roll_shades = (rolls * len(parts) / cycle, made / cycle, f"{rolls:.2f} dodge rolls a map pack, one each {cycle:.2f} s")
        around = size * (packs.RANGED_SHARE + (1 - packs.RANGED_SHARE) * (1.0 if wait >= packs.APPROACH_S else 0.5))
        build.map_rolls = (rolls / cycle, lingering_on_packs(around, roll, every),
                           f"{rolls:.2f} rolls a map pack for {names}, a pack each {cycle:.2f} s, {around:.1f} monsters around you")
    rows = []
    second = any(p["second"] > 0 for p in parts)
    if second:
        rows.append(f"without Volatile Shades {fight * played(extra, False)[1] / bare:.2f} s")
        rows.append(f"if only a Shade an enemy hits set it off {fight * played(extra, hits_alone=True)[1] / bare:.2f} s")
    if extra > 0:
        rows.append(f"without Prospero's Due's additional Shades {fight * played(0.0)[1] / bare:.2f} s")
    note = {
        "label": label, "value": f"a pack in {seconds:.2f} s, not {fight:.2f}", "confidence": "LOW", "entry": MAP_SHADES_ENTRY,
        "basis": (f"{what}. The clear score's pack of {size:g}, {objective.PACK_RADIUS / 10:g} m round, played monster by monster: "
                  f"{rolls:.1f} rolls a pack (a use each {cooldown:g} s, {SHADE_STORED:g} stored), {roll:.2f} s each"
                  + (f" off {main.name}" if busy > 0 else ", which cost your damage nothing (" + (
                      "your Minions fight on" if minion else "another model already counts those rolls' time") + ")")
                  + f"; {made:.1f} Shades, {destroyed:.1f} of them destroyed by the pack (each monster hits every {every:.2f} s and picks "
                  f"among you and your Shades evenly, LOW; {limit_how}); each blast lands on the monster that hit the Shade and what "
                  f"stands near it"
                  + ("; Volatile Shades goes off for every Shade that ends, one that runs out or that the Shade Limit pushes out too "
                     "(UNVERIFIED)" if second else "")
                  + (f"; {extra_how}, taken to explode like the first (UNVERIFIED)" if extra > 0 else "")
                  + (f". Counted as {reached:.1f} of {size:g} monsters reached (was {targets:.1f})" if more_chains > 0 else "")
                  + (f". Counted as +{more:,.0f} damage a target" if more > 0 else "")),
        "play": (("Let the pack reach you, then roll out of it" if wait > 0 else "Roll as you meet the pack")
                 + f", and again whenever {names} is ready: the monsters blow up your Shades among themselves. A pack takes "
                 f"{seconds:.2f} s; without rolling {fight:.2f} s" + "".join(f"; {r}" for r in rows) + ".")}
    if more > 0:
        note[objective.CLEAR_ADDED_NOTE] = more
    return more_chains, [note]


# --- A67-616, A67-617 (AUDIT112): the Shades of one roll share a boss's hits ---------------------------------------------------
# "At most one Shade a boss use" was asked for each Shade skill alone and as an average, and the Shade Limit wasn't asked on a boss at all:
# an OVERCOUNT as soon as a roll leaves more than one (Prospero's Due; Void Illusion beside Shadow Illusion, which was on main before). All
# of a roll's Shades stand in the same 2 s, so they share the few uses that come in them: with K = min(Shade Limit, the roll's Shades) and
# the uses at random in time, a roll loses the sum over j = 1..K of P(at least j uses while they stand). Where a Shade outlives the next roll
# (a long Duration, a short cooldown) the standing ones are followed from roll to roll: each use takes one of those that stand, any of them
# alike, a new Shade past the limit pushes the oldest out. `wide`: one use takes every Shade that stands (UNVERIFIED: a row).
POOL_ROLLS = 4  # a Shade that outlives this many rolls is followed as one that never runs out


def _pool_hits(states: dict, length: float, use_every: float, wide: bool) -> tuple[dict, float]:
    """({Shades that stand, by roll: chance} after `length` s of boss uses at random, the Shades they destroyed)."""
    mean, out, gone = length / use_every, {}, 0.0
    chance, rest, now = math.exp(-mean), 1.0, states
    for hits in range(1, 200):
        for state, p in now.items():
            out[state] = out.get(state, 0.0) + p * chance
        rest -= chance
        if rest <= 1e-12:
            break
        after: dict = {}
        for state, p in now.items():  # (one more use: `rest` of the time it comes)
            standing = sum(state)
            if not standing:
                after[state] = after.get(state, 0.0) + p
            elif wide:
                gone += p * rest * standing
                none = (0,) * len(state)
                after[none] = after.get(none, 0.0) + p
            else:
                gone += p * rest
                for i, n in enumerate(state):
                    if n:
                        left = (*state[:i], n - 1, *state[i + 1:])
                        after[left] = after.get(left, 0.0) + p * n / standing
        now = after
        chance *= mean / hits
        if len(now) == 1 and not sum(next(iter(now))):  # (nothing left to destroy)
            state = next(iter(now))
            out[state] = out.get(state, 0.0) + rest
            break
    return out, gone


@number_cache(maxsize=1024)
def _pool(gap: float, seconds: float, use_every: float, makes: tuple, limit: int, wide: bool) -> float:
    """Shades destroyed a roll. `makes`: per skill (Shades a creation, the share of rolls its cooldown lets it create at)."""
    counts = {0: 1.0}  # how many Shades one roll leaves: {n: chance}
    for per, share in makes:
        whole, part = int(per), per % 1
        own = {0: 1 - share, whole: share * (1 - part), whole + 1: share * part}
        mixed: dict = {}
        for a, p in counts.items():
            for b, q in own.items():
                if q > 1e-12:
                    mixed[a + b] = mixed.get(a + b, 0.0) + p * q
        counts = mixed
    lasting = seconds > POOL_ROLLS * gap  # (or it never runs out)
    rolls = 1 if lasting else max(math.ceil(seconds / gap - 1e-9), 1)
    first = gap if lasting else seconds - (rolls - 1) * gap  # s after a roll at which the oldest ones run out
    states, last = {(0,) * rolls: 1.0}, -1.0
    for _ in range(500):
        rolled: dict = {}
        for state, p in states.items():
            for n, q in counts.items():
                now = [state[0] + n] if lasting else [n, *state[:-1]]
                over = sum(now) - limit
                for i in range(len(now) - 1, -1, -1):  # (the oldest go first)
                    if over > 0:
                        cut = min(over, now[i])
                        now[i], over = now[i] - cut, over - cut
                rolled[tuple(now)] = rolled.get(tuple(now), 0.0) + p * q
        states, gone = _pool_hits(rolled, first, use_every, wide)
        if not lasting:
            after: dict = {}
            for state, p in states.items():  # (the oldest run out)
                after[(*state[:-1], 0)] = after.get((*state[:-1], 0), 0.0) + p
            states = after
            if gap - first > 1e-9:
                states, more = _pool_hits(states, gap - first, use_every, wide)
                gone += more
        if abs(gone - last) < 1e-9:
            break
        last = gone
    return gone


def shades_destroyed(gap: float, use_every: float, skills: tuple, limit: int, wide: bool = False) -> tuple[float, ...]:
    """Shades a boss destroys a second, by skill, for dodge rolls every `gap` s and boss uses every `use_every` s at random. `skills`: each
    (Shades a creation, its cooldown, the s its Shades stand). They stand together, so they share the uses and the Shade Limit; what is
    destroyed is shared out by how many of each stand and for how long. Zeros without rolls or uses."""
    if gap <= 0 or use_every <= 0 or limit <= 0 or not skills:
        return (0.0,) * len(skills)
    rates = [1 / max(gap, cooldown) for _, cooldown, _ in skills]
    every = 1 / max(rates)
    makes = tuple((round(max(per, 0.0), 4), round(rate * every, 4)) for (per, _, _), rate in zip(skills, rates))
    weights = [per * share * (1 - math.exp(-stands / use_every)) for (per, share), (_, _, stands) in zip(makes, skills)]
    if sum(weights) <= 0:
        return (0.0,) * len(skills)
    made = sum(per * share for per, share in makes)
    stands = sum(per * share * s for (per, share), (_, _, s) in zip(makes, skills)) / made  # (as a rule the same for both)
    total = _pool(round(every, 4), round(stands, 4), round(use_every, 4), makes, int(limit), wide) / every
    return tuple(total * w / sum(weights) for w in weights)


def boss_metres(build: Any, main: Any) -> float:
    """How far you stand from the boss's middle: Path of Building's enemyDistance (the conditions' choice), else the main skill's own."""
    from builder.search import conditions
    from builder.search.context import skill_types_of
    from builder.search.models import number

    try:
        asked = number((build.call("getConfig").get("input") or {}).get("enemyDistance")) / 10
    except Exception:  # (a stand-in build)
        asked = 0.0
    name = main.name if main is not None else ""
    ctx = getattr(build, "ctx", None)
    return asked or conditions.natural_distance(set(skill_types_of(ctx, name)) if ctx is not None and name else set(), name)


# --- U153: Gloomform's explosion when you are Hit while Sprinting ---------------------------------------------------------------
# Shadow Illusion (Gloomform): "The same explosion is also Triggered if you are Hit while Sprinting" (ActiveSkills shadow_illusion,
# 27643583; poe2db Shadow_Illusion). It is a skill of its own, ExplodeShadowIllusionSprintingPlayer ("Sprint Explosion"; our Path of
# Building overlay lacks it, checked: grep of its id over data/pob-data-1_0/game-27643583, so the Shade's row prices it): BaseMultiplier level by level the Shade's (116800 at 20), 3 m, the same increases for Shades. The export still gives it a 1 s
# cooldown; GGG, 1.0.1's notes (final text, 23 Dec): "it will still trigger with no cooldown", the tooltip was wrong (removed in Hotfix
# 3), and the withdrawn draft says damage you deal to yourself sets it off. Queen's Procession (the Ritualist's) Hits you each
# time its swarm Hits, every 0.3 s, and "damage you take from other sources while sprinting will not apply Heavy Stun or interrupt
# your sprinting": an explosion at each. Counted 0 before (an UNDERCOUNT, BIG).
# On a boss: in models.queens_procession_priced's bouts, for he stands within the 3 m of a build that circles through him (the turn
# rate is 300 a second, locust_sprint_turn_rate, read as degrees: a circle of about 1.2 m). Heartbound Loop's hits as your Minions die
# count too (KeywordPopups Hit: "Any damage that isn't damage over time is Hit damage"), at the deaths that go on while you sprint
# (MISSING11, A67-622: models.minion_died_alone; all of them before, most of which need a button: an OVERCOUNT). Every side skill you
# press stops as the main one does (A67-623, pressed_sides). Each explosion is an Attack Hit and Extracts one of the strong Impales the
# swarm leaves (A67-624; assumptions.impale). The boss's own hits on you: a row that counts 0 (boss_sets_it_off), an UNDERCOUNT.
# On a map: sprint_on_packs plays the clear score's pack: you sprint in from its edge, turn towards what is left, and each tick the
# swarm and the explosion hit what stands within their metres of you. A bout's ticks run on from pack to pack (the bar can't empty
# while you hold stacks), then 6 s with the main skill. Not counted: the pack's own hits on you (each one more explosion), the way
# between packs being shorter at a sprint, the swarm's Impales there: UNDERCOUNTS, named in the note.
# Without Queen's Procession (sprint_alone): "If you are Hit while Sprinting you will be Heavily Stunned, causing you to fall over"
# (KeywordPopups Sprint), so it counts for a build that can't be (Running Assault), at the boss's landed hits and Heartbound Loop's;
# for another build Heartbound Loop's explosions are a row: whether a hit you deal yourself trips you is UNVERIFIED (the export gives
# self_hits_apply_heavy_stun to Queen's Procession, which reads as if others don't: checked, every stat set of 27643583).
SPRINT_BLAST = "Sprint Explosion"
MAP_SPRINT_ENTRY, SPRINT_ENTRY = "model-missing6-sprint-packs", "model-missing6-sprint-explosion"
SPRINT_TURN = math.radians(300)
SWARM_METRES = 3.5


def sprint_blast(build: Any) -> tuple[float, tuple]:
    """(Gloomform's explosion, the Hits you deal to yourself that go on while you sprint and set it off: the Minion deaths Heartbound Loop
    turns into one each, models.minion_died_alone's, and Fireflower's burns, models.fireflower_feeds')."""
    from builder.search.models import number

    got = getattr(build, "sprint_blast", None)
    if not got:
        return 0.0, ()
    loop = tuple(getattr(build, "minion_died_alone", None) or ()) if number(getattr(build, "self_damage", 0.0)) > 0 else ()
    return got[0], (*loop, *(getattr(build, "fireflower_feeds", None) or ()))  # (U444)


def self_hits(build: Any, how: str) -> str:
    """(U444) The words for the Hits you deal to yourself in a Sprint (sprint_blast's), `how` their sources."""
    feeds = getattr(build, "fireflower_feeds", None) or ()
    return " ".join(x for x in (
        f"({how})" if how else "",
        "(Heartbound Loop as your Minions die: the deaths that need a button stop)" if "minions" in how.lower() or "Witchtoads" in how else "",
        "(each explosion that Ignites burns you again and sets off one more: not counted, no source says how many a second the game allows)"
        if feeds else "") if x)


def own_damage(build: Any, group: dict) -> dict | None:
    """(MISSING11, U181: an UNDERCOUNT) {"skills": PoB's names of the parts that deal it, "cooldown": whether its cooldown sets how often
    they hit} for a group whose damage reaches the score as a model's fixed added number, which no what-if moves: Queen's Procession's swarm (queens_swarm) and the illusions' explosions
    (sprint_blast, shade_parts). None for any other. The search ranks such a group's supports by that damage (Gems.own_rises): before,
    they all read 0 and the first the game text fitted went in."""
    from builder.search import models

    names = {g.get("name") for g in group.get("gems") or () if not g.get("support")}
    if models.QUEENS_PROCESSION in names and getattr(build, "queens_swarm", None):
        return {"skills": {models.QUEENS_PROCESSION}, "cooldown": True}
    held = names & set(models.ILLUSIONS)
    if held:
        shades = getattr(build, "shade_parts", None)
        if shades or getattr(build, "sprint_blast", None):
            blasts = {models.ILLUSIONS[name][1] for name in held}  # (a part PoB may leave unnamed)
            return {"skills": {s.get("name") or "" for s in group.get("skills") or () if s.get("id") in blasts} or held,
                    # (while you sprint with the swarm the explosion keeps its pace, not the Shades')
                    "cooldown": bool(shades) and not getattr(build, "queens_swarm", None)}
    return None


def sprint_stops(build: Any) -> tuple[float, str, frozenset[str]]:
    """(OLD1, U307: models.SPRINT_STOPS' note) (the share of a Sprint your other presses take, each with the dodge roll that starts it
    again; which, how often; their names) of the presses the build counts all through the fight: those the search chose, those made for an effect
    alone, the kept-up skills' casts, the Glory skills and the presses a model charges you for (their time alone where nobody says how many
    they are: LOW, too little). A side skill on its cooldown with damage of its own waits for the pause instead (pressed_sides)."""
    from builder.search import models
    from builder.search.models import number

    objective = getattr(build, "objective", None)
    if not models.SPRINT_STOPS or objective is None:
        return 0.0, "", frozenset()
    shares = getattr(build, "player_time_shares", None) or {}
    chosen = {k: number(v) for k, v in models.press_choices(build, raw=True).items() if number(v) > 0 and not str(k).startswith("_")}
    rows, names = [], set()
    for name, index, uses, time, effect in shares.get("stops") or ():
        if (effect or name in chosen or models.press_group_key(name, index) in chosen) and time > 0:
            rows.append((uses, time, name))
            names.add(name)
    in_ledger = {name for name, *_ in shares.get("stops") or ()}
    own = {k: v for k, v in chosen.items() if (models.press_group_split(k) or (k,))[0] not in in_ledger}
    kept = getattr(objective, "upkeep_rates", None) or {}
    for uses, time, what in ((sum(own.values()), number(getattr(objective, "press_busy", 0.0)), ", ".join(sorted(own))),
                             (sum(number(v) for v in kept.values()), number(getattr(objective, "upkeep_busy", 0.0)), ", ".join(sorted(kept))),
                             (0.0, number(getattr(objective, "glory_busy", 0.0)), "your Glory skills"),
                             *((0.0, number(v), k) for part in ("deducted", "charged") for k, v in (shares.get(part) or {}).items())):
        if time > 0:
            rows.append((uses, time, what))
            names.update(own if what and what == ", ".join(sorted(own)) else ())
    taken = sum(uses * models.DODGE_ROLL_SECONDS + time for uses, time, _ in rows)
    return taken, ", ".join(f"{what} {uses:.2g} times a second" if uses > 0 else f"{what} {time:.0%} of the time"
                            for uses, time, what in rows), frozenset(names)


def main_left(build: Any) -> float:
    """(U307) The share of the time the player-time ledger leaves the main skill beside the presses (1 without a ledger)."""
    from builder.search import models
    from builder.search.models import number

    scales = getattr(getattr(build, "objective", None), "press_scales", None) or {}
    return min(max(number(scales.get(models.MAIN_SHARE, 1.0)), 0.0), 1.0) if models.SPRINT_STOPS else 1.0


def pressed_sides(build: Any, leave: frozenset[str] = frozenset()) -> tuple[tuple[float, float, str, float], ...]:
    """((DPS, seconds from one press to the next, 0 where unread; name, its cooldown or 0), ...) of the Full DPS entries a press of yours
    feeds beside the main skill (models.press_model's), for models.sprint_loss. What a model adds for a pressed skill beyond its entry isn't in it (a small
    OVERCOUNT of the Sprint). `leave`: the skills pressed in the Sprint too (sprint_stops), which lose nothing."""
    from builder.search.models import number
    from builder.search.objective import entry_count, press_key

    objective, stats = getattr(build, "objective", None), getattr(build, "stats", None) or {}
    main = getattr(objective, "main_entry", None)
    scales, presses = getattr(objective, "entry_scales", None) or {}, getattr(objective, "press_scales", None) or {}
    paces, waits, out = getattr(build, "linger_presses", None) or {}, getattr(build, "press_waits", None) or {}, []
    for e in (stats.get("SkillDPS") or ()) if getattr(objective, "full", False) else ():
        name, source = e.get("name"), e.get("source") or e.get("name")
        key = press_key(name, e.get("source"))
        if key not in presses or main in (name, source) or source in leave:
            continue
        pace = number(paces.get(source))
        gap, cooldown = waits.get(source) or (1 / pace if pace > 0 else 0.0, 0.0)
        out.append((number(e.get("dps")) * entry_count(e.get("count")) * scales.get(name, 1.0) * presses[key], gap, str(name), cooldown))
    return tuple(row for row in out if row[0] > 0)


def landed_on_you(build: Any) -> tuple[float, float]:
    """(the boss's hits a second that land on you, as a benefit reads them: one a damaging use; the same at the faster pace the defence
    checks take). (TRAIN195, an OVERCOUNT) sprint_alone counted its explosions at the second (bosses.benefit_skill_time's note)."""
    from builder.search import assumptions, boss_hits, bosses

    seen = {**assumptions.roll_stats(build), **build.call(
        "stats", fields=[*boss_hits.ADAPT_FIELDS, "AvoidAllDamageFromHitsChance", "AvoidProjectilesChance"])}
    return boss_hits.landing_hits({**seen, "enemySkillTime": bosses.benefit_skill_time(seen)}), boss_hits.landing_hits(seen)


def boss_sets_it_off(build: Any, at_boss: float) -> list[dict]:
    """(AUDIT112 25 Dec, an UNDERCOUNT said, not counted) A row for Gloomform's explosions the boss's own hits on you set off while you
    sprint through him, beside Queen's Procession's. `at_boss`: the share of the fight you do."""
    blast, _ = sprint_blast(build)
    if blast <= 0 or at_boss <= 0:
        return []
    landed, most = landed_on_you(build)
    if landed <= 0:
        return []
    more = landed * at_boss * blast
    return [{
        "label": "Gloomform: the boss's own hits on you while you sprint*", "value": "0 DPS counted", "confidence": "LOW", "entry": SPRINT_ENTRY,
        "basis": (f"each Hit you take while Sprinting sets off one more explosion ({blast:,.0f}, no cooldown), and others' hits don't end a "
                  f"Queen's Procession Sprint: {landed:.2f} of the boss's hits land a second x {at_boss:.0%} of the fight at him = about "
                  f"{more:,.0f} DPS more ({most * at_boss * blast:,.0f} at the faster pace the defence checks take). Left out: how often he "
                  "reaches a build that circles through him isn't known (an UNDERCOUNT)"),
        "play": f"Without his hits: as counted. With them: up to about {more:,.0f} DPS more, for the Life they cost you"}]


def sprint_alone(build: Any, texts: list[str]) -> tuple[float, list[dict]]:
    """(added DPS on a boss, notes) of Gloomform's explosion for a build that sprints without Queen's Procession (the note above): the
    main skill and the side skills you press stop, each hit on you explodes. Nothing where it has no source, or on a map."""
    from builder.search import models, objective, packs
    from builder.search.models import number

    blast, dying = sprint_blast(build)
    deaths, how = models.deaths_in_bout(dying, math.inf)
    if blast <= 0 or getattr(build, "queens_swarm", None) or packs.is_mapping_build(build):
        return 0.0, []
    texts = [str(t).strip() for t in texts]
    immune = any(models.SPRINT_NO_HEAVY_STUN.match(t) or models.SPRINT_NO_HEAVY_STUN_HIT.match(t) for t in texts)
    landed = landed_on_you(build)[0] if immune else 0.0
    if landed + deaths <= 0:
        return 0.0, []
    main = objective.main_dps(getattr(build, "stats", None) or {}) * main_left(build)
    away = min(max(number(getattr(build, "off_boss", 0.0)), 0.0), 0.95)  # (A67-665: away from the boss or Frozen, none reaches him)
    stopped, stopped_how, pressed = sprint_stops(build)  # (U307: each of those presses ends the Sprint)
    away = 1 - (1 - away) * max(1 - stopped, 0.0)
    total = (landed + deaths) * blast * (1 - away)
    lost, lost_how = models.sprint_loss(pressed_sides(build, pressed), math.inf, math.inf)
    copies = number(getattr(build, "roll_worth", 0.0)) * (1 - away)  # (A67-664: a roll ends the Sprint; their own row carries it)
    added = total - main - lost if immune and total - main - lost - copies > 0 else 0.0
    what = " and ".join(x for x in (f"{landed:.2f} landed boss hits a second" if landed > 0 else "",
                                    f"{deaths:.2f} you deal to yourself {self_hits(build, how)}"
                                    if deaths > 0 else "") if x)
    return added, [{
        "label": "Gloomform: sprint through the boss and let yourself be hit*", "value": f"{added:,.1f} DPS", "confidence": "LOW",
        "entry": SPRINT_ENTRY,
        "basis": (f"{what}, each an explosion of {blast:,.0f} while you sprint (no cooldown)"
                  + (f", but for {away:.1%} of the fight ({'; '.join(x for x in (getattr(build, 'off_boss_how', '') or ('' if stopped > 0 else 'off the boss'), stopped_how) if x)})"
                     if away > 0 else "")
                  + f": {total:,.0f} a second, against the main "
                  f"skill's {main:,.0f}" + (f" and your side skills' {lost:,.0f} ({lost_how}), which stop" if lost > 0 else
                                            ", which stops") + (
                      "; you can't be Heavy Stunned while Sprinting, so nothing trips you" if immune else
                      ". 0: a Hit while Sprinting knocks you down; whether one you deal to yourself does is UNVERIFIED")),
        "play": (f"Without it: the main skill. With it: sprint in circles through the boss, {total:,.0f} DPS"
                 + ("" if immune else ", if your own hits don't knock you down (test it in the game)"))}]


def sprint_pool(build: Any) -> float:
    """The boss's Life and Energy Shield, for how long one bout without an end lasts."""
    from builder.search import bosses, conditions

    try:
        boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
        return conditions.boss_pool(bosses.of({"_boss": boss}).name)
    except Exception:  # (a stand-in build)
        return 0.0


def keep_swarm(build: Any, row: dict, added: float, bout: tuple | None) -> tuple[float, tuple | None, tuple]:
    """Takes what a map pack needs off queens_procession_priced's row and keeps it (build.queens_swarm). (added DPS, bout, the Life its
    hits on you cost a second and those hits a second): on a mapping request no boss, so nothing here; sprint_on_packs counts there."""
    from builder.search import packs

    swarm, hurt = row.pop("swarm", None), row.pop("hurt", (0.0, 0.0))
    try:
        mapping = packs.is_mapping_build(build)
    except AttributeError:  # (a stand-in build)
        mapping = False
    if not swarm:
        return added, bout, hurt
    build.queens_swarm = {**swarm, "on_boss": 0.0 if mapping else max(added, 0.0)}
    if not mapping:
        return added, bout, hurt
    if row.get("value"):
        row["basis"] += "; no boss on a map: 0 here, the map pack's own row says what it is worth"
        row["value"] = 0
    return 0.0, (bout[0], False) if bout else bout, getattr(build, "map_sprint_hurt", None) or (0.0, 0.0)


@number_cache(maxsize=512)
def _swarm_packs(life: float, radius: float, speed: float, tick: float, hit: float, metres: float, blast: float, blast_m: float,
                 stacks: float) -> tuple[float, float]:
    """(seconds a pack takes a swarm that starts at its edge with `stacks` Swarm's Advance, its hits on you): mean over the layouts."""
    from builder.search import models

    seconds = used = 0.0
    for spots in _spots(radius):
        left, alive = [life * x for x in PACK_LIVES], set(range(len(spots)))
        x, y, facing, held, ticks, struck = -radius, 0.0, 0.0, stacks, 0, 0
        while alive and ticks < 300:
            ticks += 1
            to_x, to_y = (sum(spots[i][k] for i in alive) / len(alive) for k in (0, 1))
            turn = math.remainder(math.atan2(to_y - y, to_x - x) - facing, 2 * math.pi)
            facing += min(max(turn, -SPRINT_TURN * tick), SPRINT_TURN * tick)
            x, y = x + speed * tick * math.cos(facing), y + speed * tick * math.sin(facing)
            away = {i: math.dist((x, y), spots[i]) for i in alive}
            if min(away.values()) > metres:
                continue
            worth = hit * (1 + models.QP_PER_STACK * min(held, models.QP_MAX_STACKS))
            held, struck = held + 1, struck + 1
            for i, d in away.items():
                left[i] -= (worth if d <= metres else 0.0) + (blast if d <= blast_m else 0.0)
            alive = {i for i in alive if left[i] > 0}
        done = 1 - sum(max(left[i], 0.0) for i in alive) / (life * sum(PACK_LIVES))
        if done <= 1e-9:
            return math.inf, 0.0
        seconds, used = seconds + ticks * tick / done, used + struck / done  # (one too weak to finish: as fast on)
    return seconds / LAYOUTS, used / LAYOUTS


def swarm_cycle(sprinted: float, hits: float, ticks: float, fight: float, walk: float, pause: float) -> tuple[float, float]:
    """(seconds a pack takes on average, the share of packs you sprint through): a bout of `ticks` hits is worth ticks / `hits` packs of
    `sprinted` + `walk` s each, then `pause` s in which the main skill clears packs of `fight` + `walk` s."""
    if not math.isfinite(sprinted) or hits <= 0 or ticks <= 0:
        return fight, 0.0
    if ticks == math.inf:
        return sprinted, 1.0
    mine, theirs = ticks / hits, pause / (fight + walk)
    return (mine * (sprinted + walk) + pause) / (mine + theirs) - walk, mine / (mine + theirs)


def sprint_speed(stats: dict, texts: list[str]) -> float:
    """Metres a second at a sprint, as recovery.sprint_row reads it."""
    from builder.search import recovery
    from builder.search.models import number

    own = recovery.SPRINT_OWN_INC * (recovery.UNSTANCE_SPRINT_SHARE if any(recovery.UNSTANCE_LINE.match(t) for t in texts) else 1.0)
    inc = own + sum(float(m.group(1)) for t in texts if (m := recovery.SPRINT_SPEED.match(t)))
    return recovery.SPRINT_BASE_SPEED * ((number(stats.get("EffectiveMovementSpeedMod")) or 1.0) + inc / 100)


def sprint_on_packs(build: Any, main: Any, chains: float = 0.0, forbidden=frozenset(), on_top: float = 0.0
                    ) -> tuple[float, list[dict]]:
    """(chains to add to build.cond_chains, notes) of sprinting through map packs as Queen's Procession's swarm, Gloomform's explosion
    with it (build.queens_swarm, a resolve behind). `on_top`: damage a target the clear score got already (the Shades')."""
    from builder.search import models, objective, packs, recovery
    from builder.search.models import number

    build.map_sprint_hurt = None
    swarm = getattr(build, "queens_swarm", None)
    if not swarm or not rules10.on() or not clears(build) or MAP_SPRINT_ENTRY in forbidden or main is None:
        return 0.0, []
    fields = [p + f for p in ("", "Minion.") for f in (*packs.KILL_FIELDS, *objective.CLEAR_PARTS)]
    stats = {**build.call("stats", fields=[*dict.fromkeys(fields), "EffectiveMovementSpeedMod", packs.USE_SHARE]),
             "LedgerCondChains": chains}
    damage = objective.main_dps(stats)
    if damage <= 0:
        return 0.0, []
    texts = [str(e.get("text") or "").strip() for e in build.call("sourceLines").get("lines") or ()]
    label = f"{models.QUEENS_PROCESSION}: sprint through map packs ({models.QP_QUEST})*"
    if any(recovery.CANNOT_SPRINT.match(t) for t in texts):
        return 0.0, [{"label": label, "value": 0, "confidence": "HIGH", "entry": MAP_SPRINT_ENTRY, "basis": "you can't sprint: 0"}]
    mapping = packs.is_mapping_build(build)
    score = objective.clear_estimate(stats, damage)
    uses, targets, size = max(number(score["uses_per_second"]), 1e-3), score["targets"], objective.PACK_SIZE
    walk = objective.TRAVEL_SECONDS / max(number(score["movement_speed"]) or 1.0, 0.1)
    # (a balanced search's clear score counts the boss's sprint bouts, `on_boss`, already: as damage a target)
    counted = damage + max(on_top, 0.0) + (0.0 if mapping else number(swarm.get("on_boss")))
    fight = size / targets * (objective.MONSTER_LIFE / counted + 1 / uses)
    blast, _ = sprint_blast(build)
    blast_m = (getattr(build, "sprint_blast", None) or (0.0, SHADE_BLAST))[1]
    life, speed = objective.MONSTER_LIFE / (sum(PACK_LIVES) / len(PACK_LIVES)), sprint_speed(stats, texts)
    ticks, tick, pause = swarm["ticks"], swarm["tick"], models.QP_LOSS_DELAY + models.QP_BAR_EMPTY
    stopped, stopped_how, _ = sprint_stops(build)  # (U307: each of those presses ends the Sprint)

    def played(burst: float) -> tuple[float, float, float, float]:
        held, got = 0.0, (math.inf, 0.0)
        for _ in range(2):  # (the stacks a pack finds half-way through a bout)
            got = _swarm_packs(*(float(f"{x:.3g}") for x in (life, objective.PACK_RADIUS / 10, speed, tick, swarm["hit"], SWARM_METRES,
                                                             burst, blast_m, held)))
            held = float(models.QP_MAX_STACKS) if ticks == math.inf else min(max((ticks - got[1]) / 2, 0.0), models.QP_MAX_STACKS)
        got = (got[0] / (1 - stopped) if stopped < 0.999 else math.inf, got[1])
        return (*got, *swarm_cycle(*got, ticks, fight, walk, pause))

    alone, hits, seconds, share = played(blast)
    what = f"the swarm's {swarm['hit']:,.0f} within {SWARM_METRES:g} m" + (
        f" and Gloomform's explosion, {blast:,.0f} within {blast_m:.1f} m," if blast > 0 else "") + f" every {tick:.2f} s" + (
        f" (your presses and the dodge rolls after them take {stopped:.0%} of the Sprint: {stopped_how})" if stopped > 0 else "")
    if seconds >= fight * (1 - 1e-6):
        return 0.0, [{"label": label, "value": "no faster", "confidence": "LOW", "entry": MAP_SPRINT_ENTRY,
                      "basis": f"{what}: a pack takes {alone:.2f} s at a sprint, {fight:.2f} s with {main.name}"
                               + ("" if ticks == math.inf else f", and after {ticks:g} hits on yourself you must stop for {pause:g} s"),
                      "play": f"Don't sprint through map packs: {main.name} clears them faster."}]
    minion = objective.per_second(stats, "Minion.") > objective.per_second(stats)
    area = 1 + (size - 1) * (max(number(stats.get("AreaOfEffectRadius")), 0.0) / objective.PACK_RADIUS) ** 2
    more_chains, more, reached = pack_credit(seconds, counted, targets, uses, not minion,
                                             max(number(stats.get("ProjectileCount")), 1.0) * area)
    struck = hits * share / (seconds + walk)  # its hits on you a second
    build.map_sprint_hurt = (struck * swarm["hurt"], struck) if mapping else None
    bare = f"; without Gloomform's explosions {played(0.0)[2]:.2f} s" if blast > 0 else ""
    note = {
        "label": label, "value": f"a pack in {seconds:.2f} s, not {fight:.2f}", "confidence": "LOW", "entry": MAP_SPRINT_ENTRY,
        "basis": (f"{what}, through the clear score's pack of {size:g}, {objective.PACK_RADIUS / 10:g} m round, at {speed:.1f} m/s: dead in "
                  f"{alone:.2f} s after {hits:.1f} hits on yourself ({swarm['hurt']:,.0f} Life each). "
                  + ("They leave nothing, so they never stun you and you never stop" if ticks == math.inf else
                     f"{ticks:g} hits is what your Heavy Stun bar takes, so {ticks / hits:.1f} packs a bout, then {pause:g} s with {main.name}: "
                     f"{share:.0%} of packs at a sprint")
                  + ". Not counted: more explosions as monsters hit you, the shorter way between packs, the swarm's Impales"
                  + (f". Counted as {reached:.1f} of {size:g} monsters reached (was {targets:.1f})" if more_chains > 0 else "")
                  + (f". Counted as +{more:,.0f} damage a target" if more > 0 else "")),
        "play": (f"Sprint into each pack and circle in it until it is dead"
                 + ("" if ticks == math.inf else f"; after {ticks:g} hits on yourself stop, before they stun you, and fight with {main.name} for "
                                                 f"{pause:g} s") + f". A pack takes {seconds:.2f} s on average; with {main.name} alone {fight:.2f} s{bare}.")}
    if more > 0:
        note[objective.CLEAR_ADDED_NOTE] = more
    return more_chains, [note]


# --- U156: an ailment your main skill Consumes, as the damage between its hits finds it -----------------------------------------
# conditions.consumed_share is right for the main skill's own hits: each ailment on the boss is found by the next hit, which ends it. Put
# there by one of those hits it stays the whole gap between two of them, so the share of the time and the share of the hits are one
# number. Put there by another skill or a ground it comes at any moment of the gap and stays half of it on average, so what does its damage
# between the hits (Minions, other skills, their damage over time) finds it half as often (MISSING8's play: 9.5% of the hits, 4.8% of
# the time; an OVERCOUNT for that damage). The search weighs a part-time effect by one share for the whole DPS (inner._weigh_uptimes), so
# that share becomes the mean over the damage: the main skill's part at the hits', the other entries' part at the time's. LOW: the main
# skill's own damage over time stays at the hits' share (an OVERCOUNT where it is large), and so does what a model adds.
CONSUMED_BOXES = {"Shock": "conditionEnemyShocked", "Ignite": "conditionEnemyIgnited", "Bleed": "conditionEnemyBleeding",
                  "Poison": "conditionEnemyPoisoned"}


def time_for_hits(own: float, others: float, ground: float = 0.0, kept: float = 0.0) -> float:
    """What a Consumed ailment's share of the TIME is of its share of the main skill's hits: 1 where the main skill's hits put it there, half
    where others (`others` applications a second, or a ground the share `ground` of the time) do. `kept`: consumptions that
    leave it there (Endless Circuit)."""
    if own + others <= 0 and ground <= 0:
        return 1.0
    mine = (1 - min(max(ground, 0.0), 1.0)) * (own / (own + others) if own + others > 0 else 0.0)
    return 1 - (1 - mine) / 2 * (1 - min(max(kept, 0.0), 1.0))


def beside_the_main(build: Any) -> float:
    """The part of the Full DPS that isn't the main skill's own entry, 0 to 1."""
    from builder.search.models import number
    from builder.search.objective import entry_count, press_key

    objective, stats = getattr(build, "objective", None), getattr(build, "stats", None) or {}
    main = getattr(objective, "main_entry", None)
    if not main or not getattr(objective, "full", False):
        return 0.0
    scales, presses = getattr(objective, "entry_scales", None) or {}, getattr(objective, "press_scales", None) or {}
    own = rest = 0.0
    for e in stats.get("SkillDPS") or []:
        worth = (number(e.get("dps")) * entry_count(e.get("count")) * scales.get(e.get("name"), 1.0)
                 * presses.get(press_key(e.get("name"), e.get("source")), 1.0))
        if e.get("name") == main:
            own += worth
        else:
            rest += worth
    return max(rest, 0.0) / (own + rest) if own > 0 and rest > 0 else 0.0


def between_consumptions(build: Any, stats: dict, grounds: dict[str, float], kept: Any = None) -> dict[str, tuple[float, str]]:
    """{box: (what the share it is weighed by is multiplied by, how)} for the ailments the main skill Consumes. `stats`: the resolver's,
    with "_consumes" and "_ailment_others"; `grounds`: {ailment: the share of the time a ground puts it there}; `kept`(stats,
    ailment): conditions.consume_reapply."""
    from builder.search import models
    from builder.search.models import number

    consumes = stats.get("_consumes") or {}
    rest = beside_the_main(build) if rules10.on() and any(a in consumes for a in CONSUMED_BOXES) else 0.0
    if rest <= 0:
        return {}
    seen, out = models.at_main_share(stats), {}
    hits = number(seen.get("Speed")) * models.spread_hits(seen) * (number(seen.get("HitChance")) or 100.0) / 100
    for ailment, box in CONSUMED_BOXES.items():
        if ailment not in consumes:
            continue
        own = hits * min(number(seen.get(f"{ailment}ChancePerHit")) / 100, 1.0)
        others = sum(number(o[1]) * number(o[2]) for o in (stats.get("_ailment_others") or {}).get(ailment) or ())
        part = time_for_hits(own, others, number(grounds.get(ailment)), kept(stats, ailment) if kept else 0.0)
        if part < 1 - 1e-6:
            out[box] = (1 - rest * (1 - part), f"your main skill Consumes it; the other skills' damage, {rest:.0%} of the whole, finds it "
                                               f"{part:.0%} as often as its hits do")
    return out


def weighed_between(build: Any, effects: dict) -> dict:
    """inner._part_time's {box: (share, info)} with those shares (build.between_consumed, set by the resolver)."""
    for box, (part, how) in (getattr(build, "between_consumed", None) or {}).items():
        if box in effects:
            up, info = effects[box]
            effects[box] = (up * part, {**info, "label": f"{info.get('label')} ({how})"})
    return effects


# --- U118's leftover: Catalytic Trigger, Cooldown uses for your Traps from kills ------------------------------------------------
# "10% chance per Ailment on Enemies you kill to gain a Cooldown use of your Traps" (the notable shadow_traps6_; its stat
# %_chance_on_kill_per_ailment_on_enemy_to_reset_single_cooldown_charge_of_each_trap_skill_independently: each Trap skill rolls for
# itself). Nothing read it (an UNDERCOUNT to 0 on maps and beside a boss's adds; mechr1.stealth_trap_regain names it). Kills: the
# build's own on a map (packs.kill_stats, thrown again in the fights: the walk's share of the time goes on top), the adds' beside a
# boss; a lone boss dies once: 0. Ailments on the slain: each kind the main skill's hits before the killing one put on it (Ignite,
# Bleed, Poison, Shock, Chill at PoB's chance a hit), so a build that kills with one hit gets none from it (what its other skills or
# the ground put there isn't read: an UNDERCOUNT; Freeze and Electrocute build up: not read either). A use is worth a throw only where
# the cooldown holds the throws back.
CATALYTIC_ENTRY = "model-missing6-catalytic-trigger"
CATALYTIC = re.compile(r"^(\d+(?:\.\d+)?)% chance per Ailment on Enemies you kill to gain a Cooldown use of your Traps$", re.I)
SLAIN_AILMENTS = ("Ignite", "Bleed", "Poison", "Shock", "Chill")


def ailments_on_the_slain(build: Any, stats: dict) -> tuple[float, str]:
    """(how many kinds of Ailment an enemy carries as you kill it, on average, how)."""
    from builder.search import missing4
    from builder.search.models import number

    read = build.call("stats", fields=[f"{a}ChancePerHit" for a in SLAIN_AILMENTS])
    chances = {a: min(number(read.get(f"{a}ChancePerHit")) / 100, 1.0) for a in SLAIN_AILMENTS}
    chances = {a: p for a, p in chances.items() if p > 0}
    field = missing4.mark_adds(build, stats)
    hit = number(field.get("per_hit"))
    if field.get("map"):
        rows = [(field["shares"][r], field["lives"][r]) for r in field["shares"] if r in field["lives"]]
    else:
        rows = [(wave * share / gap, life) for gap, wave, share, life, _ in field.get("waves") or [] if gap > 0]
    weight = sum(w for w, life in rows if life > 0)
    if hit <= 0 or weight <= 0 or not chances:
        return 0.0, "no hit read" if hit <= 0 else "your main skill inflicts none" if not chances else "nothing to kill"
    before = [(w / weight, max(math.ceil(life / hit - 1e-9) - 1, 0)) for w, life in rows if life > 0]
    held = {a: sum(w * (1 - (1 - p) ** n) for w, n in before) for a, p in chances.items()}
    return sum(held.values()), (", ".join(f"{a} {x:.0%}" for a, x in held.items()) + " by the hits before the killing one ("
                                + f"{sum(w * n for w, n in before):.1f} on average)")


def catalytic_trigger(build: Any, main: Any, texts: list[str], stats: dict, row: dict, more: float = 1.0, forbidden=frozenset()
                      ) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a Trap main skill: `row` its useRates row (speed held by the cooldown, castRate its own), `more` what
    Stealth's regained uses made of its throws already."""
    from builder.search import bosses, conditions, models, packs
    from builder.search.models import number

    chance = sum(float(m.group(1)) for t in texts for m in [CATALYTIC.match(str(t).strip())] if m) / 100
    if chance <= 0 or not rules10.on() or main is None or CATALYTIC_ENTRY in forbidden or not row:
        return [], []
    label = f"{main.name}: Cooldown uses from kills (Catalytic Trigger)*"
    speed, uncapped, cooldown = number(row.get("speed")) * more, conditions.one_use_rate(row), number(row.get("cooldown"))
    if cooldown <= 0 or speed <= 0 or uncapped <= speed * (1 + 1e-6):
        return [], [{"label": label, "value": "x1.000", "confidence": "MEDIUM", "entry": CATALYTIC_ENTRY,
                     "basis": f"its cooldown doesn't hold its throws back ({speed:.3f} a second, {uncapped:.3f} at most): a use more adds none"}]
    seen = packs.kill_stats(build) if packs.is_mapping_build(build) else bosses.kill_stats(stats.get("_boss") or bosses.DEFAULT)
    kills, where = number(seen.get(bosses.KILLS_STAT)), "the boss's adds"
    if packs.is_mapping_build(build):
        fight, walk = number(seen.get("_map_fight")), number(seen.get("_map_travel"))
        kills *= (fight + walk) / fight if fight > 0 else 1.0  # (those the walk leaves unused are thrown at the next pack)
        where = "your own kills, over the time you fight"
    held, how = ailments_on_the_slain(build, stats)
    gained = kills * min(chance * held, 1.0)
    now = min(speed + gained, uncapped)
    k = now / speed
    note = {"label": label, "value": f"x{k:.3f} throws", "confidence": "LOW", "entry": CATALYTIC_ENTRY,
            "basis": (f"{chance:.0%} for each Ailment on an enemy you kill: {kills:.3f} kills a second ({where}) x {held:.2f} Ailments ({how}) = "
                      f"{gained:.3f} uses a second beside the cooldown's {speed:.3f} (at most {uncapped:.3f}, its throw time). Each of your "
                      "Trap skills rolls for itself: another Trap's uses aren't counted"),
            "play": (f"Put Ailments on what you are about to kill: {main.name} is thrown {now:.3f} times a second, {speed:.3f} without the kills."
                     if k > 1 + 1e-9 else f"No kills with an Ailment on them here: {main.name} gets no use back.")}
    return ([models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name, tag=CATALYTIC_ENTRY)] if k > 1 + 1e-9 else []), [note]


# --- U157: Intimidate's Shockwaves, one from each enemy an Empowered attack hits -------------------------------------------------
# insulting_cry_max_triggered_shockwaves_per_action, its own text (specific_skill_stat_descriptions/intimidate.csd, 27643583): "Empowered
# Attacks Trigger a Shockwave on up to the first {1} enemies Hit": 5 at every level in 1.0.0; 5, 6 from level 9, 7 from level 17 since
# 1.0.1 (its notes: "the number of Shockwaves now scales up with Level, now 7 at level 20 (previously 5 at all levels)"). Each is an area
# 1.4 m round (TriggeredIntimidateShockwavePlayer). builder.preview.intimidate counted one an attack, on its one target: right for a boss
# alone (its Shockwave is the first enemy's), too low where the attack hits more. Beside a boss, each add your swing takes with it
# and that stands within the Shockwave's reach sends the boss one more (LOW: half the adds that near stand in the swing). In a map pack
# the clear score's pack is played use by use: every enemy the Empowered attack hits, up to the most, sends one to all within 1.4 m.
# On a mapping request the boss's own 20 Power Empowered two attacks a Warcry; the pack's own Power (a Normal 1, a Magic 2, a Rare 5: 14)
# Empowers one (an OVERCOUNT gone). LOW: that several Shockwaves of one attack all hurt the same monster (UNVERIFIED; the row counts
# one a monster an attack). Not read: your Area of Effect on them, their 100% more Stun buildup.
WAVE_ENTRY, WAVE_SET = "model-missing6-intimidate-shockwaves", "TriggeredIntimidateShockwavePlayer"
WAVE_METRES, WAVE_MOST, WAVE_IN_SWING = 1.4, 5.0, 0.5
PACK_POWER = 5 * POWER["Normal"] + 2 * POWER["Magic"] + POWER["Rare"]  # (PACK_LIVES' five, two and one)


def wave_metres() -> float:
    return live_stats.value(WAVE_SET, "active_skill_base_area_of_effect_radius", 10 * WAVE_METRES) / 10


def waves_on_a_boss(build: Any, stats: dict, most: float) -> tuple[float, str]:
    """(the Shockwaves an Empowered attack puts on the boss, how): its own, and one from each add in the swing near enough."""
    from builder.search import bosses, objective
    from builder.search.models import number

    boss = stats.get("_boss") or bosses.DEFAULT
    metres = wave_metres() + bosses.hit_radius({"_boss": boss})[0]
    rate, _, how = bosses.adds_near(boss, metres)
    dps = objective.main_dps({**(getattr(build, "stats", None) or {})})
    lives = number(bosses.add_life(boss)[0]) / dps if dps > 0 else 0.0
    more = min(rate * lives * WAVE_IN_SWING, max(most - 1, 0.0))
    return 1 + more, (f"its own and {more:.3f} from adds: {rate:.3f} a second die within {metres:.1f} m of it, each living "
                      f"{lives:.2f} s under your damage, half of them in the swing, LOW; {how}")


def _wave_fight(near: tuple, life: float, damage: float, targets: int, uses: float, attacks: int, gap: float, most: int, wave: float,
                metres: float, once: bool) -> float:
    """Seconds one pack takes, use by use: each hits the weakest monster and those nearest it, `targets` in all; the first `attacks` uses
    after a Warcry (at the start and every `gap` s) send a Shockwave of `wave` from the first `most` they hit to all within `metres`
    (`once`: a monster takes one of them an attack)."""
    left = [life * x for x in PACK_LIVES]
    alive, ready, cry, t = set(range(len(left))), 0, 0.0, 0.0
    for n in range(1, 20 * EVENTS):
        if attacks and wave > 0 and (n - 1) / uses >= cry - 1e-9:
            ready, cry = attacks, cry + gap
        t = n / uses
        first = min(alive, key=lambda i: (left[i], i))
        struck = [first, *[j for _, j in near[first] if j in alive][: targets - 1]]
        for j in struck:
            left[j] -= damage / uses
        if ready > 0:
            ready -= 1
            took = [0] * len(left)
            for i in struck[:most]:
                for j in (i, *(j for gone, j in near[i] if gone <= metres)):
                    took[j] += 1
            for j, times in enumerate(took):
                left[j] -= wave * (min(times, 1) if once else times)
        alive = {i for i in alive if left[i] > 1e-9}
        if not alive:
            return t
    done = 1 - sum(max(left[i], 0.0) for i in alive) / (life * sum(PACK_LIVES))
    return t / done if done > 1e-9 else math.inf


@number_cache(maxsize=512)
def _wave_packs(life: float, radius: float, damage: float, targets: float, uses: float, attacks: int, gap: float, most: int, wave: float,
                metres: float, once: bool) -> float:
    low, total = int(math.floor(targets)), 0.0
    part = targets - low
    for near in _layouts(radius):
        for reach, weight in ((max(low, 1), 1 - part), (low + 1, part)):
            if weight > 1e-6:
                total += weight * _wave_fight(near, life, damage, reach, uses, attacks, gap, most, wave, metres, once)
    return total / LAYOUTS


def wave_packs(damage: float, targets: float, uses: float, attacks: int, gap: float, most: float, wave: float, metres: float,
               once: bool = False) -> float:
    """The share of its time the clear score's pack still takes with Intimidate's Shockwaves (1 without)."""
    from builder.search import objective

    def short(x: float) -> float:
        return float(f"{x:.3g}") if math.isfinite(x) else x
    fixed = (short(objective.MONSTER_LIFE / (sum(PACK_LIVES) / len(PACK_LIVES))), objective.PACK_RADIUS / 10, short(damage),
             round(min(max(targets, 1.0), 8.0), 1), short(max(uses, 1e-3)))
    bare = _wave_packs(*fixed, 0, 0.0, 0, 0.0, 0.0, False)
    got = _wave_packs(*fixed, int(attacks), short(max(gap, 0.1)), int(most), short(max(wave, 0.0)), short(metres), once)
    return min(got / bare, 1.0) if 0 < bare < math.inf else 1.0


def waves_on_packs(build: Any, main: Any, chains: float = 0.0, forbidden=frozenset(), on_top: float = 0.0) -> tuple[float, list[dict]]:
    """(chains to add to build.cond_chains, notes) of Intimidate's Shockwaves in a map pack (build.shockwave_parts, what
    preview.intimidate read this resolve). `on_top`: damage a target the clear score got already (the Shades', the sprint's)."""
    from builder.preview import intimidate
    from builder.search import objective, packs
    from builder.search.models import number

    parts = getattr(build, "shockwave_parts", None)
    if not parts or not rules10.on() or not clears(build) or WAVE_ENTRY in forbidden or main is None:
        return 0.0, []
    fields = [p + f for p in ("", "Minion.") for f in (*packs.KILL_FIELDS, *objective.CLEAR_PARTS)]
    stats = {**build.call("stats", fields=[*dict.fromkeys(fields), "EffectiveMovementSpeedMod", packs.USE_SHARE]),
             "LedgerCondChains": chains}
    damage = objective.main_dps(stats)
    minion = objective.per_second(stats, "Minion.") > objective.per_second(stats)
    if damage <= 0 or minion or parts["wave"] <= 0 or parts["uses"] <= 0:
        return 0.0, []
    mapping = packs.is_mapping_build(build)
    score = objective.clear_estimate(stats, damage)
    uses, targets, size = max(number(score["uses_per_second"]), 1e-3), score["targets"], objective.PACK_SIZE
    walk = objective.TRAVEL_SECONDS / max(number(score["movement_speed"]) or 1.0, 0.1)
    plain = damage + max(on_top, 0.0)
    # (a balanced search's clear score counts the boss's Shockwaves already: as damage a target)
    counted = plain + (0.0 if mapping else parts["on_boss"])
    attacks, gap, most = max(intimidate.empowered(PACK_POWER, parts["level"]), 1), 1 / parts["uses"], parts["most"]
    metres = wave_metres()

    def fight(dps: float) -> float:
        return size / targets * (objective.MONSTER_LIFE / dps + 1 / uses)

    alone = fight(plain)

    def seconds_with(once: bool) -> tuple[float, float]:
        """(s a pack takes on average, the share of packs that find the Warcry off its cooldown)"""
        with_it = alone * wave_packs(plain, targets, uses, attacks, gap, most, parts["wave"], metres, once)
        ready = min((with_it + walk) / gap, 1.0)
        return ready * with_it + (1 - ready) * alone, ready

    seconds, ready = seconds_with(False)
    label = "Intimidate's Shockwaves in a map pack*"
    what = (f"a Warcry as you meet the pack ({PACK_POWER:g} Power: {attacks} Empowered attack{'s' if attacks > 1 else ''}), each a Shockwave of "
            f"{parts['wave']:,.0f} from each of the first {most:g} enemies it hits, on all within {metres:.1f} m; {main.name} reaches "
            f"{targets:.1f} of the pack")
    if seconds >= fight(counted) * (1 - 1e-6):
        return 0.0, [{"label": label, "value": "no faster", "confidence": "LOW", "entry": WAVE_ENTRY,
                      "basis": f"{what}: a pack takes {seconds:.2f} s, {alone:.2f} s without them",
                      "play": f"Intimidate's Shockwaves gain nothing more in map packs beside {main.name}."}]
    area = 1 + (size - 1) * (max(number(stats.get("AreaOfEffectRadius")), 0.0) / objective.PACK_RADIUS) ** 2
    more_chains, more, reached = pack_credit(seconds, counted, targets, uses, True,
                                             max(number(stats.get("ProjectileCount")), 1.0) * area)
    note = {
        "label": label, "value": f"a pack in {seconds:.2f} s, not {alone:.2f}", "confidence": "LOW", "entry": WAVE_ENTRY,
        "basis": (f"{what}. The clear score's pack of {size:g}, {objective.PACK_RADIUS / 10:g} m round, played use by use; the Warcry is ready "
                  f"every {gap:.1f} s, so {ready:.0%} of packs get one. If a monster takes only one of an attack's "
                  f"Shockwaves (UNVERIFIED): {seconds_with(True)[0]:.2f} s. A bigger pack Empowers more attacks (not counted)"
                  + (f". Counted as {reached:.1f} of {size:g} monsters reached (was {targets:.1f})" if more_chains > 0 else "")
                  + (f". Counted as +{more:,.0f} damage a target" if more > 0 else "")),
        "play": f"Warcry Intimidate as you meet each pack, then hit as many of it as you can with {main.name}: a pack takes {seconds:.2f} s, "
                f"without the Shockwaves {alone:.2f} s."}
    if more > 0:
        note[objective.CLEAR_ADDED_NOTE] = more
    return more_chains, [note]

# --- U166: Splash, a Strike's additional Hit on the monsters round its target -----------------------------------------------------
# KeywordPopups MeleeSplash (27643583; poe2db Splash_Damage, 25 Dec 2026, the same words): "[Strike] Skills can be made to deal Splash
# damage when hitting an enemy, causing an additional [Hit] to other enemies around the one hit by the [Strike]. The base radius of Splash
# damage is 1.5 metres." Neither gives a share of the damage, so the additional Hit is read as a whole one (MEDIUM). It never hits the
# struck enemy, so a lone boss takes nothing of it, and the ledger's four entries left it at 0 on maps too (an UNDERCOUNT). Who has it:
# "Strikes deal Splash Damage" (Greathammers' implicits, uniques, a corruption, a rune, Tribal Fury, Master at Arms' Ruin), Divine
# Strikes while they last, Reckoning (Execratus Hammer: 1 a Hit you take, up to 10, all gone with your next Strike, 20% more area each),
# and for Minions their belt line and the supports Minion Splash I and II. Your Area of Effect widens it (Reckoning's "with 20% more area
# of effect" says that area counts). Read as the clear score reads an area: PACK_SIZE monsters spread evenly over PACK_RADIUS.
# LOW: Reckoning's stacks taken to add up (1 + 0.2 a stack, the lower reading), your hits taken at the pace the "when hit" gains use.
# Not counted: a boss's adds, other Strike skills beside the main one, a Minion's Strikes where its gem carries no Strike type.
SPLASH_ENTRY, SPLASH_METRES = "model-missing6-splash", 1.5
SPLASH = re.compile(r"^Strikes deal Splash Damage$", re.I)
RECKONING = re.compile(r"^Gain (\d+) Reckoning when Hit by an Enemy$", re.I)
RECKONING_AREA, RECKONING_MOST = 0.20, 10
MINIONS_SPLASH = re.compile(r"^Minions' Strikes have Melee Splash$", re.I)
MINION_SPLASH_SUPPORTS = frozenset({"Minion Splash I", "Minion Splash II"})


def splash_others(metres: float) -> float:
    """The monsters round the one struck that a Splash `metres` round reaches, as the clear score counts an area."""
    from builder.search import objective

    return (objective.PACK_SIZE - 1) * min(max(metres, 0.0) / (objective.PACK_RADIUS / 10), 1.0) ** 2


def splash_a_use(always: float, area: float, stacks: float = 0.0) -> tuple[float, float]:
    """(other monsters a Strike's Splash hits on average, the share of Strikes with a Splash): `always` the chance of one without
    Reckoning, `area` your Area of Effect multiplier, `stacks` the Reckoning gained between two Strikes on average."""
    total, share, left = 0.0, 0.0, 1.0
    for n in range(RECKONING_MOST + 1):
        p = left if n == RECKONING_MOST else math.exp(-stacks) * stacks ** n / math.factorial(n)
        left = max(left - p, 0.0)
        has = 1.0 if n else min(max(always, 0.0), 1.0)
        share += p * has
        total += p * has * splash_others(SPLASH_METRES * math.sqrt(max(area, 0.0) * (1 + RECKONING_AREA * n)))
    return total, share


def reached_with(targets: float, others: float) -> float:
    """The clear score's monsters a use once it reaches `others` more (its curve towards PACK_SIZE)."""
    from builder.search import objective

    span = objective.PACK_SIZE - 1
    reach = 1 - span * math.log1p(-min((targets - 1) / span, SPAN_CAP))
    return 1 + span * -math.expm1(-(reach + max(others, 0.0) - 1) / span)


def splash_on_packs(build: Any, main: Any, texts: list[str], chains: float = 0.0, forbidden=frozenset()) -> tuple[float, list[dict]]:
    """(chains to add to build.cond_chains, notes) of a Strike main skill's Splash in a map pack, yours or your Minions'."""
    from builder.search import context, objective, packs
    from builder.search.models import number

    if not rules10.on() or not clears(build) or main is None or SPLASH_ENTRY in forbidden:
        return 0.0, []
    lines = [str(t).strip() for t in texts]
    always, divine = any(SPLASH.match(t) for t in lines), min(max(number(getattr(build, "divine_splash", None)), 0.0), 1.0)
    gained = sum(float(m.group(1)) for t in lines if (m := RECKONING.match(t)))
    gems = {g.get("name") for group in build.groups() if group.get("index") == main.group
            for g in group.get("gems") or () if g.get("enabled", True)}
    helped = [f"{n}" for n in sorted(MINION_SPLASH_SUPPORTS & gems)]
    if any(MINIONS_SPLASH.match(t) for t in lines):
        helped.append("\"Minions' Strikes have Melee Splash\"")
    if not (always or divine or gained or helped):
        return 0.0, []
    fields = [p + f for p in ("", "Minion.") for f in (*packs.KILL_FIELDS, *objective.CLEAR_PARTS, "AreaOfEffectMod")]
    stats = {**build.call("stats", fields=[*dict.fromkeys(fields), "EffectiveMovementSpeedMod", packs.USE_SHARE, "EvadeChance",
                                           "EffectiveBlockChance", "EffectiveProjectileBlockChance", "enemySkillTime"]),
             "LedgerCondChains": chains}
    damage = objective.main_dps(stats)
    minion = objective.per_second(stats, "Minion.") > objective.per_second(stats)
    if damage <= 0 or not (helped if minion else always or divine or gained):
        return 0.0, []
    label = f"{main.name}: Splash on the monsters round its target*"
    if not context.is_strike(build.ctx, main.name):
        return 0.0, [{"label": label, "value": "0", "confidence": "MEDIUM", "entry": SPLASH_ENTRY,
                      "basis": f"Splash is an additional Hit of Strikes, and {main.name} isn't one"}]
    got = objective.clear_estimate(stats, damage)
    uses, targets = max(number(got["uses_per_second"]), 1e-3), got["targets"]
    area = number(stats.get(("Minion." if minion else "") + "AreaOfEffectMod")) or 1.0
    stacks, how = 0.0, []
    if minion:
        always = True
        how.append(" and ".join(helped))
    else:
        if always:
            how.append('"Strikes deal Splash Damage"')
        if divine and not always:
            how.append(f"Divine Strikes for {divine:.0%} of the time")
        if gained:
            from builder.search import boss_hits

            landed, landed_how = boss_hits.gain_hits(
                {**stats, "_boss": getattr(getattr(build.ctx, "request", None), "boss", None)})
            stacks = gained * landed / uses
            how.append(f"Reckoning: {gained:g} a Hit you take, {landed_how} (LOW), {stacks:.2f} between two Strikes")
    others, share = splash_a_use(1.0 if always else divine, area, stacks)
    if others <= 1e-6:
        return 0.0, [{"label": label, "value": "0", "confidence": "LOW", "entry": SPLASH_ENTRY, "basis": "; ".join(how) + ": none of your Strikes has one"}]
    then = reached_with(targets, others)

    def fight(reached: float) -> float:
        return objective.PACK_SIZE / reached * (objective.MONSTER_LIFE / damage + 1 / uses)

    note = {
        "label": label, "value": f"+{others:.2f} monsters a Strike", "confidence": "LOW-MEDIUM", "entry": SPLASH_ENTRY,
        "basis": (f"{'; '.join(how)}. {share:.0%} of the Strikes Hit the others within {SPLASH_METRES * math.sqrt(area):.2f} m of their target as "
                  f"well ({SPLASH_METRES:g} m x your Area of Effect), taken as a whole Hit: the game's text gives no smaller one. "
                  f"The clear score's pack of {objective.PACK_SIZE:g}, {objective.PACK_RADIUS / 10:g} m round, spread evenly: {then:.1f} monsters a use, "
                  f"{targets:.1f} without. The boss itself takes none of it"),
        "play": (f"Strike a monster in the middle of the pack: a pack takes {fight(then):.2f} s, without the Splash {fight(targets):.2f} s."
                 + (" Let them Hit you between two Strikes: each Hit widens the next one." if stacks > 0 else ""))}
    if minion:  # (the clear score takes no chains for Minions: what the reach saves goes on as damage a target)
        more = pack_credit(fight(then), damage, targets, uses, False)[1]
        if more > 0:
            note[objective.CLEAR_ADDED_NOTE] = more
        return 0.0, [note]
    return extra_chains(stats, 0.0, others, chains), [note]


# --- U134 and what it showed: a Curse on a map pack --------------------------------------------------------------------------
# A Curse you cast by hand was read on a map as on a boss: one cast each 9 s, and on every monster you hit (an OVERCOUNT on mapping
# requests). A pack is somewhere else every few seconds, so each pack asks for a cast of its own (and another where the fight outlasts
# the Curse); it lands curse_delay after the cast (1.5 s), and covers what stands within its radius (3.1 m at gem level 20; the clear
# score's pack is 4 m round). Hex Bloom ("spreading their effects when a Cursed target dies"; transfer_hexes_to_X_nearby_enemies_on_kill
# 1, within 3 m) hands it on at each death, Contagion too ("spreads itself, Curses ... to nearby enemies", 1.7 m, U85). `share` is
# then the share of the pack's Life you take while it is Cursed. LOW: monsters that bunch up are covered better; you kill the
# Cursed ones first; the cast comes as you meet the pack (cast ahead, while you still walk up, is the row). As before: Auras
# (Blasphemy), a meta gem's or an item's Curses, Hexblast's own, Repulsion; and a Balanced search, whose Curses are the boss's.
CURSE_PACKS_ENTRY = "model-missing6-curses-on-packs"
HEX_BLOOM, HEX_BLOOM_SET, HEX_BLOOM_REACH = "Hex Bloom", "SupportHexBloomPlayer", 3.0


@number_cache(maxsize=256)
def cursed_life(radius: float, reach: float, copies: float, targets: float) -> float:
    """The share of a pack's Life that is Cursed as you take it: a Curse `radius` m round, laid on the monster where it covers most;
    each Cursed death hands it to `copies` monsters within `reach` m; you kill `targets` at a time, Cursed ones first."""
    n, total = len(PACK_LIVES), 0.0

    def killed(near: tuple, many: int) -> float:
        cursed = max(({i, *(j for m, j in near[i] if m <= radius)} for i in range(n)), key=lambda c: sum(PACK_LIVES[i] for i in c))
        alive, taken = set(range(n)), 0.0
        while alive:
            first = min(alive, key=lambda i: (i not in cursed, PACK_LIVES[i], i))
            batch = [first, *[j for _, j in near[first] if j in alive][: many - 1]]
            taken += sum(PACK_LIVES[i] for i in batch if i in cursed)
            alive.difference_update(batch)
            for i in batch:
                if i in cursed:
                    left = [j for m, j in near[i] if m <= reach and j in alive and j not in cursed]
                    cursed.update(left[: int(min(copies, n))])
        return taken / sum(PACK_LIVES)

    low, part = int(targets), targets % 1
    for near in _layouts(pack_radius()):
        total += (1 - part) * killed(near, max(low, 1)) + (part * killed(near, low + 1) if part > 1e-6 else 0.0)
    return total / LAYOUTS


def curses_on_packs(build: Any, uses: list) -> list:
    """(the note above) `uses` (models.CurseUse) with the Curses you cast by hand read on a map's packs; unchanged off a mapping
    request."""
    import dataclasses

    from builder.search import models, packs
    from builder.search.models import number

    if not uses or not rules10.on() or not packs.is_mapping_build(build):
        return uses
    kills = packs.kill_stats(build)
    fight, travel = number(kills.get("_map_fight")), number(kills.get("_map_travel"))
    targets = round(min(max(number(kills.get("_map_targets")), 1.0), 8.0), 1)
    if fight <= 0:
        return uses
    worn, names = {}, set()
    for group in build.groups():
        gems = {g.get("name") for g in group.get("gems") or [] if g.get("enabled", True)} if group.get("enabled", True) else set()
        names |= gems
        for name in gems:
            worn.setdefault(name, set()).update(gems)
    out = []
    for use in uses:
        once = use.how.startswith("cast by hand once")  # (infinite Duration: still a cast for each pack)
        if not (use.by_hand or once) or use.share <= 0 or use.hexblast or use.name == models.REPULSION:
            out.append(use)
            continue
        radius = number((getattr(build, "curse_radii", None) or {}).get(use.name)) / 10 or models.CURSE_ZONE_RADIUS
        reach, copies, how = 0.0, 0.0, ""
        if HEX_BLOOM in worn.get(use.name, ()):
            reach, how = HEX_BLOOM_REACH, f"; {HEX_BLOOM} hands it on at each death within {HEX_BLOOM_REACH:g} m"
            copies = live_stats.value(HEX_BLOOM_SET, "transfer_hexes_to_X_nearby_enemies_on_kill", 1.0)
        if CONTAGION in names and SPREAD_RADIUS > reach:
            reach, copies, how = SPREAD_RADIUS, 99.0, f"; {CONTAGION} hands it on at each death within {SPREAD_RADIUS:g} m"
        covers, bare = (round(cursed_life(round(radius, 2), *way, targets), 4) for way in ((reach, copies), (0.0, 0.0)))
        casts = max(math.ceil((fight - use.delay) / use.duration), 1) if use.duration > 0 and not once else 1
        on = max(1 - use.delay / fight, 0.0)
        cycle = fight + travel
        out.append(dataclasses.replace(use, share=covers * on, by_hand=True, every=cycle / casts, fight=0.0, how=(
            f"cast by hand on each map pack ({fight:.2f} s a pack, one each {cycle:.2f} s): it lands {use.delay:g} s after the cast, so it is on "
            f"for {on:.0%} of the fight, and its {radius:.1f} m cover {covers:.0%} of the pack's Life as you take it{how}"
            + (f" ({bare:.0%} without)" if how else "") + f": {covers * on:.0%} (LOW). Row: cast ahead, so that it lands as you arrive, "
            f"{covers:.0%}. PoB counts it on every monster, always")))
    return out
