"""R10 MECHAB1's 1.0 models (the second MECH-A worker: ailments, buildup, Armour Break, Exposure, grounds and the uniques /
supports that feed them; scratch/manager/r10/queues/MECHA2.tsv). Each model cites its 1.0.0 patch-note line
(scratch/manager/research/patchnotes/1.0.0.md); numbers the notes don't give are PROVISIONAL (poe2db 1.0, 8 Dec 2026) in one
named constant each, for the 11 Dec game-file export to replace; readings that can't be settled before 1.0 are on
scratch/manager/r10/recheck/MECHAB1.md. Pure functions: the Conditions / Assumptions hooks hand them the build's numbers."""
from __future__ import annotations

import re

from builder import rules10
from builder.search import models
from builder.search.objective import number


# Brittle Armour (1.0.0 line 1197; an UNDERCOUNT for Cold hitters): "Brittle Armour: Now also has Fully Broken Armour you
# inflict with Supported Skill also increases Cold Damage Taken from Hits." Read as PoB reads its 0.5 twins ("fully broken
# armour you inflict also increases fire / cold and lightning damage taken from hits": ModParser's ArmourBreak<Element>
# DamageTaken flags, CalcPerform 727-742: the Fully Broken effect, 20 x (1 + increased effect), also on that element's
# damage taken from Hits): the boss's Cold damage taken from Hits rises by Fully Broken's 1.0 25% (models.FULLY_BROKEN_INC_10
# on PoB's 20) while it is Fully Broken, for the Full Breaks the supported (main) skill inflicts: its share of the Armour
# broken a second (1 - the other groups' Breaks over the total, conditions._break_endurance's split; MEDIUM: a Full Break
# credited to the sources in proportion to the Armour they break). PoB's flag can't be weighed by a share, so the 25% is
# a raw Cold damage taken INC on the boss under its ArmourFullyBroken condition (the box's ON arm), x the share. Not
# carried: the build's increased Fully Broken / Sundered effect lines on the Cold part (a small UNDERCOUNT, MEDIUM). The
# support on a side skill only: 0 (conditions reads it on the main skill only, as its Freeze-break; a GAP, labelled).
# Caveats checked: what changes it, by meaning: the Full Break share (the Armour Break model: every source), who completes
# the Full Breaks (the split above), Fully Broken's effect (the INC lines: not carried, above), Sundered Armour (its
# raise on the Cold part: not carried), the boss's Cold hits (only Cold damage from Hits gains).
BRITTLE_ARMOUR = "Brittle Armour"
# % (1.0.0 line 561: "Fully Broken Armour now grants 25% increased Physical Damage taken"): derived from models' 1.0 raise
# on PoB's hard-coded 20 (CalcPerform 728; models.FULLY_BROKEN_INC_10, the manager 08 Dec 23:06: one source, not two)
FULLY_BROKEN_TAKEN_10 = 20.0 * (1 + models.FULLY_BROKEN_INC_10 / 100)


def brittle_main_share(stats: dict) -> tuple[float, str]:
    """(the share of the boss's Full Breaks the main skill inflicts, how) when Brittle Armour supports it (conditions put
    stats["_brittle_break"]); (0.0, "") without it."""
    if not stats.get("_brittle_break"):
        return 0.0, ""
    total = number(stats.get("_break_rate_all"))
    scale = number(stats.get("_break_side_scale")) or 1.0
    side = sum(number(o[1]) for o in stats.get("_break_others") or []) * scale
    share = max(0.0, 1.0 - side / total) if total > 0 else 1.0
    return share, (f"{share:.0%} of the Armour broken is the supported main skill's" if share < 1
                   else "the supported main skill inflicts every Full Break")


# (R10 MODEL19, A80-34: a small UNDERCOUNT) the support's implicit is fully_broken_armour_and_sundered_armour_you_inflict_
# also_applies_to_cold_damage (1.0 SupportBrittleArmourPlayer): Sundered Armour's "additional 25%" (KeywordPopups
# SunderedArmour; models.sundered_mods' 1.0 25, PoB's 20 x SUNDER_INC_10) reaches Cold too, for the Sundered share of
# the Fully Broken time (Assumptions.sunder_share), on the same Full Breaks the supported skill inflicts (`share`).
SUNDERED_TAKEN_10 = 20.0 * models.SUNDER_INC_10 / 100


