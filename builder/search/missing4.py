"""(MISSING4, 24 Dec 2026) What the last 113 audit rows of scratch/manager/MISSING_LIST.md turned out to hide: numbers of a
skill we model that nothing read. Every number is the game's own, named by its stat id and read from the newest export
(live_stats); the typed value beside it is game 27491293's (1.0.0), the same on 27643583 (1.0.1) unless said.

Two of these rows are stat maps, because PoB itself then does the sum on every set it scores: engine/data10_patch.lua
statMap10 (Viper Strike's second Poison while dual wielding, the Sandstorm support's Lightning on Sand Disks).

(checked, for every "nothing reads it" here: a search by stat id and by the skill's name over builder, engine/bridge.lua and
ledger at missing-1 984468e6d, missing-2, missing-3 and items-30, and PoB's SkillStatMap.lua and Data/Skills statMaps, vendor
and overlay 27491293; no second source was read for the numbers, so each stays UNVERIFIED against poe2db.)"""

from __future__ import annotations

import math
import os
import re
from typing import Any

from builder import rules10
from builder.search import live_stats

# --- Infernal Step (Oro's Sacrifice): its Strikes and its Damage a Sacrificial Flame (an UNDERCOUNT, about x2.8) ----------
# infernal_step.csd: "When you use this Skill, gain 1 Sacrificial Flame then take 400 Fire Damage per Sacrificial Flame";
# "Teleports and Strikes 2 times, plus an additional 3 per Sacrificial Flame"; "15% more Damage per Sacrificial Flame" (+0.2 a
# quality point); flicker_strike_repeat_attack_speed_+%_final 113. PoB scores one Strike a use at the skill's own speed (49% of
# base) and maps none of these. As Flicker Strike's (r10_gemr1.flicker_factors): the first Strike at its own speed, each repeat
# at 113% more, so a use of n Strikes takes 1 + (n - 1) / 2.13 of PoB's use time. The Flames are the build's own
# (parse8_lines.flames_held at Infernal Step's real uses a second), at least the one this use gains before it strikes.
INFERNAL_STEP, INFERNAL_SET, INFERNAL_ENTRY = "Infernal Step", "InfernalStepPlayer", "model-missing4-infernal-step"
STEP_BASE, STEP_PER_FLAME = 2.0, 3.0  # passions_rebuke_base_flicker_count, ..._extra_flickers_per_sacrificial_flame_stack
STEP_REPEAT_MORE, STEP_DAMAGE, STEP_BURN = 113.0, 15.0, 400.0
STEP_DAMAGE_STAT = "damage_+%_final_per_sacrificial_flame_stack"
FLAMES_MAX = 3.0


def infernal_step(flames: float, base: float = STEP_BASE, per: float = STEP_PER_FLAME,
                  repeat: float = STEP_REPEAT_MORE) -> tuple[float, float]:
    """(the use-rate factor on PoB's Speed, Strikes a use) at `flames` Sacrificial Flames."""
    strikes = max(1.0, base + per * min(max(flames, 0.0), FLAMES_MAX))
    return 1.0 / (1.0 + (strikes - 1.0) / (1.0 + repeat / 100)), strikes


# (MISSING6, TRAIN193A's finding on real PoB, 24 Dec) A slow build never came to rest: its Flames were read from the use rate, its use
# rate from the Flames. Below about 0.47 uses a second a use at 3 Flames takes longer than the 12 s they last, so they run out, the next
# use has 1, is quicker, keeps them ... The uses are played one after another instead, from the Speed WITHOUT this model's own mod: 1, 2,
# 3 Flames, each use as long as its own Strikes; a use of 12 s or more loses them. Strikes, Damage, Life and the Flames are that round's
# averages. A quicker build holds 3 and reads as before.
def step_uses(plain: float, base: float = STEP_BASE, per: float = STEP_PER_FLAME, repeat: float = STEP_REPEAT_MORE
              ) -> list[tuple[int, float]] | None:
    """[(Flames, seconds) of each use] of one round at `plain` uses a second before its own Strikes; None where 3 Flames last from
    one use to the next."""
    from builder.search import parse8_lines

    if plain <= 0:
        return None
    takes = [1.0 / (plain * infernal_step(n, base, per, repeat)[0]) for n in range(1, int(FLAMES_MAX) + 1)]
    if takes[-1] < parse8_lines.SAC_FLAME_EXPIRE:
        return None
    last = next(n for n, t in enumerate(takes) if t >= parse8_lines.SAC_FLAME_EXPIRE)
    return [(n + 1, takes[n]) for n in range(last + 1)]


def step_plain(build: Any, stats: dict) -> float:
    """Infernal Step's uses a second, as the main skill at its share of the fight, without this model's own Speed mod; 0 not read."""
    from builder.search import models

    try:
        group = build.main_group()
        sets = build.call("setRates", index=group["index"], active=group.get("mainActiveSkill") or 1, without=[INFERNAL_ENTRY])["sets"]
    except Exception:  # noqa: BLE001 (a stand-in build without the read)
        return 0.0
    speed = models.number(stats.get("Speed"))
    share = models.number(models.at_main_share(stats, per_use=False).get("Speed")) / speed if speed > 0 else 1.0
    return max((models.number(s.get("Speed")) for s in sets or []), default=0.0) * share


def step_flames(build: Any, stats: dict) -> tuple[float, float, str] | None:
    """parse8_lines.flames_held's answer for a slow Infernal Step main (step_uses); None where 3 Flames last."""
    from builder.search import parse8_lines

    build.step_round = step_uses(step_plain(build, stats))
    if not build.step_round:
        return None
    whole = sum(t for _, t in build.step_round)
    held = [(n, min(t, parse8_lines.SAC_FLAME_EXPIRE)) for n, t in build.step_round]
    return (sum(n * t for n, t in held) / whole, sum(t for n, t in held if n >= FLAMES_MAX) / whole,
            f"{INFERNAL_STEP} at " + ", ".join(f"{n} Flame{'s' if n > 1 else ''} for {t:.1f} s" for n, t in build.step_round)
            + f", then its {parse8_lines.SAC_FLAME_EXPIRE:g} s are over and it starts again at 1")


