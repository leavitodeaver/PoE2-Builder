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
    burn = read("take_x_fire_damage_per_sacrificial_flame_stack_on_skill_use", STEP_BURN)
    got = build.call("stats", fields=["Speed", "FireResist"])
    resist = min(max(models.number(got.get("FireResist")), 0.0), 90.0)
    lost = models.number(got.get("Speed")) * burn * flames * (1 - resist / 100)
    mods = [models.raw_mod("Speed", "MORE", 100 * (rate - 1), main.name, tag=INFERNAL_ENTRY, mod_flags=["Attack"]),
            models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (strikes - 1), main.name, tag=INFERNAL_ENTRY),
                                     strikes),
            models.raw_mod("Damage", "MORE", each * flames, main.name, tag=INFERNAL_ENTRY)]
    if lost > 0:
        mods.append(models.raw_mod("LifeDegen", "BASE", lost, tag=INFERNAL_ENTRY))
    return mods, [{
        "label": "Infernal Step: its Strikes and Damage a Sacrificial Flame*",
        "value": f"{strikes:.1f} Strikes a use, +{each * flames:.0f}% Damage", "confidence": "MEDIUM", "entry": INFERNAL_ENTRY,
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


def bunker_life(build: Any, found: list, lives: dict | None, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Bunkerbuster's Fire damage from the Life of the minion it consumes (see above)."""
    from builder.search import models

    if not rules10.on() or BUNKER_ENTRY in forbidden or not any(s.name == BUNKER for s in found):
        return [], []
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


def mark_adds(build: Any, stats: dict) -> dict:
    """What the Marks can sit on beside the boss: {"per_hit": the main skill's damage a hit, "waves": the preset's [(s
    between waves, adds a wave, share of the fight, one's Life, what)]} or, on a map, {"map": True, "cycle": s from pack to
    pack, "size", "kills": kills a second, "shares" / "lives" / "poise": by rarity}."""
    from builder.search import bosses, models, objective, packs

    read = {**(getattr(build, "stats", None) or {}), **(getattr(build, "boss_stats", None) or {})}
    damage, hits = objective.main_dps(read), models.hits_per_second(read)
    out: dict = {"per_hit": damage / hits if damage > 0 and hits > 0 else 0.0}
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
                 cast: float, every: float, on_boss: bool = True) -> dict:
    """The 10 s buff of Mark `name` with adds and maps counted: {"share": of the fight it is up, "casts": Mark casts a second
    beside those on the boss, "basis", "play", "map": whether the whole reading is a map's}. `base`: its share from the boss
    alone; `fill`: PoB's buildup a hit; `every`: the shortest time between two casts (inf: a timer applies the Mark)."""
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
        casts += share / gap * (1 if extra or not on_boss else 2)  # (at the limit the boss's own Mark must be cast again)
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
           "; the Mark's Limit is 1, so the boss's own is cast again after each")),
        play=(f"When an add comes, put {name} on it and leave it {word} before you kill it: {seconds:g} s of "
              f"{MARK_BUFF_GAIN:g}% of damage as extra {kind}. Without it: the buff is up {base:.0%} of the fight; with it: "
              f"{base + more:.0%}."))
    return out


def buff_mods(name: str, share: float, marked: float) -> list[dict]:
    """(1. above) The buff at the share of the fight it is up, the debuff at the share the boss carries the Mark."""
    from builder.search import models

    out = [models.raw_mod("BuffEffect", "MORE", 100 * (share - 1), name)] if share < 1.0 else []
    return out + ([models.line("1% more Effect of your Curses", 100 * (marked - 1), skill=name)] if marked < 1.0 else [])