def brittle_cold_mods(share: float, how: str, sundered: float = 0.0) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Brittle Armour's 1.0 Cold damage taken (the note above); none under 0.5 or without the support.
    `sundered`: the share of the Fully Broken time the boss is Sundered (A80-34)."""
    if not rules10.on() or share <= 0:
        return [], []
    sundered = min(max(sundered, 0.0), 1.0)
    value = (FULLY_BROKEN_TAKEN_10 + SUNDERED_TAKEN_10 * sundered) * min(share, 1.0)
    return ([models.raw_mod("ColdDamageTaken", "INC", value, enemy=True, enemy_condition="ArmourFullyBroken", hit_only=True)],
            [{"label": "Brittle Armour: Fully Broken also raises Cold damage taken (1.0)*",
              "value": f"+{value:.3g}% increased Cold damage taken from Hits while Fully Broken",
              "confidence": "MEDIUM (1.0.0 line 1197; RE-CHECK at 1.0: the effect's size taken as Fully Broken's 25%)",
              "basis": (f"Fully Broken Armour the supported skill inflicts also increases Cold damage taken from Hits: "
                        f"({FULLY_BROKEN_TAKEN_10:g}%" + (f" + Sundered's {SUNDERED_TAKEN_10:g}% x {sundered:.0%} of the "
                                                         "Fully Broken time" if sundered > 0 else "")
                        + f") x {min(share, 1.0):.0%} ({how}); the build's increased Fully Broken effect lines not "
                        "carried on the Cold part (a small undercount)")}])


# Battershout's 1.0 flat Physical part (1.0.0 line 1180; an UNDERCOUNT): "Battershout: Now also has a flat Physical Damage
# component that scales with the level of the socketed Skill gem, dealing 215 to 322 Physical Damage at level 20. Now has a
# Critical Hit Chance of 5% (previously none)." Each explosion's base (bridge.battershoutHit: PoB's PhysicalMin = Max = the
# base, so the build's modifiers, the Warcry keyword and the boss's mitigation apply to both parts) becomes 40% of the
# boss's Armour + the flat part's average. The level is the socketed Warcry gem's (the group's own level; the build's
# "+N to Level of ..." lines not read, a GAP, LOW). Other levels than 20: no source gives them before the 11 Dec export
# (poe2db 8 Dec shows only the note's level-20 range): taken to grow 5.5% a level from 20 (PoB's incrementalEffectiveness
# 0.055 for TriggeredBattershoutExplosionPlayer, the game's damage growth for this effect; LOW, RE-CHECK at 1.0). The 5%
# crit: PoB's 0.5 data already gives the explosion additional_base_critical_strike_chance 500 (sup_str.lua), poe2db "+5%
# to Critical Hit Chance": no change made (both written down; the note's "previously none" disagrees with the 0.5 data).
# No double count when PoB 1.0 adds the flat part: the bridge overrides the skill's base damage with ours (FIXUP10: as a
# SkillData mod applied last; setting skillData alone was overwritten by the 1.0 data's own flat base, so only the flat part
# was scored).
BATTERSHOUT_FLAT_20 = (215.0, 322.0)  # (1.0.0 line 1180, level 20)
BATTERSHOUT_FLAT_GROWTH = 1.055  # (the old reading, kept for reference only: no longer used)
# (RECHECK3, 11 Dec: the 1.0 export settles the other levels, DIFFERENT below 20) TriggeredBattershoutExplosionPlayer's
# secondary_minimum / maximum_base_physical_damage 0.8 / 1.2 x PoB's effectiveness (CalcTools.lua 189-192: the set's
# BaseEffectiveness 1, IncrementalEffectiveness / DamageIncrementalEffectiveness at each level's ActorLevel, x
# SkillDamageBaseEffectiveness 3.885), data/snapshot-27312575: level 20 214.9-322.4 (the note's 215-322, CONFIRMED),
# level 19 186-280, 10 46-70, 1 3.1-4.7. The 5.5%-a-level reading overcounted every level below 20 (x2.7 at 10).
# additional_base_critical_strike_chance 500 (5%): CONFIRMED, as PoB's 0.5 data. Its 40% of the broken Armour:
# support_battershout_physical_damage_equal_to_%_of_broken_armour 40, CONFIRMED.
BATTERSHOUT_FLAT_BY_LEVEL_1_0 = (
    (3.1, 4.7), (5.3, 8.0), (8.5, 12.7), (12.0, 18.1), (16.1, 24.2), (20.7, 31.1), (26.0, 39.0), (31.9, 47.9),
    (38.7, 58.1), (46.4, 69.6), (55.1, 82.7), (65.1, 97.6), (76.4, 114.6), (89.2, 133.8), (103.9, 155.8),
    (120.6, 180.9), (139.7, 209.5), (161.5, 242.2), (186.4, 279.6), (214.9, 322.4), (247.6, 371.4), (285.1, 427.6),
    (328.1, 492.1), (377.5, 566.3), (434.4, 651.7), (500.0, 750.0), (575.6, 863.4), (663.0, 994.4), (763.9, 1145.9),
    (880.9, 1321.3), (1016.4, 1524.6), (1173.7, 1760.6), (1356.6, 2034.8), (1569.4, 2354.0), (1817.4, 2726.0),
    (2106.8, 3160.2), (2445.0, 3667.6), (2840.9, 4261.4), (3304.9, 4957.3), (3849.4, 5774.1))  # (levels 1-40)


def battershout_flat(level: float) -> tuple[float, str]:
    """(the flat Physical part's average per explosion, how) at the socketed Warcry's `level`; (0.0, "") under 0.5."""
    if not rules10.on():
        return 0.0, ""
    level = max(1.0, min(number(level) or 20.0, 40.0))
    at = int(level)  # (a gem level is whole: the table's row)
    low, high = BATTERSHOUT_FLAT_BY_LEVEL_1_0[at - 1]
    return (low + high) / 2, (f"+ the 1.0 flat {low:,.0f}-{high:,.0f} Physical (the Warcry at level {at}; the 1.0 export's "
                              "TriggeredBattershoutExplosionPlayer table)")


# Thunderstep's Thunderous Impact (1.0.0 lines 343-346; an UNDERCOUNT: Shocked Ground the tool never made): "Now grants the
# Thunderous Impact Skill, and Skills which Leap into the air Trigger Thunderous Impact when you land. Thunderous Impact
# slams the ground with thunderous force, dealing attack damage which isn't based on your equipped weapon, and leaving
# Shocked Ground in the area." poe2db 8 Dec (Thunderous_Impact, level 19 as Thunderstep grants it: "Grants Skill: Level 19
# Thunderous Impact"): "Impact radius is 2.2 metres", "Shocked Ground duration is 8 seconds" (provisional). Counted here:
# the Shocked Ground, one patch a landing, at the build's own leaps (THE USER's no-flat-rates rule): every skill of the
# build whose type is Jumping (PoB's / the game's SkillType for skills that leap: Leap Slam, Pounce, Vaulting Impact,
# Molten Crash, Thunderous Leap, Stampede, Devour, Wave of Frost, Escape Shot, Disengage in today's gem data; MEDIUM that
# the 1.0 trigger reads that type), at its uses a second (the main skill at its share of the fight, the others at their
# group's rate / the search's press choice, as _human_shifts reads presses). A leap that lands AWAY from the boss lays its
# patch there: Escape Shot and Disengage leap backwards (their descriptions), so their landings are not taken to reach the
# boss (0, said; LOW). The patch is laid at the boss for the others (a leap at the target, LOW), and the boss walks out of
# it as from every ground (ground_stay). Its own hit (443% Attack Damage, 139-208 Physical + 35-659 Lightning base at level
# 19, 9% crit, "68% more Area of Effect" / "2 additional Aftershocks if you've sprinted Recently"): MECH-B's (the triggered
# hit; Conditions publishes build.thunderous_impact = (landings a second, how) for it). The sprint's part:
# missing10.sprint_slam (MISSING10 U54).
THUNDEROUS_IMPACT = "Thunderous Impact"
THUNDEROUS_IMPACT_SECONDS = 8.0  # (poe2db 1.0, 8 Dec 2026, provisional)
THUNDEROUS_IMPACT_RADIUS = 2.2  # m (poe2db 1.0, 8 Dec 2026, provisional)
THUNDEROUS_IMPACT_LINE = re.compile(r"Skills which leap into the air Trigger Thunderous Impact when you land", re.I)
# Its own hit (the manager 08 Dec 23:05: MECHAB1's; poe2db 1.0 level 19, provisional, a re-check line): 443% Attack
# Damage (PoB's baseMultiplier 4.43), 139-208 Physical and 35-659 Lightning base (a weapon-independent attack: PoB's
# nonWeaponAttack main_hand_weapon_<type>_damage stats), 9% base Critical Hit Chance. bridge.grantedAttackHit scores
# one landing in PoB with the build's modifiers (attack, area, Physical, Lightning, crit), as a skill of its own in a
# temporary group; the added DPS is landings a second x its AverageDamage. Its gem level: PoB's built level (MECHR31, below;
# the build's +levels to it not read: UNVERIFIED which apply). No Slam / Melee
# keyword given (UNVERIFIED: its tags not confirmed; a lower reading where the build has Slam lines).
# Granted at the LEVEL-20 roll (THE USER's rule, 8 Dec, via the manager 08 Dec 23:56 / 09 Dec 00:17: item-granted skill
# levels roll up to 20; COV75's 1.0 text "Grants Skill: Level (1-20) Thunderous Impact"): poe2db shows level 19 only, so
# the level-19 numbers are carried to 20 on a weapon-independent attack's own curve, PoB's Blood Explosion
# (BloodhoundsMarkExplosionPlayer, act_dex.lua: baseMultiplier 3.79 -> 4.08, base damage 182-273 -> 196-294 from level
# 19 to 20). BEST JUDGMENT (its own curve isn't published), a re-check line; the crit chance doesn't move with level.
THUNDEROUS_IMPACT_LEVEL = 20
THUNDEROUS_IMPACT_19 = {"mult": 4.43, "Physical": (139, 208), "Lightning": (35, 659)}  # (poe2db 1.0, level 19)
LEVEL_20_CURVE = {"mult": 4.08 / 3.79, "min": 196 / 182, "max": 294 / 273}  # (Blood Explosion, level 19 -> 20)
# (RECHECK3, 11 Dec: the 1.0 export, TriggeredThunderousImpactPlayer, data/snapshot-27312575) level 20: BaseMultiplier
# 38700 (487%; level 19's 34300 = 443%, poe2db's: CONFIRMED), main_hand_weapon Physical 0.4-0.6 / Lightning 0.1-1.9 x
# PoB's effectiveness 373.2 = 149-224 Physical, 37-709 Lightning (the curve's 150-224 / 38-710 within 1; its 4.77
# multiplier was 2% low: DIFFERENT, now the file's 4.87), SpellCritChance 900 (9%), radius 22, 8 s: CONFIRMED.
THUNDEROUS_IMPACT_MULT = 4.87
THUNDEROUS_IMPACT_CRIT = 9.0
THUNDEROUS_IMPACT_DAMAGE = {"Physical": (149, 224), "Lightning": (37, 709)}
# (MECHR31, ROLLCHECK1's routed OVER, 17 Dec) the level is a ROLL ("Grants Skill: Level (1-20) Thunderous Impact", THE
# USER: "items can roll higher levels"), and the game / PoB use the highest level up to it whose requirements the
# character meets (0.5.4 line 49; MECHR30's models.item_skill_built_level): the constants above are level 20's only.
# By level (BaseMultiplier, Physical, Lightning): the 1.0 overlay's TriggeredThunderousImpactPlayer (data/pob-data-1_0/
# game-27464856 Data/Skills/other.lua: levels' baseMultiplier, statSets' main_hand_weapon_* rows; scratch/mechr31/
# ti_table.py), level 20 = the constants above (RECHECK3's CONFIRMED reading). Level 1 has no baseMultiplier: 1.
THUNDEROUS_IMPACT_BY_LEVEL = {
    1: (1.0, (5, 8), (1, 26)), 2: (1.1, (9, 14), (2, 43)), 3: (1.21, (14, 21), (4, 67)),
    4: (1.33, (19, 29), (5, 92)), 5: (1.45, (25, 37), (6, 118)), 6: (1.57, (31, 46), (8, 146)),
    7: (1.7, (37, 56), (9, 176)), 8: (1.84, (44, 66), (11, 208)), 9: (1.96, (51, 76), (13, 241)),
    10: (2.1, (58, 87), (14, 275)), 11: (2.26, (66, 98), (16, 311)), 12: (2.44, (74, 110), (18, 349)),
    13: (2.63, (82, 123), (20, 389)), 14: (2.85, (90, 136), (23, 430)), 15: (3.1, (99, 149), (25, 472)),
    16: (3.38, (109, 163), (27, 516)), 17: (3.69, (118, 178), (30, 562)), 18: (4.03, (128, 193), (32, 610)),
    19: (4.43, (139, 208), (35, 659)), 20: (4.87, (149, 224), (37, 709))}


def thunderous_impact_level(groups: list[dict], texts: list[str]) -> tuple[int, str]:
    """(MECHR31) (the level Thunderous Impact hits at, how): the grant line's level (a "(1-20)" roll reads its top, the
    level-20 roll the search assumes; no grant line read: 20, as before), capped by the level PoB built it at
    (models.item_skill_level / item_skill_built_level: the item's loaded roll, capped by the character's level and
    attributes). Without a PoB group for it the line's level, its requirements unchecked (UNVERIFIED)."""
    line = next((t for t in texts or () if THUNDEROUS_IMPACT_GRANT.search(t)), None)
    line_level = (granted_level(THUNDEROUS_IMPACT_GRANT.search(line).group(0)) if line else 0) or THUNDEROUS_IMPACT_LEVEL
    built = models.item_skill_built_level(groups, THUNDEROUS_IMPACT)
    level = max(1, min(20, models.item_skill_level(line_level, built)))
    if built is None:
        return level, f"level {level}: the grant line's, PoB built no group for it (its requirements unchecked: UNVERIFIED)"
    return level, (f"level {level}, as PoB built it" + (f" (the line's {line_level} capped by the character's level and "
                                                          f"attributes, 0.5.4 line 49)" if level < line_level else ""))
