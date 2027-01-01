"""The Knight (the Duelist's 1.0 ascendancy) as 1.0 preview content (R10 NEWD2; the manager, 9 Dec 23:49; RESEARCH103
R103-3, research/ascendancies-1-0-official-r103.md: GGG's OFFICIAL screenshots, post 683 Knight1/2.png, MEDIUM-HIGH;
the minor nodes from poe2db's Knight page, read 8 Dec 2026, MEDIUM-HIGH: not on the screenshots, neither confirmed nor
contradicted). Every line "subject to change": RE-CHECK at the 11 Dec data.

The class is the Master at Arms' Duelist (builder/preview/master_at_arms.py: the Mercenary's start, sent to PoB as a
Mercenary with no ascendancy, read back as a Duelist); this module holds the Knight's nodes and applies them:
- lines PoB parses (checked one by one through bridge.parseLines, POE2T15033) go to PoB as assumption lines;
- lines it can't parse join the build's sourceLines, so the tool's text models read them as a passive's: the three
  "Skills which require Glory generate N Glory every 2 seconds" lines feed models.glory_lines (GLORY_FLAT) for every
  Glory skill of the build;
- the rest are modelled here from the build's own rates (no flat rates): Lead the Crusade's x1.15 against a single
  Rare / Unique in your Presence (conditions.boss_in_presence), Liberator's Chariot (its Glory from the main's Attack
  hits on the boss and the build's Glory lines), the Honourbound cycle (Valour from the boss in your Presence and the
  Glory the Chariot consumes; Strikes spend it), Oathsworn's Shrine buff share of that cycle.
GAPS (no numbers on any source, R103-5): the Chariot's Banner tab (Stun only), the Standards' defensive buffs (Allies only) and
Ezomyte's Curse: rows at 0, said (UNDERCOUNTs), never silent. (R10 NEWD4: Wave of Justice, the Chariot's Explosion and
the Standards' damage are now modelled from GGG's 1.0.0 preview tree export 73854d1: STANDARD_L1's note.)

The layout (R103-3, MEDIUM-HIGH; the minors' places from knight.json's 'after', MEDIUM): five branches from the start;
Lead the Crusade after Glorious Entrance OR Bannerlord (through the second Glory Generation, LOW: one shared small taken,
as the 7 minor / notable pairs); Oathsworn after Honourbound. Each node 1 point, 8 points (tree.ASCENDANCY_POINTS);
the start free.
"""

from __future__ import annotations

import math
import os
from copy import deepcopy
from typing import Any

from builder.preview import ASTERISK

CLASS, ASCENDANCY = "Duelist", "Knight"
POINTS = 8
CONFIDENCE = ("MEDIUM-HIGH for the notables' text (GGG's official screenshots, post 683); the minors' text and places "
              "MEDIUM (poe2db); a point a node (LOW-MEDIUM)")

# node: (parents (any one allocated suffices; () = next to the start), [(line, parsed by PoB (POE2T15033))])
NODES: dict[str, tuple[tuple[str, ...], list[tuple[str, bool]]]] = {
    "Banner Duration": ((), [("Banner Skills have 25% increased Duration", True)]),
    "Bannerlord": (("Banner Duration",), []),  # (its line is the chosen Standard: STANDARDS)
    "Glory Generation": ((), [("Skills which require Glory generate 1 Glory every 2 seconds", False)]),
    "Glorious Entrance": (("Glory Generation",), [("Grants Skill: Liberator's Chariot", False)]),
    # (R10 NEWD4: the links and smalls as in GGG's 1.0.0 preview tree export 73854d1, scratch/ggg1/asc/Duelist2.cards.txt;
    # 1.0 PREVIEW: subject to change. Glorious Entrance 7040 -> Glory Generation 62406 -> Lead the Crusade 52121, and
    # Bannerlord 36189 -> Banner Area 30474 -> Lead the Crusade: poe2db's layout had Bannerlord reach the second Glory
    # Generation. Honourbound 39210 -> Armour and Evasion 60122 -> Oathsworn 14460: there is NO "Empowered Attack Damage"
    # small (poe2db's; checked: every Duelist2 node and override in the file), so its 20% increased Empowered Attack
    # Damage is gone (an OVERCOUNT fixed).)
    "Glory Generation (second)": (("Glorious Entrance",),
                                  [("Skills which require Glory generate 1 Glory every 2 seconds", False)]),
    "Banner Area": (("Bannerlord",), [("Banner Skills have 15% increased Area of Effect", True)]),
    "Lead the Crusade": (("Glory Generation (second)", "Banner Area"),
                         [("Skills which require Glory generate 3 Glory every 2 seconds", False)]),  # (+ CRUSADE)
    "Armour and Evasion": ((), [("15% increased Armour and Evasion Rating", True)]),
    "Honourbound": (("Armour and Evasion",), [("Grants Skill: Honourbound Blade", False),
                                              ("Gain 4 Valour every 2 seconds while a Rare or Unique monster is in "
                                               "your Presence", False),
                                              ("Gain 4 Valour per 10 Glory consumed", False)]),
    "Armour and Evasion (second)": (("Honourbound",), [("15% increased Armour and Evasion Rating", True)]),
    "Oathsworn": (("Armour and Evasion (second)",), [("When you become Honourbound, gain a random non-damaging Shrine "
                                                      "buff for 20 seconds", False)]),
    "Companion Damage": ((), [("Companions deal 15% increased Damage", True)]),
    "Esteemed Mentor": (("Companion Damage",), [("Grants Skill: Summon Squire", False)]),
    "Block": ((), [("8% increased Block chance", True)]),
    "Righteous Bastion": (("Block",), [("Gain Guard for 4 seconds equal to 25% of Damage Blocked", False)]),
}
# (NEWD2) granted skills this module models itself: their "Grants Skill" line stays out of sourceLines, so the generic
# "granted by a passive, PoB built no skill: not counted" row doesn't contradict the model's row
MODELLED_GRANTS = frozenset({"Grants Skill: Liberator's Chariot"})
STANDARDS = ("Maraketh Standard", "Karui Standard", "Vaal Standard", "Ezomyte Standard", "Kalguuran Standard")
# Lead the Crusade's "Select One" (R103-3 (c)): option 1's more Damage and option 2's less Damage taken need a SINGLE
# Rare or Unique enemy in your Presence (PoB parses those two only partly: modelled here); the Surrounded halves PoB parses.
SINGLE_MORE = "15% more Damage while a single Rare or Unique enemy is in your Presence"
SINGLE_LESS_TAKEN = "15% less Damage taken while a single Rare or Unique enemy is in your Presence"
CRUSADE = {1: [(SINGLE_MORE, False), ("15% less Damage taken while Surrounded", True)],
           2: [("15% more Damage while Surrounded", True), (SINGLE_LESS_TAKEN, False)]}
CRUSADE_MORE = 15.0
# The Standards' rates (L15 cards, R103-3): (made when a Banner is placed, one every N s); their damage: STANDARD_L1
STANDARD_RATES = {"Maraketh Standard": (3, 2.2, "Whirlwinds"), "Karui Standard": (3, 1.4, "Earthen Protrusions"),
                  "Vaal Standard": (2, 8.0, "Blood Fields"), "Ezomyte Standard": (0, 0.0, "curses"),
                  "Kalguuran Standard": (6, 0.75, "Runemarks")}
# Liberator's Chariot, level 15 (GGG's card, R103-3 (4); poe2db's L13 474% / 800% / 50% is older)
CHARIOT_PCT = 558.0
CHARIOT_GLORY = 100.0  # "Requires 100 Glory to use"
CHARIOT_NAME = "Liberator's Chariot"  # (R10 GEMR18: chariot_spend's main-skill exclusion)
CHARIOT_POWER_SHARE = 1.0 * 0.5  # "100% of Monster Power as Glory when you Hit with an Attack", "50% less ... Unique"
CHARIOT_ADDED_TIME = 0.10  # "Added Attack Time +0.10s" (the preview card; the old reading, kept for the record)
# (RECHECK2, 11 Dec: the installed 1.0, 27312575) a charge takes a FIXED 0.5 s: GrantedEffectsPerLevel MountedChargePlayer
# AttackTime 500 at every level and its stat set's base_minimum_channel_time_ms 500 (a floor attack speed can't cut),
# not "the main's attack time + 0.10 s" (the preview card's "Added Attack Time"). Was the old reading's ~0.6-1.1 s:
# a charge cost more of the fight than it does (an UNDERCOUNT).
CHARIOT_TIME = 0.5
# Honourbound (R103-3 (1)): 4 Valour every 2 s with a Rare / Unique in your Presence; 4 per 10 Glory consumed
VALOUR_PER_2S, VALOUR_PER_10_GLORY, VALOUR_PER_STRIKE = 4.0, 4.0, 5.0
# (R10 NEWD4; were GAPs, R103-5) the level-1 numbers GGG's 1.0.0 preview tree export prints (73854d1; 1.0 PREVIEW:
# subject to change): Honourbound 39210's Wave of Justice "Attack Damage: 80%", cooldown 0.25 s, 5 m wave; Glorious
# Entrance 7040's Explosion tab "Attack Damage: 240%", 2.4 m, "Explodes when Charge ends near Enemies or Terrain" (its
# Charge 180% at L1 against the screenshot's 558% at L15). The tool reads the Chariot at L15, so best judgment (LOW,
# RE-CHECK at the 11 Dec gem data): the Knight's other skills grow as the Chariot does, x3.1; rows level 1 and Sand of
# the Dunes' growth (x2.35).
KNIGHT_GROWTH = CHARIOT_PCT / 180.0
WAVE_L1, WAVE_COOLDOWN, EXPLOSION_L1 = 80.0, 0.25, 240.0
# (RECHECK5, 11 Dec, R104-6 / R103-5: the 1.0 game files, build 27312575) each skill's OWN Attack Damage per level from
# GrantedEffectStatSetsPerLevel.BaseMultiplier (100% + x / 100; the convention checked on Sand of the Dunes 20% L1 / 47%
# L15 and Blades of the Blackguard 66% L13, as their screenshots print; the Chariot's own row gives 180% L1 / 558% L15,
# as GGG's cards). Level 1 equals the preview cards. Rows: HonourboundBladeShockwavePlayer (Wave of Justice),
# MountedChargeExplosionPlayer, CulturalBannerMarakethWhirlwindPlayer, CulturalBannerKaruiStonePlayer,
# CulturalBannerKalguurRuneExplosionPlayer. Was each card's level 1 x KNIGHT_GROWTH (x3.1, the Chariot's growth, LOW):
# an OVERCOUNT of 27% on Wave of Justice (248% vs 196%) and 17% on the Maraketh / Karui hits; the Explosion and the
# Runemark grow as the Chariot does (744%, 124%: unchanged).
# (RECHECK5B, AUDIT80 A80-19, an UNDERCOUNT x1.28-1.57 at level 20) every gem level 1-20 from the same rows
# (MountedChargePlayer for the Chariot), read at the level the node grants the skill at: granted_level.granted_skill_level
# (PoB's rule, the highest level the character level allows: 20 from 90; UNVERIFIED for 1.0, no exported field gives
# it). Was level 15 for every build (the preview screenshots' level).
KNIGHT_ROWS = {
    "Wave of Justice": (80, 88, 97, 106, 114, 122, 131, 139, 146, 153, 161, 169, 177, 186, 196, 205, 216, 226, 238, 250),
    "Explosion": (240, 264, 291, 319, 347, 377, 409, 440, 471, 505, 543, 585, 632, 685, 744, 810, 884, 968, 1062, 1168),
    "Maraketh Standard": (60, 66, 73, 79, 86, 93, 100, 106, 112, 119, 125, 133, 141, 150, 159, 169, 180, 191, 204, 217),
    "Karui Standard": (140, 154, 170, 185, 200, 216, 232, 248, 262, 277, 293, 310, 329, 349, 371, 394, 419, 446, 475, 507),
    "Kalguuran Standard": (40, 44, 49, 53, 58, 63, 68, 73, 79, 84, 90, 98, 105, 114, 124, 135, 147, 161, 177, 195),
    "Liberator's Chariot": (180, 198, 218, 239, 260, 283, 307, 330, 353, 379, 407, 439, 474, 514, 558, 608, 663, 726, 797,
                            876),
}
KNIGHT_PCT = {level: {name: float(row[level - 1]) for name, row in KNIGHT_ROWS.items()} for level in range(1, 21)}
KNIGHT_LEVEL = 15  # (the preview screenshots' level; the models read knight_level(build))