def infernal_step_for(assumptions: Any, main: Any, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Infernal Step as the main skill at the Flames it holds (see above)."""
    from builder.search import conditions, models, parse8_lines

    if main is None or main.name != INFERNAL_STEP or not rules10.on() or INFERNAL_ENTRY in forbidden:
        return [], []
    build = assumptions.build
    read = lambda stat, typed: live_stats.value(INFERNAL_SET, stat, typed)
    held, _at_max, how = parse8_lines.flame_state(getattr(build, "sacrificial_flame", None))
    flames = min(max(held, 1.0), FLAMES_MAX)
    base = read("passions_rebuke_base_flicker_count", STEP_BASE)
    per = read("passions_rebuke_extra_flickers_per_sacrificial_flame_stack", STEP_PER_FLAME)
    repeat = read("flicker_strike_repeat_attack_speed_+%_final", STEP_REPEAT_MORE)
    rate, strikes = infernal_step(flames, base, per, repeat)
    rows = build.call("activeSkills", levelStats=[main.name])["skills"]
    each = models.number((conditions.main_entry(build, main.name, rows).get("levelStats") or {}).get(STEP_DAMAGE_STAT))
    each = each or read(STEP_DAMAGE_STAT, STEP_DAMAGE)  # (PoB's level stats hold the quality's part too)
    uses = getattr(build, "step_round", None)
    damage = each * flames
    if uses:  # (a slow build's round: step_uses)
        flames = sum(n for n, _ in uses) / len(uses)
        hits = [infernal_step(n, base, per, repeat)[1] for n, _ in uses]
        strikes = sum(hits) / len(hits)
        damage = each * sum(h * n for h, (n, _) in zip(hits, uses)) / sum(hits)
        rate = len(uses) / sum(1 / infernal_step(n, base, per, repeat)[0] for n, _ in uses)
    burn = read("take_x_fire_damage_per_sacrificial_flame_stack_on_skill_use", STEP_BURN)
    got = build.call("stats", fields=["Speed", "FireResist"])
    resist = min(max(models.number(got.get("FireResist")), 0.0), 90.0)
    a_second = len(uses) / sum(t for _, t in uses) if uses else models.number(got.get("Speed"))
    lost = a_second * burn * flames * (1 - resist / 100)
    build.step_hits = a_second if lost > 0 else 0.0  # (U451: each use is a hit on yourself, missing8.own_hits)
    mods = [models.raw_mod("Speed", "MORE", 100 * (rate - 1), main.name, tag=INFERNAL_ENTRY, mod_flags=["Attack"]),
            models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (strikes - 1), main.name, tag=INFERNAL_ENTRY),
                                     strikes),
            models.raw_mod("Damage", "MORE", damage, main.name, tag=INFERNAL_ENTRY)]
    if lost > 0:
        mods.append(models.raw_mod("LifeDegen", "BASE", lost, tag=INFERNAL_ENTRY))
    return mods, [{
        "label": "Infernal Step: its Strikes and Damage a Sacrificial Flame*",
        "value": f"{strikes:.1f} Strikes a use, +{damage:.0f}% Damage", "confidence": "MEDIUM", "entry": INFERNAL_ENTRY,
        "basis": (f"{flames:.2f} Sacrificial Flames ({how or 'not read yet: the one a use gains'}): {base:g} Strikes + {per:g} a "
                  f"Flame, the repeats at {repeat:g}% more Attack Speed (x{rate:.3f} PoB's use rate), {each:g}% more Damage a "
                  f"Flame. Each use costs {burn:g} Fire Damage a Flame: {lost:,.0f} Life a second at your {resist:g}% Fire "
                  "Resistance (other damage-taken modifiers not read). Every Strike taken to hit the boss (MEDIUM). Infernal Step "
                  "beside another main skill is still scored as one Strike a use (an UNDERCOUNT)"),
        "play": (f"Keep using Infernal Step inside {parse8_lines.SAC_FLAME_EXPIRE:g} s so its Flames never run out: at 1 Flame "
                 f"{infernal_step(1, base, per, repeat)[1]:g} Strikes a use, at 3 {infernal_step(3, base, per, repeat)[1]:g}")}]


# --- Dancing Mirages (Vow of Naoma): 10 Tailwind a use (AUDIT112's A67-599; an UNDERCOUNT) --------------------------------
# DancingMiragesPlayer: gain_x_tailwind_stacks_on_skill_use 10 ("Gain 10 Tailwind stacks on Skill use"), cooldown 7 s at level
# 1 and 5.1 s at 20, cast 0.1 s that nothing changes. Ten at once and all lost at the next hit is the same mean as
# models.tailwind_model's even climb: with a use every g s and a hit every h s, 5h / g for h <= g and 10 - 5g / h after.
MIRAGES, MIRAGES_SET, MIRAGES_ENTRY = "Dancing Mirages", "DancingMiragesPlayer", "model-missing4-dancing-mirages"
MIRAGES_TAILWIND, MIRAGES_CAST = 10.0, 0.1


def mirage_uses(build: Any) -> tuple[float, str] | None:
    """(uses a second, how) of the build's Dancing Mirages; None without it."""
    from builder.search import conditions, models

    for g in build.groups():
        names = [s.get("name") for s in g.get("skills") or []]
        if g.get("enabled", True) and MIRAGES in names:
            row = next(iter(build.call("useRates", indices=[g["index"]], actives=[names.index(MIRAGES) + 1])["rates"] or []),
                       None)
            if not row:
                return 0.0, "no use rate read"
            each, why, _ = conditions.skill_use_rate(row, models.press_choices(build))
            return each, why
    return None


def with_mirages(build: Any, gains: list | None, main: Any, forbidden=frozenset()) -> tuple[list | None, list[dict]]:
    """(models.tailwind_model's `gains` with Dancing Mirages' added, the main skill's time its presses take)."""
    from builder.search import models

    if not rules10.on() or MIRAGES_ENTRY in forbidden or (used := mirage_uses(build)) is None:
        return gains, []
    uses, why = used
    stacks = live_stats.value(MIRAGES_SET, "gain_x_tailwind_stacks_on_skill_use", MIRAGES_TAILWIND)
    gains = [*(gains or []), (uses * stacks, f"{stacks:g} a use of {MIRAGES} at {uses:.3f} uses/s ({why})")]
    if uses <= 0 or main is None:
        return gains, []
    return gains, [{**models.raw_mod("DPS", "MORE", -100 * min(uses * MIRAGES_CAST, 1.0), main.name, tag=MIRAGES_ENTRY),
                    models.PLAYER_TIME_KEY: f"{MIRAGES} presses"}]


# --- Bunkerbuster (Siegebreaker): 14% of the consumed minion's Life as Fire (an UNDERCOUNT) ------------------------------
# bunkerbuster.csd "Fire damage from Minion Life 14%" (bunkerbuster_minion_permillage_max_life_as_fire_damage 140 at level 20)
# on top of its 369-554 Physical. Base damage of the Spell, scaled by your Spell modifiers as PoB does a corpse's Life for
# Detonate Dead (CalcOffence 2411-2414, FireBonusMin / Max). It takes the closest reviving minion: which one isn't known, so
# the average of the build's Reviving minions' maximum Life (LOW; the smallest and largest in the row).
BUNKER, BUNKER_SET, BUNKER_ENTRY = "Bunkerbuster", "BunkerbusterPlayer", "model-missing4-bunkerbuster-life"
BUNKER_STAT, BUNKER_PERMILLE = "bunkerbuster_minion_permillage_max_life_as_fire_damage", 140.0
# (OLD1, U404, AUD1's find: an OVERCOUNT) NO REVIVING MINION, NO EXPLOSION. "Target a location to send the closest reviving Minion
# moving towards it ..., then consume that minion to create a powerful explosion" (ActiveSkills bunkerbuster, 27643583): PoB's
# whole entry counted at every cast, minions or not (real-search build 0076: 711 of its 4,459 DPS with none at all). Now x the
# share of your casts that find one (bunker_loaded): 0 without a Reviving minion, and with N of them each cast eats one, the first
# death starts the timer, the k-th adds a k-th of it (at most the full timer), and all come back together when it ends
# (KeywordPopups Reviving; models.shared_wave, revive_seconds with Siegebreaker's cut; a Companion has its own). Not counted, said: what else kills your minions (fewer casts find one), and the walk of up to 4 s (bunkerbuster_maximum_explosion_delay_ms)
# in which the boss can leave its 2 m: how far the minion walks is in no data. POE2_BUNKER_MINIONS=0: as before.
BUNKER_MINIONS = os.environ.get("POE2_BUNKER_MINIONS", "1") != "0"


def bunker_loaded(minions: float, casts: float, revive: float, companions: float = 0.0, companion_revive: float = 0.0) -> float:
    """The share of `casts` Bunkerbuster casts a second that find a Reviving minion: `minions` under the one timer of `revive` s
    (models.shared_wave), and `companions`, each back `companion_revive` s after its own death (1.0.0 line 593)."""
    from builder.search import models

    if minions + companions < 1:
        return 0.0
    if casts <= 0:
        return 1.0
    every, share = 1.0 / casts, 0.0
    if minions >= 1:
        uses, cycle, _wait = models.shared_wave(minions, every, revive)
        share = uses * every / cycle if cycle > 0 else 1.0
    if companions >= 1:
        share += companions * every / max(companion_revive, every)
    return min(share, 1.0)


def bunker_share(found: list, stats: dict | None) -> tuple[float, str]:
    """(the share of Bunkerbuster's casts that explode, how) from the build's Reviving minions and its casts a second
    (models.BUNKER_STAT, a round behind; not cast yet: as if each found one)."""
    from builder.search import models

    reviving = [s for s in found if s.summon and s.summon.get("persistent") and not models.number(s.summon.get("duration"))]
    if not reviving:
        return 0.0, "no Reviving minion in the build: nothing for it to consume, no explosion"
    casts = models.number(((stats or {}).get(models.BUNKER_STAT) or (0.0,))[0])
    own = [s for s in reviving if models.companion_revive(s)]
    rest = [s for s in reviving if not models.companion_revive(s)]
    count, friends = (sum(max(models.number(s.summon.get("limit")), 1.0) for s in part) for part in (rest, own))
    timer = models.revive_seconds(rest, stats)[0] if rest else 0.0  # (Siegebreaker's cut in it)
    theirs = models.revive_seconds(own, stats)[0] if own else 0.0
    share = bunker_loaded(count, casts, timer, friends, theirs)
    said = [f"{count:g} Reviving minion{'s' if count != 1 else ''} under one {timer:.3g} s timer"] * bool(rest) + [
        f"{friends:g} Companion{'s' if friends != 1 else ''} back after {theirs:.3g} s"] * bool(own)
    return share, f"{' and '.join(said)}, {casts:.2f} casts a second: {share:.0%} of the casts find one"


def bunker_life(build: Any, found: list, lives: dict | None, forbidden=frozenset(), stats: dict | None = None
                ) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the share of Bunkerbuster's casts that explode, and its Fire damage from the Life of the minion it consumes
    (see above)."""
    from builder.search import models

    if not rules10.on() or BUNKER_ENTRY in forbidden or not any(s.name == BUNKER for s in found):
        return [], []
    mods, notes = _bunker_fire(build, lives)
    if BUNKER_MINIONS and (mods or stats is not None):
        share, how = bunker_share(found, stats)
        if share <= 0 and mods:  # (a Life read, so there is one: its kind not told)
            share, how = 1.0, "a Reviving minion's Life is read, its number isn't: every cast taken to find one"
        if share >= 0.9995:
            return mods, notes
        mods = [models.raw_mod("DPS", "MORE", 100 * (share - 1), BUNKER, tag=BUNKER_ENTRY)] + (mods if share > 0 else [])
        notes = [{"label": "Bunkerbuster: a Reviving minion for each explosion*", "value": f"x{share:.3f}", "confidence": "MEDIUM",
                  "entry": BUNKER_ENTRY,
                  "basis": (f"each cast sends one of your Reviving minions off and consumes it. {how}. Not counted: minions that die "
                            "another way (fewer casts find one), and the minion's walk of up to 4 s, in which the boss can leave the 2 m"),
                  "play": (f"Bunkerbuster explodes on {share:.0%} of its casts here; without a Reviving minion it does nothing"
                           if share > 0 else "Bring Reviving minions (Skeletons, Zombies, a Companion ...): without one Bunkerbuster does "
                                             "nothing")}] + (notes if share > 0 else [])
    return mods, notes


def _bunker_fire(build: Any, lives: dict | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Bunkerbuster's Fire damage from the Life of the minion it consumes."""
    from builder.search import models

    label = "Bunkerbuster: Fire damage from the consumed minion's Life*"
    held = sorted(v for v in (lives or {}).values() if v > 0)
    if not held:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": BUNKER_ENTRY,
                     "basis": "no Reviving minion's Life read: with none there is nothing for it to consume",
                     "play": "Bring a Reviving minion with high Life: 14% of it is added to the explosion"}]
    rows = build.call("activeSkills", levelStats=[BUNKER])["skills"]
    got = next((models.number((r.get("levelStats") or {}).get(BUNKER_STAT)) for r in rows if r.get("name") == BUNKER), 0.0)
    share = (got or live_stats.value(BUNKER_SET, BUNKER_STAT, BUNKER_PERMILLE)) / 1000
    life = sum(held) / len(held)
    fire = share * life
    return ([models.raw_mod(f"Fire{end}", "BASE", fire, BUNKER, tag=BUNKER_ENTRY) for end in ("Min", "Max")],
            [{"label": label, "value": f"+{fire:,.0f} Fire", "confidence": "MEDIUM-LOW", "entry": BUNKER_ENTRY,
              "basis": (f"{share:.1%} of the minion's maximum Life, base damage your Spell modifiers scale (as PoB scales a "
                        f"corpse's Life). Which minion is closest isn't known: the average of your Reviving minions' "
                        f"{life:,.0f} Life ({held[0]:,.0f} to {held[-1]:,.0f}; {share * held[0]:,.0f} to "
                        f"{share * held[-1]:,.0f} Fire)"),
              "play": "Use Bunkerbuster while your highest-Life minion is the one reviving closest to the boss"}])