LEAPS_AWAY = ("Escape Shot", "Disengage")  # (their descriptions: a leap backwards)
JUMPING = "Jumping"


def thunderous_landings(texts: list[str], leapers: dict[str, tuple[set, float]]) -> tuple[float, str]:
    """(landings a second that Trigger Thunderous Impact at the boss, how): `leapers` {skill: (its skill types, uses a
    second)} for the build's skills (the main one at its share); (0.0, "") without Thunderstep's line."""
    if not any(THUNDEROUS_IMPACT_LINE.search(t) for t in texts):
        return 0.0, ""
    rate, parts, away = 0.0, [], []
    for name, (types, uses) in sorted(leapers.items()):
        if JUMPING not in (types or ()) or number(uses) <= 0:
            continue
        if name in LEAPS_AWAY:
            away.append(name)
            continue
        rate += number(uses)
        parts.append(f"{name} {number(uses):.2f}/s")
    how = ("; ".join(parts) or "the build uses no skill that leaps into the air: 0") + (
        f"; {', '.join(away)} leap backwards, landing away from the boss: not counted" if away else "")
    return rate, f"{THUNDEROUS_IMPACT} on landing from a leap ({how})"


# Birth of Fury's Flamewalker skill (1.0.0 lines 211-214; an UNDERCOUNT for the new item, whose 0.5 "Drop Ignited Ground
# while moving" line is gone, line 212): "Now grants the Flamewalker Skill. while active, stride forth with the glorious aid
# of Ngamahu leaving a trail of Ignited Ground with every step. Ignites inflicted by this skill are able to Spread." Read
# from the item's "Grants Skill: Level N Flamewalker" line (poe2db 8 Dec doesn't show the 1.0 item's text yet: the form of
# Thunderstep's / Radiant Grief's 1.0 "Grants Skill: Level 19 ..." lines; FOR COV75). Not the passive notable Flamewalker
# ("Gain 15% of Damage as Extra Fire Damage while on Ignited Ground"): the regex needs "Grants Skill". Its trail is read as
# the 0.5 trail was (conditions.ignited_ground: a play style, walk or roll through the boss's spot within the ground's
# life, only when you fight within its 2 m and don't stand still), the skill taken to be kept active all fight (LOW: its
# cost / Spirit isn't known). The ground's life: no number published: Ignited Ground's default 4 s (KeywordPopups
# IgnitedGround "By default, Ignited Ground lasts for 4 seconds"; LOW, RE-CHECK at 1.0). Its Ignite's damage (a skill's,
# scaling with its level and supports) isn't known before the export: the ground's Ignited share is counted (the boxes and
# Flammability), its own Ignite DPS not added (WAITS-1.0-DATA, an UNDERCOUNT, said). Spread: the Ignites move to other
# enemies; against the lone boss the tool scores there's no other enemy to take them (adds aren't modelled).
# (AUDIT67 A67-37: COV75's SSF text keeps the roll "Level (1-20)"; GRANTED_LEVEL reads a number or a range, granted_level
# the range's top, the level-20 roll)
GRANTED_LEVEL = r"Level (\d+|\(\d+-\d+\))"
FLAMEWALKER_SKILL_LINE = re.compile(rf"Grants Skill: {GRANTED_LEVEL} Flamewalker\b", re.I)
# (RECHECK3B, 11 Dec; RECHECK3's MECHAB1 213 / 317 verdicts) THE 1.0 EXPORT (data/snapshot-27312575):
# specific_skill_stat_descriptions/flamewalker.csd: "Drops [IgnitedGround|Ignited Ground] while moving, which lasts 6
# seconds and [Ignite|Ignites] as though dealing {0} to {1} [Fire] Damage" (0.5's provisional 4 s, Ignited Ground's
# default, was an UNDERCOUNT; its Ignite's damage was unread); radiance.csd: "[Ignite|Ignites] as though dealing {0} to {1}
# [Fire] damage" (not the old aura's 200). The {0} / {1}: GrantedEffectStatSets FlamewalkerPlayer (BaseEffectiveness 7.8)
# / RadiancePlayer (7.5), both IncrementalEffectiveness 0.17, DamageIncrementalEffectiveness 0.0106, the floats
# secondary_minimum / maximum_base_fire_damage 0.8 / 1.2 at all 40 levels, through PoB's spell-damage formula
# (CalcTools.lua 189-192) at each level's ActorLevel. The mean of {0} and {1} by gem level 1-40 below (scratch/recheck3b/
# secondary_fire.py): Flamewalker 24-36 (1), 1011-1516 (19), 1172-1758 (20); Radiance 23-35 (1), 972-1458 (19), 1127-1690
# (20). The level is the granting line's (granted_level; "(1-20)" reads 20), capped since MECHR30 by the level PoB built
# it at (models.item_skill_built_level: the character's level and attributes). The build's modifiers aren't applied to it
# (as for the other "as though dealing" grounds).
FLAMEWALKER_GROUND_SECONDS = 6.0
FLAMEWALKER_FIRE_BY_LEVEL_1_0 = (
    30.3, 44.1, 63.8, 86.3, 112.1, 141.5, 175.2, 213.6, 257.6, 307.8, 365.3, 431.2, 506.6, 593.2, 692.5, 806.7, 938.1,
    1089.3, 1263.7, 1465.0, 1697.5, 1966.6, 2278.3, 2639.9, 3059.8, 3548.2, 4116.9, 4780.2, 5554.8, 6460.8, 7521.9,
    8766.6, 10228.8, 11949.3, 13976.8, 16369.7, 19198.5, 22547.9, 26520.4, 31239.5)