def knight_level(build) -> int:
    """The gem level the Knight's nodes grant their skills at (granted_level's shared rule)."""
    from builder.search.granted_level import granted_skill_level

    return granted_skill_level(int(getattr(getattr(build, "ctx", None), "level", 0) or 0))


def knight_pct(skill: str, level: int = KNIGHT_LEVEL) -> float:
    return KNIGHT_PCT[level][skill]


def chariot_pct(level: int = KNIGHT_LEVEL) -> float:
    return KNIGHT_PCT[level]["Liberator's Chariot"]


def growth_rows(dps: float, skill: str, at: int = KNIGHT_LEVEL) -> str:
    """Other levels' rows of a DPS read at level `at` (the hit scales with the Attack Damage %)."""
    return ", ".join(f"level {level} {dps * knight_pct(skill, level) / knight_pct(skill, at):,.0f}"
                     for level in (1, 15, 20) if level != at)
SHRINE_SECONDS = 20.0

# (R10 NEWD4) Bannerlord's five Standards, from the level-1 cards in GGG's 1.0.0 preview tree export (73854d1, node 36189;
# variants Maraketh 20710, Karui 21650, Vaal 44073, Ezomyte 55212, Kalguuran 4106; 1.0 PREVIEW: subject to change;
# scratch/ggg1/asc/Duelist2.cards.txt). Their rates stay STANDARD_RATES' L15 screenshot numbers (the tool's level for
# the Knight's skills); their damage percentages are the 1.0 files' level-15 values (KNIGHT_PCT; RECHECK5).
# - How often: the build's OWN Banner placements (no flat rate): each Banner skill's placements a second and the time it
#   stands in the boss's area, read by Conditions.banner_placements (the same reading the BannerPlanted box uses: Glory
#   uses x 1.0's 10 s x its duration modifiers x the melee stay share), one per type at a time (1.0.0 lines 625 / 1050);
#   and each Chariot charge, which places its Banner when it ends ("Banner duration after Charge is 10 seconds", +25%
#   from Banner Duration, which Bannerlord needs). A Standard makes N objects on a placement, then one every T s while the
#   Banner stands (T over the build's Cooldown Recovery: "Modifiers to Cooldown Recovery Rate also apply"), and runs at
#   +100% Cooldown Recovery while the Chariot charges. No Banner skill and no Chariot: 0, said.
# - Whether a lone boss sets each off (best judgment, LOW, RE-CHECK at 1.0; the alternatives kept as rows):
#   Maraketh: the Whirlwinds form on enemies in the Banner's area ("Slowing enemies and Blinding them in its area"), and
#     "Entering or leaving" collapses one: you walk into it with the boss inside once it has 3 stages (a stage a second
#     from the Banner), a hit of 60% x (1 + 150% x 2) each. Rows: collapsed at stage 1; never on the boss (0).
#   Karui: a Warcry near the protrusions shatters every one (each a 140% Slam, 1 m): explosions a second = the
#     protrusions made, at most 10 (the limit) a Warcry, at the build's own Warcry rate (assumptions.warcries_used_
#     recently). No Warcry: 0. The boss taken within 1 m of each (the Banner planted at it). Row: none reach it (0).
#   (U707, 31 Dec 2026: for all four, only what lies where the boss is: STANDARD_SPREAD's note; "every one" below is a row now)
#   Kalguuran: every Runemark is set off by the boss (it fights in the Banner's area; 0.5 m activation, limit 20), a 40%
#     Attack on its own 1-8 Lightning, "not based on your Weapon's damage". Row: none set off (a boss standing still).
#   Vaal: Blood Fields (2 m) under the boss for the seconds each lasts (GEMR41: VAAL_FIELD_SECONDS' note; was "while
#     the Banner stands", an OVERCOUNT): its 10.1 Physical damage a second (Spell) over that share, grown to the granted
#     level along the Blood Field's own 1.0 row (vaal_growth). Row: the boss outside them (0). The build's modifiers to
#     it not read (an UNDERCOUNT).
#     (GEMR39, RESEARCH130 Q5, MEDIUM-HIGH) The fields ARE Ground Surfaces you create (CulturalBannerVaalBloodPoolPlayer
#     has CreatesGroundEffect, the type Persistent Ground I-III's "Skills which create Ground Surfaces" allow; poe2db
#     lists Blood Field under Persistent Ground), so Coagulation's 20% more area applies: (GEMR41) the boss staying
#     inside a 2 m field (radius x sqrt(1.2) under Coagulation, conditions.ground_stay) is in the headline now.
#   Ezomyte: 0 (the note at its row).
# - Their buffs go to "Allies", and "You do not count as your own Ally" (checked: KeywordPopups Allies, game 26650308,
#   the tool's reading everywhere: models.py / recovery.py's Ally notes): rows, for the build's minions / Squire only.
STANDARD_L1 = {"Maraketh Standard": {"pct": 60.0, "stages": 3, "per_stage": 1.5, "limit": 6},
               "Karui Standard": {"pct": 140.0, "limit": 10},
               "Vaal Standard": {"dot": 10.1, "limit": 3},
               "Kalguuran Standard": {"pct": 40.0, "base": (1.0, 8.0), "limit": 20}}
# (GEMR40, GEMR39's open item; a possible OVERCOUNT, UNVERIFIED) Blood Field radius 2 m (game 27491293
# CulturalBannerVaalBloodPoolPlayer active_skill_base_area_of_effect_radius 20; its csd "Blood Field radius is {0} metres",
# divide_by_ten). Where a field forms is NOT in the game data (checked: ActiveSkills cultural_banner_vaal "Your placed
# Banners periodically forms fields of Blood Ground"; the csd "Create a Blood Field when you place a Banner" / "Placed
# Banners create a Blood Field every {0} seconds"; no placement / offset stat in either stat set; poe2db NOT read: a
# second source is open, GEMR40 RESEARCH). (GEMR41: RESEARCH131 Q5 answered it, in the Banner's area: the note below.)
VAAL_FIELD_RADIUS = 2.0
# (GEMR41, the manager 21 Dec 08:30 from RESEARCH131 Q5 (MEDIUM), an OVERCOUNT: the headline kept the boss in a field
# whenever the Banner stood) The fields form in the placed Banner's area, not under enemies (no targeting stat or text;
# the exact spot UNVERIFIED), 2 on placement then 1 every 8 s over Cooldown Recovery, limit 3 (checked: the stat sets
# CulturalBannerVaalPlayer / CulturalBannerVaalBloodPoolPlayer, game 27491293; poe2db "Create 2 Blood Fields when you
# place a Banner", RESEARCH131). They carry no duration stat, so KeywordPopups BloodGround's "lasts 4 seconds by default"
# applies (UNVERIFIED that the default covers them; mechr1.BLOOD_GROUND_SECONDS reads the same 4 s for Sevira's pools).
# Their duration modifiers by meaning: ground_effect_duration_+% (Lasting Ground, Persistent Ground I-III) is the only
# Ground Surface duration stat a player source carries (checked: every Stats id holding ground + duration, blood_ground /
# blood_field / cultural_banner, and their users in Mods, PassiveSkills, GrantedEffectStatSets(+PerLevel),
# GrantedEffectQualityStats and BuffDefinitions, game 27491293, scratch/gemr41/scan.py; no Mods or passive row; the
# rest are monster / Jagged / Shocked / Chilled / Ignited / Consecrated Ground stats; GEMR43's second source: the 1.0
# PoB overlay game-27491293 and the vendored 0.5 PoB carry it only in Data/Skills/sup_str.lua's four Ground supports'
# stat sets, +50% each, and no ModCache line reads a Ground Surface duration; RESEARCH132 Q2 (b) found the same with
# uses.py, 0 mods and 0 passives), read from the Banner skills' applied supports (vaal_field_seconds); the same 4 s x
# that for the map packs' reader (models.vaal_blood_fields, GEMR43). "increased Skill Effect Duration" on the field's
# keyword-default ground: UNVERIFIED, not read (RESEARCH132 Q2 (b), LOW-MEDIUM leaning NO: the field's only duration
# stat is the allies' 1 s buff linger, base_secondary_skill_effect_duration, which SED does lengthen; ground lifetime runs
# its own chain, ground_effect_duration_+% -> virtual_skill_ground_effect_duration_+%, not the SED virtual stat; no patch
# note says either way). The 1 s linger is never read as a field's lifetime (GEMR43 row 1: checked, every reader of
# the fields: knight.vaal_field_seconds / vaal_field_exposure and models.vaal_blood_fields read 4 s x the Ground Surface
# duration). cultural_banner_cooldown_speed_+% (the Standards' Input_Stats) comes only from the
# Chariot's charging buff (checked: the same scan), already in standard_rate. HEADLINE (the research's suggestion): the
# Banner planted at the boss (the play), the fields at it; each field's 4 s from its forming (vaal_field_cover over the
# Banner's window) x the boss in the Banner's area (its stay) x the boss staying inside the 2 m field over its seconds
# (conditions.ground_stay, Coagulation's area inside it). Rows: the old upper reading (in a field whenever the Banner
# stands); the fields scattered over the Banner's whole area; the Banner planted where you fight from.
VAAL_FIELD_SECONDS = 4.0
CHARIOT_BANNER_SECONDS, BANNER_DURATION_NODE = 10.0, 0.25
CHARGING_RECOVERY = 1.0  # "Standards are Triggered while Charging with 100% increased Cooldown Recovery Rate"
# (RECHECK2, 11 Dec: the installed 1.0, snapshot-27312575; levels 1-20 for granted_level's level, RECHECK5B's A80-19)
# The Vaal Blood Field's own growth: CulturalBannerVaalBloodPoolPlayer base_physical_damage_to_deal_per_minute x PoB's
# CalcTools effectiveness (SkillDamageBaseEffectiveness 3.885 x base 9.35 x (1 + 0.17 (actor level - 1)) x 1.0126 ^
# (actor level - 1), the row's ActorLevel): 36.33 a minute at level 1 .. 940.64 at 15 (x25.9) .. 2126.15 at 20 (x58.5).
# Was Contagion's curve (x22.8 at 15): an UNDERCOUNT. The level-1 card's 10.1 a second kept as the base (LOW).
VAAL_FIELD_PER_MINUTE = (36.33, 53.07, 77.33, 105.40, 137.90, 175.50, 219.03, 269.46, 327.90, 395.68, 474.38, 565.83,
                         672.23, 796.14, 940.64, 1109.36, 1306.62, 1537.55, 1808.28, 2126.15)
# The Kalguuran Runemark's own Lightning base: CulturalBannerKalguurRuneExplosionPlayer's float stats
# main_hand_weapon_minimum / maximum_lightning_damage 0.1 / 1.9 x the same effectiveness (base 1.1, incremental 0.2735):
# 0.4-8.1 at level 1 (the card's 1-8), 7.8-148.4 at 15, 11.7-222.9 at 20. The old reading kept level 1's 1-8 (an
# UNDERCOUNT). Absolute values LOW (PoB's formula on the 1.0 rows), the growth solid.
KALGUUR_BASE_BY_LEVEL = ((0.4, 8.1), (0.7, 13.6), (1.1, 20.9), (1.5, 28.8), (2.0, 37.2), (2.4, 46.0), (2.9, 55.4),
                         (3.4, 65.3), (4.0, 75.6), (4.6, 86.5), (5.2, 97.9), (5.8, 109.8), (6.4, 122.2), (7.1, 135.0),
                         (7.8, 148.4), (8.5, 162.3), (9.3, 176.7), (10.1, 191.6), (10.9, 207.0), (11.7, 222.9))
# The Ezomyte Standard's less Curse Magnitudes: SupportCulturalBannerEzomytePlayer support_blasphemy_curse_effect_+%_final
# -55 at level 1, one less a level: -41 at 15, -36 at 20 (the preview screenshot's "20% less" at 15 was wrong).


def vaal_growth(level: int) -> float:
    """The Vaal Blood Field's damage at gem `level` over level 1's (its own 1.0 row)."""
    return VAAL_FIELD_PER_MINUTE[min(max(int(level), 1), 20) - 1] / VAAL_FIELD_PER_MINUTE[0]


def kalguur_base(level: int) -> tuple[float, float]:
    """The Kalguuran Runemark's own Lightning base at gem `level` (the 1.0 row through PoB's effectiveness)."""
    return KALGUUR_BASE_BY_LEVEL[min(max(int(level), 1), 20) - 1]