# --- The three Infernal Covenants' buff grows with its level (an UNDERCOUNT from level 12 on) ----------------------------
# 10% more to level 11, 11 at 12, 12 at 14, 13 at 16, 14 at 18, 15 at 20; we took the level-1 card's 10 at every level.
COVENANT_BUFF = {"Covenant of Beidat": ("CovenantOfBeidatPlayer", "skill_buff_grants_spell_damage_+%_final"),
                 "Covenant of Ghorr": ("CovenantOfGhorrPlayer", "skill_buff_grants_damage_over_time_+%_final"),
                 "Covenant of K'Tash": ("CovenantOfKtashPlayer", "skill_buff_grants_minion_damage_+%_final")}


def covenant_more(name: str, level: int | None) -> float:
    """The Covenant's "N% more" at the level its passive grants it (0 or None: 20, the project's unread level)."""
    at = min(max(int(level or 20), 1), 20)
    typed = 10.0 if at < 12 else 15.0 if at == 20 else 10.0 + (at - 10) // 2
    return live_stats.value(*COVENANT_BUFF[name], typed, at)


# --- Two 1.0 names our readers missed (small UNDERCOUNTS) ----------------------------------------------------------------
# The support Pinned: "Pin caused by Supported Skills has 50% more duration" (we asked for Pin III's stat only). Armour
# Breaker's quality: armour_breaker_armour_break_amount_+%_final, 1% more a point (0.5's armour_break_amount_+% is gone from it).
PINNED_SUPPORT, PINNED_STAT = "Pinned", "support_pinned_pin_duration_+%_final"
BREAKER, BREAKER_STAT = "Armour Breaker", "armour_breaker_armour_break_amount_+%_final"