RADIANCE_FIRE_BY_LEVEL_1_0 = (
    29.1, 42.4, 61.3, 83.0, 107.8, 136.1, 168.4, 205.4, 247.7, 296.0, 351.3, 414.6, 487.1, 570.4, 665.9, 775.7, 902.0,
    1047.4, 1215.1, 1408.6, 1632.2, 1891.0, 2190.7, 2538.3, 2942.1, 3411.7, 3958.6, 4596.3, 5341.2, 6212.3, 7232.6,
    8429.4, 9835.4, 11489.7, 13439.2, 15740.1, 18460.1, 21680.7, 25500.4, 30037.9)


def level_fire(table: tuple[float, ...], level: int) -> float:
    """The mean Fire a level-`level` skill Ignites as though dealing (a table above; clamped to 1-40, 20 for 0)."""
    level = int(level) or 20
    return table[min(max(level, 1), len(table)) - 1]


def flamewalker_trail(text: str) -> float:
    """(R10 MECHAB1) The seconds Birth of Fury's 1.0 Flamewalker trail lasts if `text` grants the skill, else 0."""
    return FLAMEWALKER_GROUND_SECONDS if FLAMEWALKER_SKILL_LINE.search(text or "") else 0.0


def flamewalker_fire(text: str, level: int | None = None) -> float | None:
    """(RECHECK3B) The Fire the Flamewalker trail Ignites as though dealing at the granted level; None without the line.
    (MECHR30) `level`: the level PoB built it at (models.item_skill_level: the line's, capped by the character's level
    and attributes, 0.5.4 line 49); None: the line's."""
    if not FLAMEWALKER_SKILL_LINE.search(text or ""):
        return None
    return level_fire(FLAMEWALKER_FIRE_BY_LEVEL_1_0, level or granted_level(text))


# Radiant Grief's 1.0 lines (1.0.0 lines 313-317; UNDERCOUNTs). poe2db 8 Dec, Radiant_Grief's 1.0 block: "Increases and
# Reductions to Light Radius also apply to Ignite Magnitude", "Grants Skill: Level 19 Radiance" (the note: "It now grants the
# Radiance Skill, which ignites enemies in an area, and increases to Light Radius also apply to Area of effect for the
# Radiance Skill. The goal of making this a skill is to allow the Ignite to scale with increased levels and the ability to
# socket supports"); its "+30-50 to Maximum Life" is a plain line PoB parses (COV75's text). The old aura ("Enemies in
# your Presence are Ignited as though dealt 200 Base Fire Damage") is gone on new items (line 316, MECH147's row).
# (315) Light Radius -> Ignite Magnitude: the build's increased / reduced Light Radius (PoB's LightRadiusMod, 1 + INC / 100;
# a MORE Light Radius modifier would ride along, none known (UNVERIFIED)) as increased Magnitude of Ignite (PoB's
# AilmentMagnitude INC for the Ignite keyword, as "x% increased Ignite Magnitude" parses), as PoB applies Corona
# Solaris' / Wreath of Phrecia's Light Radius lines to Accuracy / Damage (CalcOffence 1077-1096). Radiant Grief's own
# "30% increased Light Radius" counts among them.
# (317) Radiance: "Emit radiant light from your helmet, Igniting enemies in an Area around you based on your Light Radius". Behind
# the 50% Flammability gate (conditions.no_hit_ignite).
# (FIX1, U315) ITS REACH AND ITS BURN, from the game (27643583, RadiancePlayer): active_skill_base_area_of_effect_radius 24 = 2.4 m
# (+0.02 m a quality point; "Ignite radius is {0} metres"), additive_modifiers_to_light_radius_also_apply_to_area_of_effect.
# Before, the radius was your Presence's (a guess of 8 Dec, before the export): an OVERCOUNT of the Ignited boss for whoever fights
# from range. And its burn was added nowhere (an UNDERCOUNT, large on a build made for it: Fire, Area, Ignite Magnitude and the
# supports in it count). Now both are Path of Building's own for the skill (conditions._own_burn), and the burn joins the grounds'
# (models.ground_life_ignite_model: the strongest Ignite alone counts). Without PoB's row: the base radius and the plain burn.
RADIANCE_RADIUS = 2.4
LIGHT_RADIUS_IGNITE_LINE = re.compile(r"Increases and Reductions to Light Radius also apply to Ignite Magnitude", re.I)
RADIANCE_LINE = re.compile(rf"Grants Skill: {GRANTED_LEVEL} Radiance\b", re.I)
THUNDEROUS_IMPACT_GRANT = re.compile(rf"Grants Skill: {GRANTED_LEVEL} Thunderous Impact\b", re.I)


def granted_level(text: str) -> int:
    """The level a "Grants Skill: Level N" / "Level (a-b)" line grants: N, or b (the level-20 roll); 0 for no line."""
    m = re.search(GRANTED_LEVEL, text or "", re.I)
    return int(re.findall(r"\d+", m.group(1))[-1]) if m else 0
RADIANCE_BASE_FIRE = 200.0  # (the 0.5 aura's; no longer read: RADIANCE_FIRE_BY_LEVEL_1_0, RECHECK3B)
# (THE USER's level-20 rule, 8 Dec) their lines are read at any level or roll (GRANTED_LEVEL, granted_level gives 20 for
# "(1-20)"), and the 1.0 export's per-level damage (FLAMEWALKER_ / RADIANCE_FIRE_BY_LEVEL_1_0) at that level.