def ezomyte_less(level: int) -> float:
    """The Ezomyte Standard's % less Curse Magnitudes at gem `level` (the 1.0 row: 55 at 1 .. 36 at 20)."""
    return 56.0 - min(max(int(level), 1), 20)


VAAL_DOT_GROWTH = vaal_growth(15)  # (level 15's, the preview screenshots' level: x25.9)
EZOMYTE_LESS_L15 = ezomyte_less(15)


def standard_rate(made: float, every: float, recovery: float, sources: list[dict]) -> float:
    """Objects a Standard makes a second: for each placement source, its placements a second x (N on placing + the
    seconds it stands x recovery / T + the Chariot's charging seconds x (recovery + 1) / T)."""
    if every <= 0:
        return 0.0
    out = 0.0
    for s in sources:
        out += max(0.0, s["uses"]) * (made + max(0.0, s["stands"]) * recovery / every
                                      + max(0.0, s.get("charging", 0.0)) * (recovery + CHARGING_RECOVERY) / every)
    return out


def vaal_field_exposure(window: float, seconds: float, every: float, escape: float = 0.0, back: float = 0.0) -> float:
    """(GEMR41; GEMR42, A67-509) Seconds of a Banner's `window` a Blood Field stands at its spot AND the boss is still
    there: the opening pair at 0 (both over the same [0, seconds]), then one every `every` s while the Banner stands, each
    `seconds` long, each second weighed by exp(-escape x t), the chance the boss hasn't yet left the field it stood in at
    the placing (`escape`: its moves a second that leave the field, bosses.stay_share's k; 0: never leaves, the plain
    cover). The boss doesn't come back (stay_share's reading, the lower one). (GEMR43, RESEARCH132 Q2 (c)) `back` > 0:
    the boss outside walks back in at `back` a second (a ground affects whoever stands in it, no re-entry lock), so it is
    in with chance b/(k+b) + k/(k+b) x exp(-(k+b) t), a row."""
    window, seconds = max(0.0, window), max(0.0, seconds)
    if window <= 0 or seconds <= 0:
        return 0.0
    if every <= 0:
        spans = [(0.0, min(seconds, window))]
    elif seconds >= every:
        spans = [(0.0, window)]
    else:
        spans, start = [], 0.0
        while start < window - 1e-12:
            spans.append((start, min(start + seconds, window)))
            start += every
    k, r = max(0.0, escape), max(0.0, back)
    if k <= 0:
        return sum(b - a for a, b in spans)
    m = k + r
    return sum(r / m * (b - a) + k / m * (math.exp(-m * a) - math.exp(-m * b)) / m for a, b in spans)


def vaal_field_back(stats: dict | None, radius: float = VAAL_FIELD_RADIUS) -> tuple[float, str] | None:
    """(GEMR43, RESEARCH132 Q2 (c): a boss that walks back into a ground is affected again, MEDIUM-HIGH) (the boss's
    moves a second that bring it back inside a Blood Field at the Banner's spot, how), the 'returns' ROW: each of the
    preset's moves (bosses.relocations: L a second, mean M m, lengths exponential) a relocation about the fight's spot,
    where the Banner is planted (the headline's play), so a move lands within the field's reach with chance
    1 - exp(-reach / M): back at L x (1 - exp(-reach / M)). LOW (how often a boss walks back is boss behaviour, no data
    gives it; this reads the preset's own moves, no flat rate) and an upper reading of returns: a boss that chases a
    player who left the spot returns less. None where the boss's moves can't be read."""
    if not stats:
        return None
    try:
        from builder.search import bosses, conditions

        rate, metres, how = bosses.relocations(stats, "headline", gain=False)
        reach = radius * conditions.ground_surface_scale(stats) + bosses.hit_radius(stats)[0]
    except Exception:  # noqa: BLE001 (a stand-in's stats without the boss inputs)
        return None
    if rate <= 0 or metres <= 0:
        return 0.0, f"the boss taken to stay in it ({how})"
    b = rate * (1 - math.exp(-reach / metres))
    return b, (f"each of its {rate * 60:.1f} moves a minute a relocation about the Banner's "
               f"spot, {1 - math.exp(-reach / metres):.0%} landing within {reach:.1f} m ({b * 60:.1f} a minute; LOW, an "
               f"upper reading of returns; RESEARCH132 Q2 (c): no re-entry lock)")


def vaal_field_cover(window: float, seconds: float, every: float) -> float:
    """(GEMR41) Seconds of a Banner's `window` at least one Blood Field stands at a spot (vaal_field_exposure, the boss
    never leaving)."""
    return vaal_field_exposure(window, seconds, every)


def vaal_field_uptime(sources: list[dict], seconds: float, every: float, escape: float | None = None,
                      back: float = 0.0) -> float:
    """(GEMR41) The share of the fight a Blood Field stands under the boss: each source's placements a second x the
    seconds its Banner's fields cover (vaal_field_cover over the Banner's standing window) x the share of that window the
    boss is in the Banner's area (`stay`), capped at 1. A stand-in source without `window` reads its `stands`.
    (GEMR42, A67-509) With the boss's `escape` rate from the field read: the fields form at the Banner's spot and the
    field lies inside the Banner's area, so a boss still in the field is in the area too; the area's stay is NOT
    multiplied on (it overlaps), each second weighs the chance the boss is still in the field (vaal_field_exposure)."""
    out = 0.0
    for s in sources:
        window = s.get("window", s.get("stands", 0.0))
        if escape is not None:
            out += max(0.0, s["uses"]) * vaal_field_exposure(window, seconds, every, escape, back)
        else:
            out += max(0.0, s["uses"]) * vaal_field_cover(window, seconds, every) * max(0.0, s.get("stay", 1.0))
    return min(1.0, out)


def vaal_field_escape(stats: dict | None, radius: float = VAAL_FIELD_RADIUS) -> tuple[float, float, str] | None:
    """(GEMR42, A67-509) (the boss's moves a second that take it out of a Blood Field at its spot, the fixed-move row's,
    how), bosses.stay_share's k on the field's radius (x Coagulation's Ground Surface area, conditions.ground_surface_scale);
    None where the boss's moves can't be read (a stand-in)."""
    if not stats:
        return None
    try:
        from builder.search import bosses, conditions

        rate, metres, how = bosses.relocations(stats, "headline", gain=False)
        reach = radius * conditions.ground_surface_scale(stats) + bosses.hit_radius(stats)[0]
    except Exception:  # noqa: BLE001 (a stand-in's stats without the boss inputs)
        return None
    if rate <= 0 or metres <= 0:
        return 0.0, 0.0, f"the boss taken to stay in it ({how})"
    k = rate * math.exp(-reach / metres)
    fixed = rate if metres > reach else 0.0
    return k, fixed, (f"{k * 60:.1f} moves a minute take it further than {reach:.1f} m (its {rate * 60:.1f} a minute, "
                      f"{metres:g} m each, lengths exponential, LOW; {how})")


def vaal_field_seconds(build: Any) -> tuple[float, str]:
    """(GEMR41) A Blood Field's seconds: KeywordPopups BloodGround's 4 s default (the fields carry no duration stat) x
    (1 + the Ground Surface duration PoB applies to the build's Banner skills: ground_effect_duration_+%, Lasting Ground /
    Persistent Ground I-III, the stat's only carriers; UNVERIFIED that a Banner's support reaches its Standard's fields)."""
    from builder.search import conditions, models as _m

    inc = 0.0
    try:
        rows = build.call("activeSkills", supportStats=[conditions.GROUND_SURFACE_DURATION_STAT])["skills"]
        inc = max((_m.number((r.get("supportStats") or {}).get(conditions.GROUND_SURFACE_DURATION_STAT))
                   for r in rows if not r.get("disabled") and r.get("name") in conditions.BANNERS), default=0.0)
    except Exception:  # (a stand-in build: the default)
        inc = 0.0
    seconds = VAAL_FIELD_SECONDS * (1 + max(inc, -100.0) / 100)
    how = (f"{VAAL_FIELD_SECONDS:g} s (KeywordPopups BloodGround's default)"
           + (f" x{1 + inc / 100:.2f} (the Banner's {inc:+g}% Ground Surface duration, UNVERIFIED that it reaches the "
              f"fields)" if inc else ""))
    return seconds, how


def fight_metres(build: Any, main_name: str | None, stats: dict | None = None) -> float:
    """(GEMR42, GEMR41's open row) The metres the build fights the boss from, as Assumptions.fight_metres reads them:
    the stats' own distance inputs where present (conditions._boss_metres), else PoB's enemyDistance (the conditions'
    choice), else the main skill's natural distance (a melee main 2 m). The preview's stats carry no _main_types, so
    _boss_metres alone read every main at the ranged 5 m."""
    from builder.search import conditions, models as _m

    if stats and (stats.get("_distance_choice") or stats.get("_main_types")):
        return conditions._boss_metres(stats)
    try:
        given = _m.number(build.call("getConfig")["input"].get("enemyDistance")) / 10
    except Exception:  # noqa: BLE001 (a stand-in build)
        given = 0.0
    if given > 0:
        return given
    from builder.search.context import skill_types_of

    try:
        types = set(skill_types_of(build.ctx, main_name)) if main_name else set()
    except Exception:  # noqa: BLE001 (a stand-in build without ctx)
        types = set()
    return conditions.natural_distance(types, main_name or "")


def vaal_spot_rows(stats: dict | None, added: float, build: Any = None, main_name: str | None = None) -> str:
    """(GEMR41) The rows on where the fields form (UNVERIFIED): scattered over the Banner's whole area, and the Banner
    planted where you fight from (the build's fight distance against the field's radius; GEMR42: fight_metres where a
    build is given)."""
    if not stats or added <= 0:
        return ""
    from builder.search import conditions, r10_mechc2

    try:
        radius = VAAL_FIELD_RADIUS * conditions.ground_surface_scale(stats)
        area = r10_mechc2.banner_metres(conditions.BANNER_METRES)
        out = (f" Row: the fields scattered over the Banner's whole {area:g} m area (spot UNVERIFIED) x"
               f"{min(1.0, (radius / area) ** 2):.2f} = {added * min(1.0, (radius / area) ** 2):,.1f}")
        metres = fight_metres(build, main_name, stats) if build is not None else conditions._boss_metres(stats)
        out += (f"; the Banner planted where you fight from ({metres:g} m from the boss) "
                + (f"{added:,.1f} (inside the field's {radius:.1f} m)." if metres <= radius
                   else f"0 (outside the field's {radius:.1f} m)."))
        return out
    except Exception:  # noqa: BLE001 (a stand-in's stats without the fight inputs: no row)
        return ""


def standard_uptime(sources: list[dict]) -> float:
    """The share of the fight a placed Banner (of any source) stands in the boss's area, capped at 1."""
    return min(1.0, sum(max(0.0, s["uses"]) * max(0.0, s["stands"]) for s in sources))


def maraketh_stage3_rate(sources: list[dict], made: float, every: float, recovery: float) -> float:
    """(R10 MODEL10, AUDIT77 A67-123) Maraketh Whirlwinds a second that reach 3 stages, on the SHARED reading of the card's
    "Placed Banners add a stage to a Whirlwind in their area every second" (as its sister line, ONE stage a second for all
    the Banner's Whirlwinds, over the build's Cooldown Recovery; LOW): each placement takes at most its standing seconds x
    recovery / 2 of the Whirlwinds it makes to 3 stages; the rest collapse at stage 1. The Chariot's charging seconds
    make Whirlwinds (standard_rate) but add no stages (its Banner isn't placed until the charge ends)."""
    if every <= 0:
        return 0.0
    steps = STANDARD_L1["Maraketh Standard"]["stages"] - 1
    out = 0.0
    for s in sources:
        stands = max(0.0, s["stands"])
        each = made + stands * recovery / every + max(0.0, s.get("charging", 0.0)) * (recovery + CHARGING_RECOVERY) / every
        out += max(0.0, s["uses"]) * min(each, stands * recovery / steps)
    return out


def maraketh_factor(stages: int) -> float:
    """'Collapse deals +150% more damage per additional stage'."""
    spec = STANDARD_L1["Maraketh Standard"]
    return 1 + spec["per_stage"] * (max(1, min(stages, spec["stages"])) - 1)


def karui_explosions(made: float, cries: float) -> float:
    """Protrusions shattered a second: all made, at most the limit a Warcry; no Warcry: 0."""
    if cries <= 0:
        return 0.0
    return min(made, STANDARD_L1["Karui Standard"]["limit"] * cries)