def both_more(*values: float) -> float:
    """Several "N% more" as one."""
    out = 1.0
    for v in values:
        out *= 1 + float(v or 0) / 100
    return 100 * (out - 1)


# --- Marks: whose buff is up, on whom, and what a second one gives (U18; THE USER, 24 Dec 2026: adds and maps count) -------
# KeywordPopups Mark: "You can have multiple Marked enemies at once, but each individual enemy can only have a single Mark
# applied to them at once"; number_of_marks_allowed_per_type 1 ("Limit {0} Marked target"), +1 with "Mark Skills have +1 to
# Limit" (Heavy Bow's implicit). So the limit is per KIND of Mark: a second, different Mark can sit on an add without any +1.
# 1. (an OVERCOUNT, up to x1.3) Freezing / Voltaic Mark give YOU 30% of damage as extra Cold / Lightning for 10 s once the
#    Marked enemy is Frozen / Electrocuted. PoB files that under effectType "Buff" (always on, for every such Mark in the
#    build, outside its one Mark slot) and scales it by BuffEffect; mark_model only ever cut CurseEffect, which reaches the
#    Mark's debuff (CalcPerform 2071-2083 against 2411-2426, vendor v0.23.1; the engine test covers Sniper's Mark, which has no
#    such buff). buff_mods cuts the buff at its own uptime, and the debuff (more buildup) at the time the boss carries it.
# 2. (an UNDERCOUNT) an add Freezes far sooner than the boss: buff_on_adds. An add gives the buff if the build's own hits
#    Freeze it before they kill it (frozen_first: PoB's buildup a hit against a Normal monster's Poise, its Life over the
#    build's damage a hit; a use that kills it outright gives nothing), one buff a wave (the lower reading).
# 3. On a map each pack is new: the buff comes if some monster of the pack Freezes before it dies (the Rare lives longest).
# Read as LOW: the build's damage a hit is its damage on the boss (an add with less Armour dies in fewer hits).
MARK_LIMIT = re.compile(r"^Mark Skills have \+(\d+) to Limit$", re.I)
MARK_ADDS_KEY = "_mark_adds"  # stats key: mark_adds' answer, for models.mark_model
MARK_BUFF_GAIN = 30.0  # thaumaturgist_mark_damage_buff_damage_%_to_gain_as_lightning / freezing_mark_damage_buff_..._as_cold