def light_radius_ignite_mods(texts: list[str], light_mod: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Radiant Grief's 1.0 Light Radius -> Ignite Magnitude (the note above); `light_mod` PoB's
    LightRadiusMod. None without the line or with no Light Radius modifier."""
    if not any(LIGHT_RADIUS_IGNITE_LINE.search(t) for t in texts):
        return [], []
    inc = 100 * (number(light_mod) - 1) if number(light_mod) > 0 else 0.0
    if abs(inc) < 1e-9:
        return [], []
    return ([models.raw_mod("AilmentMagnitude", "INC", inc, keywords=["Ignite"])],
            [{"label": "Light Radius applies to Ignite Magnitude (Radiant Grief, 1.0)*",
              "value": f"{inc:+.3g}% Magnitude of Ignite", "confidence": "MEDIUM (1.0.0 line 315)",
              "basis": f"the build's Light Radius x{number(light_mod):.3g} (PoB's LightRadiusMod) as increased Ignite "
                       "Magnitude, as PoB applies its other 'Light Radius also apply to' lines"}])


def radiance_ignite(texts: list[str], boss_m: float, light_mod: float, built_level: int | None = None,
                    reach_m: float = 0.0) -> tuple[float, str, float]:
    """(share of the fight Radiance keeps the boss in reach of its Ignite, how, the Fire damage it Ignites as though
    dealing) from Radiant Grief's 1.0 skill (the note above); (0.0, "", 0.0) without it. `reach_m`: PoB's own radius of the
    skill (every Area line of yours in it), 0 where it wasn't read."""
    line = next((t for t in texts if RADIANCE_LINE.search(t)), None)
    if line is None:
        return 0.0, "", 0.0
    scale = max(number(light_mod), 0.0) ** 0.5 if number(light_mod) > 0 else 1.0
    radius = number(reach_m) or RADIANCE_RADIUS * scale
    level = granted_level(line) or 20
    if built_level:  # (MECHR30: PoB's built level, capped by the character level / attributes, 0.5.4 line 49)
        level = min(level, int(built_level))
    fire = level_fire(RADIANCE_FIRE_BY_LEVEL_1_0, level)
    head = (f"Radiance (Radiant Grief's skill): {radius:.1f} m around you ({RADIANCE_RADIUS:g} m in the game's data, wider with "
            f"Light Radius and Area of Effect), Igniting as though dealing {fire:,.0f} Fire on average at level {level}")
    if radius >= number(boss_m):
        return 1.0, f"{head}: the boss, {number(boss_m):.1f} m to its edge, is in reach all fight", fire
    return 0.0, f"{head}: the boss, {number(boss_m):.1f} m to its edge, is out of reach: 0", fire


# Empire's Grasp's 1.0 line (1.0.0 lines 409-411; an UNDERCOUNT): "Now grants Sundered Armour on Knocking back enemies with
# Fully Broken Armour. Existing Items will not have these changes." COV75's 1.0 text: "Inflict Sundered Armour when you
# Knock Back an Enemy with Fully Broken Armour" (cov's tool_uniques raw_1_0). KeywordPopups / poe2db Sundered_Armour:
# "Debuff negates all Armour, and causes increased Physical damage taken from Hits" (+25% under 1.0, line 562), renewing
# and lasting as the Full Break (line 883: MECH146's sundered_share / sunder_stint). The knockbacks: the main skill's hits
# a second x PoB's KnockbackChanceOnHit (the build's knockback chance lines), each one on the Fully Broken boss Sundering
# it, fed into the same Sunder applications a second as Sunder's hits and Morning Star's chance (MECH146's path). A Unique
# boss can be knocked back, 75% less far (models.knockback_note: MonsterUnique12, RESEARCH42 R42-26, MEDIUM-HIGH; the
# Aberration immune in one stance, a GAP); Empire's Grasp's own "Knockback direction is reversed" pulls it in. Not
# counted: the other groups' knockbacks (a lower reading, said), knockback from a source PoB's chance doesn't hold (a Heavy
# Stun's or a skill's built-in push PoB doesn't put in KnockbackChanceOnHit: a GAP); with a Sunder gem in the build its
# uses are read instead (the larger source kept by MECH146's path; the two not added: a lower reading).
KNOCKBACK_SUNDER_LINE = re.compile(r"(?:Inflict|grants?) Sundered Armour (?:when you|on) Knock(?:ing)? ?Back", re.I)


def knockback_sunders(texts: list[str], hits: float, knockback_pct: float) -> tuple[float, str]:
    """(Sunder applications a second from knockbacks, how) for Empire's Grasp's 1.0 line; (0.0, "") without it."""
    if not any(KNOCKBACK_SUNDER_LINE.search(t) for t in texts):
        return 0.0, ""
    chance = min(max(number(knockback_pct), 0.0), 100.0) / 100
    rate = max(number(hits), 0.0) * chance
    return rate, (f"Empire's Grasp: Sundered Armour on each knockback of the Fully Broken boss ({chance:.0%} knockback "
                  f"chance x the main skill's {number(hits):.2f} hits/s" + ("" if chance > 0 else
                  "; the build has no knockback chance: 0") + "; a Unique boss still counts as Knocked Back, 75% less "
                  "far (RESEARCH101 R101-70, MEDIUM-HIGH); the Aberration's no-knockback stance (StanceNoMoveNoKnockback) "
                  "gives none, its share of the fight in no source: not taken off, a possible OVERCOUNT on that preset)")


# Myris Uxor's Executioner (1.0.0 lines 461-462; an UNDERCOUNT): "Now grants the Executioner Buff, which grants 100%
# increased Culling Strike Threshold as well as damage against enemies on low life." poe2db 8 Dec has no number for the
# buff's damage part (Executioner / Guillotine pages: the Guillotine's "gain Executioner for 20 seconds on Killing Blow";
# the old vaal_cleave_executioner_buff's stats are Cleave's): best judgment (MEDIUM-LOW, RE-CHECK at 1.0): the note's
# "100% increased" covers both, so 100% increased Damage against Enemies on Low Life; the buff held all fight while the
# helmet is worn (the item "grants" it; no trigger named). Rows: the damage part at 50% (if smaller) is said in the note,
# not scored. Applied as PoB mods: CullPercent INC (as Fear Incarnate's, conditions.FEAR_EFFECT: the boss's Cull threshold
# from bosses.cull_threshold / PoB's CullMultiplier) and Damage INC under the enemy's LowLife condition (PoB's
# conditionEnemyLowLife box, which Search.weigh_life weighs at the boss's Low Life share once the build has a "low life"
# line: the item's 1.0 line must name Low Life (FOR COV75), else the damage part stays off, the lower reading).
# (RECHECK3D, 11 Dec 2026; RECHECK3C's helper, h_verdicts MECHAB1 23) The 1.0 files settle it: the item line is "You have
# Executioner" (Mods UniqueHasExecutioner1, stat has_executioner_buff 1; the 1.0 PoB overlay's ModItemExclusive.lua 2964),
# held while worn (no trigger; the 20 s is the Guillotine's), and the 1.0 KeywordPopups Executioner reads "The Executioner
# Buff grants 100% increased Culling Strike Threshold and 100% increased Damage with Hits against Enemies that are on Low
# Life" (both 100s CONFIRMED). The damage part is Hits only: PoB's ModFlag.Hit (before: all damage, so a DoT or ailment
# build's Low Life damage was an OVERCOUNT). Its Low Life weighing: Search.weigh_life now also runs for this line (the
# real line names no Low Life, so the damage part was never weighed on a real copy: an UNDERCOUNT there).
EXECUTIONER_LINE = re.compile(r"\b(?:grants?|you have)(?: the)? Executioner\b", re.I)
EXECUTIONER_CULL_INC = 100.0  # (1.0.0 line 462)
EXECUTIONER_LOW_LIFE_INC = 100.0  # (the 1.0 KeywordPopups Executioner: "100% increased Damage with Hits"; RECHECK3D)


def executioner_mods(texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Myris Uxor's 1.0 Executioner buff (the note above); none without its line."""
    if not any(EXECUTIONER_LINE.search(t) for t in texts):
        return [], []
    return ([models.raw_mod("CullPercent", "INC", EXECUTIONER_CULL_INC),
             models.raw_mod("Damage", "INC", EXECUTIONER_LOW_LIFE_INC, enemy_condition="LowLife", mod_flags=["Hit"])],
            [{"label": "Executioner (Myris Uxor, 1.0)*",
              "value": f"{EXECUTIONER_CULL_INC:g}% increased Culling Strike Threshold, {EXECUTIONER_LOW_LIFE_INC:g}% "
                       "increased Damage with Hits against the boss on Low Life",
              "confidence": "HIGH (the 1.0 KeywordPopups Executioner; Mods UniqueHasExecutioner1)",
              "basis": "the buff held all fight while worn ('You have Executioner'); its damage part on Hits only, "
                       "weighed at the boss's Low Life share (Search.weigh_life)"}])


# The Sentry's 1.0 line (1.0.0 lines 516-517; an UNDERCOUNT): "No longer grants Accuracy Rating. It now grants your ignites
# deal Damage 10% faster per Ignite you have inflicted recently, up to a maximum of 200%. Existing items are unaffected by
# these changes." The count is the build's own (THE USER's no-flat-rates rule): its Ignites inflicted in the past 4 s
# (KeywordPopups Recently) = the Ignite applications a second x 4: the main skill's landing hits x their Ignite chance with
# the live Flammability (conditions.stacked_ignite_chance, as ailment_uptime reads it, at its share of the fight) plus the
# other groups' Ignites (stats["_ailment_others"], ignite_others' rows); each application counted, a re-Ignite of the
# boss included (every hit that Ignites inflicts an Ignite, MEDIUM). Bonus = min(200, 10 x that count) as increased
# Ignite speed (PoB's IgniteFaster INC, as "Ignites you inflict deal Damage N% faster" parses: its rate modifier, the
# Ignite's damage a second up and its duration down by the same factor, so PoB's average Ignite DPS rises only where the
# Ignite is kept up: a rarely-up Ignite deals the same total, sooner; POE2T16100). The steady count, not its ramp in the fight's first 4 s, and the mean count's bonus, not the mean of the capped
# bonus (both MEDIUM, small). No Ignite: 0, said.
# (RECHECK3D, 11 Dec 2026; RECHECK3C's helper, h_verdicts MECHAB1 27) The REAL 1.0 line: the 1.0 export's Mods
# UniqueIgnitesFasterBurnPerRecentIgnite1, stat ignites_you_inflict_deal_damage_+%_faster_per_ignite_inflicted_recently_up_
# to_200% 10, "Ignites you inflict deal Damage 10% faster per Ignite you\nhave inflicted Recently, up to a maximum of 200%"
# (the 1.0 PoB overlay's ModItemExclusive.lua 6400: two item lines). The note's wording had no "you inflict" and one line,
# so a real 1.0 Sentry counted 0 (an UNDERCOUNT). Now "you inflict" is optional and the two lines are joined
# (models.join_split_lines). PoB applies neither fragment (Item.lua skips a line with leftover text), so no double count.
SENTRY_LINE = re.compile(r"Ignites (?:you inflict )?deal Damage (\d+)% faster per Ignite you\s+have inflicted Recently, "
                         r"up to (?:a maximum of )?(\d+)%", re.I)
RECENTLY_S = 4.0  # (KeywordPopups Recently: the past 4 seconds; conditions.RECENTLY)


def ignites_a_second(stats: dict) -> tuple[float, str]:
    """(the build's Ignite applications a second on the boss, how): the main skill's (stacked Flammability) and the other
    groups'."""
    from builder.search import conditions

    main = models.at_main_share(stats)
    hits = number(main.get("Speed")) * models.spread_hits(main) * min(number(main.get("HitChance")) or 100.0, 100.0) / 100.0
    chance = min(number(stats.get("IgniteChancePerHit")) / 100.0, 1.0)
    others = [o for o in (stats.get("_ailment_others") or {}).get("Ignite") or () if o[1] > 0 and o[2] > 0]
    extra = sum(h * c for _, h, c, _ in others)
    own = hits * conditions.stacked_ignite_chance(chance, hits, extra)[0] if chance > 0 else 0.0
    return own + extra, (f"the main skill's {own:.2f} Ignites/s" + (f" + the other groups' {extra:.2f}/s" if extra else ""))


def sentry_mods(texts: list[str], rate: float, how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for The Sentry's 1.0 line at `rate` Ignites inflicted a second (the note above)."""
    m = next((m for t in models.join_split_lines(list(texts)) if (m := SENTRY_LINE.search(t))), None)
    if m is None:
        return [], []
    each, cap = float(m.group(1)), float(m.group(2))
    count = max(number(rate), 0.0) * RECENTLY_S
    bonus = min(cap, each * count)
    note = {"label": "The Sentry: Ignites deal damage faster per Ignite inflicted Recently (1.0)*",
            "value": f"{bonus:.3g}% faster", "confidence": "MEDIUM (1.0.0 line 517)",
            "basis": f"{count:.2f} Ignites in the past {RECENTLY_S:g} s ({how}) x {each:g}%, at most {cap:g}%"
                     + ("" if count > 0 else ": the build inflicts no Ignite, 0")}
    return ([models.raw_mod("IgniteFaster", "INC", bonus)] if bonus > 0 else []), [note]


def thunderous_impact_dps(landings: float, hit: dict, how: str, level: int = THUNDEROUS_IMPACT_LEVEL,
                          level_how: str = "") -> tuple[float, list[dict]]:
    """(added DPS, notes) for Thunderous Impact's own hit: `landings` a second (build.thunderous_impact), `hit`
    bridge.grantedAttackHit's row (AverageDamage: one landing's damage with the build's modifiers, hit and crit chance
    in); `level` the level it hits at (thunderous_impact_level, MECHR31), `level_how` how that was read."""
    if landings <= 0:
        return 0.0, []
    each = number(hit.get("AverageDamage"))
    dps = landings * each
    reason = f" ({hit['reason']})" if hit.get("reason") else ""
    mult, phys, light = THUNDEROUS_IMPACT_BY_LEVEL[max(1, min(20, int(level or THUNDEROUS_IMPACT_LEVEL)))]
    basis = (f"{landings:.2f} landings a second x {each:,.0f} a landing (PoB: {mult:.0%} Attack Damage, "
             f"{phys[0]}-{phys[1]} Physical + {light[0]}-{light[1]} Lightning, {THUNDEROUS_IMPACT_CRIT:g}% crit, the "
             f"build's attack modifiers; {level_how or f'level {level}'}: the 1.0 export's numbers at that level){reason}; "
             f"{how}")
    return dps, [{"label": "Thunderous Impact hits*", "value": f"{dps:,.0f}", "basis": basis, "confidence": "MEDIUM"}]


def thunderous_impact_hit(build, level: int = THUNDEROUS_IMPACT_LEVEL) -> dict:
    """bridge.grantedAttackHit for Thunderous Impact's hit at `level` (THUNDEROUS_IMPACT_BY_LEVEL; MECHR31)."""
    mult, phys, light = THUNDEROUS_IMPACT_BY_LEVEL[max(1, min(20, int(level or THUNDEROUS_IMPACT_LEVEL)))]
    return build.call("grantedAttackHit", id="ThunderousImpact", name=THUNDEROUS_IMPACT, mult=mult,
                      crit=THUNDEROUS_IMPACT_CRIT, damage={"Physical": list(phys), "Lightning": list(light)}) or {}


# Gas Arrow (1.0.0 line 890; the manager 08 Dec 23:05): "Gas Cloud now applies a Necrotic Poison" is MECH147's
# (models.NECROTIC_POOLS holds its cloud pool, "AddedGasArrowCloud": outside the Poison limit under 1.0). The rest: "The
# Explosion now deals 307-876% Attack Damage at gem levels 7-20 (previously 147-281%), and the Gas Cloud now deals
# 273-779% Attack Damage (previously 115-218%)" (PoB's current sets: Poison Cloud 1.15-2.18, Explosion 1.47-2.81 at 7 /
# 20, act_dex.lua GasArrowPlayer). The levels between are read on a geometric curve through the two ends (PoB's own
# curves are near-geometric), and past them the same growth (levels 1-6 and 21+: BEST JUDGMENT, a re-check line).
# Each set's multiplier is lifted from PoB's own (bridge setRates' BaseMultiplier at the set's GemLevel), never below
# it: a PoB that already carries the 1.0 values gets x1 (no double count). Its hit and its ailments (Poison, Ignite,
# Bleed: their magnitude follows the hit) scale by the ratio. The Skeletal Sniper's Gas Arrow is the minion's own skill
# (GasShotSkeletonSniperMinion): the line names the gem, so it's left as it is (UNVERIFIED whether 1.0 changed it).
GAS_ARROW_10 = {"Poison Cloud": (2.73, 7.79), "Explosion": (3.07, 8.76)}  # (level 7, level 20)
GAS_ARROW_10_LEVELS = (7, 20)
GAS_ARROW_10_FIELDS = ("TotalDPS", "AverageDamage", "PoisonDPS", "IgniteDPS", "BleedDPS")


# (RECHECK3B, 11 Dec; RECHECK3's MECHBB3 890 verdict: the geometric curve read ~5% over at 13, 4.43 vs 4.22) THE 1.0
# EXPORT (data/snapshot-27312575, GrantedEffectStatSetsPerLevel BaseMultiplier) at every gem level 1-40:
# GasArrowGasDegenPlayer (the Cloud) and GasArrowGasExplosionPlayer (the Explosion); the notes' 7 / 20 ends to the %.
GAS_ARROW_10_BY_LEVEL = {
    "Poison Cloud": (
    1.60, 1.76, 1.94, 2.13, 2.32, 2.52, 2.73, 2.94, 3.14, 3.37, 3.62, 3.90, 4.22, 4.57, 4.96, 5.40, 5.90, 6.45,
    7.08, 7.79, 8.57, 9.42, 10.37, 11.40, 12.54, 13.80, 15.18, 16.70, 18.37, 20.20, 22.22, 24.45, 26.89, 29.58,
    32.54, 35.79, 39.37, 43.31, 47.64, 52.41),
    "Explosion": (
    1.80, 1.98, 2.18, 2.39, 2.60, 2.83, 3.07, 3.30, 3.53, 3.79, 4.07, 4.39, 4.74, 5.14, 5.58, 6.08, 6.63, 7.26,
    7.97, 8.76, 9.64, 10.60, 11.66, 12.83, 14.11, 15.52, 17.08, 18.78, 20.66, 22.73, 25.00, 27.50, 30.25, 33.28,
    36.61, 40.27, 44.30, 48.73, 53.60, 58.96)}


def gas_arrow_10_multiplier(label: str, level: float) -> float:
    """Gas Arrow's 1.0 Attack Damage multiplier for set `label` at gem `level` (0.0 for a set the line doesn't name):
    the export's (GAS_ARROW_10_BY_LEVEL), linear between whole levels, clamped to 1-40."""
    table = GAS_ARROW_10_BY_LEVEL.get(label)
    if not table or level <= 0:
        return 0.0
    at = min(max(float(level), 1.0), float(len(table)))
    low = int(at)
    if low >= len(table):
        return table[-1]
    return table[low - 1] + (table[low] - table[low - 1]) * (at - low)


def gas_arrow_10_sets(sets: list[dict], scored: str | None) -> tuple[list[dict], float, list[dict]]:
    """(sets with the 1.0 Cloud / Explosion damage, the ratio for the set PoB scores (1.0: none), notes) under rules10;
    the sets unchanged under 0.5 or where PoB gives no multiplier / level."""
    if not rules10.on():
        return sets, 1.0, []
    out, ratio_scored, parts = [], 1.0, []
    for row in sets:
        label, pob, level = row.get("label"), number(row.get("BaseMultiplier")), number(row.get("GemLevel"))
        target = gas_arrow_10_multiplier(label, level)
        ratio = max(1.0, target / pob) if target > 0 and pob > 0 else 1.0
        if ratio > 1.0:
            row = {**row, **{k: number(row[k]) * ratio for k in GAS_ARROW_10_FIELDS if k in row}}
            parts.append(f"{label} {pob:.0%} -> {target:.0%} at level {level:g} (x{ratio:.2f})")
            if label == scored:
                ratio_scored = ratio
        out.append(row)
    if not parts:
        return sets, 1.0, []
    return out, ratio_scored, [{
        "label": "Gas Arrow's 1.0 Cloud / Explosion damage*", "value": "; ".join(parts), "confidence": "MEDIUM",
        "basis": ("1.0.0 line 890: the Explosion 307-876% and the Gas Cloud 273-779% Attack Damage at gem levels 7-20 "
                  "(previously 147-281% / 115-218%); between and past those levels a geometric curve (BEST JUDGMENT, "
                  "re-check); each set's hit and ailments scaled from PoB's own multiplier (x1 where PoB already "
                  "carries 1.0's)")}]


# Molten Blast (1.0.0 line 960; the manager 08 Dec 23:05: its Ignite part only): "Now has Ignite inflicted also Breaks
# Armour equal to 50% of Ignite Damage". Read as Corrosion's Poison wording is (conditions._armour_break_source, MECH89):
# 50% of the skill's Ignite damage a second (PoB's IgniteDPS: its Ignite as PoB keeps it on the boss, after resistance;
# MEDIUM, "damage" read as dealt) Breaks that much Armour a second. Given to Molten Blast as the main skill and as a side
# skill (break_others: its IgniteDPS at its use rate). PoB's Molten Blast holds no such stat (act_str MoltenBlastPlayer;
# 0.5 has none), so it's the line under rules10. Its "Attack Speed of 100% of Base (previously 75%)" and "0.2 seconds
# Added Attack Time" are MECH-B2's added-time mechanism (r10-mechb2): FOR the MECH-B2 successor, not here.
MOLTEN_BLAST = "Molten Blast"
MOLTEN_BLAST_IGNITE_BREAK = 50
MOLTEN_BLAST_BREAK_LINE = f"Ignite inflicted also Breaks Armour equal to {MOLTEN_BLAST_IGNITE_BREAK}% of Ignite Damage"
IGNITE_BREAK = re.compile(r"breaks armour equal to ([\d.]+)% of ignite damage", re.I)


def molten_blast_break_lines(skill: str | None) -> list[str]:
    """The 1.0 Ignite Armour Break line for Molten Blast (none under 0.5 or for another skill)."""
    return [MOLTEN_BLAST_BREAK_LINE] if rules10.on() and skill == MOLTEN_BLAST else []


def ignite_break(text: str, stats: dict) -> tuple[float, str] | None:
    """(Armour broken a second, how) for an "Ignite ... Breaks Armour equal to X% of Ignite Damage" line; None for others."""
    if not (m := IGNITE_BREAK.search(text)):
        return None
    ignite = number(stats.get("IgniteDPS"))
    return (float(m.group(1)) / 100 * ignite,
            f"{m.group(1)}% of its Ignite damage, {ignite:,.0f} a second (PoB's IgniteDPS; MEDIUM; 1.0.0 line 960)")


# The Parried debuff's duration (1.0.0 line 1713; the manager 08 Dec 23:05): "Fixed a bug where multiplicative skill
# effect duration modifiers did not apply to the duration of the Parried debuff". models.PARRIED_SECONDS (2 s,
# base_parry_duration_ms) was used with no modifier at all (an UNDERCOUNT, labelled LOW). Now each Parry skill's (Parry,
# Refutation) Parried seconds come from PoB (bridge.parriedDuration): its ParryDebuffDuration (the base x the build's
# "Parried Debuff Duration" modifiers, which the game applied before 1.0 too), and under 1.0 x the skill's MORE Duration
# modifiers (the fix). Read whether "skill effect duration" means the skill's Duration stat (PoB's "Duration" /
# "PrimaryDuration" MORE; MEDIUM). Where PoB gives nothing, models.PARRIED_SECONDS stays.
PARRY_SKILL_NAMES = ("Parry", "Refutation")


def parried_seconds(build) -> tuple[dict[str, float], str]:
    """({Parry skill: Parried seconds}, how) for the build (see the note above); ({}, "") with neither skill."""
    got = (build.call("parriedDuration", names=list(PARRY_SKILL_NAMES)) or {}).get("skills") or {}
    if not isinstance(got, dict):  # (an empty Lua table reaches Python as a list)
        return {}, ""
    out, parts = {}, []
    for name, row in sorted(got.items()):
        base = number(row.get("ParryDebuffDuration"))
        if base <= 0:
            # (MECHR29, FIXUP10 item 1; an UNDERCOUNT over the 1.0 data: its Parry skills carry no base_parry_duration_ms,
            # so PoB gives no ParryDebuffDuration and every "increased Parried Debuff Duration" line was dropped) the
            # game's base (KeywordPopups ParriedDebuff, game 27464856: "Parried lasts 2 seconds by default") x PoB's own
            # multiplier on it (bridge.parriedDuration's ParryDebuffMod: the build's lines, the boss's buff expiration)
            base = models.PARRIED_SECONDS * (number(row.get("ParryDebuffMod")) if row.get("ParryDebuffMod") is not None
                                             else 1.0)
        more = (number(row.get("DurationMore")) or 1.0) if rules10.on() else 1.0
        out[name] = base * more
        parts.append(f"{name} {base:g} s" + (f" x{more:.2f} (its more Duration, 1.0.0 line 1713)" if more != 1.0 else ""))
    return out, "Parried lasts " + "; ".join(parts) if parts else ""


# Skeletal Frost Mages' Ice Armour (1.0.0 line 1715; the manager 08 Dec 23:06, RESEARCH101 R101-66): "Fixed a bug where
# the Ice Armour buff applied by Skeletal Frost Mages was not causing effected targets to be treated as Frozen for other
# effects". Who it reaches (checked: ActiveSkills apply_rimeshield, game 26650308: "apply Ice Armour to Minions in an
# area ... counting as Frozen for other effects"): your Minions only, never the boss or you. So the player's own "while
# Frozen" lines (the unique mods PhysicalDamageWhileFrozenUnique___1 / LifeRegenerationWhileFrozenUnique__1 /
# HandWrapsUniqueMutatedVaalFreezeDuration, the passive oracle_beast_corruption7: every Mods / PassiveSkills /
# GrantedEffectStatSets / SoulCoreStats row with a while-Frozen stat on its holder, checked) never meet it, and no minion
# stat reads its own Frozen (checked: the Stats ids holding "frozen" / "freeze" with minion / self / ally / while: only
# minion_chance_to_freeze_%, the minions freezing others). What reads a Frozen ally: Shattering Roar (the Skeletal
# Brutes' Command: it Consumes Freeze and bursts 2.4 m around each Frozen target, R101-66 MEDIUM-HIGH) - MECH-B2's, on
# r10-mechb2: FOR the MECH-B2 successor. This part publishes how often an Ice-Armoured (so Frozen) minion is there to be
# consumed: build.ice_armour_frozen = (Ice Armour casts a second, the share of the fight an armour is up, how). The rate
# is a Command press each time its cooldown is up (a play strategy under the button cap, as models.shattering_roar's),
# over the Frost Mages' Cooldown Recovery, the 1 s cast a floor; 1.0's 6 s cooldown and 4 s duration (R101-66, from
# poe2db 1.0: provisional, a re-check line; 0.5's 12 s cooldown, models.COMMANDS). Presses lost while every Frost Mage
# is fallen are taken off as shattering_roar does. Under 0.5 it isn't Frozen: none. Whether consuming the Freeze ends the
# armour (R101-66: UNVERIFIED, reading yes) and whether the armoured minion stands within 2.4 m of the boss are the
# successor's.
FROST_MAGE = "Skeletal Frost Mage"
ICE_ARMOUR_COOLDOWN_10, ICE_ARMOUR_SECONDS_10, ICE_ARMOUR_CAST = 6.0, 4.0, 1.0


def ice_armour_frozen(skills: list, main, stats: dict) -> tuple[float, float, str]:
    """(Ice Armour casts a second, share of the fight an Ice-Armoured minion counts as Frozen, how) under 1.0 (see the
    note above); (0, 0, why) without Frost Mages or under 0.5."""
    if not rules10.on():
        return 0.0, 0.0, "Ice Armour doesn't count as Frozen before 1.0"
    mage = next((s for s in skills if FROST_MAGE in s.name and s.summon), None)
    mages = number(mage.summon.get("limit")) if mage else 0.0
    if mages <= 0:
        return 0.0, 0.0, "no Skeletal Frost Mages kept up, so no Ice Armour"
    every = max(ICE_ARMOUR_COOLDOWN_10 / (mage.cooldown_recovery or 1.0), ICE_ARMOUR_CAST)
    fallen, _, fall_how = models.fallen_skeletons(skills, main, stats)
    bones = sum(number(s.summon.get("limit")) for s in skills if s.summon and s.summon.get("persistent")
                and not number(s.summon.get("duration")) and models.is_skeleton(s))
    down = (fallen / bones) ** mages if bones > 0 and fallen > 0 else 0.0
    casts = (1.0 - down) / every
    up = min(1.0, casts * ICE_ARMOUR_SECONDS_10)
    return casts, up, (f"Ice Armour (your Skeletal Frost Mages' Command: one press every {every:.3g} s, its 1.0 "
                       f"{ICE_ARMOUR_COOLDOWN_10:g} s cooldown over your Cooldown Recovery, provisional) armours your "
                       f"minions for {ICE_ARMOUR_SECONDS_10:g} s, and they count as Frozen meanwhile (1.0.0 line 1715): "
                       f"{casts:.3f} casts a second, up {up:.0%} of the fight"
                       + (f", {down:.1%} of presses lost to every Frost Mage being fallen ({fall_how})" if down > 0
                          else ""))