# (FIX5, U707; RCK1's find of 31 Dec 2026, an OVERCOUNT: about x20 for the Runemarks) Where a Standard's objects lie. Every one was taken
# to reach the boss ("best judgment, LOW"). Seen in a 1.0 fight (DrMVG94, Z3fwskdFk6k, 1668 to 1700 s): 15 to 20 Runemarks spread over the
# whole Banner circle out to its rim, one or two near the pole; and said there: against a boss that stands in one spot "you want a smaller
# war banner because the Kalguuran standard runes will be less spread out. So they're more likely to overlap on the boss". The game
# files give no spot for any of the four (checked: the stat sets of the eight CulturalBanner skills, 27643583); for Karui's a player says
# "within the radius of the banner" (DEQB947NNyw, 147 to 157 s), for the Maraketh and Vaal ones the spread isn't seen: the same, the lower
# reading, with the old one as a row. So any spot of the circle is as likely as another:
# - the boss stands within `reach` (the object's own radius + his hit radius) of a share (reach / the Banner's radius)^2 of them;
# - his moves carry him over others while they lie: each sweeps a strip 2 x reach wide (bosses.relocations, the fewest tallied: a gain).
#   How long an object lies isn't in the data (no duration stat): until its Banner ends, the lower reading; the limit of 20 isn't reached
#   in a Banner's 10 s. The Karui stones go off together at the Warcry, so a move doesn't help there.
# - a boss who leaves the circle meets none (a melee main's `stands` has that in it already; a ranged one's hasn't).
# The Banner's radius is the build's own (PoB's AreaOfEffectRadius of its set), so a smaller one helps, as the player says; the objects' own
# radii are the files' (the build's area on them not read: an UNDERCOUNT). POE2_STANDARD_SPREAD=0: every one reaches him, as before.
STANDARD_SPREAD = os.environ.get("POE2_STANDARD_SPREAD", "1") != "0"
STANDARD_REACH = {"Maraketh Standard": 1.8, "Karui Standard": 1.0, "Kalguuran Standard": 0.5, "Vaal Standard": VAAL_FIELD_RADIUS}  # m
WHIRLWIND_STAGE_REACH = 0.3  # m more a stage past the first (sandstorm_swipe_storm_radius_+_per_stage 3)


def banner_area(build: Any) -> tuple[float, str]:
    """(metres, how): the radius of the build's Banners, the widest of several (the lower reading); the level-20 one where PoB gives none."""
    from builder.search import conditions, models as _m, r10_mechc2

    got = []
    try:
        for group in build.groups():
            for n, skill in enumerate(group.get("skills") or [], 1):
                if group.get("enabled") is not False and skill.get("name") in conditions.BANNERS:
                    sets = build.call("setRates", index=group["index"], active=n).get("sets") or []
                    got += [(_m.number(s.get("AreaOfEffectRadius")) / 10, skill["name"]) for s in sets]
    except Exception:  # noqa: BLE001 (a stand-in build)
        got = []
    metres, name = max(got, default=(0.0, ""))
    if metres > 0:
        return metres, f"{name}'s {metres:.1f} m"
    metres = r10_mechc2.banner_metres(conditions.BANNER_METRES)
    return metres, f"{metres:g} m, a level-20 Banner's (PoB gave none)"


def touch_share(reach: float, area: float, moves: float = 0.0, metres: float = 0.0, seconds: float = 0.0, aged: bool = False) -> float:
    """(U707) The chance that an object lying anywhere in a circle of `area` m is touched by a boss within `reach` m: where he stands, or as
    his `moves` a second of `metres` m each carry him over it in the `seconds` it lies. `aged`: the mean of objects laid down evenly over
    those seconds, each lying until their end."""
    if area <= 0:
        return 1.0
    still = min(1.0, (max(reach, 0.0) / area) ** 2)
    strip = 2 * max(reach, 0.0) * metres * (1 - math.exp(-area / metres)) / (math.pi * area * area) if metres > 0 else 0.0
    k = max(moves, 0.0) * strip * max(seconds, 0.0)
    missed = ((1 - math.exp(-k)) / k if aged else math.exp(-k)) if k > 1e-12 else 1.0
    return 1.0 - (1.0 - still) * missed


def boss_walk(stats: dict | None) -> tuple[float, float, float, str]:
    """(his hit radius, moves a second, metres each, how): the fewest moves tallied (they help here); none where they can't be read."""
    from builder.search import bosses

    try:
        rate, metres, how = bosses.relocations(stats or {}, "headline", gain=True)
        return bosses.hit_radius(stats or {})[0], max(rate, 0.0), max(metres, 0.0), how
    except Exception:  # noqa: BLE001 (a stand-in's stats)
        return bosses.HIT_RADIUS[bosses.WORST], 0.0, 0.0, "his moves not read: none"


def standard_share(standard: str, sources: list[dict], made: float, every: float, recovery: float, area: float, stats: dict | None,
                   stage: int = 1) -> float:
    """(U707) The share of a Standard's objects that reach the boss: the placing's and the Chariot's charge's lie the whole window, the
    others from their forming on."""
    from builder.search import bosses

    radius, moves, metres, _ = boss_walk(stats)
    reach = STANDARD_REACH[standard] + WHIRLWIND_STAGE_REACH * (stage - 1) + radius
    if standard == "Karui Standard":
        moves = 0.0
    hit = total = 0.0
    for s in sources:
        window = s.get("window", s.get("stands", 0.0))
        first = made + max(0.0, s.get("charging", 0.0)) * (recovery + CHARGING_RECOVERY) / every
        later = max(0.0, s["stands"]) * recovery / every
        inside = 1.0
        if s.get("stay", 1.0) >= 1.0:  # (a ranged main's: the boss may still leave the circle)
            try:
                inside = bosses.stay_share(stats or {}, area, window)[0]
            except Exception:  # noqa: BLE001
                inside = 1.0
        uses = max(0.0, s["uses"])
        total += uses * (first + later)
        hit += uses * inside * (first * touch_share(reach, area, moves, metres, window)
                                + later * touch_share(reach, area, moves, metres, window, aged=True))
    return hit / total if total > 0 else 0.0


def spread_words(standard: str, share: float, area_how: str, stats: dict | None, stage: int = 1) -> str:
    radius, moves, metres, how = boss_walk(stats)
    reach = STANDARD_REACH[standard] + WHIRLWIND_STAGE_REACH * (stage - 1)
    return (f"{share:.1%} of them reach the boss: they lie anywhere in the Banner's circle ({area_how}), he touches what is within "
            f"{reach:g} m of him (his own {radius:g} m more)"
            + ("" if standard == "Karui Standard" or moves <= 0 else
               f", standing or on his way ({moves * 60:.1f} moves a minute, {metres:g} m each, LOW: {how})")
            + " (U707: a 1.0 fight's Runemarks lay spread out to the rim; no spot in the files, LOW)")


def vaal_field_scattered(window: float, seconds: float, every: float, share: float, leaves: float = 0.0) -> float:
    """(U707) Seconds of a Banner's `window` the boss is in at least one Blood Field, each lying anywhere in the circle and holding him with
    chance `share`: two at the placing, one every `every` s, `seconds` long each; `leaves`: his moves a second out of the circle."""
    window = max(0.0, window)
    births = [0.0, 0.0]
    while every > 0 and births[-1] + every < window - 1e-12:
        births.append(births[-1] + every)
    marks = sorted({0.0, window, *(t for b in births for t in (b, b + seconds) if t < window)})
    out = 0.0
    for a, b in zip(marks, marks[1:]):
        lying = min(sum(1 for t in births if t <= a + 1e-12 and a < t + seconds - 1e-12), STANDARD_L1["Vaal Standard"]["limit"])
        there = (math.exp(-leaves * a) - math.exp(-leaves * b)) / leaves if leaves > 1e-12 else b - a
        out += (1 - (1 - min(max(share, 0.0), 1.0)) ** lying) * there
    return out


def vaal_spread(sources: list[dict], seconds: float, every: float, area: float, area_how: str, stats: dict | None) -> tuple[float, str]:
    """(U707) (the share of the fight the boss is in a Blood Field, the fields scattered over the Banner's circle, how)."""
    from builder.search import bosses, conditions

    radius = boss_walk(stats)[0]
    try:
        wide = VAAL_FIELD_RADIUS * conditions.ground_surface_scale(stats or {})
    except Exception:  # noqa: BLE001
        wide = VAAL_FIELD_RADIUS
    try:
        rate, metres, _ = bosses.relocations(stats or {}, "headline", gain=False)
        leaves = rate * math.exp(-(area + radius) / metres) if rate > 0 and metres > 0 else 0.0
    except Exception:  # noqa: BLE001
        leaves = 0.0
    share = touch_share(wide + radius, area)
    up = min(1.0, sum(max(0.0, s["uses"]) * vaal_field_scattered(s.get("window", s.get("stands", 0.0)), seconds, every, share, leaves)
                      for s in sources))
    return up, (f"; but the fields form anywhere in the Banner's circle ({area_how}; the spot isn't in the files: the lower reading, U707), "
                f"so each holds the boss with {share:.0%} ({wide:.1f} m + his own {radius:g} m)")


def _recovery(build: Any) -> tuple[float, str]:
    """The build's global Cooldown Recovery multiplier: the lowest over its enabled skills (PoB's calcLib.mod of
    CooldownRecovery on each; a skill's own supports only raise it), 1 when not read."""
    try:
        rows = [s for s in build.call("activeSkills")["skills"] if not s.get("disabled")]
        got = [float(s.get("cooldownRecovery") or 0) for s in rows if float(s.get("cooldownRecovery") or 0) > 0]
    except Exception as error:
        return 1.0, f"Cooldown Recovery not read ({type(error).__name__}): x1"
    if not got:
        return 1.0, "no Cooldown Recovery read: x1"
    return min(got), f"Cooldown Recovery x{min(got):.2f} (the lowest over the build's skills)"


def standard_sources(build: Any, main_name: str, have: set, spend: dict) -> tuple[list[dict], list[str]]:
    """([{name, uses: placements a second, stands: seconds in the boss's area a placement, charging}], how): the build's
    Banner skills (Conditions.banner_placements) and the Chariot's charges (the note above)."""
    from builder.search import conditions

    out, how = [], []
    try:
        groups = build.call("groups")["groups"]
        banners = sorted({n["name"] for g in groups if g.get("enabled") is not False for n in g.get("gems") or []
                          if n.get("enabled", True) and n["name"] in conditions.BANNERS})
    except Exception as error:
        banners = []
        how.append(f"the Banner skills not read ({type(error).__name__})")
    if banners:
        try:
            placed, _texts = conditions.Conditions(build, main_name).banner_placements(banners)
        except Exception as error:
            placed = []
            how.append(f"{', '.join(banners)}: placements not read ({type(error).__name__}): 0")
        for p in placed:
            uses = max(0.0, float(p["uses"]))
            stands = p["duration"] * p["stay"]
            if uses > 0:
                stands = min(stands, 1 / uses)  # (one per type: the next placement replaces it)
            out.append({"name": p["name"], "uses": uses, "stands": stands, "charging": 0.0,
                        "window": min(p["duration"], 1 / uses) if uses > 0 else p["duration"], "stay": p["stay"]})
            how.append(f"{p['name']} placed {uses:.3f}/s (its Glory, as the Banner placed box reads it), "
                       f"{stands:.1f} s in the boss's area each ({p['duration']:.1f} s x{p['stay']:.2f}: a melee main "
                       f"follows the boss out of it, conditions.banner_stay)")
    else:
        how.append("no Banner skill in the build")
    if "Glorious Entrance" in have and spend.get("uses", 0) > 0:
        uses = spend["uses"]
        seconds = CHARIOT_BANNER_SECONDS * (1 + (BANNER_DURATION_NODE if "Banner Duration" in have else 0.0))
        try:
            boss = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None)}
            from builder.search.context import skill_types_of

            types = skill_types_of(getattr(build, "ctx", None), main_name)
            stay, _ = conditions.banner_stay(types, boss, seconds)
        except Exception as error:
            stay = 1.0
            how.append(f"the boss's moves not read ({type(error).__name__}): taken to stay in the Banner's area")
        stands = min(seconds * stay, 1 / uses)
        out.append({"name": "Liberator's Chariot", "uses": uses, "stands": stands,
                    "charging": spend.get("use_time", 0.0), "window": min(seconds, 1 / uses), "stay": stay})
        how.append(f"each Chariot charge ({uses:.3f}/s) places its Banner, {seconds:g} s (10 s + 25% Banner Duration; "
                   f"other duration modifiers not read) x{stay:.2f} in the boss's area (its own Banner type beside a "
                   f"Banner skill's, LOW), and the Standard runs +100% Cooldown Recovery during the "
                   f"{spend.get('use_time', 0.0):.2f} s charge")
    return out, how