def mark_extra(lines: Any) -> int:
    """The build's "Mark Skills have +N to Limit" lines, summed."""
    texts = (re.sub(r"^(?:\{[^}]*\})*", "", str((x or {}).get("text") or "")).strip() for x in lines or [])
    return sum(int(m.group(1)) for m in map(MARK_LIMIT.match, texts) if m)


def frozen_first(per_hit: float, fill: float, life: float, poise: float) -> bool:
    """Whether hits of `per_hit` damage and `fill`% buildup (PoB's, against 100% Poise) Freeze / Electrocute a monster of
    `life` and `poise`% before the one that kills it."""
    each = fill / poise if poise > 0 else 0.0
    if per_hit <= 0 or each <= 0 or life <= 0:
        return False
    return math.ceil(1 / each - 1e-9) < math.ceil(life / per_hit - 1e-9)


def damage_a_hit(build: Any) -> float:
    """The main skill's damage a hit (the minion's, for a minion main), its damage and its hits read from PoB in one call; 0 where
    it never Hits. (MISSING6; TRAIN193A on real PoB, 24 Dec: an UNDERCOUNT to 0 in every build) `build.stats` holds the score's own
    fields, no Speed and no HitChance, so the hits read from there were 0. LOW: a skill that lands several hits a use counts them
    where a model says so (build.main_hits_per_use)."""
    from builder.search import models, objective, packs

    try:
        read = build.call("stats", fields=[*(p + f for p in ("", "Minion.") for f in (*packs.KILL_FIELDS, "Speed", "HitChance")),
                                           models.SPREAD_HITS, packs.USE_SHARE])
    except Exception:  # noqa: BLE001 (a stand-in build without the read)
        return 0.0
    own, minion = objective.per_second(read), objective.per_second(read, "Minion.")
    if minion > own:
        chance = read.get("Minion.HitChance")
        hits = models.number(read.get("Minion.Speed")) * (1.0 if chance is None else models.number(chance) / 100)
    else:
        hits = (models.hits_per_second(read) * objective.use_share(read)
                * max(models.number(getattr(build, "main_hits_per_use", None)), 1.0))
    return max(own, minion) / hits if hits > 0 else 0.0


def mark_adds(build: Any, stats: dict) -> dict:
    """What the Marks can sit on beside the boss: {"per_hit": the main skill's damage a hit, "waves": the preset's [(s
    between waves, adds a wave, share of the fight, one's Life, what)]} or, on a map, {"map": True, "cycle": s from pack to
    pack, "size", "kills": kills a second, "shares" / "lives" / "poise": by rarity}."""
    from builder.search import bosses, models, packs

    read = {**(getattr(build, "stats", None) or {}), **(getattr(build, "boss_stats", None) or {})}
    out: dict = {"per_hit": damage_a_hit(build)}
    if packs.is_mapping_build(build):
        kills = packs.kill_stats(build)
        shares, size, _ = packs.mix(read)
        mean = sum(shares[r] * packs.RARITY_LIFE[r] for r in shares)
        life = models.number(kills.get(bosses.ADD_LIFE_STAT))
        return {**out, "map": True, "size": size, "shares": shares, "kills": models.number(kills.get(bosses.KILLS_STAT)),
                "cycle": models.number(kills.get("_map_fight")) + models.number(kills.get("_map_travel")),
                "lives": {r: life * packs.RARITY_LIFE[r] / mean for r in shares},
                "poise": {r: packs.POISE_COLUMN * packs.POISE_RARITY[r] for r in shares}}
    return {**out, "waves": [(k.every, k.wave, k.share, k.life, k.what.split(" (")[0]) for k in bosses.of(stats).kills]}


def map_mark_charges(field: dict) -> tuple[float, float]:
    """(Frenzy Charges one Sniper's Mark consume gives on a map, the most consumes a second: one a monster killed). 1.0.0 line
    898: 1 on a Normal or Magic monster, 2 on a Rare; you Mark the pack's Rare when it has one."""
    rare = 1 - (1 - min(max(field["shares"].get("Rare", 0.0), 0.0), 1.0)) ** field["size"]
    return 1.0 + rare, field["kills"]


