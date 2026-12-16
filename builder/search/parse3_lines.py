"""PARSE3 (16 Dec 2026): 1.0 item lines PoB 0.5's parser can't read and no ledger stand-in can carry (a ranged unique
line has no `mod:` form: ledger RAW_MOD takes one number), read by small models from the build's rolled lines
(bridge.sourceLines gives each unique line at its roll). Hooked in Assumptions.models beside PARSE2's blocks."""

from __future__ import annotations

import math
import re

from builder.search.models import line, raw_mod

# "N% of Evasion Rating also grants Chaos Damage reduction": 1.0 stat chaos_damage_reduction_%_from_evasion_rating
# (Stats 28080), on UniquePercentEvasionRatingAppliesToChaosDamage1 (40-50; Duskblight) (checked: every stat id holding
# "from_evasion" in game 27340507's Mods (Stat1-6), PassiveSkills, SoulCoreStats, GrantedEffectStatSets(PerLevel): this
# mod is the Chaos stat's one carrier; the 1.0 overlay's texts "also grants Chaos" the same; poe2db not checked: second source UNVERIFIED). PoB 0.5 parses only the Elemental form, "N% of Evasion Rating also grants
# Elemental Damage reduction" (ModParser 3260: EvasionAppliesTo<Fire|Cold|Lightning>DamageTaken BASE N); CalcDefence
# 2565 reads EvasionAppliesTo<type>DamageTaken for every type of its dmgTypeList, Chaos included, adding N% of Evasion to
# the Armour that type's hits meet. So the Chaos line is EvasionAppliesToChaosDamageTaken BASE N, the same reading PoB
# gives the Elemental line (HIGH as a mapping; how the game combines it with Armour is PoB's, not re-checked here).
EVASION_CHAOS = re.compile(r"^(\d+(?:\.\d+)?)% of Evasion Rating also grants Chaos Damage reduction$", re.I)