def flat_attack_hit(build: Any, skill_id: str, name: str, pct: float, damage: dict,
                    types: list[str]) -> tuple[float, str]:
    """One hit of a granted Attack on its OWN base damage (not the weapon's): bridge.grantedAttackHit with `damage`."""
    from builder.search import models

    try:
        row = build.call("grantedAttackHit", id=skill_id, name=name, mult=pct / 100, crit=5, damage=damage,
                         types=list(types))
    except Exception as error:
        return 0.0, f"not scored ({type(error).__name__})"
    hit = models.number(row.get("AverageDamage"))
    if hit <= 0:
        return 0.0, f"PoB scored no hit ({row.get('reason') or 'no reason given'})"
    return hit, (f"its own base {', '.join(f'{lo:g}-{hi:g} {k}' for k, (lo, hi) in damage.items())} at {pct:g}% with the "
                 f"build's global modifiers (PoB's grantedAttackHit; 5% critical chance, LOW)")


# (U409; an OVERCOUNT: the whole number without a Banner, about x9 with one) What a Standard's Banner makes, by its granted effect's id: a
# Triggered skill without a cooldown, which PoB rates at your weapon's speed, as if you swung it. As the build's main skill its own
# entry goes at this file's rate (0 without a Banner; Karui: without a Warcry), and the count below isn't added on top of it.
STANDARD_HALVES = {"CulturalBannerMarakethWhirlwindPlayer": "Maraketh Standard", "CulturalBannerKaruiStonePlayer": "Karui Standard",
                   "CulturalBannerKalguurRunePlayer": "Kalguuran Standard", "CulturalBannerVaalBloodPoolPlayer": "Vaal Standard"}


def standard_half(build: Any, main: Any) -> str | None:
    """(U409) The Standard whose hidden half is the build's main skill; None for any other main skill."""
    from builder.search import follow_ups

    standard = STANDARD_HALVES.get(getattr(main, "skill_id", None) or "")
    return standard if standard and follow_ups.scored(build, main.skill_id) else None


def half_mods(main: Any, rate: float, more: float = 1.0, share: float | None = None) -> list[dict]:
    """(U409) Mods: the main skill `main` goes off `rate` times a second, each at `more` times PoB's hit; with `share` (a damage over
    time: the Blood Field) for that share of the fight."""
    from builder.search import follow_ups, models

    if share is not None:
        cut = 100 * (min(max(share, 0.0), 1.0) - 1)
        return models.in_group([models.raw_mod("Damage", "MORE", round(cut, 4), main.name, mod_flags=["Dot"])], main.group, {main.name})
    mods = follow_ups.at_rate(main.name, rate, main.group)
    if rate > 0 and abs(more - 1) > 1e-6:
        mods += models.in_group([models.raw_mod("DPS", "MORE", round(100 * (more - 1), 4), main.name)], main.group, {main.name})
    return mods


def standard_model(build: Any, main_name: str, standard: str, have: set, spend: dict, stats: dict | None = None,
                   half: Any = None) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) of the chosen Standard (the note above STANDARD_L1). `half` (U409): the main skill, where it is what
    this Standard's Banner makes: its own entry gets the rate, nothing is added."""
    from builder.preview.master_at_arms import granted_weapon_hit

    made, every, what = STANDARD_RATES[standard]
    lvl = knight_level(build)
    label = f"Bannerlord: {standard}{ASTERISK}"
    tail = f"GGG tree 73854d1 node 36189's {standard} card (level 1); 1.0 PREVIEW: subject to change; RE-CHECK at 1.0"
    if standard == "Ezomyte Standard":
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"Banner Auras also apply the socketed Curse to enemies in them, at {ezomyte_less(lvl):g}% "
                               f"less Magnitudes (level {lvl}, the 1.0 data; 55% less at level 1). The search doesn't socket a Curse into a "
                               f"granted skill, and a build that casts its own Curse already has it at full Magnitude on "
                               f"the boss: so 0. Its gain (the Curse without casting it: the cast time saved) isn't "
                               f"counted (an UNDERCOUNT for a Curse build); {tail}{ASTERISK}")}], 0.0
    sources, how = standard_sources(build, main_name, have, spend)
    recovery, rec_how = _recovery(build)
    rate = standard_rate(made, every, recovery, sources)
    spec = STANDARD_L1[standard]
    where = (f"{made} {what} a placement and one every {every:g} s at L15 (over {rec_how}); placements: "
             + "; ".join(how) + f": {rate:.3f} {what} a second")
    added, notes, play = 0.0, [], ""
    ally_mods: list[dict] = []  # (MISSING10 U76: the Runemarks' buff on your minions)
    half_at: list[dict] = []  # (U409: what the main skill's own entry gets)
    area, area_how = banner_area(build) if STANDARD_SPREAD else (0.0, "")  # (U707)
    lands = (lambda stage=1: standard_share(standard, sources, made, every, recovery, area, stats, stage)) if STANDARD_SPREAD else lambda stage=1: 1.0  # noqa: E501
    if standard == "Maraketh Standard":
        pct = knight_pct(standard, lvl)
        full = maraketh_factor(spec["stages"])
        rate = min(rate, spec["limit"] * recovery / (spec["stages"] - 1))  # (the limit while each waits 2 s)
        hit, hit_how = granted_weapon_hit(build, "MarakethWhirlwind", standard, pct * full, ["Area"]) if rate > 0 \
            else (0.0, "")
        # (R10 MODEL10, AUDIT77 A67-123, an OVERCOUNT-risk) ONE stage a second shared by the Banner's Whirlwinds is the
        # headline (maraketh_stage3_rate); every Whirlwind gaining its own stage a second (the old reading) is a row
        full_rate = min(rate, maraketh_stage3_rate(sources, made, every, recovery))
        wide, near = lands(spec["stages"]), lands()  # (U707: the boss in one at 3 stages, at stage 1)
        each_reading = rate * hit * wide
        added = full_rate * hit * wide + (rate - full_rate) * hit / full * near
        walked = full_rate * hit + (rate - full_rate) * hit / full
        if half is not None:  # (PoB's Whirlwind is one at stage 1: sandstorm_swipe_max_stages is "Display Only" there)
            half_at = half_mods(half, rate * near, (full_rate * full * wide / near + rate - full_rate) / rate if rate * near > 0 else 1.0)
        basis = (f"{where}. Collapsed on the boss (you walk into it with the boss inside: best judgment, LOW"
                 + (f"; at 3 stages {spread_words(standard, wide, area_how, stats, spec['stages'])}; at stage 1 {near:.1%}; row, you lead "
                    f"him into every one: {walked:,.0f}" if STANDARD_SPREAD else "") + "). The "
                 f"Banner adds ONE stage a second shared by its Whirlwinds (the card's 'add a stage to a Whirlwind ... "
                 f"every second', read like its 'create a Whirlwind every 2.2 s'; AUDIT77 A67-123, LOW): "
                 f"{full_rate:.3f} a second reach 3 stages (at most a placement's standing seconds x recovery / 2), "
                 f"the other {rate - full_rate:.3f} collapse at stage 1. {pct:g}% (level {lvl} (the granted level: PoB's rule, UNVERIFIED for 1.0) in the 1.0 files; "
                 f"60% at level 1) x{full:g} at 3 stages (+150% more per extra stage) = {hit:,.0f} a hit, x1 at "
                 f"stage 1 ({hit_how or 'none'}). Rows: every Whirlwind gains its own stage a second (all at 3 stages) "
                 f"{each_reading:,.0f}; all collapsed at stage 1 {rate * hit / full * near:,.0f}; {growth_rows(added, standard, lvl)}; never "
                 f"on the boss 0. Not counted: its Slow and Blind on the "
                 f"boss; its Evasion buff (Allies only: 'You do not count as your own Ally', KeywordPopups); 'Elemental "
                 f"Whirlwinds' (what makes one isn't printed); {tail}")
        play = (f"Walk into each Maraketh Whirlwind with the boss in it once it has 3 stages: without it 0, with it "
                f"{added:,.0f} DPS{ASTERISK}")
    elif standard == "Karui Standard":
        from builder.search.assumptions import warcries_used_recently
        from builder.search import conditions

        try:
            count, cry_how, _ = warcries_used_recently(build)
        except Exception as error:
            count, cry_how = 0.0, f"Warcries not read ({type(error).__name__})"
        cries = count / conditions.RECENTLY
        every_boom = karui_explosions(rate, cries)
        near = lands()  # (U707)
        booms = every_boom * near
        if half is not None:
            half_at = half_mods(half, booms)
        pct = knight_pct(standard, lvl)
        hit, hit_how = granted_weapon_hit(build, "KaruiExplosion", standard, pct, ["Melee", "Slam", "Area"]) \
            if booms > 0 else (0.0, "")
        added = booms * hit
        basis = (f"{where}. A Warcry near them shatters them all (at most {spec['limit']} a Warcry): the build's "
                 f"Warcries {cries:.3f}/s ({cry_how}), so {every_boom:.3f} explosions a second, each {pct:g}% (level {lvl} (the granted level: PoB's rule, UNVERIFIED for 1.0) in the "
                 f"1.0 files; 140% at level 1) = {hit:,.0f} a hit ({hit_how or 'none'}); "
                 + (f"{spread_words(standard, near, area_how, stats)}; row, every one within 1 m of him: {every_boom * hit:,.0f}"
                    if STANDARD_SPREAD else "the boss taken within 1 m of each (the Banner planted at it, LOW)")
                 + f". No Warcry: 0. Rows: {growth_rows(added, standard, lvl)}; none reach the boss 0. "
                 f"Not counted: its Armour buff (Allies only: 'You do not count as your own Ally', KeywordPopups); {tail}")
        play = (f"Warcry beside the Karui protrusions at the boss: without a Warcry 0, with your Warcries "
                f"{added:,.0f} DPS{ASTERISK}")
    elif standard == "Kalguuran Standard":
        from builder.search import missing10

        near = lands()  # (U707)
        set_off = rate * near
        ally_mods, ally_how = missing10.runemark_allies(build, set_off)
        if half is not None:
            half_at = half_mods(half, set_off)
        pct = knight_pct(standard, lvl)
        lo, hi = kalguur_base(lvl)
        hit, hit_how = flat_attack_hit(build, "KalguuranRunemark", standard, pct, {"Lightning": [lo, hi]},
                                       ["Area", "Lightning"]) if rate > 0 else (0.0, "")
        added = set_off * hit
        basis = (f"{where}. " + (f"{spread_words(standard, near, area_how, stats)}: {set_off:.3f} a second; row, every one set off: "
                                 f"{rate * hit:,.0f}" if STANDARD_SPREAD else
                                 f"Each Runemark set off by the boss (it fights in the Banner's area; 0.5 m activation, limit "
                                 f"{spec['limit']}: best judgment, LOW)") + f". A hit of {pct:g}% (level {lvl} (the granted level: PoB's rule, UNVERIFIED for 1.0) in the 1.0 files; 40% at level 1) on its "
                 f"own {lo:g}-{hi:g} Lightning (level {lvl}: the 1.0 row's base through PoB's effectiveness formula, "
                 f"LOW; RECHECK2) = {hit:,.0f} ({hit_how or 'none'}). Rows: {growth_rows(added, standard, lvl)} (the "
                 f"base held at level {lvl}'s); the card's level-1 base 1-8 kept (the old reading) "
                 f"{added * 4.5 / ((lo + hi) / 2):,.0f}; none set off (a boss standing still) 0. Not counted: its "
                 f"Electrocution buildup; its Guard on Allies ('You do not count as your own Ally', KeywordPopups). "
                 f"{ally_how} (MISSING10 U76); {tail}")
        play = (f"Fight the boss over the Kalguuran Runemarks: {added:,.0f} DPS"
                + (" (the smaller the Banner's area, the closer they lie, and the more of them he sets off)" if STANDARD_SPREAD else "")
                + ASTERISK)
    elif standard == "Vaal Standard":
        upper = standard_uptime(sources)  # (the old reading: the boss in a field whenever the Banner stands, a row)
        seconds, sec_how = vaal_field_seconds(build)
        cycle = every / recovery if recovery > 0 else every
        timed = vaal_field_uptime(sources, seconds, cycle)
        stay, stay_fixed, stay_how = 1.0, 1.0, "the boss's moves not read: taken to stay in it"
        back_row, back_up = "", 0.0
        # (GEMR42, AUDIT106 A67-509) the fields form at the Banner's spot and lie inside its area: a boss still in the
        # field is in the area too, so the two stays overlap and aren't multiplied. Each field second is weighed by
        # the chance the boss hasn't left the field since the placing (vaal_field_exposure; GEMR41 restarted that
        # clock at every field, as if each formed under the boss: the later fields read high). `timed` (the area
        # stay) stays the reading where the boss's moves can't be read.
        escape = vaal_field_escape(stats) if timed > 0 else None
        never = vaal_field_uptime(sources, seconds, cycle, 0.0)
        if escape is not None:
            up = vaal_field_uptime(sources, seconds, cycle, escape[0])
            up_fixed = vaal_field_uptime(sources, seconds, cycle, escape[1])
            back = vaal_field_back(stats)  # (GEMR43 row 3: a labelled row, the headline keeps "never returns")
            if back is not None and back[0] > 0:
                up_back = vaal_field_uptime(sources, seconds, cycle, escape[0], back[0])
                back_row = (f" the boss walking back in x{up_back / never if never > 0 else 1.0:.2f} "
                            f"{{:,.1f}} ({back[1]});")
                back_up = up_back
            stay = up / never if never > 0 else 1.0
            stay_fixed = up_fixed / never if never > 0 else 1.0
            stay_how = (f"from each placing, {escape[2]}; leaving the Banner's area means leaving the field, so the "
                        f"area's stay is inside this (A67-509; GEMR41's area x field product read "
                        f"{timed / never if never > 0 else 1.0:.2f} x the field's own)")
            timed = never
        else:
            up = timed
        pole_up, spread_how = up, ""
        if STANDARD_SPREAD and up > 0:  # (U707)
            scattered, spread_how = vaal_spread(sources, seconds, cycle, area, area_how, stats)
            up = min(up, scattered)
        dot = spec["dot"] * vaal_growth(lvl)
        # (GEMR38, from MECHR21: Coagulation's Bleeding Magnitude on Blood Ground damage, which PoB leaves out)
        from builder.search import r10_gemr1 as _g38, r10_models10 as _m38
        coag = _g38.coagulation_for(build, _m38.build_lines(build))
        dot *= coag[0]
        added = up * dot
        try:  # (GEMR19, B33: read by assumptions' Blood Pool block, a round behind)
            build.vaal_blood_ground = (dot, up)
        except Exception:
            pass
        # (GEMR37, AUDIT101 A67-400, an OVERCOUNT after the mech-r1 merge: RESEARCH120 B33, only the strongest Blood Ground
        # applies) a Blood Stance Blade Plunge's ground (mech-r1's build.plunge_blood_ground (DoT, uptime, counted), scored
        # ALONE there, read a round behind) is under the boss too: the Blood Fields add only beyond it
        plunge = getattr(build, "plunge_blood_ground", None)
        beyond = ""
        from builder.search import models as _m, r10_gemr1
        if plunge and _m.number(plunge[0]) > 0 and _m.number(plunge[1]) > 0 and added > 0:
            pair = (_m.number(plunge[0]), _m.number(plunge[1]))
            alone = added
            added = r10_gemr1.blood_ground_dps([(dot, up), pair]) - r10_gemr1.blood_ground_dps([pair])
            beyond = (f" Blade Plunge's Blood Ground ({pair[0]:,.1f} a second, up {pair[1]:.0%}) is under the boss "
                      f"too and only the strongest Blood Ground applies (RESEARCH120 B33, MEDIUM): {added:,.1f} beyond "
                      f"it (alone {alone:,.1f}).")
        scale = added / (up * dot) if up * dot > 0 else 0.0  # (beyond the plunge, the rows below at the same share)
        if half is not None:
            half_at = half_mods(half, 0.0, share=up * scale)
        pole = dot * scale
        basis = (f"{where}. Its Blood Fields (2 m, limit {spec['limit']}) form in the placed Banner's area, not under "
                 f"enemies (RESEARCH131 Q5, MEDIUM; the spot UNVERIFIED): the Banner planted at the boss, the fields at "
                 f"it (LOW). Each lasts {sec_how}: 2 at placing, then one every {cycle:.1f} s ({every:g} s over "
                 f"recovery x{recovery:.2f}), so a field stands under the boss {timed:.0%} of the fight (the Banners' "
                 f"windows{'' if escape is not None else ', the boss in their area'}), x{stay:.2f} for the boss "
                 f"staying inside the field ({stay_how}) = "
                 f"{f'{pole_up:.0%}{spread_how}: ' if spread_how else ''}{up:.0%} x {dot:,.0f} Physical a second (10.1 on the level-1 card x"
                 f"{vaal_growth(lvl):.1f}, the Blood Field's own 1.0 row to level {lvl}, LOW; one field at a time, as "
                 f"ground effects); the build's other modifiers to it not read (an UNDERCOUNT). Rows"
                 f"{f', every field at the pole: as he moves {pole_up * pole:,.1f};' if spread_how else ':'} the boss in a "
                 f"field whenever the Banner stands (the old reading, an OVERCOUNT by RESEARCH131) "
                 f"{upper * dot * scale:,.1f}; the boss's fixed-move reading x{stay_fixed:.2f} "
                 f"{timed * stay_fixed * dot * scale:,.1f};{back_row.format(back_up * dot * scale)} the boss never "
                 f"leaving the field {timed * dot * scale:,.1f}; "
                 f"level 1 "
                 f"{up * spec['dot'] * coag[0] * scale:,.1f}; the boss outside them 0."
                 f"{'' if spread_how else vaal_spot_rows(stats, added, build, main_name)} Not counted: its 30% Recoup (Allies only: 'You do "
                 f"not count as your own Ally', KeywordPopups). Corrupted Blood is poe2db-only (not on GGG's card);"
                 + (f" {coag[1]}." if coag[1] else "")
                 + (" Coagulation's 20% more Area of Effect of Ground Surfaces you create reaches the Blood Fields "
                    "(RESEARCH130 Q5, MEDIUM-HIGH: Blood Field has CreatesGroundEffect, the type Persistent Ground's "
                    "'Ground Surfaces' supports take): the field's radius x sqrt(1.2) in the boss's stay above."
                    if coag[1] else "")
                 + f"{beyond} {tail}")
        play = (f"Plant the Banner at the boss so its Blood Fields form {'around' if spread_how else 'under'} it: without it 0, with it "
                f"{added:,.0f} DPS{ASTERISK}")
    if half is not None:
        nothing = "" if added > 0 else ". Nothing in the build sets it off: 0"
        basis += (f". {half.name} is the main skill: its own damage counts at this rate, so the number here is the same thing measured "
                  f"another way and isn't added{nothing}")
    notes.append({"label": label, "value": f"{added:,.0f} DPS", "confidence": "LOW", "basis": basis + ASTERISK,
                  **({"play": play} if play else {})})
    return ally_mods + half_at, notes, 0.0 if half is not None else added