def buff_on_adds(name: str, ailment: str, fill: float, base: float, field: dict | None, extra: int, seconds: float,
                 cast: float, every: float, on_boss: bool = True, carried: float = 1.0) -> dict:
    """The 10 s buff of Mark `name` with adds and maps counted: {"share": of the fight it is up, "casts": Mark casts a second
    beside those on the boss, "basis", "play", "map": whether the whole reading is a map's}. `base`: its share from the boss
    alone; `fill`: PoB's buildup a hit; `every`: the shortest time between two casts (inf: a timer applies the Mark). `carried`:
    the share of the fight the boss carries it (MISSING11 U168: less than 1 where you cast it for each Freeze), which is how often an
    add's Mark takes it off the boss."""
    from builder.search import packs

    out = {"share": base, "casts": 0.0, "basis": "", "play": "", "map": False}
    if not field:
        return out
    per_hit, word = field.get("per_hit", 0.0), "Frozen" if ailment == "Freeze" else "Electrocuted"
    kind = "Cold" if ailment == "Freeze" else "Lightning"
    if field.get("map"):
        out["map"] = True
        cycle, size, shares = field["cycle"], field["size"], field["shares"]
        good = [r for r in shares if frozen_first(per_hit, fill, field["lives"][r], field["poise"][r])]
        found = 1 - (1 - min(sum(shares[r] for r in good), 1.0)) ** size
        if cycle <= 0 or found <= 0 or every == math.inf:
            why = ("your clear wasn't read" if cycle <= 0 else f"your hits kill every monster before it is {word}"
                   if found <= 0 else "a timer applies the Mark, not you (not counted, an undercount)")
            return {**out, "share": 0.0, "basis": f"on a map, {why}: no buff"}
        up = 1 - (1 - found) ** (seconds / cycle) if seconds >= cycle else found * seconds / cycle
        up = min(up, seconds / every if every > 0 else 1.0)
        out.update(share=up, casts=up / seconds, basis=(
            f"on a map: Mark a monster your hits leave {word} before they kill it ({' or '.join(good)}: {found:.0%} of the "
            f"packs have one), a new pack each {cycle:.1f} s: the {seconds:g} s buff is up {up:.0%} of the time* (LOW)"
            + (f"; your +{extra} to Mark Limit adds nothing to this buff here, since one {word} monster already covers "
               f"{seconds:g} s" if extra else "")),
            play=(f"On a map, put {name} on the pack's toughest monster and leave it {word} before it dies: you gain "
                  f"{MARK_BUFF_GAIN:g}% of damage as extra {kind} for {seconds:g} s. Without it: no buff; with it: up "
                  f"{up:.0%} of the time."))
        return out
    got, casts, parts = 0.0, 0.0, []
    for gap, _wave, share, life, what in field.get("waves") or []:
        if life <= 0 or gap <= 0 or not frozen_first(per_hit, fill, life, packs.POISE_COLUMN):
            parts.append(f"{what}: " + ("its Life isn't known" if life <= 0 else f"your hits kill it before it is {word}"))
            continue
        got += min(1.0, seconds / gap) * share
        casts += share / gap * (1 if extra or not on_boss else 1 + carried)  # (at the limit the boss's own must be cast again)
        parts.append(f"{what}: one every {gap:g} s, {word} before it dies")
    if not parts:
        return out
    more = min(got, 1.0) * (1 - base)
    worth = MARK_BUFF_GAIN / (100 + MARK_BUFF_GAIN) * more
    if every == math.inf or worth <= casts * cast:
        out["basis"] = "; ".join(parts) + ": no buff from adds" + (
            " (a timer applies the Mark, not you)" if every == math.inf and more > 0 else
            " (the casts would cost more than it gives)" if more > 0 else "")
        return out
    out.update(share=base + more, casts=casts, basis=(
        "; ".join(parts) + f": Marking it adds {more:.0%} of the fight with the buff* (LOW), for {casts * cast:.1%} of your time"
        + ("" if not on_boss else f"; your +{extra} to Mark Limit keeps the boss Marked meanwhile" if extra else
           "; the Mark's Limit is 1, so the boss's own is cast again after each"
           + ("" if carried >= 1 else f" that takes it off the boss ({carried:.0%} of them)"))),
        play=(f"When an add comes, put {name} on it and leave it {word} before you kill it: {seconds:g} s of "
              f"{MARK_BUFF_GAIN:g}% of damage as extra {kind}. Without it: the buff is up {base:.0%} of the fight; with it: "
              f"{base + more:.0%}."))
    return out


def buff_mods(name: str, share: float, marked: float) -> list[dict]:
    """(1. above) The buff at the share of the fight it is up, the debuff at the share the boss carries the Mark."""
    from builder.search import models

    out = [models.raw_mod("BuffEffect", "MORE", 100 * (share - 1), name)] if share < 1.0 else []
    return out + ([models.line("1% more Effect of your Curses", 100 * (marked - 1), skill=name)] if marked < 1.0 else [])