def evasion_chaos_model(texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for EVASION_CHAOS's lines (summed)."""
    total = sum(float(m.group(1)) for t in texts if (m := EVASION_CHAOS.match(t.strip())))
    if total <= 0:
        return [], []
    return [raw_mod("EvasionAppliesToChaosDamageTaken", "BASE", total, tag="EvasionChaos")], [{
        "label": f"{total:g}% of Evasion Rating also grants Chaos Damage reduction*",
        "value": f"{total:g}% of Evasion as Armour against Chaos hits",
        "confidence": "HIGH",
        "basis": ("given to PoB as EvasionAppliesToChaosDamageTaken, the reading PoB gives the Elemental form of the "
                  "line (its Chaos hits then meet Armour plus this share of Evasion); PoB doesn't read the Chaos line "
                  "(0 before)"),
        "play": f"without it Chaos hits meet no Evasion; with it {total:g}% of your Evasion counts as Armour against them"}]


# "Hits have N% chance to refresh Bleeding Duration": 1.0 stat local_refresh_bleeding_duration_on_hit_%_chance (Stats
# 27820, a weapon-LOCAL stat: hits with that weapon), the implicit of SwordImplcitRefreshBleedOnHitChance1 / 2 (10-15)
# (checked: every stat id holding "refresh_bleeding" in game 27340507's Mods Stat1-6, PassiveSkills, SoulCoreStats,
# GrantedEffectStatSets(PerLevel): these two mods only; the global / main_hand_ / off_hand_ / virtual_ forms have no
# carrier; poe2db not checked: second source UNVERIFIED). PoB reads nothing of it (ModParser has no "refresh bleeding" form: checked by grep).
# PoB holds one Bleed at a time (maxStacks 1, CalcOffence 5228) and counts it by applications x Duration (ailmentStacks,
# 5257-5261): the uptime below one, and past it the "strongest one applies" roll average (5306-5308). A refresh resets
# the Bleeds already on the target to their full Duration D, so a Bleed lives on while refreshing hits come less than D
# apart: with refreshing hits at rate L (this weapon's hits a second x the chance, taken as random), its expected life is
# (e^(L D) - 1) / L (a renewal: the first gap over D ends it), at most the fight's length (flasks.fight_length). Counted as
# that factor on the main skill's Bleed Duration (EnemyBleedDuration MORE), which PoB's uptime and roll average then read.
# The rate is the build's own: the main Attack's hits a second (PoB's HitSpeed or Speed x HitChance), with the weapon's
# share of them (one weapon: all; two weapons alternating: half each; a skill hitting with both each use: all). MEDIUM:
# random refreshes; Bleeds from other skills not counted (the lower reading); RE-CHECK at 1.0 whether a refresh also
# re-applies the Bleed's damage (taken as the duration only, as the line says).
BLEED_REFRESH = re.compile(r"^Hits have (\d+(?:\.\d+)?)% chance to refresh Bleeding Duration$", re.I)
BLEED_REFRESH_TAG = "BleedRefresh"
BLEED_REFRESH_FIELDS = ["HitSpeed", "Speed", "HitChance", "BleedDuration", "BleedDPS", "DualWieldDoubleHits",
                        "MainHandHitChance", "OffHandHitChance"]
# (AUDIT97 A67-323a) the hands the main skill hits with: PoB fills output.MainHand / OffHand only for the hands its pass
# uses (CalcOffence 2517-2555; the bridge reads them as MainHand<field>, bridge.lua 2219), so a held weapon the skill
# can't hit with (a two-hander beside another weapon) gets none of the hits.
HAND_OF = {"Weapon 1": "MainHandHitChance", "Weapon 2": "OffHandHitChance"}
WEAPON_SLOTS = ("Weapon 1", "Weapon 2")


def bleed_life_factor(rate: float, duration: float, fight: float) -> float:
    """A Bleed's expected life over its Duration with refreshing hits at `rate` a second: (e^(rate D) - 1) / (rate D),
    capped at the fight's length / D (and at least 1)."""
    if rate <= 0 or duration <= 0:
        return 1.0
    x = rate * duration
    cap = max(fight / duration, 1.0) if fight > 0 else float("inf")
    if x > 50:  # (e^50: far past any fight's length)
        return cap if cap != float("inf") else math.exp(50) / x
    return max(1.0, min((math.expm1(x)) / x, cap))


def bleed_refresh_model(lines: list[tuple[str, str]], weapons: set[str], read: dict, main_name: str | None,
                        attack: bool, fight: float, fight_how: str = "") -> tuple[list[dict], list[dict]]:
    """(mods, notes) for BLEED_REFRESH. `lines`: (source, text) of the build's lines (bridge.sourceLines' "item:<slot>");
    `weapons`: the weapon slots holding a weapon (not a shield, focus or quiver); `read`: PoB's BLEED_REFRESH_FIELDS for
    the main skill WITHOUT this model's mod; `attack`: the main is an Attack; `fight`: the fight's seconds."""
    chances = {}
    for source, text in lines:
        if (m := BLEED_REFRESH.match(text.strip())) and source.startswith("item:") and source[5:] in WEAPON_SLOTS:
            chances[source[5:]] = chances.get(source[5:], 0.0) + float(m.group(1)) / 100
    if not chances:
        return [], []
    label = f"{max(chances.values()):.0%} chance to refresh Bleeding Duration on Hit*"

    def zero(why: str) -> tuple[list[dict], list[dict]]:
        return [], [{"label": label, "value": "+0", "confidence": "MEDIUM", "basis": why,
                     "play": "the line needs an Attack with this weapon that inflicts Bleeding"}]

    if main_name is None or not attack:
        return zero("the main skill isn't an Attack, so it makes no hits with the weapon: 0")
    duration, bleed = float(read.get("BleedDuration") or 0), float(read.get("BleedDPS") or 0)
    if duration <= 0 or bleed <= 0:
        return zero(f"{main_name} inflicts no Bleeding (PoB's BleedDPS 0): nothing to refresh")
    hits = float(read.get("HitSpeed") or read.get("Speed") or 0) * float(read.get("HitChance") or 0) / 100
    both = read.get("DualWieldDoubleHits") is True
    held = [s for s in WEAPON_SLOTS if s in weapons]
    if any(read.get(HAND_OF[s]) is not None for s in held):
        held = [s for s in held if read.get(HAND_OF[s]) is not None]
    rate = sum(hits * (1.0 if (len(held) < 2 or both) else 0.5) * c for s, c in chances.items() if s in held)
    factor = bleed_life_factor(rate, duration, fight)
    if factor <= 1.0:
        return zero(f"no refreshing hit with the weapon ({rate:.3f} a second): 0")
    capped = fight > 0 and abs(factor - fight / duration) < 1e-9
    return [raw_mod("EnemyBleedDuration", "MORE", round(100 * (factor - 1), 2), main_name, tag=BLEED_REFRESH_TAG)], [{
        "label": label, "value": f"x{factor:.2f} Bleed life", "confidence": "MEDIUM",
        "basis": (f"{main_name}: {hits:.2f} hits a second" + (", the weapon's half of two alternating" if
                  len(held) == 2 and not both and len(chances) < 2 else "") + f", {rate:.3f} refreshing hits a second; a "
                  f"{duration:.1f} s Bleed lives (e^(L D) - 1) / L = {factor * duration:.1f} s on average"
                  + (f" (capped at the fight, {fight:.0f} s: {fight_how})" if capped else "")
                  + ", given to PoB as Bleed Duration, so its uptime and the strongest-Bleed average read it (refreshes "
                    "taken as random; Bleeds of other skills not counted); PoB doesn't read the line (0 before)"),
        "play": f"without it a Bleed lasts {duration:.1f} s; with it about {factor * duration:.1f} s while you keep hitting"}]


# "Bow Rain Skills fire N% increased number of Projectiles": 1.0 stat bow_rain_skills_number_of_arrows_+% (Stats 30081),
# BowImplicitRainSkillArrows1 (50; a bow base implicit, items10's base table) (checked: every stat id holding "rain" with
# "projectile" / "arrow" in game 27340507's Stats; Mods rows holding 30081: this one). PoB 0.5 has no "increased number of
# Projectiles" form (checked: ModParser "number of projectiles" keys 4986 / 4990, both other mechanics); its projectile
# count is sum(BASE) x More(ProjectileCount) (CalcOffence 1120 / 1451). Given as ProjectileCount MORE N on the main skill
# when it is a Bow Rain skill (SkillType Bow and Rain: Rain of Arrows and the other Rain-typed bow skills; a Spear Rain
# skill isn't a Bow one); MECH-B's crossbow "+1 Rain projectile" is the BASE twin (r10_mechb3.rain_projectiles). Rain of
# Arrows' boss model (models.rain_landing_share) reads the arrow count as how long a rain lasts. MEDIUM: an "increased
# number" taken as x(1 + N%) of the whole count (no other increase of the count exists to add to: the same Stats search),
# rounding UNVERIFIED; a Rain side skill isn't read (named).
BOW_RAIN_MORE = re.compile(r"^Bow Rain Skills fire (\d+(?:\.\d+)?)% increased number of Projectiles$", re.I)


def bow_rain_model(texts: list[str], main_name: str | None, main_types: set[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for BOW_RAIN_MORE (summed)."""
    pct = sum(float(m.group(1)) for t in texts if (m := BOW_RAIN_MORE.match(t.strip())))
    if pct <= 0 or main_name is None:
        return [], []
    label = f"Bow Rain Skills fire {pct:g}% increased number of Projectiles*"
    if not {"Bow", "Rain"} <= set(main_types):
        return [], [{"label": label, "value": "+0", "confidence": "HIGH",
                     "basis": f"{main_name} isn't a Bow Rain skill (a Rain side skill isn't read)",
                     "play": "the line needs a Bow Rain skill such as Rain of Arrows"}]
    return [raw_mod("ProjectileCount", "MORE", pct, main_name, tag="BowRainArrows")], [{
        "label": label, "value": f"x{1 + pct / 100:g} arrows", "confidence": "MEDIUM",
        "basis": (f"{main_name}: x{1 + pct / 100:g} the arrows a use, given to PoB as its projectile count (a rain then "
                  "lasts longer on the boss: models.rain_landing_share); PoB doesn't read the line (0 before); the "
                  "game's rounding of the count UNVERIFIED"),
        "play": f"without it {main_name}'s own arrow count; with it x{1 + pct / 100:g}"}]


# "Gain N Tailwind after expending a total of M Combo": 1.0 stat on QuarterstaffImplicitTailwindPerCombo1 (1 per 10; a
# quarterstaff base implicit) (checked: every stat id holding "tailwind" in game 27340507's Stats, and the Mods rows
# holding them: this one carries the Combo form; poe2db not checked: second source UNVERIFIED). PoB 0.5 reads nothing of it (its Tailwind keys,
# ModParser 697 / 973 / 1583 / 1851 / 6518: none is a gain line). Tailwind (KeywordPopups): a stacking Buff, 2% increased
# Skill Speed a stack (and movement, Evasion, Deflection), at most 10, all lost when Hit. Its gain rate is the build's
# own: the Combo its Combo skills expend a second (assumptions.combo_spends: each skill with a Combo requirement at
# usage.combo_rate's rotation x the Combo a use) x N / M; summed with the build's other Tailwind gains into MECH-B's
# models.tailwind_model (one buff, one stack count, lost at each boss hit that lands or is Blocked). No Combo skill: 0.
# MEDIUM: a use taken to expend its required Combo (a skill expending more than its requirement: an undercount);
# Vruun's Inevitability's Combo not summed (as combo_spends).
TAILWIND_COMBO = re.compile(r"^Gain (\d+) Tailwind after expending a total of (\d+) Combo$", re.I)


def tailwind_combo_gains(texts: list[str], spends_of) -> list[tuple[float, str]]:
    """[(Tailwind gained a second, how)] for TAILWIND_COMBO's lines; `spends_of()`: assumptions.combo_spends(build)."""
    found = [(int(m.group(1)), int(m.group(2))) for t in texts if (m := TAILWIND_COMBO.match(t.strip()))]
    if not found:
        return []
    spends, parts = spends_of()
    combo = sum(uses * each for uses, each, _ in spends)
    out = []
    for gain, every in found:
        if every <= 0:
            continue
        rate = combo * gain / every
        out.append((rate, f"{rate:.3f}/s from expending Combo ({combo:.2f} Combo/s: "
                          + ("; ".join(parts) or "no Combo skill in the build") + f"; {gain} a {every} Combo)"))
    return out


# "Chaos Resistance of Enemies in your Presence is 0": 1.0 stat enemies_in_presence_have_no_chaos_resistance on
# UniqueLoreweaveOriginalSin2 / UniqueEnemiesInPresenceHaveNoChaosResistance1 (Original Sin; items10.UNIQUE_TEXT_10 adds
# the line) (checked: the 1.0 overlay sweep's sources for the line, scratch/manager/r10/gaps10/sweep-overlay-27404403;
# poe2db not checked: second source UNVERIFIED). PoB 0.5 drops it (probe POE2T29708, parseLines: the PLAYER's ChaosResist
# OVERRIDE 0 with " of Enemies in your Presence " left over, unsupported; no "enemies in your presence have N% chaos
# resistance" form reads it either). The model: while the boss stands in the build's Presence (conditions.boss_in_presence:
# its distance against PoB's PresenceRadius), the enemy's ChaosResist OVERRIDE 0, which PoB's calcResistForType reads
# for hits and damage over time (CalcOffence 687, enemyDB:Override). Outside it: 0, with a note. MEDIUM: "is 0" taken as
# PoB's Override (a Curse or Exposure lowering the boss's Chaos Resistance under 0 is then lost too, as the line says;
# the game's ordering UNVERIFIED).
CHAOS_RES_ZERO = re.compile(r"^Chaos Resistance of Enemies in your Presence is 0$", re.I)
CHAOS_RES_ZERO_TAG = "PresenceChaosResZero"


def chaos_res_zero_model(texts: list[str], presence: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for CHAOS_RES_ZERO; `presence`: conditions.boss_in_presence(build, None)."""
    if not any(CHAOS_RES_ZERO.match(t.strip()) for t in texts):
        return [], []
    label = "Chaos Resistance of Enemies in your Presence is 0*"
    how = presence.get("_boss_presence_how", "")
    if not presence.get("_boss_in_presence"):
        return [], [{"label": label, "value": "+0", "confidence": "MEDIUM",
                     "basis": f"the boss isn't in your Presence ({how}): 0",
                     "play": "stand within your Presence radius of the boss to strip its Chaos Resistance"}]
    return [raw_mod("ChaosResist", "OVERRIDE", 0, tag=CHAOS_RES_ZERO_TAG, enemy=True)], [{
        "label": label, "value": "boss Chaos Resistance 0", "confidence": "MEDIUM",
        "basis": (f"{how}: the boss's Chaos Resistance set to 0 (PoB's enemy ChaosResist Override, read for hits and "
                  "damage over time); PoB doesn't read the line (0 before)"),
        "play": "without it the boss's own Chaos Resistance; with it 0 while it stands in your Presence"}]


# "Hits that Freeze targets always inflict Bleeding" (UniqueHitsThatFreezeAlwaysBleed1) and "Aggravate Bleeding on
# targets you Freeze" (UniqueAggravateBleedOnFreezing1): PoB 0.5 parses nothing of either (the 1.0 overlay sweep). Their
# rate is the build's own: the boss's Freezes a second credited to the main skill's hits (conditions.own_freeze_rate:
# models.buildup_rate x its share of the bar's fill; the boss's threshold, its x6 window after each Freeze and the pause
# while Frozen in it). No Freeze: 0, with a note.
# - Bleed: the hit that Freezes Bleeds whatever its roll, so the main skill's Bleed chance a hit rises by
#   f x (1 - c) (f: its hits that Freeze, freezes / hits; c: PoB's BleedChancePerHit read without this mod), given to PoB
#   as "N% chance to inflict Bleeding" on the main skill. MEDIUM: the freezing hit taken as one of the main skill's.
# - Aggravate: each Freeze Aggravates every live Bleed (KeywordPopups Aggravate: "...do so to all Bleeding Debuffs
#   currently on that target"), the same event form as Rusted Spikes' Pins: a cycle (period 1 / freezes, one event at its
#   start) handed to MECH's models.aggravate_model, which sizes the extra (PoB's Aggravated: AilmentMagnitude MORE 100 on
#   Bleed, CalcSetup 1000).
FREEZE_BLEED = re.compile(r"^Hits that Freeze (?:targets|enemies) always inflict Bleeding$", re.I)
AGGRAVATE_ON_FREEZE = re.compile(r"^Aggravate Bleeding on (?:targets|enemies) you Freeze$", re.I)
FREEZE_BLEED_TAG = "FreezeBleed"
FREEZE_BLEED_FIELDS = ["BleedChancePerHit", "BleedDPS"]
AGGRAVATE_ON_FREEZE_NAME = "Aggravate Bleeding on targets you Freeze"


def freeze_bleed_model(texts: list[str], freezes: float, freeze_how: str, hits: float, chance_pct: float, bleed: float,
                       main_name: str | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for FREEZE_BLEED: `freezes` / `hits` a second (the main skill's), `chance_pct` its Bleed chance a hit
    and `bleed` PoB's BleedDPS, both read without this mod."""
    if not any(FREEZE_BLEED.match(t.strip()) for t in texts):
        return [], []
    label = "Hits that Freeze always inflict Bleeding*"
    if main_name is None or freezes <= 0 or hits <= 0:
        return [], [{"label": label, "value": "+0", "confidence": "MEDIUM",
                     "basis": f"no Freeze of the boss from the main skill's hits ({freeze_how}): 0",
                     "play": "the line needs a main skill that Freezes the boss"}]
    c = min(max(chance_pct, 0.0), 100.0) / 100
    f = min(freezes / hits, 1.0)
    extra = f * (1 - c)
    if extra <= 0:
        return [], [{"label": label, "value": "+0", "confidence": "HIGH",
                     "basis": f"{main_name} already Bleeds on every hit: nothing to add"}]
    return [line("1% chance to inflict Bleeding", 100 * extra, skill=main_name, tag=FREEZE_BLEED_TAG)], [{
        "label": label, "value": f"+{100 * extra:.2f}% Bleed chance a hit", "confidence": "MEDIUM",
        "basis": (f"{main_name}: {freezes:.3f} Freezes a second ({freeze_how}) of its {hits:.2f} hits: {f:.1%} of its "
                  f"hits Freeze, each Bleeding whatever its {c:.0%} roll"
                  + ("" if bleed > 0 else " (PoB's BleedDPS 0 before: a Bleed needs Physical hit damage)")
                  + "; PoB doesn't read the line (0 before)"),
        "play": f"without it {c:.0%} a hit; with it {c + extra:.2%} while you Freeze the boss"}]


def freeze_aggravate_cycle(freezes: float, freeze_how: str) -> tuple[str, float, float, float, bool, str]:
    """AGGRAVATE_ON_FREEZE as models.aggravate_model's cycle (name, period, window, hits in it, at start, how); period 0
    (aggravate_model drops it) without a Freeze."""
    if freezes <= 0:
        return (AGGRAVATE_ON_FREEZE_NAME, 0.0, 0.0, 0.0, True, f"no Freeze of the boss ({freeze_how})")
    return (AGGRAVATE_ON_FREEZE_NAME, 1.0 / freezes, 0.0, 0.0, True,
            f"the boss Frozen by the main skill's hits every {1 / freezes:.1f} s ({freeze_how}), each Aggravating every "
            "live Bleed")