def default_allocation() -> dict:
    """The allocation a fresh Knight starts from (choose() improves it): the damage branch (Glory, the Chariot, Lead
    the Crusade 1) and Honourbound to Oathsworn: 8 points."""
    return {"nodes": ["Glory Generation", "Glorious Entrance", "Glory Generation (second)", "Lead the Crusade",
                      "Armour and Evasion", "Honourbound", "Armour and Evasion (second)", "Oathsworn"],
            "standard": STANDARDS[0], "crusade": 1}


def points(alloc: dict) -> int:
    return len(alloc.get("nodes") or [])


def legal(alloc: dict) -> bool:
    """Every node reachable from the start through allocated nodes, within the points."""
    have = set(alloc.get("nodes") or [])
    if points(alloc) > POINTS or len(have) != points(alloc) or not have <= set(NODES):
        return False
    reached, grew = set(), True
    while grew:
        grew = False
        for name in have - reached:
            parents = NODES[name][0]
            if not parents or any(p in reached for p in parents):
                reached.add(name)
                grew = True
    return reached == have


def lines_of(alloc: dict) -> list[tuple[str, str, bool]]:
    """(node, line, parsed by PoB) for every allocated line."""
    have = alloc.get("nodes") or []
    out = [(name, text, parsed) for name in NODES if name in have for text, parsed in NODES[name][1]]
    if "Bannerlord" in have:
        out.append(("Bannerlord", f"Grants Skill: {alloc.get('standard') or STANDARDS[0]}", False))
    if "Lead the Crusade" in have:
        out += [("Lead the Crusade", text, parsed) for text, parsed in CRUSADE[alloc.get("crusade") or 1]]
    return out


# (R10 NEWD5; the manager 10 Dec 23:42, TREAD1) PoB's tree 1_0 (GGG's 1.0.0 preview export 73854d1): the Knight's nodes are
# PoB's own; NODES' names by node id (the export's links: 60949 the Glory Generation next to the start, 62406 the one
# after Glorious Entrance; 55891 / 60122 the Armour and Evasion before / after Honourbound). The picks are their own
# allocated nodes (real PoB POE2T15094: Bannerlord of the Maraketh 20710, Crusade of Justice 48839).
REAL_NODES = {3731: "Banner Duration", 36189: "Bannerlord", 60949: "Glory Generation", 7040: "Glorious Entrance",
              62406: "Glory Generation (second)", 30474: "Banner Area", 52121: "Lead the Crusade",
              55891: "Armour and Evasion", 39210: "Honourbound", 60122: "Armour and Evasion (second)", 14460: "Oathsworn",
              15395: "Companion Damage", 52006: "Esteemed Mentor", 19198: "Block", 60095: "Righteous Bastion"}
REAL_STANDARDS = {20710: "Maraketh Standard", 21650: "Karui Standard", 44073: "Vaal Standard", 55212: "Ezomyte Standard",
                  4106: "Kalguuran Standard"}
REAL_CRUSADE = {48839: 1, 996: 2}


def real_allocation(passives: list[dict]) -> dict:
    """(R10 NEWD5) The allocation dict (default_allocation's keys) of the Knight nodes PoB holds on tree 1_0; a choice
    with no pick taken: None (no Standard, no Crusade option)."""
    from builder.preview.master_at_arms import _ids

    ids = _ids(passives)
    return {"nodes": [name for node, name in REAL_NODES.items() if node in ids],
            "standard": next((name for node, name in REAL_STANDARDS.items() if node in ids), None),
            "crusade": next((option for node, option in REAL_CRUSADE.items() if node in ids), None), "real": True}


def is_knight(build: Any) -> bool:
    """A Knight: the virtual one (tree 0_5), or (R10 NEWD5) PoB's own on tree 1_0."""
    from builder.preview.master_at_arms import real_passives

    if getattr(build, "virtual_ascendancy", None) == ASCENDANCY:
        return True
    return real_passives(build, ASCENDANCY) is not None


def allocation(build: Any) -> dict:
    """The build's Knight allocation: (R10 NEWD5) on tree 1_0 the nodes PoB holds (read each call, never stored as
    knight_alloc), else the virtual one."""
    from builder.preview.master_at_arms import real_passives

    if getattr(build, "virtual_ascendancy", None) != ASCENDANCY:
        passives = real_passives(build, ASCENDANCY)
        if passives is not None:
            return real_allocation(passives)
    alloc = getattr(build, "knight_alloc", None)
    if not alloc:
        alloc = build.knight_alloc = default_allocation()
    return alloc


# The model ------------------------------------------------------------------------------------------------------

def _tags(build: Any, name: str) -> set[str]:
    from builder.search.context import is_strike, skill_types_of  # (lazy: context imports search modules)

    gem = (getattr(getattr(build, "ctx", None), "gems", None) or {}).get(name) or {}
    tags = gem.get("tags") or []
    out = {t.lower() for t in (tags if isinstance(tags, list) else tags.keys())}
    # (FIXUP2 row 1) a Strike a form, an item or a weapon grants isn't in ctx.gems: its Strike type counts (is_strike);
    # (FIXUP2) and a Slam's, the same way (its Slam type, skill_types_of: gems then every gem)
    ctx = getattr(build, "ctx", None)
    if "strike" not in out and ctx is not None and is_strike(ctx, name):
        out.add("strike")
    if "slam" not in out and ctx is not None and "Slam" in skill_types_of(ctx, name):
        out.add("slam")
    return out