# --- What a map gives that a reader wrote off as "a lone boss" (THE USER, 24 Dec 2026; the sweep of our own code) ----------
# "+1 mark limit isn't something that should be flat out ignored- some bosses spawn adds ... and having more marks would help
# with mapping if someone is using the optimizer on mapping mode": 0 only where the boss's adds, the player and the map all
# give 0 for THIS request. packs.map_near already gives the on-kill explosions the packs; these readers still asked the boss
# preset, whose default has no adds at all:
# - Vorana's Siege's "Isolated" stood at 100% of a map (an OVERCOUNT, x1.2 of the hits: a pack's members stand beside each
#   other): alone_share, the last monster left when a use reaches one or two;
# - Doom Blast on a Cursed kill, Soul Eater's deaths in your Presence, Unwilling Offering's enemies in Culling range, "on
#   killing a Rare or Unique" lines, the Covenants' Recovery on Kill and Rupture's explosions stood at 0 (UNDERCOUNTS);
# - Soul Eater's "when you Hit a Unique" lines ate one all map long (an OVERCOUNT: a pack holds no Unique; a Rare counts at
#   the time spent on Rares, packs.rare_life_share).
# (checked: git grep over builder at join-192 for "lone boss" / "one boss" / "single boss", 480 mentions, and for adds_near,
# PRESETS[..].kills and bosses.kill_stats; those still open are in scratch/manager/MISSING_LIST.md.)
MAP_KEY = "_m4_map"  # Conditions' stats key: map_facts' answer on a mapping request, absent otherwise


def map_facts(build: Any) -> dict | None:
    """On a mapping build {"size", "targets": monsters a use reaches, "rare": the Rares' share of the monsters, "rare_time":
    of the pack's Life, "kills": a second, "main_share": the main skill's part of them, "how"}; None on a boss."""
    from builder.search import bosses, models, packs

    if not packs.is_mapping_build(build):
        return None
    kills = packs.kill_stats(build)
    shares, size, _ = packs.mix(build.boss_stats)
    return {"size": models.number(kills.get("_map_size")) or size, "targets": models.number(kills.get("_map_targets")),
            "rare": shares["Rare"], "rare_time": packs.rare_life_share(build.boss_stats.get(packs.JUICE_KEY)),
            "kills": models.number(kills.get(bosses.KILLS_STAT)), "main_share": models.number(kills.get("_map_main_share", 1.0)),
            "how": str(kills.get("_map_kills_how") or "")}


def alone_share(size: float, targets: float) -> float:
    """The share of a pack's fight with one monster left (no ally within 6 m): 1 / size when a use hits one at a time,
    0 when it reaches two or more (the last ones die together)."""
    return min(max(2.0 - max(targets, 1.0), 0.0) / size, 1.0) if size > 0 and targets > 0 else 0.0


def beside_share(stats: dict) -> tuple[float, str] | None:
    """(share of a map's kills with a living pack member beside the slain, how) from stats packs.kill_stats filled
    (packs.near_kills' reading); None on a boss."""
    from builder.search import models

    size, targets = models.number(stats.get("_map_size")), models.number(stats.get("_map_targets"))
    if size <= 0:
        return None
    share = max(0.0, 1.0 - targets / size)
    return share, (f"on a map, packs of {size:.1f} dying {targets:.1f} at a time: {share:.0%} of the kills have a living "
                   "pack member beside them (LOW-MEDIUM, the pack's spacing taken as within the blast)")


# Rupture the Soul / the Flesh: "Cursed Enemies killed by you, or by Allies in your Presence, have a 33% chance to explode,
# dealing a quarter of their maximum Life as Chaos (Physical) damage" (models.RUPTURE_EXPLODE, whose bound reads presets only).
RUPTURE_ENTRY = "model-missing4-rupture-on-maps"