def chariot_rate(hits: float, glory_flat: float, glory_inc: float, use_time: float,
                 power: float, side: float = 0.0, uses: float | None = None) -> tuple[float, float]:
    """(Chariot uses a second, Glory a second): 100% of the boss's Monster Power a hit, 50% less from a Unique, scaled
    by 'increased Glory generation'; plus the build's flat Glory lines (a second, for each Glory skill); 100 Glory a
    use. Its time is taken from the fight: uses = glory / (100 + glory x use_time).
    (MECHR64, an OVERCOUNT above 2 hits a second) KeywordPopups Glory: "each Skill can only generate Glory once every 0.5
    seconds per monster", which every other Glory reader keeps (models.merged_gains): the main's `hits` a second in its
    `uses` a second (default: one a hit), and `side`, the build's other Attacks' hits a second (an UNDERCOUNT before)."""
    from builder.search import models

    gains = models.merged_gains(max(0.0, hits), max(0.0, hits if uses is None else uses), side)
    glory = gains * CHARIOT_POWER_SHARE * power * max(0.0, 1 + glory_inc / 100) + max(0.0, glory_flat)
    if glory <= 0:
        return 0.0, 0.0
    return glory / (CHARIOT_GLORY + glory * max(0.0, use_time)), glory


def chariot_hit(build: Any) -> tuple[float, str]:
    """(AUDIT69 A67-61) (one charge's hit, how): master_at_arms.granted_weapon_hit at 558% (Weapon 1's own damage, the
    build's global modifiers, none of the main skill's supports)."""
    from builder.preview.master_at_arms import granted_weapon_hit

    hit, how = granted_weapon_hit(build, "LiberatorsChariot", "Liberator's Chariot", chariot_pct(knight_level(build)),
                                  ["Melee", "Physical"])
    return hit, (f"{hit:,.0f} a charge: {how}" if hit > 0 else how)


def build_texts(build: Any, alloc: dict) -> list[str]:
    """Every line of the build (sourceLines: its Glory and Valour lines), or the allocation's unparsed lines without a
    bridge."""
    texts = [text for _n, text, parsed in lines_of(alloc) if not parsed]
    try:
        texts = [entry["text"] for entry in build.call("sourceLines")["lines"]]
    except Exception:
        pass
    return texts


def chariot_spend(build: Any, main_name: str | None, stats: dict, texts: list[str] | None = None) -> dict:
    """(AUDIT69 A67-74: ONE reading of the Chariot's charges, called by knight_model and by glory_consumed, so the Valour
    defence reads this pass's Glory spend, not the last pass's) {uses: charges a second, per_s: Glory a second, use_time,
    hits: Attack hits a second, glory: the build's Glory lines}; all 0 without Glorious Entrance or a main skill."""
    from builder.search import models

    out = {"uses": 0.0, "per_s": 0.0, "use_time": 0.0, "hits": 0.0, "glory": None}
    if not main_name or not is_knight(build) or "Glorious Entrance" not in (allocation(build).get("nodes") or []):
        return out
    if main_name == CHARIOT_NAME:
        # (R10 GEMR18, AUDIT100 A67-389) the Chariot IS the main skill: its uses are the main's, rated from the build's
        # Glory by Assumptions.glory_main (models.GLORY_MAIN_ONLY), and its hits are the main's DPS. A side Chariot from
        # the same main's hits would count it twice: none here (one Chariot, main OR side, never both). Valour from the
        # Glory a Chariot main consumes isn't read here (an UNDERCOUNT of Honourbound's Valour, said in the row).
        return {**out, "main": True}
    texts = build_texts(build, allocation(build)) if texts is None else texts
    glory = models.glory_lines(texts)
    chance = min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100
    uses = models.number(models.at_main_share(stats).get("Speed"))
    hits = uses * chance if "attack" in _tags(build, main_name) else 0.0
    use_time = CHARIOT_TIME  # (RECHECK2: the 1.0 data's fixed 500 ms; was one attack time + CHARIOT_ADDED_TIME)
    side = chariot_side_hits(build, main_name)
    charges, per_s = chariot_rate(hits, glory["flat"], glory["inc"], use_time, models.UNIQUE_MONSTER_POWER,
                                  sum(h for _n, h in side), uses)
    return {"uses": charges, "per_s": per_s, "use_time": use_time, "hits": hits, "glory": glory, "side": side}


def chariot_side_hits(build: Any, main_name: str) -> list[tuple[str, float]]:
    """(MECHR64) [(what, hits a second)] of the build's other Attacks on the boss ("Build Glory by Attacking enemies"): the
    rows every other Glory skill reads (conditions.glory_rows, a round behind), without the Chariot itself (no Glory for a
    skill while it is active); none for a stand-in build."""
    from types import SimpleNamespace

    from builder.search import conditions

    return [(r["name"], float(r["hits"])) for r in conditions.glory_rows(build, SimpleNamespace(name=main_name))
            if r.get("attack") and r["name"] != CHARIOT_NAME]


def glory_consumed(build: Any, main_name: str | None = None, stats: dict | None = None) -> float:
    """(AUDIT69 A67-68 (a), A67-74) Glory a second the build's Knight consumes (the Chariot's), read NOW from the build
    (chariot_spend; `stats` read from the bridge when not given): the one number both the Waves / Oathsworn rows and
    valour.py's defence (assumptions' Valour block) feed to valour.honourbound_cycle. Other Glory skills' spending isn't
    added (an UNDERCOUNT of Valour, said in the row)."""
    if not is_knight(build):
        return 0.0
    if main_name is None:
        try:
            main_name = (build.call("summary") or {}).get("mainSkill")
        except Exception:
            return 0.0
    if stats is None:
        try:
            stats = build.call("stats", fields=["Speed", "HitChance"]) or {}
        except Exception:
            return 0.0
    return chariot_spend(build, main_name, stats)["uses"] * CHARIOT_GLORY


def knight_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) of the build's Knight allocation (none for any other build)."""
    from builder.preview.master_at_arms import points_text
    from builder.search import conditions, models, valour

    try:  # (GEMR19, RESEARCH120 B33: the Vaal Blood Fields' (DoT, uptime) for Blood Pool's strongest-ground reading)
        build.vaal_blood_ground = None
    except Exception:  # (a frozen test double)
        pass
    if main is None or not is_knight(build):
        return [], [], 0.0
    lvl = knight_level(build)
    alloc = allocation(build)
    real = bool(alloc.get("real"))
    have = set(alloc.get("nodes") or [])
    mods: list[dict] = []
    notes: list[dict] = []
    added = 0.0
    from builder.preview.master_at_arms import virtual_line_mods

    for _node, text, parsed in ([] if real else lines_of(alloc)):  # (R10 NEWD5: on tree 1_0 PoB applies its own lines)
        # (MECHR35) as tree 1_0 treats the node line: a pob_wrong stand-in, PoB's parse, or the ledger's gap rewrite
        # (the Glory lines' entry is model-only: nothing here, sourceLines' text models read them). Lead the Crusade's
        # "single Rare or Unique" lines and the Chariot's grant are modelled below on this path, so not sent twice.
        if text in (SINGLE_MORE, SINGLE_LESS_TAKEN) or text in MODELLED_GRANTS:
            continue
        mods.extend(virtual_line_mods(text, parsed, tag="Knight"))
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    own =models.number(stats.get("LedgerBaseMultiplier")) * 100
    uses = models.number(models.at_main_share(stats).get("Speed"))
    tags = _tags(build, main.name)
    attack = "attack" in tags
    try:
        presence = conditions.boss_in_presence(build, None)
    except Exception as error:  # (said in the row, not silent)
        presence = {"_boss_in_presence": True, "_boss_presence_how": f"not read ({type(error).__name__}): taken inside"}
    inside = bool(presence.get("_boss_in_presence"))
    where = presence.get("_boss_presence_how", "")
    texts = build_texts(build, alloc)  # (every Glory line of the build)
    spend = chariot_spend(build, main.name, stats, texts)
    notes.append({"label": f"{ASCENDANCY}{ASTERISK}", "value": "allocated", "confidence": CONFIDENCE,
                  "basis": (f"{ASCENDANCY} (1.0 preview, GGG's screenshots): {', '.join(n for n in NODES if n in have)}"
                            + (f"; Bannerlord: {alloc.get('standard')}" if "Bannerlord" in have else "")
                            + (f"; Lead the Crusade: option {alloc.get('crusade') or 1}" if "Lead the Crusade" in have else "")
                            + f"; {points_text(build, alloc, points(alloc), POINTS)}. "
                            + ("On PoB's 1.0 tree (GGG's 1.0.0 preview export 73854d1): the nodes are PoB's own, read "
                               "from the build's allocation; PoB applies the lines it parses"
                               + ("; Bannerlord taken with no Standard picked: none" if "Bannerlord" in have and
                                  not alloc.get("standard") else "") if real else
                               "A Duelist is scored as a Mercenary (the same start, 1.0.0 line 827) with these nodes "
                               "applied by the tool")
                            + f"; RE-CHECK at the 11 Dec data{ASTERISK}")})
    # Lead the Crusade
    if "Lead the Crusade" in have and real:
        # (R10 NEWD5) on tree 1_0 the picked option is PoB's own node: TREAD1's ledger tree10a-single-rare-unique-presence
        # (-taken) rewrites its "single Rare or Unique" line into PoB's "a Rare or Unique Enemy in your Presence", which
        # PoB gates by the boss's distance itself: not added here as well (it would count twice)
        option = alloc.get("crusade")
        notes.append({"label": f"Lead the Crusade{ASTERISK}", "value": f"option {option}" if option else 0,
                      "confidence": "MEDIUM-HIGH",
                      "basis": ((f"Crusade of {'Justice' if option == 1 else 'Faith'} taken: PoB applies its lines (the "
                                 f"'single Rare or Unique' half through TREAD1's 1.0 ledger entry), gated by the boss "
                                 f"in your Presence ({where})") if option else
                                "no Crusade option picked: only its 3 Glory every 2 s") + ASTERISK})
    elif "Lead the Crusade" in have:
        option = alloc.get("crusade") or 1
        if option == 1:
            if inside:
                mods.append(models.raw_mod("Damage", "MORE", CRUSADE_MORE, tag="Knight"))
            notes.append({"label": f"Lead the Crusade: 15% more Damage{ASTERISK}",
                          "value": "x1.15" if inside else 0, "confidence": "MEDIUM-HIGH",
                          "basis": (f"'{SINGLE_MORE}': the boss is the single Unique (the presets' adds are Normal "
                                    f"monsters, bosses.Kills: no Rare beside it); {where}. Its 3 Glory every 2 s goes to "
                                    f"the build's Glory skills (the Glory model reads it){ASTERISK}")})
        else:
            if inside:
                mods.append(models.raw_mod("DamageTaken", "MORE", -CRUSADE_MORE, tag="Knight"))
            notes.append({"label": f"Lead the Crusade: 15% more Damage while Surrounded{ASTERISK}",
                          "value": "PoB's Surrounded condition", "confidence": "MEDIUM",
                          "basis": (f"PoB applies the line under its Surrounded condition (a lone boss doesn't Surround "
                                    f"you; a line that makes you count as Surrounded turns it on); its "
                                    f"15% less Damage taken with the single Unique in your Presence: "
                                    f"{'applied' if inside else 'not'} ({where}){ASTERISK}")})
    # Liberator's Chariot
    chariot_uses = 0.0
    if "Glorious Entrance" in have and spend.get("main"):  # (R10 GEMR18, A67-389: the Chariot is the main skill)
        notes.append({"label": f"Liberator's Chariot (side){ASTERISK}", "value": 0, "confidence": "HIGH",
                      "basis": ("the Chariot is the main skill: its uses come from the build's Glory (the main skill's "
                                "Glory row) and its hits are the main DPS, so no side Chariot is added from the same "
                                "hits (one Chariot, never twice). Not read: Honourbound's Valour from the Glory a Chariot "
                                f"main consumes (an UNDERCOUNT){ASTERISK}")})
    elif "Glorious Entrance" in have:
        label = f"Liberator's Chariot{ASTERISK}"
        hits, use_time, glory = spend["hits"], spend["use_time"], spend["glory"]
        chariot_uses, per_s = spend["uses"], spend["per_s"]
        if chariot_uses > 0:
            mods.append({**models.raw_mod("DPS", "MORE", -100 * chariot_uses * use_time, main.name),
                         models.PLAYER_TIME_KEY: "Liberator's Chariot's charges"})
        charge_hit, charge_how = chariot_hit(build)
        dps = chariot_uses * charge_hit
        # (R10 NEWD4) the crash Explosion: one a charge (the charge ends at the boss), the weapon's own hit at 240% L1
        from builder.preview.master_at_arms import granted_weapon_hit

        boom_pct = knight_pct("Explosion", lvl)
        boom, _ = granted_weapon_hit(build, "LiberatorsChariotExplosion", "Liberator's Chariot", boom_pct,
                                     ["Melee", "Area", "Physical"]) if chariot_uses > 0 else (0.0, "")
        boom_dps = chariot_uses * boom
        dps += boom_dps
        upper = chariot_uses * hit * chariot_pct(lvl) / own if attack and own > 0 else 0.0
        inc_said = f" x {1 + glory['inc'] / 100:.2f} (increased Glory generation)" if glory["inc"] else ""
        added += dps
        notes.append({"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"100 Glory a charge: {per_s:.2f} Glory a second ({hits:.2f} Attack hits a second on the "
                                f"boss"
                                + ("; the build's other Attacks: " + ", ".join(f"{n} {h:.2f}" for n, h in spend["side"])
                                   if spend.get("side") else "")
                                + f"; at most one gain every {models.GLORY_GAIN_EVERY:g} s (KeywordPopups Glory); each "
                                f"x 100% of its {models.UNIQUE_MONSTER_POWER:g} Power x 50% less from a Unique"
                                f"{inc_said}"
                                f" + {glory['flat']:.2f} a second from the build's Glory lines), {chariot_uses:.3f} "
                                f"charges a second, each one hit: {charge_how}; and "
                                f"{use_time:.2f} s of the fight (MountedChargePlayer's fixed 500 ms attack time and "
                                f"500 ms minimum channel, the 1.0 data). The crash Explosion, one a charge at {boom_pct:g}% (level "
                                f"{lvl} (the granted level: PoB's rule, UNVERIFIED for 1.0) in the 1.0 files, MountedChargeExplosionPlayer; 240% at level 1): "
                                f"{boom:,.0f} a hit, {boom_dps:,.0f} DPS of the total (rows "
                                f"{growth_rows(boom_dps, 'Explosion', lvl)}). "
                                f"Its Banner: the row below. Not counted: the charge's own 400% more Stun buildup. Upper row: "
                                f"{main.name}'s hit scaled by {chariot_pct(lvl):g}% / its {own:.0f}% (its supports carried "
                                f"over, A67-61): {upper:,.0f} DPS{ASTERISK}"),
                      "play": f"Charge the boss with Liberator's Chariot each time Glory is full{ASTERISK}"})
        from builder.search import missing10  # (U63: its own Banner's Stun, Stun Threshold and Movement Speed)

        flag_mods, flag_notes = missing10.chariot_banner(next(
            (s for s in standard_sources(build, main.name, have, spend)[0] if s["name"] == CHARIOT_NAME), None))
        mods, notes = mods + flag_mods, notes + flag_notes
    # Honourbound, Oathsworn (valour.honourbound_cycle: the one reading, A67-68 (a))
    consumed = chariot_uses * CHARIOT_GLORY  # (= glory_consumed(build, main.name, stats): one reading, A67-74)
    if "Honourbound" in have:
        from builder.search import follow_ups

        side, side_how = follow_ups.side_strikes(build)  # (MECHR65: a side Strike spends Valour and makes a Wave too)
        strikes = (uses if "strike" in tags else 0.0) + side
        gain, most, fill, held = valour.honourbound_cycle(texts, strikes, consumed, inside)
        waves = strikes if math.isfinite(held) else 0.0
        cycle = fill + held
        how = ("no Valour source (the boss outside your Presence, no Glory consumed): never" if gain <= 0 else
               f"{gain:.2f} Valour a second fills {most:g} in {fill:.1f} s; " + (
                   f"then {most / VALOUR_PER_STRIKE:g} Strikes at {strikes:.2f}/s "
                   f"{f'({side_how} beside the main skill) ' if side else ''}spend it in {held:.1f} s"
                   if math.isfinite(held) else "no Strike spends it: Honourbound the rest of the fight"))
        # (R10 NEWD4: the damage from GGG's tree export, 80% at L1, was a GAP) a Wave a Strike while Honourbound, at
        # most one every 0.25 s (its cooldown), the weapon's own hit (the Chariot's route)
        from builder.preview.master_at_arms import granted_weapon_hit

        share = held / cycle if math.isfinite(cycle) and cycle > 0 else 0.0
        wave_rate = min(waves, 1 / WAVE_COOLDOWN) * share
        wave_pct = knight_pct("Wave of Justice", lvl)
        wave, wave_how = granted_weapon_hit(build, "WaveOfJustice", "Honourbound Blade", wave_pct,
                                            ["Melee", "Area", "Physical"]) if wave_rate > 0 else (0.0, "")
        wave_dps = wave_rate * wave
        added += wave_dps
        notes.append({"label": f"Honourbound's Waves of Justice{ASTERISK}", "value": f"{wave_dps:,.0f} DPS",
                      "confidence": "LOW",
                      "basis": (f"{how}; Glory consumed: the Chariot's only (other Glory skills' not added: an "
                                f"UNDERCOUNT of Valour) (maximum Valour {most:g}: poe2db's Valour keyword, "
                                f"provisional; the player's own maximum UNVERIFIED); Waves of Justice "
                                f"{wave_rate:.2f} a second on average (one every 0.25 s at most), each {wave:,.0f} at "
                                f"{wave_pct:g}% ({wave_how or 'none'}): level {lvl} (the granted level: PoB's rule, UNVERIFIED for 1.0) in the 1.0 files "
                                f"(HonourboundBladeShockwavePlayer; 80% at level 1, as GGG's card); rows "
                                f"{growth_rows(wave_dps, 'Wave of Justice', lvl)}; the 5 m wave taken to reach the boss; "
                                f"{where}{ASTERISK}"),
                      "play": f"Once Honourbound, keep Striking: each Strike spends 5 Valour on a Wave of "
                              f"Justice{ASTERISK}"})
        if "Oathsworn" in have:
            # (RESEARCH104 R104-8, MEDIUM / LOW-MEDIUM) The Hammer of Faith's words, so its pool and weights
            # (conditions.SHRINE_WEIGHTS, R26-39 / R37-10); one roll a becoming Honourbound, 20 s
            from builder.search import conditions as shrine_conditions

            if not math.isfinite(fill):
                roll, said = 0.0, "never Honourbound: 0"
            elif not math.isfinite(held):
                roll, said = 0.0, "Honourbound once, early, the rest of the fight: one buff, ~0 of a long fight"
            else:
                roll = min(1.0, SHRINE_SECONDS / cycle)
                said = f"a 20 s buff every {cycle:.1f} s cycle: {roll:.0%} of the fight holds one"
            weights = shrine_conditions.SHRINE_WEIGHTS
            pick = {k: v / sum(weights.values()) for k, v in weights.items()}
            accel, diamond = roll * pick.get("Acceleration", 0.0), roll * pick.get("Diamond", 0.0)
            if accel > 0:
                mods += [models.raw_mod(n, "INC", round(accel * shrine_conditions.SHRINE_SKILL_SPEED, 2), tag="Knight")
                         for n in ("Speed", "WarcrySpeed", "TotemPlacementSpeed")]
            crit = min(100.0, max(0.0, models.number(stats.get("CritChance")))) / 100
            multi = models.number(stats.get("CritMultiplier"))
            multi = multi / 100 if multi > 10 else multi
            factor = (multi / (1 + crit * (multi - 1)) - 1) if multi > 1 else 0.0
            if diamond > 0 and factor > 0:
                mods.append(models.raw_mod("DPS", "MORE", round(100 * diamond * factor, 3), main.name, tag="Knight"))
            notes.append({"label": f"Oathsworn's Shrine buff{ASTERISK}", "value": f"{roll:.0%} uptime",
                          "confidence": "LOW-MEDIUM",
                          "basis": (f"a random non-damaging Shrine buff when you become Honourbound: {said}. The pool and "
                                    f"weights read as The Hammer of Faith's (the same words, R104-8): Acceleration "
                                    f"{accel:.1%} of the fight ({shrine_conditions.SHRINE_SKILL_SPEED:g}% increased Skill "
                                    f"Speed), Diamond {diamond:.1%} (always Critical Hits: the main's hits x"
                                    f"{1 + factor:.2f} then, from {crit:.0%} at x{multi:.2f}); the rest are defence / loot "
                                    f"(rows only); RE-CHECK at 1.0{ASTERISK}")})
    # Bannerlord's Standard, Esteemed Mentor, Righteous Bastion: rows (GAPs)
    half = standard_half(build, main)  # (U409: what a Standard makes, as the main skill)
    from builder.search import follow_ups

    beside_mods, beside_names = follow_ups.beside(build, STANDARD_HALVES)
    mods += beside_mods
    notes += follow_ups.beside_note(beside_names, ASTERISK)
    if half or "Bannerlord" in have and (alloc.get("standard") or not real):  # (R10 NEWD5: 1_0 needs the pick taken)
        standard = half or alloc.get("standard") or STANDARDS[0]
        std_mods, std_notes, std_added = standard_model(build, main.name, standard, have, spend, stats, main if half else None)
        mods += std_mods
        notes += std_notes
        added += std_added
    if "Esteemed Mentor" in have:
        notes.append({"label": f"Summon Squire{ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": ("a Reviving Companion with the gear and melee skills you give it (90 to all Attributes, "
                                "80% less Damage taken, 20% more Damage per different skill used in 8 s). The passive only "
                                "grants him: what he does is counted in his own skill group, with his own rows (his "
                                "skills at his own pace, how long he lives, his Rage and Souls, builder/search/squire.py), "
                                f"so this row adds nothing; 0 if the build has no Squire group{ASTERISK}")})
    if "Righteous Bastion" in have:
        notes.append({"label": f"Righteous Bastion{ASTERISK}", "value": "see its Guard row", "confidence": "MEDIUM",
                      "basis": (f"Guard for 4 s equal to 25% of Damage Blocked: the row 'Guard from Righteous Bastion', at the "
                                f"hits this build Blocks{ASTERISK}")})
    return mods, notes, added


# The choice round (Tree.ascendancy_round) ------------------------------------------------------------------------

def options(alloc: dict) -> list[dict]:
    """Every legal allocation one change away: a node added, removed, or swapped for another (one removed and one
    added: at 8 points that's the only way to move); the Standard; Lead the Crusade's option."""
    have = list(alloc.get("nodes") or [])
    out = []
    for name in NODES:
        if name in have:
            fewer = [n for n in have if n != name]
            out.append({**alloc, "nodes": fewer})
            out += [{**alloc, "nodes": fewer + [other]} for other in NODES if other not in have]
        else:
            out.append({**alloc, "nodes": have + [name]})
    if "Bannerlord" in have:
        out += [{**alloc, "standard": s} for s in STANDARDS if s != alloc.get("standard")]
    if "Lead the Crusade" in have:
        out.append({**alloc, "crusade": 2 if (alloc.get("crusade") or 1) == 1 else 1})
    seen, kept = set(), []
    for o in out:
        key = (frozenset(o["nodes"]), o.get("standard"), o.get("crusade"))
        if legal(o) and key != (frozenset(have), alloc.get("standard"), alloc.get("crusade")) and key not in seen:
            seen.add(key)
            kept.append(o)
    return kept


def choose(tree: Any, passes: int = 3) -> bool:
    """master_at_arms.choose's rule for the Knight: each option scored on the build through resolve, steepest ascent
    from the current allocation, up to `passes` times; once per main skill; ties keep the current one."""
    build = tree.build
    if getattr(build, "virtual_ascendancy", None) != ASCENDANCY:  # (R10 NEWD5: on tree 1_0 the search's own round)
        return False
    main = (build.call("summary") or {}).get("mainSkill")
    if getattr(build, "knight_chosen_for", None) == main:
        return False
    from builder.search.tree import EPSILON

    start = deepcopy(allocation(build))

    def score(alloc: dict) -> float:
        build.knight_alloc = deepcopy(alloc)
        if tree.resolve is not None:
            tree.resolve()
        build.refresh()
        return build.score

    best, best_score = start, score(start)
    for _ in range(passes):
        scored = [(score(option), option) for option in options(best)]
        top = max(scored, key=lambda pair: pair[0], default=None)
        if top is None or top[0] <= best_score + EPSILON:
            break
        best_score, best = top
    score(best)
    build.knight_chosen_for = main
    return best != start