def rupture_on_maps(texts: list[str], near: tuple | None, curses: list, resist: Any,
                    forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Rupture's explosions on a map's packs. `near`: packs.map_near (None on a boss: the bound's 0 stands);
    `resist(type)`: the map monsters' resistance in % (Physical: 0, their Armour not read, LOW)."""
    from builder.search import models

    found = [m for t in texts if (m := models.RUPTURE_EXPLODE.match(str(t).strip()))]
    if not found or near is None or not rules10.on() or RUPTURE_ENTRY in forbidden:
        return [], []
    (beside, _, how), life = near
    cursed = max((min(max(c.share, 0.0), 1.0) for c in curses or []), default=0.0)
    dps, parts = 0.0, []
    for m in found:
        chance, kind = float(m.group(1)) / 100, m.group(2).lower()
        hit = life / 4 * (1 - min(resist(kind), 100.0) / 100)
        dps += beside * cursed * chance * hit
        parts.append(f"{chance:.0%} x {hit:,.0f} {kind.capitalize()}")
    label = "Rupture: Cursed map monsters explode when killed*"
    if dps <= 0:
        return [], [{"label": label, "value": "0 DPS", "confidence": "LOW", "entry": RUPTURE_ENTRY,
                     "basis": ("no Curse of yours is up, so nothing you kill is Cursed" if cursed <= 0 else
                               f"no kill leaves a pack member beside it ({how})"),
                     "play": "Curse the pack before you kill it: each Cursed kill can explode on the monsters beside it"}]
    return [models.added_input("RuptureExplode", dps)], [{
        "label": label, "value": f"{dps:,.1f} DPS", "confidence": "LOW", "entry": RUPTURE_ENTRY,
        "basis": (f"PoB scores none of it. {beside:.2f} kills/s beside a living monster ({how}) x {cursed:.0%} of them Cursed "
                  f"(your best Curse's uptime, LOW) x {' + '.join(parts)} (a quarter of an average monster's {life:,.0f} "
                  "Life). One neighbour a blast, your damage modifiers on it not read (UNDERCOUNTS)"),
        "play": f"Curse the pack before you kill it. Without a Curse: 0; with it: {dps:,.1f} DPS of explosions"}]


# --- What a kill gives YOU: Bloodstalker's Life, Deatheater's Life and Mana, the Covenants' Recovery on Kill -----------------
# Bloodstalker (First Blood): bloodstalker_%_maximum_life_recovered_on_marked_kill 15 ("recover 15% of maximum Life when the
# Prey is slain"), one Prey a use: assassin.deaths_dagger_rate's min(uses, kills). Deatheater (a support): "Supported Skills
# consume 15 Corpses within 5 metres when entering Stealth", 1% of maximum Life and 1% of maximum Mana a Corpse: at the
# supported skill's own Stealth entries (build.stealth_entries' parts), Corpses from models.corpse_supply. Nothing read either
# (checked: git grep on both stat ids and names over builder, engine, ledger at join-192, missing-1 to -3 and items-30; PoB's
# SkillStatMap; poe2db not read). "Recover" is PoB's {pool}Recovery BASE: Recovery Rate scales it, increased Regeneration not.
PREY_SET, PREY_STAT, PREY_LIFE = "BloodstalkerPlayer", "bloodstalker_%_maximum_life_recovered_on_marked_kill", 15.0
PREY_ENTRY = "model-missing4-bloodstalker-life"
DEATHEATER, DEATHEATER_SET, DEATHEATER_ENTRY = "Deatheater", "SupportDeatheaterPlayer", "model-missing4-deatheater"
DEATHEATER_CORPSES, DEATHEATER_EACH = 15.0, 1.0
STEALTH_PART = {"Shroud": "Shroud", "Duplicity": "Duplicity", "Shadowstep": "Shadowstep", "Bloodstalker": "Assassin"}


def prey_life(life: float, rate: float, how: str, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Bloodstalker's Life at `rate` slain Prey a second (assassin.deaths_dagger_rate's answer)."""
    from builder.search import models

    if not rules10.on() or PREY_ENTRY in forbidden:
        return [], []
    each = live_stats.value(PREY_SET, PREY_STAT, PREY_LIFE)
    gain = each / 100 * max(life, 0.0) * max(rate, 0.0)
    return ([models.raw_mod("LifeRecovery", "BASE", gain, tag=PREY_ENTRY)] if gain > 0 else []), [{
        "label": "Bloodstalker: Life recovered when your Prey is slain*", "value": f"{gain:,.0f} Life/s", "confidence": "LOW",
        "entry": PREY_ENTRY, "basis": f"{each:g}% of your {life:,.0f} maximum Life a slain Prey: {how}",
        "play": ("Use Bloodstalker on a monster you are about to kill, not on the boss"
                 + (f": without a slain Prey 0, with it {gain:,.0f} Life a second" if gain > 0 else ""))}]


def deatheater(groups: list[dict], parts: dict, supply: float, users: int, life: float, mana: float,
               forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Deatheater's Life and Mana. `parts`: build.stealth_entries' entries a second by source; `supply`:
    Corpses a second, shared evenly with the build's `users` other Corpse skills (as models.corpse_model does)."""
    from builder.search import models

    held = [g for g in groups if g.get("enabled") is not False and any(
        x.get("name") == DEATHEATER and x.get("enabled", True) for x in g.get("gems") or [])]
    if not held or not rules10.on() or DEATHEATER_ENTRY in forbidden:
        return [], []
    names = {x.get("name") for g in held for x in g.get("gems") or [] if x.get("enabled", True)}
    entries = sum(models.number(parts.get(part)) for name, part in STEALTH_PART.items() if name in names)
    most = live_stats.value(DEATHEATER_SET, "support_deatheater_consume_up_to_X_corpses_on_entering_stealth",
                            DEATHEATER_CORPSES)
    corpses = min(entries * most, max(supply, 0.0) / (users + 1))
    mods, gains = [], []
    for pool, amount in (("Life", life), ("Mana", mana)):
        each = live_stats.value(DEATHEATER_SET, f"support_deatheater_recover_%_maximum_{pool.lower()}_per_corpse",
                                DEATHEATER_EACH)
        gain = corpses * each / 100 * max(amount, 0.0)
        gains.append(f"{gain:,.0f} {pool}/s")
        if gain > 0:
            mods.append(models.raw_mod(f"{pool}Recovery", "BASE", gain, tag=DEATHEATER_ENTRY))
    return mods, [{
        "label": "Deatheater: Life and Mana from Corpses on entering Stealth*", "value": ", ".join(gains), "confidence": "LOW",
        "entry": DEATHEATER_ENTRY,
        "basis": (f"{entries:.3f} Stealth entries a second by its supported skill, up to {most:g} Corpses each; {supply:.3g} "
                  f"Corpses a second lie there" + (f", shared with {users} other Corpse skill{'s' if users > 1 else ''}"
                                                   if users else "") + f": {corpses:.3g} consumed a second"),
        "play": ("Enter Stealth on top of the dead: each Corpse within 5 m gives 1% of your Life and Mana. "
                 f"Without Corpses: 0; with them: {', '.join(gains)}")}]


COVENANT_KILL = {"Covenant of Beidat": ("Mana", "skill_buff_grants_recover_%_maximum_mana_on_kill"),
                 "Covenant of Ghorr": ("Life", "skill_buff_grants_recover_%_maximum_life_on_kill")}


def covenant_kill(name: str, level: int, up: float, kills: float) -> tuple[list[dict], str]:
    """(mods, how): the Covenant's "Recover N% of maximum Life / Mana on Kill" at its uptime, for a build whose enemies die
    (recovery.py takes PoB's LifeOnKill / ManaOnKill x the kills a second)."""
    from builder.search import models

    if kills <= 0:
        return [], "Recovery on Kill: 0, no enemy dies before the boss in this fight"
    if name not in COVENANT_KILL:
        return [], "Recovery on Kill (Energy Shield): missing6.ktash_on_kill reads it"
    pool, stat = COVENANT_KILL[name]
    each = live_stats.value(COVENANT_BUFF[name][0], stat, 1.0, level)
    return ([models.line(f"Recover 1% of maximum {pool} on Kill", each * up)],
            f"Recovery on Kill: {each:g}% of maximum {pool} on {up:.0%} of your {kills:.2f} kills a second")
