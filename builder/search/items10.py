"""R10 ITEMS1: 1.0 item-rule changes applied to the rare affix pools (builder/search/rares.AffixPools.mods).

Caster weapons' +Spell gem level modifiers (1.0.0 lines 1381-1386): "A number of changes have been made to reduce the
amount to which gem level modifiers outcompete all other sources of damage for spellcaster builds":
- Staff: up to +4 to all Spell Gems (was +6), up to +5 to specific Spell Gem tags (was +7);
- Wand: up to +3 to all Spell Gems (was +4), up to +4 to specific tags (was +5);
- Focus: +1 to all Spell Gems (was up to +2);
- and all of these "are now prefixes instead of suffixes".
The notes give only the new tops. Model (LOW where it goes past the text): every tier whose lowest roll is above the new
top is dropped, a range reaching above it is clamped to it, the remaining tiers keep their mod levels and spawn weights
(the 11 Dec game-file export replaces this with the real rows: CASTER_LEVEL_CAPS is the one table to drop then). The
type moves to Prefix (HIGH: the notes' words), so these lines now compete with the damage prefixes for a caster
weapon's three prefix slots.

NOT here: line 1387 (the increased-damage prefixes on Staves / Wands / Foci "changed to grant more damage ... values
have not been finalised, though they will generally be lower"): no value exists in any source (checked: the 1.0 notes;
a web search 8 Dec for the new prefix values found none; poe2db carries 0.5's rows): WAITS-1.0-DATA, the 0.5 rows kept
(labelled in the ITEMS1 report). Line 1388 (new suffixes, "not been finalised"): WAITS-1.0-DATA.
0.5 (POE2_RULES=0.5): the pools are as PoB's data has them.
"""
from __future__ import annotations

import functools
import json
import os
import re
from pathlib import Path

from builder import rules10

# (item class weight key, "all" or "specific") -> the new highest +level (1.0.0 lines 1382-1386)
CASTER_LEVEL_CAPS = {("staff", "all"): 4, ("staff", "specific"): 5, ("wand", "all"): 3, ("wand", "specific"): 4,
                     ("focus", "all"): 1}
_GROUP = re.compile(r"^GlobalIncrease(Chaos|Cold|Fire|Lightning|Physical)?SpellSkillGemLevel(Weapon)?$")
_LEVEL = re.compile(r"^\+(?:(\d+)|\((\d+)-(\d+)\)) to Level of all (?:(?:Chaos|Cold|Fire|Lightning|Physical) )?Spell Skills$")


def _caster_class(mod: dict) -> str | None:
    weights = dict(zip(mod.get("weightKey") or [], mod.get("weightVal") or []))
    found = [k for k in ("staff", "wand", "focus") if weights.get(k, 0) > 0]
    return found[0] if len(found) == 1 else None


def _only(mod: dict, keep: str | None, drop: str | None) -> dict:
    """The row with spawn weight kept only for `keep` (every other positive key 0), or with `drop`'s weight 0."""
    keys = list(mod.get("weightKey") or [])
    vals = [(v if (k == keep if keep else k != drop) else 0) for k, v in zip(keys, mod.get("weightVal") or [])]
    return {**mod, "weightVal": vals}


def caster_level_10(mod: dict) -> list[dict]:
    """A caster weapon's +Spell level mod as 1.0 has it: [the 1.0 copy for the caster class (capped, a Prefix), plus the
    row as it was for any other class that shares it (PoB's GlobalSpellGemsLevel1 is a focus AND an amulet row: the
    notes change the focus only)]; a 1.0 tier with no such roll: [] (or only the other classes' copy). Any other mod:
    [mod] (the same dict)."""
    found = _GROUP.match(mod.get("group") or "")
    kind = _caster_class(mod) if found else None
    cap = CASTER_LEVEL_CAPS.get((kind, "specific" if found and found.group(1) else "all")) if kind else None
    lines = [mod[k] for k in sorted((k for k in mod if k.isdigit()), key=int)]
    if cap is None or len(lines) != 1 or not (level := _LEVEL.match(lines[0])):
        return [mod]
    weights = dict(zip(mod.get("weightKey") or [], mod.get("weightVal") or []))
    others = [_only(mod, None, kind)] if any(v > 0 for k, v in weights.items() if k != kind) else []
    low = int(level.group(1) or level.group(2))
    high = int(level.group(1) or level.group(3))
    if low > cap:
        return others
    high = min(high, cap)
    number = f"{low}" if low == high else f"({low}-{high})"
    key = next(k for k in mod if k.isdigit())
    caster = {**_only(mod, kind, None), key: re.sub(r"^\+(?:\d+|\(\d+-\d+\))", "+" + number, lines[0]), "type": "Prefix"}
    if others:
        caster["id"] = mod["id"] + ":" + kind  # (two rows of one id would read as one)
    return [caster] + others


# 1.0.0 line 1435: "The Physical and Elemental Added Damage Explicit Modifiers on Two-hand Weapons have also been
# reduced by roughly 9%." PoB's rows: LocalAdded(Physical|Fire|Cold|Lightning)DamageTwoHand<n> (spawn tags crossbow,
# warstaff, two-hand sword / axe / mace, talisman; Physical: two_hand_weapon). Every number x TWO_HAND_ADDED_10 (the
# notes' "roughly": LOW, as the commit says (AUDIT67 A67-22); the 11 Dec export replaces it), rounded, at least 1. Bows roll the one-hand rows in PoB's data
# (LocalAddedPhysicalDamage: bow, one_hand_weapon), so they stay as they are (UNVERIFIED whether 1.0 cuts a bow's rows:
# the note says "Two-hand Weapons"; its 1.3x line names Quarterstaves, Two-hand Maces and Crossbows). Chaos isn't named.
TWO_HAND_ADDED_10 = 0.91
# (AUDIT67 A67-22) The 1.0 export brings these rows already cut, so the cut would apply twice: _added_10 cuts only a row
# that still reads as 0.5's (TWO_HAND_05: the 0.5 data's top Physical row, a fingerprint read from the same pool), and the
# constant goes with DROP_AT_EXPORT_10 below
TWO_HAND_05 = ("LocalAddedPhysicalDamageTwoHand9", "Adds (37-55) to (63-94) Physical Damage")
_TWO_HAND_CUT = True  # (mods_10 sets it from the pool it reads: False once the data's rows are 1.0's)
# The 1.0 stand-ins to drop (or re-check) when the 1.0 game files land (11 Dec): each was written against 0.5's data.
# Those that SCALE a 0.5 number (applied twice on 1.0 data) come first; the rest set absolute values or match 0.5 text,
# so on 1.0 data they do nothing or name a row that's gone (their tests then say so)
DROP_AT_EXPORT_10 = (
    "items10.TWO_HAND_ADDED_10 (guarded: TWO_HAND_05)",
    "items10.MORE_SPELL_SHARE_10 (an assumption row, until the 1.0 values)", "items10.CASTER_LEVEL_CAPS",
    "items10.BASE_OVERRIDES_10", "items10.UNIQUE_TEXT_10", "items10.BASE_MOVES_10", "alloys.REMOVED_10 / REPLACED_10",
    "builder/data/cultivated_10.json (tools/build_cultivated.py current)",
    # (AUDIT67 A67-29) the affix tables SCALE / retext 0.5 rows: on 1.0 data they'd apply twice (A67-22's problem)
    "items10.AFFIX_SCALE_10 / AFFIX_SCALE_ONLY_10 (scale the 0.5 tiers)", "items10.AFFIX_LOCAL_CRIT_10 (scales the 0.5 tiers)",
    "items10.AFFIX_REMOVED_10 / AFFIX_REPLACED_10 / AFFIX_NEW_TAG_10", "items10.BASE_IMPLICITS_10",
    # (POBA3F) absolute text / flags from the notes; on 1.0 data they repeat the export or name a line it words differently
    "items10.POOL_GROUPS_REMOVED_10", "items10.RUNE_TEXT_10 / RUNE_FLAGS_10 (and bridge setRuneOverrides)",
)
_TWO_HAND_ADDED = re.compile(r"^LocalAdded(Physical|Fire|Cold|Lightning)DamageTwoHand\d+_*$")


def two_hand_added(mod_id: str) -> bool:
    return bool(_TWO_HAND_ADDED.match(mod_id.split("+")[0]))


def scale_added_10(mod_id: str, line: str) -> str:
    """A two-hand added-damage row's line under 1.0 (numbers x TWO_HAND_ADDED_10); any other line, and 0.5, as it is."""
    if not rules10.on() or not _TWO_HAND_CUT or not two_hand_added(mod_id) or not line.startswith("Adds "):
        return line
    return re.sub(r"\d+", lambda m: str(max(1, round(int(m.group(0)) * TWO_HAND_ADDED_10))), line)


def _added_10(mod: dict) -> dict:
    if not two_hand_added(mod.get("id") or ""):
        return mod
    return {k: (scale_added_10(mod["id"], v) if k.isdigit() else v) for k, v in mod.items()}


# (R10 ITEMS1) 1.0's affix changes on items the notes give line by line (1.0.0 lines 1505-1549; in no R10 queue: this
# lane's topic). Read by mods_10, so the rare pool (rares.AffixPools.mods), the Desecration pools and legality all see them.
# AFFIX_SCALE_10: "now have values of A-B at Tier 1 (previously C-D), with lower Tiers being adjusted accordingly": the
# family's top row (highest level among rows spawning on those classes) gets exactly (A-B); every lower row's numbers x
# B / D, rounded, at least 1 (LOW: "adjusted accordingly" doesn't say how; the 11 Dec export replaces it). Rows: their id
# prefix + a trailing tier number, spawning (weight > 0) on the named tags (checked: tests/test_items1_affixes10.py lists
# each family's rows and their tags). 1547's old top: the notes say 51-58, 0.5's data DamageWithBows6 is (51-59).
# line -> (id prefix, spawn tags, (new top lo, new top hi), old top hi)
AFFIX_SCALE_10 = {
    1535: ("SpellDamage", {"amulet"}, (39, 45), 30),
    1536: ("FireDamagePercent", {"ring"}, (35, 40), 30),
    1537: ("ColdDamagePercent", {"ring"}, (35, 40), 30),
    1538: ("LightningDamagePercent", {"ring"}, (35, 40), 30),
    1539: ("ChaosDamagePercent", {"ring"}, (35, 40), 30),
    1540: ("CastSpeedJewellery", {"ring", "amulet"}, (21, 24), 28),
    1541: ("IncreasedCastSpeed", {"wand", "focus"}, (28, 30), 35),
    1542: ("IncreasedCastSpeedTwoHand", {"staff"}, (43, 48), 52),
    1546: ("ProjectileSpeed", {"quiver"}, (36, 40), 46),
    1547: ("DamageWithBows", {"quiver"}, (41, 45), 59),
}
# Line 1507 ("Maximum Life Modifiers on Armour now have values of +225-250 at Tier 1 for Body Armour (previously
# +200-214)"): only the rows that roll on Body Armour ALONE (IncreasedLife12-13) are changed; the lower rows are shared
# with helmets, gloves, boots, shields, belts and jewellery, and the note doesn't say whether those change (UNVERIFIED:
# left as 0.5, the smaller reading)
AFFIX_SCALE_ONLY_10 = {1507: ("IncreasedLife", {"body_armour"}, (225, 250), 214)}
# Rows that "can no longer roll" on those tags (their weight there set to 0): line -> (ids, tags)
AFFIX_REMOVED_10 = {
    1505: ({f"CriticalMultiplier{n}" for n in range(1, 10)}, {"gloves"}),
    1531: ({"AbyssModGlovesUlamanSuffixIncisionChance"}, None),
    1543: ({"AddedFireDamage9"}, {"quiver"}),
    1544: ({"AddedColdDamage9"}, {"quiver"}),
    1545: ({"AddedLightningDamage9"}, {"quiver"}),
    1549: ({"AbyssModGlovesAmanamuSuffixDazeChance"}, None),
    # (POBA3F sweep) 1422: "The Thrud's Might rune no longer allows items it is socketed into to roll increased speed or
    # critical modifier magnitudes": the two Destruction rows (influence rows, tag "destruction"; the rune's other
    # Destruction rows stay)
    1422: ({"DestructionInfluenceSpeedModifierEffect", "DestructionInfluenceCriticalModifierEffect"}, None),
}
# A row's line replaced: line -> (id, the 1.0 line)
AFFIX_REPLACED_10 = {1529: ("AbyssModWandUlamanPrefixBleedMagnitude", "(74-89)% increased Damage over Time"),
                     # (AUDIT67 A67-29) 1504: "The 'of Unmaking' Modifier now grants 35-40% increased Critical Hit Chance
                     # (previously 35-38%)": the plain line's row (amulets). The sceptre's "Allies in your Presence" and
                     # the quiver's "for Attacks" Unmaking rows also read 35-38; the note names neither (UNVERIFIED:
                     # left at 0.5, the smaller reading)
                     1504: ("CriticalStrikeChance6", "(35-40)% increased Critical Hit Chance"),
                     # (POBA3F sweep) 1554: "The Soul Modifiers available on Body Armours with Medved's Tending socketed
                     # now grant 1-15% increased Life, Mana or Spirit (previously 1-20%)": the three Soul rows (one
                     # tier each). The flat Life + Mana hybrid isn't named: kept
                     "1554 life": ("SoulInfluenceIncreasedLifePercent", "(1-15)% increased maximum Life"),
                     "1554 mana": ("SoulInfluenceIncreasedManaPercent", "(1-15)% increased maximum Mana"),
                     "1554 spirit": ("SoulInfluenceIncreasedSpiritPercent", "(1-15)% increased Spirit"),
                     # (POBA3F sweep) 1522 / 1523: "The Bolting / Perforating Timelost Jewel Modifier now grant 1-2%
                     # increased damage with Crossbow / Bow attacks (previously 2-3%)": the radius rows reading (2-3)%
                     # (the data's wording "Damage with Crossbows / Bows" kept)
                     1522: ("JewelRadiusCrossbowDamage",
                            "Small Passive Skills in Radius also grant (1-2)% increased Damage with Crossbows"),
                     1523: ("JewelRadiusBowDamage", "Small Passive Skills in Radius also grant (1-2)% increased Damage with Bows")}
# (AUDIT67 A67-29) 1503: "Critical Hit Chance Modifiers on Martial Weapons now provide Increased Local Critical Hit
# Chance, with values of 57-66% at Tier 1 (previously ... +4.41-5% at Tier 1). Lower Tier Modifiers have been adjusted
# accordingly": the family's rows (id prefix, spawning on the tag) become "(a-b)% increased Critical Hit Chance" (PoB
# folds an untagged CritChance INC on a weapon into the weapon's own crit: Item.lua calcLocal, as local); the top row
# exactly 57-66, each lower row its 0.5 numbers x 66 / 5 (LOW: "adjusted accordingly" doesn't say how)
AFFIX_LOCAL_CRIT_10 = {1503: ("LocalCriticalStrikeChance", "weapon", (57, 66), 5.0)}
# (AUDIT67 A67-29) 1506: "Critical Hit Chance Modifiers can now roll on Gloves": the plain line's rows that roll on
# helmets (CriticalStrikeChance1-5) roll on gloves at the helmet's weight (LOW: the note gives no weights or tiers;
# the amulet-only top row stays off gloves, as off helmets). 1505's other half (Critical Damage Bonus off gloves) is
# AFFIX_REMOVED_10. line -> (id prefix, the tag whose weight is copied, the new tag)
AFFIX_NEW_TAG_10 = {1506: ("CriticalStrikeChance", "helmet", "gloves")}
# (POBA3F, the manager's 10 Dec 11:38 brief; in no R10 queue) 1.0.0 lines 1525-1528, the jewel pool: families that "can
# no longer roll" on jewels, by mod GROUP (the family, so a new tier id in the 1.0 export is caught too), their weight set
# to 0 only on the jewel tags named (an item row of the same group keeps its weight). line -> (groups, tags, pools)
#  1525 "Chance to inflict Bleeding on Hit Modifiers can no longer roll on Jewels, Radius Jewels, Mace Corruption Outcomes
#       and Desecration Outcomes": BaseChanceToBleed on plain and radius jewels; LocalChanceToBleed on maces (the
#       Corruption pool's Vaal Orb enchant, rares.corruption_enchants). Desecration: no offered Desecrated row grants
#       "chance to inflict Bleeding on Hit" (checked: ctx.data.mods["Desecrated"] by text, the only two are the Heart of the
#       Well's and Grip of Kulemak's unique-only rows, which desecrated.py never offers); "increased chance to inflict
#       Bleeding" rows (AbyssModJewelPrefixBleedChanceAndMagnitude, the gloves' Ulaman suffix) scale a chance and aren't
#       named: kept (UNVERIFIED that they stay).
#  1526 "Chance to Blind on Hit, Daze on Hit, and inflict Incision on Hit Modifiers can no longer roll on Jewels"
#  1527 "You can no longer roll Attack Speed with specific Weapon types on Jewels, instead you can only roll increased
#       Attack Speed that applies to all Weapon types" (IncreasedAttackSpeed stays)
#  1528 "Critical Hit Chance Modifiers can no longer roll on Jewels": the player's crit chance rows (all, for Attacks, for
#       Spells, with a weapon). Minions' crit chance (MinionCriticalStrikeChanceIncrease) is the minions' modifier, not
#       named: kept (UNVERIFIED).
# 1526-1528 say "Jewels" where 1525 says "Jewels, Radius Jewels": the Time-Lost (radius) rows of 1526-1528 are kept
# (UNVERIFIED either way; never dropped on an unverified reading, CLAUDE.md). Unarmed Attack Speed and the Axe / Dagger /
# Sword / Flail rows already spawn on no jewel in PoB's data (weight 0). Imported items keep their lines (legacy items
# exist; legality reads a 0.5-made jewel with one as ILLEGAL, the same caveat as the Contempt rows above). A BRIDGE: the
# 11 Dec 1.0 export should carry these weights already (r10/recheck/POBA3F.md); setting 0 again is then a no-op.
JEWEL_TAGS_10 = frozenset({"strjewel", "dexjewel", "intjewel"})
RADIUS_JEWEL_TAGS_10 = frozenset({"str_radius_jewel", "dex_radius_jewel", "int_radius_jewel"})
# (RECHECK1, 11 Dec: the 1.0 export, build 27312575, Mods SpawnWeight) every row named below reads weight 0 on these
# tags in the 1.0 Mods table, so the gate now matches the data: the Time-Lost (radius) twins of 1509 / 1513 / 1526-1528
# are off too (JewelRadiusCriticalChance / AttackCriticalChance / SpellCriticalChance, JewelRadius{Bow,Crossbow,
# Quarterstaff}Speed, JewelRadius{BlindonHit,DazeBuildup,IncisionChance}, JewelRadiusSpearCriticalDamage /
# AttackCriticalDamage, JewelRadiusPoisonChance: 0.5 weight 1, 1.0 weight 0); the plain jewels' Minion crit chance
# (JewelMinionCriticalChance intjewel 0; its radius twin JewelRadiusMinionCriticalChance stays at 1); the Desecrated
# hybrid AbyssModJewelPrefixBleedChanceAndMagnitude (str / int / dex jewel 0); and the Corruption Bleed outcome on every
# class it had (CorruptionLocalChanceToBleed1 / CorruptionUpgradeLocalChanceToBleed1: mace, sword, axe, flail all 0,
# not only mace). Still a BRIDGE over PoB's 0.5 tables until PoB's own 1.0 data lands (setting 0 again is a no-op).
POOL_GROUPS_REMOVED_10 = {
    1528: (frozenset({"CriticalStrikeChance", "AttackCriticalStrikeChance", "SpellCriticalStrikeChance",
                      "CritChanceWithDaggerForJewel", "FlailCriticalChance"}), JEWEL_TAGS_10 | RADIUS_JEWEL_TAGS_10),
    "1528 minions": (frozenset({"MinionCriticalStrikeChanceIncrease"}), JEWEL_TAGS_10),
    1527: (frozenset({"AxeAttackSpeedForJewel", "BowAttackSpeedForJewel", "CrossbowSpeed", "DaggerAttackSpeedForJewel",
                      "StaffAttackSpeedForJewel", "SpearAttackSpeed", "SwordAttackSpeedForJewel"}),
           JEWEL_TAGS_10 | RADIUS_JEWEL_TAGS_10),
    1526: (frozenset({"AttacksBlindOnHitChance", "DazeBuildup", "IncisionChance"}), JEWEL_TAGS_10 | RADIUS_JEWEL_TAGS_10),
    1525: (frozenset({"BaseChanceToBleed", "HybridAbyssModJewelBleedChanceAndMagnitude"}),
           JEWEL_TAGS_10 | RADIUS_JEWEL_TAGS_10),
    "1525 corruption": (frozenset({"LocalChanceToBleed"}), frozenset({"mace", "sword", "axe", "flail"})),
    # (POBA3F sweep) 1509: "Weapon- and skill-type-specific critical damage bonus modifiers are no longer obtainable on
    # jewels": with Spears (weapon) and for Attack Damage (skill type: the line's pair 1518-1519 turns Liquid Fear's
    # "Critical Hit Damage for Attacks / for Spells" jewel outcomes into plain Critical Hit Damage); the Spell group too,
    # should the data put one on jewels. The generic CriticalStrikeMultiplier stays (1510 widens it).
    1509: (frozenset({"SpearCriticalDamage", "AttackCriticalStrikeMultiplier", "SpellCriticalStrikeMultiplier"}),
           JEWEL_TAGS_10 | RADIUS_JEWEL_TAGS_10),
    # (POBA3F sweep) 1513: "Poison Chance is no longer obtainable from Corruption Implicit Modifiers or Jewels": the
    # jewels' chance to Poison on Hit (plain and radius) and the weapons' Vaal outcome "chance to Poison on Hit with this
    # weapon" on every tag (CORRUPTED_ALL: a Corrupted row only)
    1513: (frozenset({"BaseChanceToPoison"}), JEWEL_TAGS_10 | RADIUS_JEWEL_TAGS_10),
    "1513 corruption": (frozenset({"LocalChanceToPoisonOnHit"}), None),
}
CORRUPTED_ALL = None  # (a POOL_GROUPS_REMOVED_10 tag set: every tag, on a "Corrupted" row only)
# (POBA3F sweep) 1510: "Increased Critical Damage Bonus and increased effect of Ailments from Critical hits can now roll on
# all jewel types": the plain jewel rows get every plain jewel tag (strjewel / dexjewel / intjewel) they lack, at the
# weight of the jewel tag they have (LOW: the notes give no weight). The Time-Lost twins are left as they are (UNVERIFIED
# whether "all jewel types" reaches Time-Lost jewels; a row is never guessed in on the larger reading).
# line -> (ids, tags)
# (RECHECK1: the 1.0 export gives JewelRadiusCriticalDamage / JewelRadiusCriticalAilmentEffect weight 1 on all three
# radius tags too, 0.5 int / dex+int only)
JEWEL_TAGS_ADDED_10 = {1510: (frozenset({"JewelCriticalDamage", "JewelCriticalAilmentEffect"}), JEWEL_TAGS_10),
                       "1510 radius": (frozenset({"JewelRadiusCriticalDamage", "JewelRadiusCriticalAilmentEffect"}),
                                       RADIUS_JEWEL_TAGS_10)}


# (POBA3F sweep) 1.0's augment rules the notes give, on the rune data's slot entries (GameData.runes; RuneCatalog reads
# "limit" / "limitId" and "isSocketBound" there). name -> {field: value} set on every slot entry of that augment.
# - 1426: "The Soul Core of Quipolatl is now Limited to 1" (0.5's data: no limit, so a weapon's sockets took several
#   "5% increased Attack Speed" cores, and boots several "15% reduced Slowing Potency" cores).
# - 1423: "The Astrid's Creativity Rune is now Socket-Bound" (0.5: replaceable, AUDIT38 F2; gear.astrid_trial then
#   keeps it in the socket instead of swapping in the build's best rune).
RUNE_FLAGS_10 = {
    "Soul Core of Quipolatl": {"limit": 1, "limitId": "Soul Core of Quipolatl"},
    "Astrid's Creativity": {"isSocketBound": True},
}


# (POBA3F sweep) 1.0's augment TEXT the notes give (1.0.0 lines 1399-1429), the one table: GameData.runes and the ledger's
# rune_lines read it through rune_10, and PobEngine.sync_rules hands it to the bridge (BRIDGE_R10.setRuneOverrides), which
# puts it in PoB's data.itemMods.Runes, so PoB parses the 1.0 line when it builds a socketed item's rune lines (Item.lua
# UpdateRunes parses the entry's text each time). name -> {slot: {"lines": [the slot's whole 1.0 lines] (absent: kept),
# "orders": {line number: statOrder} for a line of a new stat (absent: the old line's order at that place; past the old
# count, 99000 + n), "bonded" / "bonded_orders": the same for the Bonded lines}}. Existing runes change too: a socketed
# rune reads the game's current text (the notes say "existing items are unaffected" only of Kingsguard, line 1404).
RUNE_TEXT_10: dict[str, dict[str, dict]] = {
    # (RECHECK6; GGG's 11 Dec note edit) "Legacy of Lifesprig Rune: After spending 200 Mana your next plant skill will be
    # Overgrown (previously +2 to Level of all Spell Skills)": the 1.0 export / PoB's 1.0 overlay ModRunes.lua wand slot,
    # in its wording, statOrder 9887 (the overlay's); the Bonded line kept (the overlay's is unchanged). Before: 0.5's +2
    # Spell levels under 1.0 while the overlay is off, an OVERCOUNT. models.OVERGROW_MANA reads the line
    "Legacy of Lifesprig": {"wand": {"lines": ["After spending 200 mana your next Plant skill will be Overgrown"],
                                     "orders": {1: 9887}}},
    # 1402: "The Legacy of Hoghunt Rune now grants +3% to Critical Hit Chance (previously +5%)"
    "Legacy of Hoghunt": {"two hand mace": {"lines": ["+3% to Critical Hit Chance", "Maim on Critical Hit"]}},
    # 1428: "The Idol of Thruldana now grants Targets can be affected by +1 of your Poisons at the same time, Poisons you inflict deal
    # Damage 10% slower (previously 25% reduced Poison Duration) when socketed in a Martial Weapon". The sceptre slot is unchanged.
    "Idol of Thruldana": {"weapon": {"lines": ["Targets can be affected by +1 of your Poisons at the same time", "Poisons you inflict deal Damage 10% slower"], "orders": {1: 9328, 2: 99002}}},
    # 1408: "The Legacy of Elevore Rune now grants Use a Random Charm when you Deflect a Hit (previously Charms gain 1 charge per
    # Second and +1 Charm Slot)". The Bonded line is not named in the note, so it is kept (UNVERIFIED).
    "Legacy of Elevore": {"helmet": {"lines": ["Use a Random Charm when you Deflect a Hit"], "orders": {1: 99001}}},
    # 1411: "The Rune of Acrobatics has been renamed to Rune of Liberation, and now grants +1 Charm Slot when socketed into a
    # Weapon" (the name: renames_1_0.yaml; PoB's 0.5 data keeps "Rune of Acrobatics"). (RECHECK1B) The 1.0 export settles
    # it: the Charm Slot REPLACES the flask-charge line (data/pob-data-1_0/game-27312575 ModRunes "Rune of Liberation"
    # weapon: "+1 Charm Slot" alone; Bonded "Charms gain 0.25 charges per Second", as 0.5's, kept). Was: both lines, an
    # OVERCOUNT of 0.2 flask charges a second. On the 1.0 PoB data this entry finds no rune of that name and does nothing
    # (the export's Liberation entry stands). Order 9317, the Charm Slot line's (Idol of Maxarius)
    "Rune of Acrobatics": {"weapon": {"lines": ["+1 Charm Slot"], "orders": {1: 9317}}},
    # 1421: "Saqawal's Rune of the Sky now grants Gain 7% of Damage as Extra Damage of All Elements for Wand or Staff items (previously 5%)"
    "Saqawal's Rune of the Sky": {"staff": {"lines": ["Gain 7% of Damage as Extra Damage of all Elements"]}, "wand": {"lines": ["Gain 7% of Damage as Extra Damage of all Elements"]}},
    # 1419: "Stone Runes now grant +50/80/110/140 to Stun and Ailment Threshold when socketed in Armour items (previously
    # +50/75/100/125 to Stun Threshold Only)" (as two lines PoB reads: it parses no "Stun and Ailment Threshold" line, POE2T18241; LOW, the export settles it)
    "Lesser Stone Rune": {"armour": {"lines": ["+50 to Stun Threshold", "+50 to Ailment Threshold"], "orders": {2: 99002}}},
    "Stone Rune": {"armour": {"lines": ["+80 to Stun Threshold", "+80 to Ailment Threshold"], "orders": {2: 99002}}},
    "Greater Stone Rune": {"armour": {"lines": ["+110 to Stun Threshold", "+110 to Ailment Threshold"], "orders": {2: 99002}}},
    "Perfect Stone Rune": {"armour": {"lines": ["+140 to Stun Threshold", "+140 to Ailment Threshold"], "orders": {2: 99002}}},
    # 1418: "Mind Runes now grant Leeches 5/6/7/8% of Physical Damage as Mana when socketed in Martial Weapons (previously 2/3/4/5%)"
    "Lesser Mind Rune": {"weapon": {"lines": ["Leeches 5% of Physical Damage as Mana"]}},
    "Mind Rune": {"weapon": {"lines": ["Leeches 6% of Physical Damage as Mana"]}},
    "Greater Mind Rune": {"weapon": {"lines": ["Leeches 7% of Physical Damage as Mana"]}},
    "Perfect Mind Rune": {"weapon": {"lines": ["Leeches 8% of Physical Damage as Mana"]}},
    # 1416: "Iron Runes now grant 25/40/50/60% Increased Spell Damage when socketed in Wand or Staff items (previously 20/25/30/35%)";
    # 1417: "Iron Rune Bonded Modifiers on Wand or Staff now grant 15% increased Immobilisation Buildup (previously Break Armour on
    # Critical Hit with Spells equal to 12% of Physical Damage dealt)" (one rune, two lines: one commit)
    "Lesser Iron Rune": {"staff": {"lines": ["25% increased Spell Damage"], "bonded": ["15% increased Immobilisation buildup"]}, "wand": {"lines": ["25% increased Spell Damage"], "bonded": ["15% increased Immobilisation buildup"]}},
    "Iron Rune": {"staff": {"lines": ["40% increased Spell Damage"], "bonded": ["15% increased Immobilisation buildup"]}, "wand": {"lines": ["40% increased Spell Damage"], "bonded": ["15% increased Immobilisation buildup"]}},
    "Greater Iron Rune": {"staff": {"lines": ["50% increased Spell Damage"], "bonded": ["15% increased Immobilisation buildup"]}, "wand": {"lines": ["50% increased Spell Damage"], "bonded": ["15% increased Immobilisation buildup"]}},
    "Perfect Iron Rune": {"staff": {"lines": ["60% increased Spell Damage"], "bonded": ["15% increased Immobilisation buildup"]}, "wand": {"lines": ["60% increased Spell Damage"], "bonded": ["15% increased Immobilisation buildup"]}},
    # 1420: "Storm Runes now grant Gain 12/14/16/18% of Damage as Extra Lightning when socketed in Wand or Staff items (previously 6/8/10/12)"
    "Lesser Storm Rune": {"staff": {"lines": ["Gain 12% of Damage as Extra Lightning Damage"]}, "wand": {"lines": ["Gain 12% of Damage as Extra Lightning Damage"]}},
    "Storm Rune": {"staff": {"lines": ["Gain 14% of Damage as Extra Lightning Damage"]}, "wand": {"lines": ["Gain 14% of Damage as Extra Lightning Damage"]}},
    "Greater Storm Rune": {"staff": {"lines": ["Gain 16% of Damage as Extra Lightning Damage"]}, "wand": {"lines": ["Gain 16% of Damage as Extra Lightning Damage"]}},
    "Perfect Storm Rune": {"staff": {"lines": ["Gain 18% of Damage as Extra Lightning Damage"]}, "wand": {"lines": ["Gain 18% of Damage as Extra Lightning Damage"]}},
    # 1415: "Glacial Runes now grant Gain 12/14/16/18% of Damage as Extra Cold Damage when socketed in Wand or Staff items (previously 6/8/10/12%)"
    "Lesser Glacial Rune": {"staff": {"lines": ["Gain 12% of Damage as Extra Cold Damage"]}, "wand": {"lines": ["Gain 12% of Damage as Extra Cold Damage"]}},
    "Glacial Rune": {"staff": {"lines": ["Gain 14% of Damage as Extra Cold Damage"]}, "wand": {"lines": ["Gain 14% of Damage as Extra Cold Damage"]}},
    "Greater Glacial Rune": {"staff": {"lines": ["Gain 16% of Damage as Extra Cold Damage"]}, "wand": {"lines": ["Gain 16% of Damage as Extra Cold Damage"]}},
    "Perfect Glacial Rune": {"staff": {"lines": ["Gain 18% of Damage as Extra Cold Damage"]}, "wand": {"lines": ["Gain 18% of Damage as Extra Cold Damage"]}},
    # 1414: "Desert Runes now grant Gain 12/14/16/18% of Damage as Extra Fire Damage when socketed in Wand or Staff items (previously 6/8/10/12%)"
    "Lesser Desert Rune": {"staff": {"lines": ["Gain 12% of Damage as Extra Fire Damage"]}, "wand": {"lines": ["Gain 12% of Damage as Extra Fire Damage"]}},
    "Desert Rune": {"staff": {"lines": ["Gain 14% of Damage as Extra Fire Damage"]}, "wand": {"lines": ["Gain 14% of Damage as Extra Fire Damage"]}},
    "Greater Desert Rune": {"staff": {"lines": ["Gain 16% of Damage as Extra Fire Damage"]}, "wand": {"lines": ["Gain 16% of Damage as Extra Fire Damage"]}},
    "Perfect Desert Rune": {"staff": {"lines": ["Gain 18% of Damage as Extra Fire Damage"]}, "wand": {"lines": ["Gain 18% of Damage as Extra Fire Damage"]}},
    # 1413: "Body Runes now grant Leeches 5/6/7/8% of Physical Damage as Life when socketed in Martial Weapons (previously
    # 3/4/5/6%), +30/45/60/75 to Maximum Energy Shield when socketed in Wands or Staves (previously +30/40/50/60), and
    # +30/60/75/90 to Maximum Life when socketed in Armour items (previously +30/45/60/75)" (Lesser / plain / Greater / Perfect)
    "Lesser Body Rune": {"weapon": {"lines": ["Leeches 5% of Physical Damage as Life"]}, "staff": {"lines": ["+30 to maximum Energy Shield"]}, "wand": {"lines": ["+30 to maximum Energy Shield"]}, "armour": {"lines": ["+30 to maximum Life"]}},
    "Body Rune": {"weapon": {"lines": ["Leeches 6% of Physical Damage as Life"]}, "staff": {"lines": ["+45 to maximum Energy Shield"]}, "wand": {"lines": ["+45 to maximum Energy Shield"]}, "armour": {"lines": ["+60 to maximum Life"]}},
    "Greater Body Rune": {"weapon": {"lines": ["Leeches 7% of Physical Damage as Life"]}, "staff": {"lines": ["+60 to maximum Energy Shield"]}, "wand": {"lines": ["+60 to maximum Energy Shield"]}, "armour": {"lines": ["+75 to maximum Life"]}},
    "Perfect Body Rune": {"weapon": {"lines": ["Leeches 8% of Physical Damage as Life"]}, "staff": {"lines": ["+75 to maximum Energy Shield"]}, "wand": {"lines": ["+75 to maximum Energy Shield"]}, "armour": {"lines": ["+90 to maximum Life"]}},
    # 1429: "The Idol of Maxarius now grants +0.30 Flask Charges Per Second when Socketed into a Sceptre (previously +0.20)"
    "Idol of Maxarius": {"sceptre": {"lines": ["Flasks gain 0.3 charges per Second"]}},
    # 1400: "The Legacy of The Unleashed Rune now grants 20% of Damage Taken from hits bypasses Energy Shield if Energy Shield
    # is below half (previously 25%)"
    "Legacy of The Unleashed": {"body armour": {"lines": ["20% of Damage taken from Hits bypasses Energy Shield if Energy Shield is below half"]}},
    # 1410: "The Bonded Modifier on Legacy of Spiteful Floret Rune now grants +10 to Strength (previously Attacks have 20%
    # chance to cause Bleeding)" (a new stat, order 99001)
    "Legacy of Spiteful Floret": {"talisman": {"lines": ["Every 5 Rage also grants 5% of Damage taken Recouped as Life"], "bonded": ["+10 to Strength"], "bonded_orders": {1: 99001}}},
    # 1399: "The Legacy of Bristleboar Rune no longer grants Gain 10 Rage when Critically Hit. It now provides Every Rage also
    # grants 1 Life Regeneration per second" (a new stat, order 99002; ModParser's "^every rage also grants " tag)
    "Legacy of Bristleboar": {"body armour": {"lines": ["Gain 5 Rage when Hit by an Enemy", "Every Rage also grants 1 Life Regeneration per second"], "orders": {2: 99002}}},
    # 1406: "The Legacy of Edyrn's Tusks Rune no longer grants 50% chance to inflict Bleeding on Hit, or 50% reduced Slow Potency
    # on you. It instead now provides +120-160 Physical Thorns Damage": written in PoB's Thorns form "120 to 160 Physical
    # Thorns damage" (ModParser DMGTHORNS; LOW: the notes' "+120-160" may be a rolled range, read as the range itself)
    "Legacy of Edyrn's Tusks": {"body armour": {"lines": ["120 to 160 Physical Thorns damage"], "orders": {1: 99001}}},
    # 1407: "The Legacy of The Blood Thorn Rune now Adds 10 to 17 Physical Damage (previously 4 to 8), and no longer causes
    # Bleeding on Hit. The Bonded Modifier has also changed to provide +5% to Thorns Critical Hit Chance (previously 10%
    # increased Magnitude of Bleeding you inflict)" (Bonded: a new stat, order 99001)
    "Legacy of The Blood Thorn": {"quarterstaff": {"lines": ["Adds 10 to 17 Physical Damage"], "bonded": ["+5% to Thorns Critical Hit Chance"], "bonded_orders": {1: 99001}}},
    # 1401: "The Legacy of Wanderlust Rune now grants 66% reduced Slowing Potency of Debuffs on You (previously Your Speed is
    # Unaffected by Slows)" (order 4746, the Slowing Potency line's; recovery.SLOW_POTENCY reads it)
    "Legacy of Wanderlust": {"boots": {"lines": ["66% reduced Slowing Potency of Debuffs on You"], "orders": {1: 4746}}},
    # 1425: "Warding Rune of Equinox now grants 60% Less Mana Regeneration Rate (previously 40%)"
    "Warding Rune of Equinox": {"caster": {"lines": ["60% less Mana Regeneration Rate", "Mana Recovery from Regeneration is also applied to Runic Ward"]}},
    # 1405: "The Legacy of the Smiling Knight Rune now grants 50% chance to Aggravate Bleed on Critical Hit (previously 100%).
    # The Bonded Modifier now grants 15% increased Critical Hit Chance (previously 20%)" (the 0.5 line's wording with the
    # chance: models.AGGRAVATE_CRIT reads it)
    "Legacy of The Smiling Knight": {"helmet": {"lines": ["50% chance to Aggravate Bleeding on targets you Critically Hit with Attacks"], "bonded": ["15% increased Critical Hit Chance"]}},
    # 1403: "The Legacy of Runeseeker's Call Rune now grants 65% Increased Effect of Socketed Runes for Wands (previously 75%)"
    "Legacy of Runeseeker's Call": {"wand": {"lines": ["65% increased effect of Socketed Runes"]}},
}


def _orders(old: list, count: int, fixed: dict) -> list:
    return [fixed.get(n + 1, old[n] if n < len(old) else 99000 + n + 1) for n in range(count)]


def _rune_text(entry: dict, over: dict) -> dict:
    out = dict(entry)
    if "lines" in over:
        for key in [k for k in out if k.isdigit()]:
            del out[key]
        out.update({str(n + 1): line for n, line in enumerate(over["lines"])})
        out["statOrder"] = _orders(entry.get("statOrder") or [], len(over["lines"]), over.get("orders") or {})
    if "bonded" in over:
        old = entry.get("bonded") or {}
        out["bonded"] = {**{str(n + 1): line for n, line in enumerate(over["bonded"])},
                         "statOrder": _orders(old.get("statOrder") or [], len(over["bonded"]), over.get("bonded_orders") or {})}
    return out


def rune_10(rune: dict) -> dict:
    """An augment's data entry under 1.0 (RUNE_FLAGS_10 on each slot entry, RUNE_TEXT_10's lines on the slots named);
    0.5, or an augment not listed: as it is."""
    name = rune.get("name")
    flags, text = RUNE_FLAGS_10.get(name), RUNE_TEXT_10.get(name)
    from builder.pob import data10

    if text and data10.active():
        # (PBEXPORT3, the manager 23:51) the 1.0 overlay's rune text is the game's: one owner (the bridge's
        # setRuneOverrides stands down too; scratch/pbexport3/rune_overrides_vs_overlay.json lists every difference)
        text = None
    if not (flags or text) or not rules10.on():
        return rune
    slots = {}
    for key, entry in rune["slots"].items():
        if isinstance(entry, dict):
            entry = {**entry, **(flags or {})}
            if text and key in text:
                entry = _rune_text(entry, text[key])
        slots[key] = entry
    return {**rune, "slots": slots}


def lua_rune_overrides(runes: list[dict]) -> str:
    """RUNE_TEXT_10 as a Lua table literal for BRIDGE_R10.setRuneOverrides: {[name] = {[slot] = {lines = {...}, statOrder =
    {...}, bonded = {[1] = ..., statOrder = {...}}}}}, the slot entries as rune_10 makes them from `runes` (the 0.5 data)."""
    import json

    def text(value: str) -> str:
        assert value.isascii(), value  # (json.dumps escapes only what Lua 5.1 reads the same way)
        return json.dumps(value)

    def lines(entry: dict) -> str:
        keys = sorted((k for k in entry if k.isdigit()), key=int)
        orders = ", ".join(repr(o) for o in entry.get("statOrder") or [])
        return ", ".join(text(entry[k]) for k in keys) + f", statOrder = {{{orders}}}"

    by_name = {r["name"]: r for r in runes}
    out = []
    for name, slots in RUNE_TEXT_10.items():
        if name not in by_name:
            continue
        made = _rune_slots_10(by_name[name])
        parts = []
        for slot, over in slots.items():
            entry = made.get(slot)
            if not isinstance(entry, dict):
                continue
            fields = []
            if "lines" in over:
                fields.append(f"lines = {{{lines(entry)}}}")
            if "bonded" in over:
                fields.append(f"bonded = {{{lines(entry['bonded'])}}}")
            parts.append(f"[{text(slot)}] = {{{', '.join(fields)}}}")
        out.append(f"[{text(name)}] = {{{', '.join(parts)}}}")
    return "{" + ", ".join(out) + "}"


def _rune_slots_10(rune: dict) -> dict:
    text = RUNE_TEXT_10.get(rune.get("name")) or {}
    return {k: (_rune_text(v, text[k]) if isinstance(v, dict) and k in text else v) for k, v in rune["slots"].items()}

def pool_groups_10(mods: list[dict]) -> list[dict]:
    """The rows with POOL_GROUPS_REMOVED_10's weights zeroed on the named tags (1.0 rules over PoB's 0.5 data only; 0.5,
    or PoB's 1.0 data: as they are; mods_10's note)."""
    from builder.search import models

    if not rules10.on() or not models.pob_data_05():
        return mods
    out = []
    for mod in mods:
        named = [t for groups, t in POOL_GROUPS_REMOVED_10.values() if mod.get("group") in groups]
        tags = frozenset().union(*(t for t in named if t is not CORRUPTED_ALL))
        if CORRUPTED_ALL in named and mod.get("type") == "Corrupted":
            tags = frozenset(mod.get("weightKey") or ())
        if tags and tags & set(mod.get("weightKey") or ()):
            keys, vals = list(mod.get("weightKey") or ()), list(mod.get("weightVal") or ())
            mod = {**mod, "weightVal": [0 if k in tags else v for k, v in zip(keys, vals)]}
        for ids, wanted in JEWEL_TAGS_ADDED_10.values():
            keys, vals = list(mod.get("weightKey") or ()), list(mod.get("weightVal") or ())
            have = [v for k, v in zip(keys, vals) if k in wanted and v > 0]
            if mod.get("id") in ids and have:
                extra = sorted(wanted - set(keys))
                mod = {**mod, "weightKey": extra + keys, "weightVal": [max(have)] * len(extra) + vals}
        out.append(export_weights_10(mod))
    return out


# (RECHECK1, AUDIT80 A80-7: "gate jewel rows by the 1.0 SpawnWeight itself") Every Jewel / Corruption / Desecrated pool
# row PoB 0.5 has takes the 1.0 export's SpawnWeight (builder/data/mods_rows_10.json "pool_weights", from
# data/snapshot-27312575 Mods; scratch/recheck1/gen_weights10.py), after the notes-based gates above (which it
# supersedes: they stay as the documentation of each 1.0 line). Caught besides them: JewelSpellCriticalDamage /
# JewelShapeshiftSpeed (+ radius twins) and AbyssModJewelPrefixPoisonChanceAndMagnitude at 0 (A80-7, OVERCOUNTS), the
# Corruption Blind outcome 0, JewelDagger / Sword / TrapDamage (+ radius) now rolling (UNDERCOUNTS), JewelCriticalDamage
# on every jewel, a dozen Abyss weapon / focus / gloves rows gone. The export's catch-all tag "default" is written as the
# row's own PoB catch-all key (PoB's last key: "jewel" on jewels). NOT added (FOR REL): the 1.0 jewel rows PoB 0.5 has no
# id for (~65: Ambush / Impale / Shade / Sand Disk / Fragment jewel rows and new Abyss jewel rows: an UNDERCOUNT).
@functools.lru_cache(maxsize=1)
def _pool_weights_10() -> dict[str, tuple[list, list]]:
    return {k: (v[0], v[1]) for k, v in json.loads(ROWS_10_FILE.read_text(encoding="utf-8"))["pool_weights"].items()}


def export_weights_10(mod: dict) -> dict:
    """`mod` with the 1.0 export's SpawnWeight when the export has its id (see the note above), else as it is."""
    found = _pool_weights_10().get(mod.get("id") or "")
    if found is None:
        return mod
    keys, vals = list(found[0]), list(found[1])
    own = list(mod.get("weightKey") or ())
    if keys and keys[-1] == "default" and own and own[-1] != "default" and own[-1] not in keys:
        keys[-1] = own[-1]
    if keys == own and vals == list(mod.get("weightVal") or ()):
        return mod
    return {**mod, "weightKey": keys, "weightVal": vals}


# Line 1532 ("a new set of Prefix Modifiers that can roll on Belts that grant your Flasks +0.56-0.62 Flask Charges per
# second at the highest Tier"): not built: the notes give no tiers, levels or weights (WAITS-1.0-DATA, 11 Dec: the 1.0
# Mods table's belt Flask-charge prefix rows). Until then belts lack it: an UNDERCOUNT for builds that use flasks / charms
_TIER = re.compile(r"^(.*?)(\d+)_*$")


def _spawns_on(mod: dict, tags: set[str]) -> bool:
    weights = dict(zip(mod.get("weightKey") or (), mod.get("weightVal") or ()))
    return any(weights.get(t, 0) > 0 for t in tags)


def _scale_numbers(text: str, factor: float) -> str:
    return re.sub(r"\d+", lambda m: str(max(1, round(int(m.group(0)) * factor))), text)


def affixes_10(mods: list[dict]) -> list[dict]:
    """The pool's rows with AFFIX_SCALE_10 / AFFIX_REMOVED_10 / AFFIX_REPLACED_10 applied (1.0 only: mods_10)."""
    tops: dict[int, str] = {}
    scales = {**AFFIX_SCALE_10, **AFFIX_SCALE_ONLY_10}

    def member(mod: dict, line: int) -> bool:
        prefix, tags = scales[line][0], scales[line][1]
        if not ((t := _TIER.match(mod.get("id") or "")) and t.group(1) == prefix and _spawns_on(mod, tags)):
            return False
        if line in AFFIX_SCALE_ONLY_10:
            return {k for k, v in zip(mod.get("weightKey") or (), mod.get("weightVal") or ()) if v > 0} <= tags
        return True

    for line in scales:
        family = [m for m in mods if member(m, line)]
        if family:
            tops[line] = max(family, key=lambda m: (m.get("level") or 0, m["id"]))["id"]
    crit_top = {}
    for line, (prefix, tag, _, _) in AFFIX_LOCAL_CRIT_10.items():
        family = [m for m in mods if (t := _TIER.match(m.get("id") or "")) and t.group(1) == prefix
                  and _spawns_on(m, {tag})]
        if family:
            crit_top[line] = max(family, key=lambda m: (m.get("level") or 0, m["id"]))["id"]
    removed = {i: tags for ids, tags in AFFIX_REMOVED_10.values() for i in ids}
    replaced = dict(AFFIX_REPLACED_10.values())
    out = []
    for mod in mods:
        mid = mod.get("id") or ""
        if mid in removed:
            tags = removed[mid]
            keys, vals = list(mod.get("weightKey") or ()), list(mod.get("weightVal") or ())
            vals = [0 if tags is None or k in tags else v for k, v in zip(keys, vals)]
            mod = {**mod, "weightVal": vals}
        if mid in replaced:
            mod = {**mod, "1": replaced[mid]}
        t = _TIER.match(mid)
        for line, (prefix, tag, (lo, hi), old) in AFFIX_LOCAL_CRIT_10.items():
            if line in crit_top and t and t.group(1) == prefix and _spawns_on(mod, {tag}):
                if mid == crit_top[line]:
                    a, b = lo, hi
                else:
                    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(mod.get("1")))]
                    a, b = (max(1, round(n * hi / old)) for n in (nums[0], nums[-1]))
                mod = {**mod, "1": f"({a}-{b})% increased Critical Hit Chance"}
        for line, (prefix, like, new) in AFFIX_NEW_TAG_10.items():
            keys, vals = list(mod.get("weightKey") or ()), list(mod.get("weightVal") or ())
            if t and t.group(1) == prefix and like in keys and new not in keys and vals[keys.index(like)] > 0:
                at = keys.index(like)
                mod = {**mod, "weightKey": keys[:at] + [new] + keys[at:], "weightVal": vals[:at] + [vals[at]] + vals[at:]}
        for line, (_, _, (lo, hi), old) in scales.items():
            if line in tops and member(mod, line):
                text = str(mod.get("1"))
                if mid == tops[line]:
                    sign = "+" if text.startswith("+") else ""
                    text = re.sub(r"^[+]?\(?\d+(?:-\d+)?\)?", f"{sign}({lo}-{hi})", text)
                else:
                    text = _scale_numbers(text, hi / old)
                mod = {**mod, "1": text}
        out.append(mod)
    return out


def two_hand_rows_are_05(mods: list[dict]) -> bool:
    """Whether the pool's TWO_HAND_05 row still reads as 0.5's (True when the row isn't there: nothing to judge by)."""
    row = next((m for m in mods if m.get("id") == TWO_HAND_05[0]), None)
    return row is None or row.get("1") == TWO_HAND_05[1]


# (RECHECK1, 11 Dec) The REAL 1.0 rows of the families whose 1.0 values the notes only sketched, from the 1.0 export
# (data/snapshot-27312575 tables/Mods.json, build 27312575; builder/data/mods_rows_10.json, made by
# scratch/recheck1/gen_rows10.py, text rendered with the export's own stat_descriptions.csd):
#  1435 two-hand added damage (LocalAdded*DamageTwoHand*: e.g. T9 Physical (34-51) to (58-86), 0.5 (37-55) to (63-94);
#       the x0.91 cut was close but not the rows);
#  1507 maximum Life (IncreasedLife1-13: the SHARED rows changed too, e.g. IncreasedLife9 (140-159), 0.5 (120-149));
#  1503 martial crit (new LocalIncreasedCriticalStrikeChance1-6 (10-16) ... (57-66)% increased; the old "+% to Critical
#       Hit Chance" rows weight 0);
#  1532 the belt Flask-charge prefix (BeltFlaskChargeGeneration1-5, levels 1-75, (0.3-0.35) ... (0.57-0.62) a second;
#       was not built: an UNDERCOUNT);
#  1387 caster MORE prefixes (MoreSpellDamageOn{Weapon,TwoHandWeapon,Focus}*, MoreSpellDamageAndMana*: wand (20-23) ...
#       (52-57)% more, staff (32-37) ... (88-99)%, focus (10-12) ... (20-21)%; every 0.5 "increased Spell / element
#       Damage" weapon prefix weight 0, the elemental ones with no MORE twin in the export).
# Under the 1.0 rules each row replaces the pool's row of its id (after the guesses above, so none of them stacks on a
# real row) and a new id is added. PoB's own group names are kept (the 1.0 family in "family_1_0"). Idempotent on
# 1.0 data. NOT done here (FOR REL: the full 1.0 pool): every other family's 1.0 rows (e.g. the caster "+N to Level of
# all <element> Spell Skills" weapon prefixes, which 1.0 re-tiers: GlobalFireSpellGemsLevelWeaponPrefix1-4 ...).
ROWS_10_FILE = Path(__file__).resolve().parents[1] / "data" / "mods_rows_10.json"


@functools.lru_cache(maxsize=1)
def export_rows_10() -> tuple[dict, ...]:
    """The 1.0 export's rows (ROWS_10_FILE), in the pool's row format."""
    return tuple(json.loads(ROWS_10_FILE.read_text(encoding="utf-8"))["rows"])


# (RECHECK1; AUDIT81 A80-20, an OVERCOUNT up to +16.6% spell DPS) Two of the export's caster prefixes can roll on one
# wand / staff / focus: MoreSpellDamageOn* (family WeaponCasterDamagePrefix) and the hybrid MoreSpellDamageAndMana*
# (family SpellDamageAndMana), and both write the same stat. The game ADDS one stat's values on an item (and shows them as
# one line); PoB parses each "N% more" line as its own MORE and MULTIPLIES them. So under the 1.0 rules a rare's explicit
# "N% more <X> Damage" lines of one kind are summed into the first one before PoB sees the item (rares.rare_text).
_MORE_LINE = re.compile(r"^(\{[^}]*\})?(\d+(?:\.\d+)?)% more (.+)$")


def merge_more_lines_10(lines: list[str]) -> list[str]:
    """`lines` (an item's explicit lines) with each repeated "N% more <X>" summed into its first line (1.0 rules only;
    0.5 and items with one such line: as they are)."""
    if not rules10.on():
        return lines
    found = [(i, m) for i, line in enumerate(lines) if (m := _MORE_LINE.match(line))]
    by_kind: dict[str, list[tuple[int, re.Match]]] = {}
    for i, m in found:
        by_kind.setdefault(m.group(3).strip().lower(), []).append((i, m))
    drop: set[int] = set()
    out = list(lines)
    for group in by_kind.values():
        if len(group) < 2:
            continue
        total = sum(float(m.group(2)) for _, m in group)
        first, m = group[0]
        out[first] = f"{m.group(1) or ''}{total:g}% more {m.group(3)}"
        drop.update(i for i, _ in group[1:])
    return [line for i, line in enumerate(out) if i not in drop]


def export_rows_overlay_10(mods: list[dict]) -> list[dict]:
    """`mods` with each export_rows_10() row replacing the row of its id, new ids appended (only on a pool that has
    any of the families: the item pool; other pools untouched)."""
    rows = {r["id"]: {k: v for k, v in r.items() if k != "family10"} for r in export_rows_10()}
    if not any(m.get("id") in rows for m in mods):
        return mods
    seen = set()
    out = []
    for m in mods:
        mid = m.get("id")
        if mid in rows:
            seen.add(mid)
            out.append(dict(rows[mid]))
        else:
            out.append(m)
    return out + [dict(r) for i, r in rows.items() if i not in seen]


# (GAP6, AUDIT83 A80-35 D2: a DOUBLE correction over PoB's 1.0 data) Every edit here re-makes 1.0's affix rows from the
# notes over PoB's 0.5 ModItem rows. Over PoB's 1.0 data (the overlay: its mods are the 1.0 export's own rows) they
# are 1.0's already, and the edits misapply: AFFIX_SCALE_10 scales the lower tiers again by new top / old top (amulet
# SpellDamage5 (33-38) -> (50-57), above the top tier: OVER; bows / cast speed / projectile speed UNDER), the local
# Critical Hit rows likewise, and the pool / caster-level edits redo what the data already says (the files win over
# the notes). So all of them follow models.pob_data_05(): 1.0 rules over PoB's 0.5 data only. The two-hand cut keeps
# its own fingerprint (TWO_HAND_05), which gives the same answer.
def mods_10(mods: list[dict]) -> list[dict]:
    """The affix rows under the 1.0 rules over PoB's 0.5 data (the note above); 0.5, or PoB's 1.0 data: as they are."""
    from builder.search import models

    global _TWO_HAND_CUT
    if not rules10.on():
        return mods
    if any(m.get("id") == TWO_HAND_05[0] for m in mods):
        _TWO_HAND_CUT = two_hand_rows_are_05(mods)  # (the Aldur conversion's scale_added_10 reads the same verdict)
    if not models.pob_data_05():  # (GAP6 A80-35 D2; AUDIT85 A80-41: the gate first, then RECHECK1's rows)
        return mods
    out = [_added_10(row) if _TWO_HAND_CUT else row for mod in affixes_10(pool_groups_10(mods))
           for row in caster_level_10(mod)]
    overlaid = export_rows_overlay_10(out)
    if overlaid is not out:
        _TWO_HAND_CUT = False  # (RECHECK1: the two-hand rows are the export's now: the Aldur conversion must not cut again)
    return overlaid


# The Shield split (1.0.0 line 1431): "Shields have been split into three different item classes: Tower Shields, Crest
# Shields, and Targes. All three, as well as Bucklers, are still considered Shields. Existing items have been updated to
# their new respective item class." The tool's ~26 checks of an item's type against "Shield" (off-hand rules, rune
# categories, Alloy classes, Desecrated armour types, Emergent Vigour, skeleton off-hands, trade categories) stay right
# whatever PoB's 1.0 data calls the classes: GameData.bases gives every shield class the type "Shield" and keeps the
# class in "shieldClass" (shield_base_10). Singular and plural spellings both (the game's ItemClasses use the plural
# "Tower Shields"; PoB's bases a singular type). Targes "grant Parry instead of Raise Shield" (line 1432): PoB's pinned 0.5
# data still gives every Targe "Grants Skill: Raise Shield" (vendor Data/Bases/shield.lua: 41 Targe bases), so under the
# 1.0 rules implicit_10 swaps it for Bucklers' own "Grants Skill: Parry" (GAP2 G2-04; was: "the base's own implicit text
# carries it", true only once PoB's 1.0 data does: then the swap finds nothing to replace).
SHIELD_CLASSES = frozenset({"Shield", "Shields", "Tower Shield", "Tower Shields", "Crest Shield", "Crest Shields", "Targe",
                            "Targes", "Buckler", "Bucklers"})


def is_shield(item_type: str | None) -> bool:
    """Whether an item type / class is a Shield (1.0's Tower / Crest Shields, Targes and Bucklers included)."""
    return (item_type or "") in SHIELD_CLASSES


# (GAP6, REWORK1's scan; 1.0.0 line 881, an UNDERCOUNT in both data modes) "Parry and Raise Shield now have inherent gem
# level scaling from level 1 to 20, previously these skills only had one level. Existing items are unaffected by this
# change." Line 1073: "Parry: ... deals 65-171% damage at Gem levels 1-20 (previously 65% at all levels)". The 1.0 data
# (the overlay's other.lua ParryPlayer / ShieldBlockPlayer, 27312575 and 27335028 alike) gives 40 levels of
# baseMultiplier, level 1 = 0.5's only level; SHIELD_SKILL_MULT_10 holds them. But the shields' 1.0 text is still a bare
# "Grants Skill: Parry" / "Grants Skill: Raise Shield" (overlay Bases), which PoB grants at level 1 (ModParser 3599), so
# PoB reads level 1's damage over EITHER data. Here, under the 1.0 rules: the skill's damage x mult[L] / mult[1] while PoB
# reads it at level 1. (GAP6, 12 Dec, the manager 07:20 from RESEARCH111: an OVERCOUNT fixed) The level L is the ITEM'S
# OWN: 10 live 1.0 rare bucklers (item level 75-81) list their granted Parry at LEVEL 1 in the item data (the field that
# matches the visible "Level N" on 40 levelled uniques; a crest shield's Raise Shield the same), with no level in the
# text. So a bare "Grants Skill: Parry" is level 1 (no change), and a stated "Grants Skill: Level N Parry" (a unique's)
# is level N. f8363b5c8 assumed 18 for a rare and 20 for a unique: withdrawn. Over PoB's 0.5 data (level 1 only) PoB
# reads level 1 whatever the text says, so a stated N gets mult[N] / mult[1]; over PoB's 1.0 data PoB grants the stated
# level itself (its gemLevel), so only what it lacks: mult[N] / mult[gemLevel]. Whether a shield's skill rises above level
# 1 in play stays UNVERIFIED: a labelled RE-CHECK row, no number. Not covered: Parry's actorLevel also scales its "added
# Physical Damage per 5 Evasion" (interpolation 3); the one damage MORE scales it by the multiplier's ratio (MEDIUM).
SHIELD_SKILL_MULT_10 = {
    "Parry": (0.65, 0.71, 0.78, 0.85, 0.92, 0.98, 1.04, 1.1, 1.14, 1.19, 1.24, 1.29, 1.34, 1.39, 1.44, 1.5, 1.55, 1.6,
              1.66, 1.71, 1.77, 1.83, 1.89, 1.95, 2.02, 2.08, 2.15, 2.23, 2.3, 2.38, 2.45, 2.54, 2.62, 2.71, 2.8, 2.89,
              2.99, 3.08, 3.19, 3.29),
    "Raise Shield": (0.8, 0.88, 0.96, 1.05, 1.13, 1.21, 1.28, 1.35, 1.41, 1.47, 1.53, 1.59, 1.65, 1.71, 1.78, 1.84, 1.91,
                     1.97, 2.04, 2.11, 2.18, 2.25, 2.33, 2.4, 2.48, 2.57, 2.65, 2.74, 2.83, 2.92, 3.02, 3.12, 3.22, 3.33,
                     3.44, 3.56, 3.67, 3.8, 3.92, 4.05),
}
SHIELD_SKILL_TAG = "ShieldSkillLevel10"
# (ITEMS27; AUDIT104 A67-432, the manager's 17 Dec 12:09 decision) only PoB's buckler Parry (skillId ParryPlayer) is
# scaled here. pbexport-8 b361bb792 gives Flourished / Balanced Longsword and the off-hand Parrying Dagger the game's own
# weapon Parry (ParrySwordTwoHandPlayer / ParryDaggerPlayer, also named "Parry", with their own per-level tables), which
# PARRY_WEAPON_MULT_10 would scale a second time (sword x0.77, dagger x0.46 at level 1, an UNDERCOUNT). The weapon-table
# branch below stays for a ParryPlayer a weapon still carries (PoB disables that one today, POE2T31666).
PARRY_BUCKLER_ID_10 = "ParryPlayer"


SHIELD_SKILL_LEVEL = re.compile(r"^Grants Skill: Level (\d+) (Parry|Raise Shield)\s*$", re.I | re.M)


def stated_shield_levels(raws: list[str]) -> dict[str, int]:
    """{skill: the highest stated level} from the carriers' "Grants Skill: Level N Parry / Raise Shield" lines."""
    out: dict[str, int] = {}
    for raw in raws:
        for m in SHIELD_SKILL_LEVEL.finditer(raw or ""):
            name = "Parry" if m.group(2).lower() == "parry" else "Raise Shield"
            out[name] = max(out.get(name, 1), int(m.group(1)))
    return out


def shield_skill_level_10(skills: list[dict], carrier_raws: list[str]) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for Parry / Raise Shield at the item's own 1.0 level (the note above): `skills` the activeSkills
    rows, `carrier_raws` the texts of the items that grant them; ([], []) under the 0.5 rules."""
    from builder.search import models

    if not rules10.on():
        return [], []
    stated = stated_shield_levels(carrier_raws)
    old_data = models.pob_data_05()
    mods, rows = [], []
    own = parry_weapon_mult_10(carrier_raws)  # (ITEMS26: a Parry from a PARRY_BASES_10 weapon alone: its own table)
    for name, mult in SHIELD_SKILL_MULT_10.items():
        here = [s for s in skills if s.get("name") == name and not s.get("disabled")
                and (name != "Parry" or s.get("skillId") in (None, PARRY_BUCKLER_ID_10))]
        if not here:
            continue
        level = min(stated.get(name, 1), len(mult))
        pob = 1 if old_data else min(max(int(max((s.get("gemLevel") or 1) for s in here)), 1), len(mult))
        if name == "Parry" and own is not None:
            weapon, table = own
            level = min(level, len(table))
            more = 100 * (table[level - 1] / mult[pob - 1] - 1)
            mods.append(models.raw_mod("Damage", "MORE", more, name, tag=SHIELD_SKILL_TAG))
            rows.append({"label": f"Parry from the {weapon}: its own Parry, level {level} (1.0)*",
                         "value": f"{table[level - 1]:.0%} of weapon damage (PoB's buckler Parry stands in at level "
                                  f"{pob}'s {mult[pob - 1]:.0%}): {more:+.0f}% more",
                         "basis": "game-27464856 GrantedEffectStatSetsPerLevel BaseMultiplier (ParrySwordTwoHandPlayer / "
                                  "ParryDaggerPlayer); PoB's 1.0 data has only the buckler's Parry; items10.PARRY_BASES_10",
                         "confidence": "MEDIUM", "play": ""})
            continue
        if level > pob:
            more = 100 * (mult[level - 1] / mult[pob - 1] - 1)
            mods.append(models.raw_mod("Damage", "MORE", more, name, tag=SHIELD_SKILL_TAG))
            rows.append({"label": f"{name}: the item's stated level {level} (1.0)*",
                         "value": f"{mult[level - 1]:.0%} of weapon damage (PoB reads level {pob}'s "
                                  f"{mult[pob - 1]:.0%}): {more:+.0f}% more",
                         "basis": "1.0.0 lines 881 / 1073; the 1.0 data's per-level table; the item's \"Level N\" line",
                         "confidence": "MEDIUM", "play": ""})
        else:
            rows.append({"label": f"{name}: level {level} (the item's own; RE-CHECK)*",
                         "value": f"{mult[level - 1]:.0%} of weapon damage",
                         "basis": ("1.0 items list a bare 'Grants Skill' shield skill at level 1 (RESEARCH111: 10 live rare "
                                   "bucklers). RE-CHECK: whether it rises above level 1 in play (UNVERIFIED; 1.0.0 line "
                                   "881's 'inherent gem level scaling')"),
                         "confidence": "MEDIUM", "play": ""})
    return mods, rows


# (ITEMS26) the game's own Parry per weapon, per level 1-40 (game-27464856 GrantedEffectStatSetsPerLevel BaseMultiplier,
# 1 + value / 10000; the buckler's set 602 gives SHIELD_SKILL_MULT_10["Parry"] exactly): ParrySwordTwoHandPlayer (set 606),
# ParryDaggerPlayer (605)
PARRY_WEAPON_MULT_10 = {
    "two-hand sword": (0.5, 0.55, 0.6, 0.66, 0.71, 0.76, 0.81, 0.86, 0.9, 0.94, 0.99, 1.03, 1.08, 1.13, 1.18, 1.23, 1.28,
                       1.34, 1.39, 1.45, 1.51, 1.58, 1.64, 1.71, 1.78, 1.86, 1.93, 2.02, 2.1, 2.19, 2.28, 2.38, 2.48, 2.58,
                       2.69, 2.8, 2.92, 3.04, 3.17, 3.3),
    "dagger": (0.3, 0.33, 0.36, 0.4, 0.43, 0.46, 0.49, 0.52, 0.54, 0.57, 0.59, 0.62, 0.65, 0.68, 0.71, 0.74, 0.77, 0.8,
               0.84, 0.87, 0.91, 0.94, 0.98, 1.03, 1.07, 1.11, 1.16, 1.21, 1.26, 1.31, 1.37, 1.43, 1.49, 1.55, 1.61, 1.68,
               1.75, 1.83, 1.9, 1.98),
}
_PARRY_LINE = re.compile(r"^Grants Skill:(?: Level \d+)? Parry\s*$", re.M)


def parry_weapon_mult_10(carrier_raws: list[str]) -> tuple[str, tuple[float, ...]] | None:
    """(the weapon's kind, its own Parry table) when every item whose text grants Parry is a PARRY_BASES_10 weapon
    (a buckler / targe's Parry is PoB's own: None then; None with no grant)."""
    granting = [raw for raw in carrier_raws if _PARRY_LINE.search(raw or "")]
    kinds = set()
    for raw in granting:
        names = [x.strip() for x in (raw or "").split("\n")[:4]]
        base = next((n for n in names if n in PARRY_BASES_10), None)
        if base is None:
            return None
        kinds.add("dagger" if base == "Parrying Dagger" else "two-hand sword")
    if len(kinds) != 1:
        return None
    kind = kinds.pop()
    return kind, PARRY_WEAPON_MULT_10[kind]


def shield_base_10(base: dict) -> dict:
    """A base whose type is one of the shield classes, as the tool's checks read it (type "Shield", the class in
    "shieldClass"); any other base the same dict. Done under both rules: a 0.5 base is already "Shield"."""
    kind = base.get("type")
    if kind == "Shield" or not is_shield(kind):
        return base
    return {**base, "type": "Shield", "shieldClass": kind}


# (R10 ITEMS1; 1.0.0 line 1387; AUDIT67 A67-18 and the manager's 20:02 ruling) "Prefixes on Staves, Wands and Foci that
# grant increased Spell damage or increased Damage of a specific type have been changed to grant more damage of the
# appropriate type instead. The values ... have not been finalised, though they will generally be lower". No 1.0 values
# found (checked 8 Dec: web search for poe2db's 1.0 "more Spell Damage" weapon prefixes: only 0.5 increased tiers). So the
# HEADLINE keeps 0.5's increased value (the user's standing preference: the lower reading leads while a reading is
# unsettled), labelled (more_spell_label_10), and a labelled-assumption row re-scores the item with each such line as MORE
# at MORE_SPELL_SHARE_10 of its value (more_spell_text_10; LOW, the manager's ruling: half, so the gap's size shows).
# The prefix families (game Mods groups on staff / wand / focus prefixes, checked by listing every Item prefix with a
# staff / wand / focus weight and "increased ... Damage"): WeaponSpellDamage, WeaponSpellDamageAndMana (its Spell
# Damage line), Fire / Cold / Lightning / Chaos DamageWeaponPrefix, PhysicalSpellDamageWeaponPrefix.
# WAITS-1.0-DATA: the 1.0 Mods rows of those groups (values, and the stat ids of the MORE lines), 11 Dec.
MORE_SPELL_SHARE_10 = 0.5
MORE_SPELL_CLASSES = frozenset({"Staff", "Wand", "Focus"})
_INCREASED_SPELL = re.compile(r"^(\d+)% increased (Spell Damage|Fire Damage|Cold Damage|Lightning Damage|Chaos Damage|"
                              r"Spell Physical Damage)$")


def _more_spell_lines(item_type: str | None, explicits: list[str]) -> list[tuple[str, str]]:
    """(the 0.5 line, its assumed 1.0 MORE line) for each such prefix line of a staff / wand / focus."""
    if item_type not in MORE_SPELL_CLASSES:
        return []
    out = []
    for line in explicits:
        if found := _INCREASED_SPELL.match(line.strip()):
            value = int(round(int(found.group(1)) * MORE_SPELL_SHARE_10))
            # "more damage of the appropriate type" (line 1387): the same damage the 0.5 line raised, no narrower (an
            # element line raised that element's attack damage too; AUDIT67 A67-24 asked why the earlier "with Spells")
            out.append((line, f"{value}% more {found.group(2)}"))
    return out


def more_spell_label_10(item_type: str | None, explicits: list[str]) -> str | None:
    """The build result's label for a staff / wand / focus holding such a prefix (None under 0.5 or when none)."""
    from builder import rules10

    lines = _more_spell_lines(item_type, explicits) if rules10.on() else []
    if not lines:
        return None
    return ("; ".join(line for line, _ in lines) + ": 0.5 value; 1.0 makes this a MORE multiplier at an unpublished "
            "lower value (1.0.0 line 1387). The assumption row scores it as " +
            "; ".join(more for _, more in lines) + f" (LOW: {MORE_SPELL_SHARE_10:.0%} of the 0.5 value)")


def more_spell_text_10(item_type: str | None, raw: str) -> str | None:
    """The item's raw text for the assumption row: each such explicit line replaced by its assumed MORE line (None
    under 0.5 or when there is none). Implicits are left alone (the note names prefixes)."""
    from builder import rules10

    if not rules10.on():
        return None
    lines = raw.split("\n")
    start = next((k for k, line in enumerate(lines) if line.startswith("Implicits:")), None)
    if start is None:
        return None
    first = start + 1 + int(lines[start].split(":")[1])
    swaps = dict(_more_spell_lines(item_type, lines[first:]))
    if not swaps:
        return None
    return "\n".join(lines[:first] + [swaps.get(line, line) for line in lines[first:]])



# (R10 ITEMS1; the user via the manager 8 Dec 19:45: "stop relying on PoB") 1.0's changes to EXISTING weapon bases' attack
# speed, base Critical Hit Chance and reload time, from the notes (1.0.0 lines 1436-1487; parsed from the notes' text and
# each old value checked against 0.5's base data: all match but two, where the notes' new value is used and both are
# said: Gemini Crossbow's reload (notes: previously 0.8, now 1.1; 0.5 data already 1.1) and Runeforged Bombard Crossbow's
# reload (notes: previously 0.6, now 0.65; 0.5 data 0.75)). Four names aren't 0.5 bases (Runeforged Long / Crescent /
# Gothic, Runemastered Gothic Quarterstaff): kept for the new bases (NEWD1 / NEWS1). base_10 applies it to GameData.bases
# (builder/data/__init__.py); the bridge's PoB base reads: FOR the engine (bridge.lua patches data.itemBases' weapon
# fields from base_overrides_10() at boot under rules10; until then PoB scores these bases at 0.5's numbers: OVERCOUNT
# where 1.0 slowed them, UNDERCOUNT where it sped them). NOT here (the notes don't list them: 1.0.0 line 1433): the base
# DAMAGE changes of every base whose speed changed (WAITS-1.0-DATA: 1.0 BaseItemTypes / WeaponTypes, 11 Dec). Name ->
# (notes line, {weapon field: 1.0 value}).
BASE_OVERRIDES_10 = {
    "Winged Spear": (1436, {"AttackRateBase": 1.6}),
    "Runeforged Winged Spear": (1436, {"AttackRateBase": 1.6}),
    "Soaring Spear": (1436, {"AttackRateBase": 1.6}),
    "War Spear": (1437, {"AttackRateBase": 1.55}),
    "Runeforged War Spear": (1437, {"AttackRateBase": 1.55}),
    "Swift Spear": (1437, {"AttackRateBase": 1.55}),
    "Flying Spear": (1437, {"AttackRateBase": 1.55}),
    "Crossblade Spear": (1437, {"AttackRateBase": 1.55}),
    "Seaglass Spear": (1438, {"AttackRateBase": 1.55, "CritChanceBase": 7.5}),
    "Akoyan Spear": (1438, {"AttackRateBase": 1.55, "CritChanceBase": 7.5}),
    "Construct Hammer": (1439, {"AttackRateBase": 1.3}),
    "Structured Hammer": (1439, {"AttackRateBase": 1.3}),
    "Fortified Hammer": (1439, {"AttackRateBase": 1.3}),
    "Plated Mace": (1440, {"AttackRateBase": 1.35}),
    "Marching Mace": (1440, {"AttackRateBase": 1.35}),
    "Runeforged Marching Mace": (1440, {"AttackRateBase": 1.35}),
    "Crown Mace": (1440, {"AttackRateBase": 1.35}),
    "Morning Star": (1441, {"AttackRateBase": 1.35}),
    "Runeforged Morning Star": (1441, {"AttackRateBase": 1.35}),
    "Warpick": (1442, {"AttackRateBase": 1.4}),
    "Runeforged Warpick": (1442, {"AttackRateBase": 1.4}),
    "Battle Pick": (1442, {"AttackRateBase": 1.4}),
    "Strife Pick": (1442, {"AttackRateBase": 1.4}),
    "Smithing Hammer": (1443, {"AttackRateBase": 1.4}),
    "Spiked Club": (1443, {"AttackRateBase": 1.4}),
    "Brigand Mace": (1443, {"AttackRateBase": 1.4}),
    "Jade Club": (1443, {"AttackRateBase": 1.4}),
    "Calescent Hammer": (1443, {"AttackRateBase": 1.4}),
    "Bandit Mace": (1443, {"AttackRateBase": 1.4}),
    "Molten Hammer": (1443, {"AttackRateBase": 1.4}),
    "Marauding Mace": (1443, {"AttackRateBase": 1.4}),
    "Akoyan Club": (1443, {"AttackRateBase": 1.4}),
    "Runeforged Spiked Club": (1444, {"AttackRateBase": 1.4}),
    "Slim Mace": (1445, {"AttackRateBase": 1.45}),
    "Runeforged Slim Mace": (1445, {"AttackRateBase": 1.45}),
    "Flared Mace": (1445, {"AttackRateBase": 1.45}),
    "Flanged Mace": (1445, {"AttackRateBase": 1.45}),
    "Felled Greatclub": (1446, {"AttackRateBase": 1.2}),
    "Runeforged Felled Greatclub": (1446, {"AttackRateBase": 1.2}),
    "Runemastered Felled Greatclub": (1446, {"AttackRateBase": 1.2}),
    "Studded Greatclub": (1447, {"AttackRateBase": 1.15}),
    "Runeforged Studded Greatclub": (1447, {"AttackRateBase": 1.15}),
    "Runemastered Studded Greatclub": (1447, {"AttackRateBase": 1.15}),
    "Forge Maul": (1448, {"AttackRateBase": 1.1}),
    "Runeforged Forge Maul": (1448, {"AttackRateBase": 1.1}),
    "Blacksmith Maul": (1448, {"AttackRateBase": 1.1}),
    "Anvil Maul": (1448, {"AttackRateBase": 1.1}),
    "Oak Greathammer": (1449, {"AttackRateBase": 1.05}),
    "Runeforged Oak Greathammer": (1449, {"AttackRateBase": 1.05}),
    "Runemastered Oak Greathammer": (1449, {"AttackRateBase": 1.05}),
    "Ironwood Greathammer": (1449, {"AttackRateBase": 1.05}),
    "Giant Maul": (1450, {"AttackRateBase": 1.0}),
    "Hefty Quarterstaff": (1451, {"AttackRateBase": 1.25}),
    "Skullcrusher Quarterstaff": (1451, {"AttackRateBase": 1.25}),
    "Barrier Quarterstaff": (1452, {"AttackRateBase": 1.3}),
    "Guardian Quarterstaff": (1452, {"AttackRateBase": 1.3}),
    "Aegis Quarterstaff": (1452, {"AttackRateBase": 1.3}),
    "Barbarous Quarterstaff": (1453, {"AttackRateBase": 1.3, "CritChanceBase": 13.0}),
    "Long Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Crackling Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Steelpoint Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Slicing Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Arcing Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Bladed Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Striking Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Bolting Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Razor Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Runeforged Long Quarterstaff": (1454, {"AttackRateBase": 1.35}),
    "Crescent Quarterstaff": (1455, {"AttackRateBase": 1.4}),
    "Smooth Quarterstaff": (1455, {"AttackRateBase": 1.4}),
    "Waxing Quarterstaff": (1455, {"AttackRateBase": 1.4}),
    "Lunar Quarterstaff": (1455, {"AttackRateBase": 1.4}),
    "Dreaming Quarterstaff": (1455, {"AttackRateBase": 1.4}),
    "Runeforged Crescent Quarterstaff": (1455, {"AttackRateBase": 1.4}),
    "Sinister Quarterstaff": (1456, {"AttackRateBase": 1.3, "CritChanceBase": 13.0}),
    "Gothic Quarterstaff": (1457, {"AttackRateBase": 1.3, "CritChanceBase": 13.0}),
    "Runeforged Gothic Quarterstaff": (1458, {"CritChanceBase": 13.0}),
    "Runemastered Gothic Quarterstaff": (1459, {"AttackRateBase": 1.5, "CritChanceBase": 13.0}),
    "Alloy Crossbow": (1465, {"AttackRateBase": 1.65}),
    "Blackfire Crossbow": (1466, {"AttackRateBase": 1.5}),
    "Bleak Crossbow": (1467, {"AttackRateBase": 1.55, "ReloadTimeBase": 1.0}),
    "Bombard Crossbow": (1468, {"AttackRateBase": 1.55}),
    "Cannonade Crossbow": (1469, {"AttackRateBase": 1.55}),
    "Construct Crossbow": (1470, {"AttackRateBase": 1.55}),
    "Dyad Crossbow": (1471, {"AttackRateBase": 1.55, "ReloadTimeBase": 0.8}),
    "Desolate Crossbow": (1472, {"AttackRateBase": 1.55, "ReloadTimeBase": 1.0}),
    "Elegant Crossbow": (1473, {"AttackRateBase": 1.55, "CritChanceBase": 8.5}),
    "Engraved Crossbow": (1474, {"ReloadTimeBase": 0.6}),
    "Gemini Crossbow": (1475, {"AttackRateBase": 1.55, "ReloadTimeBase": 0.8}),  # (RECHECK1: the 1.0 export WeaponTypes 800 ms; the notes said 1.1)
    "Painted Crossbow": (1476, {"ReloadTimeBase": 0.6}),
    "Piercing Crossbow": (1477, {"AttackRateBase": 1.55, "CritChanceBase": 8.5}),
    "Robust Crossbow": (1478, {"AttackRateBase": 1.45}),
    "Runeforged Bombard Crossbow": (1479, {"AttackRateBase": 1.55, "ReloadTimeBase": 0.75}),  # (RECHECK1: export 645 ms, 750 ms)
    "Runeforged Dyad Crossbow": (1480, {"AttackRateBase": 1.55, "ReloadTimeBase": 0.8}),
    "Runeforged Sturdy Crossbow": (1481, {"CritChanceBase": 5.0}),
    "Runemastered Dyad Crossbow": (1482, {"AttackRateBase": 1.55, "CritChanceBase": 10.0, "ReloadTimeBase": 0.5}),
    "Siege Crossbow": (1483, {"AttackRateBase": 1.55}),
    "Stout Crossbow": (1484, {"AttackRateBase": 1.45}),
    "Sturdy Crossbow": (1485, {"AttackRateBase": 1.45}),
    "Twin Crossbow": (1486, {"AttackRateBase": 1.55, "ReloadTimeBase": 0.8}),
    "Varnished Crossbow": (1487, {"ReloadTimeBase": 0.6}),
}


# (RECHECK1B, AUDIT81 A80-24) every 1.0 weapon base's whole weapon row (base damage by type, crit, APS, reload, range),
# from PoB's own exporter run on the 1.0 files (data/pob-data-1_0/game-27312575/Data/Bases) and checked against the 1.0
# export's WeaponTypes (data/snapshot-27312575): 361 of 371 bases match on DamageMin / DamageMax, APS, crit and reload; the
# other 8 have added (not converted) elemental damage from a hidden implicit on top of WeaponTypes' exact physical (Cultist /
# Adherent / Fanatic / Runeforged Zealot Bow chaos, Crackling / Arcing / Bolting Quarterstaff lightning), plus the two Energy
# Blades (no WeaponTypes row). One fix to the export: Runeforged Sturdy Crossbow writes LightningMax twice (230 from its 85%
# conversion, 67 from CrossbowImplicitLightningDamageUnique1); Lua keeps the last, the game has both: 297. Made by
# scratch/recheck1b/gen_weapons10.py. This replaces the flat TWO_HAND_DAMAGE_10 x 1.3/1.4 guess: 1.0 gives each base its own
# damage (Giant Maul 104-156, the guess 14% low; Engraved Crossbow 30-90, the guess 20% high).
WEAPON_BASES_10_FILE = Path(__file__).resolve().parents[1] / "data" / "weapon_bases_10.json"
_DAMAGE_KEY = re.compile(r"^[A-Z][a-z]+M(?:in|ax)$")


@functools.cache
def weapon_bases_10() -> dict[str, dict[str, float]]:
    return json.loads(WEAPON_BASES_10_FILE.read_text(encoding="utf-8"))["bases"]


# (ITEMS23, 17 Dec 2026; PARSE14's note) weapon base NAMES the 1.0 game holds as several rows with different damage / crit /
# speed / implicit (weapon_bases_10.json "variants", by BaseItemTypes id). PoB keeps one row per name (the last Lua block)
# and scores every item of that name on it; weapon_bases_10() keeps that same row. The offered uniques whose upgraded copy
# (base_variants: Verisium Anvil recipes, runeforging.json) sits on such a base are scored on PoB's kept row whichever row
# their recipe makes. Which rows each recipe makes: poe2db 17 Dec (weapon_bases_10.json "recipe_unique"; the game data
# has no link, checked: BaseItemTypes ids "...VerisiumUnique1-6", no upgrade table in game-27434897). Each recipe offers
# the player a choice of its unique's rows; PoB's kept (last) row is: Olrovasara: Mjolner's row (not offered,
# kept_row_is_its_own_10: an OVERCOUNT before); Mjolner: its plain Physical 54-91 row (its Lightning 85-403 + (40-60)%
# increased Lightning and its chain rows unoffered: an UNDERCOUNT for Lightning builds); Twisted Empyrean: its Cold 80% row
# (its 138-288 Physical row unoffered); Serle's Grit: its Runic Ward row (its 98-163 Physical row unoffered); Duality: its
# 78-129 Physical row (its 15% crit row unoffered); Quill Rain: its 44-81 / forking row (the better one). Modelling every
# row per recipe (base_variants.ROWS-style, with weapon damage / crit / speed) is the next step. Named here so a new one
# is seen (tests/test_items23_weapon_rows.py). (ITEMS24: done: base_variants.weapon_row_copies offers each copy once per
# row its own recipes make, the row carried as LedgerWeaponBase lines; kept_row_is_its_own_10 no longer filters offers.)
WEAPON_ROW_COPIES_10 = {
    "Duality": "Runemastered Warding Quarterstaff",
    "Mjolner": "Runemastered Torment Club",
    "Olrovasara": "Runemastered Torment Club",
    "Quill Rain": "Runeforged Shortbow",
    "Serle's Grit": "Runeforged Kalguuran Forgehammer",
    "Twisted Empyrean": "Runemastered Aberrant Sledge",
}


@functools.cache
def weapon_rows_10(name: str) -> dict[str, dict]:
    """{BaseItemTypes id: its row} for a weapon base name the 1.0 game holds as several rows; {} for a one-row name."""
    return json.loads(WEAPON_BASES_10_FILE.read_text(encoding="utf-8")).get("variants", {}).get(name, {})


# (ITEMS26, from MECHR26's unread list: its local_weapon_implicit_hidden_added_*_lightning_damage rows) One-row weapon bases
# whose row in PoB's 1.0 overlay is WRONG, so the overlay path (base_10 returns PoB's row as it is) scored them on it:
# Runeforged Sturdy Crossbow (Gatecrasher's anvil base, FourCrossbowVerisium3) is written "LightningMin = 25,
# LightningMax = 230, LightningMax = 67" (overlay Bases/crossbow.lua: the converted row's 230 and the hidden implicit
# CrossbowImplicitLightningDamageUnique1's added maximum 67 written as two keys; Lua keeps the last, so 25-67 where the
# game gives 25-297: weapon_bases_10.json, from WeaponTypes DamageMin 30 / DamageMax 271 + the hidden 0-67). The only
# duplicated damage key in the overlay's Bases (checked: every Bases/*.lua for "<Type>Max = N, <Type>Max"). A copy on one
# of these takes weapon_bases_10's whole row as LedgerWeaponBase lines (base_variants.weapon_row_copies). FOR pbexport-8:
# the regen's duplicate key.
OVERLAY_ROW_WRONG_10 = frozenset({"Runeforged Sturdy Crossbow"})


def overlay_row_fix_10(name: str) -> dict | None:
    """The game's whole weapon row for an OVERLAY_ROW_WRONG_10 base while PoB's 1.0 overlay is the data in use; else None."""
    from builder.pob import data10

    if name not in OVERLAY_ROW_WRONG_10 or not rules10.on() or not data10.active():
        return None
    return weapon_bases_10().get(name)


def kept_row_is_its_own_10(unique: str, base: str) -> bool:
    """(ITEMS23) False when PoB would score `unique`'s upgraded copy on `base` with a row another unique's recipe makes
    (PoB keeps the LAST row of a name; each row's recipe unique: weapon_bases_10.json "recipe_unique", poe2db 17 Dec).
    Olrovasara's Runemastered Torment Club is the one case: PoB's kept row (Physical 54-91, FourOneHandMace13VerisiumUnique6)
    is Mjolner's, Olrovasara's own rows are Cold 44-209 / Physical 44-73 x2, so the copy was scored on a row the game can't
    make for it (an OVERCOUNT of ~24% base damage over its Physical rows): not offered until weapon rows are modelled per
    recipe (ROWS-style, as base_variants does for armour). True for a one-row base, an unowned row, or under 0.5."""
    from builder import rules10

    rows = weapon_rows_10(base)
    if not rules10.on() or not rows:
        return True
    owner = list(rows.values())[-1].get("recipe_unique")
    return owner is None or owner == unique


def base_overrides_10() -> dict[str, dict[str, float]]:
    """{base name: {weapon field: 1.0 value}} under 1.0 (empty under 0.5): the one table both our base code and the
    engine's base reads use. A base in the 1.0 export takes its whole 1.0 weapon row (weapon_bases_10), which carries
    every damage type it deals: a damage type its 0.5 row had and its 1.0 row lacks is cleared by the readers (Moon
    Dagger's 0.5 cold: DaggerImplicitColdDamage1 is replaced in 1.0 by DaggerImplicitLunarisBoosted1); BASE_OVERRIDES_10
    (the notes' lines) fills the bases the export lacks."""
    from builder import rules10

    if not rules10.on():
        return {}
    table = {name: dict(values) for name, (_, values) in BASE_OVERRIDES_10.items()}
    for name, row in weapon_bases_10().items():
        table[name] = {**table.get(name, {}), **row}
    return table


def full_weapon_row_10(over: dict) -> bool:
    """An override carrying base damage is a whole row: the base's other damage types are cleared."""
    return any(_DAMAGE_KEY.match(k) for k in over)


# (R10 UNIQ10) the ledger entry uniq10-rally's replacement for "Rallies for (10-12)% of Weapon Damage" (a test keeps
# the two equal)
RALLY_STANDIN_10 = "Allies in your Presence gain added Attack Damage equal to (10-12)% of your Main Hand Weapon's Damage"
# (ITEMS14, A67-286) the added lines that are the tool's own stand-ins, kept on a base the 1.0 export holds (implicit_10)
IMPLICIT_STANDINS_10 = frozenset({RALLY_STANDIN_10})
# (ITEMS14, AUDIT92 A67-287) ledger entries whose PoB wording implicit_10 adds after a base's 1.0 implicit line that PoB's
# 0.5 parser can't read (a rare's base implicit gets no ledger pass; a unique's line gets it in Context.corrected_raw)
IMPLICIT_LEDGER_10 = frozenset({"items14-surpassing-pierce", "items14-projectile-attacks-chain",
                                "items15-bolts-pierce"})  # (ITEMS15: Piercing / Elegant Crossbow, bolts only: POE2T26020-26030)
# (ITEMS25, FIXUP9 17 Dec, an UNDERCOUNT) on the 1.0 overlay a base's implicit is already the game's "Rallies for (10-12)%
# of Weapon Damage" (Commander Sword, Imperial Sword: overlay sword.lua), which PoB's parser can't read, and base_10's
# overlay branch added only IMPLICIT_LEDGER_10's stand-ins: a rare Commander Sword's Rally read 0 for its allies. Off the
# overlay implicit_10 already adds RALLY_STANDIN_10 (BASE_IMPLICITS_10), so the rally entry joins the overlay's set only
OVERLAY_LEDGER_10 = IMPLICIT_LEDGER_10 | {"uniq10-rally"}


def _ledger_standins_10(text: str, ids: frozenset[str] = IMPLICIT_LEDGER_10) -> str:
    """`text` (a base's implicit lines) with the stand-in of the ledger entries `ids` (IMPLICIT_LEDGER_10's by default)
    after each line those entries translate."""
    from builder.ledger import item_lines, translate

    if not text:
        return text
    out = []
    for line in text.split("\n"):
        out.append(line)
        got = translate(line)
        if got and got[0].id in ids:
            out += [x for x in item_lines(got[1]) if x not in text.split("\n")]
    return "\n".join(out)


# (R10 ITEMS1) 1.0's base implicit changes the notes give (1.0.0 lines 1530, 1533, 1534, 1548, 1552, 1553; in no R10
# queue): (base name or "*" for every base of the type, the type) -> [(0.5 implicit line, 1.0 line)]. "Existing items are
# unaffected" on the quivers: a 1.0 base is the new text. 1.0 also allows up to 6 Charm Slots (line 558, MECHC1's row;
# PoB's engine has 3: FOR MECHC103 / the engine)
BASE_IMPLICITS_10 = {
    # (ITEMS4, the manager's 11 Dec 18:55 ruling, revised on live evidence: THE LIVE GAME OUTRANKS THE EXPORT here) the
    # headline is note line 1534's (1-2): RESEARCH110 (18:44) fetched 340 live 1.0 belts, 0 show 3 Charm Slots (all fetched
    # say "Has 2 Charm Slots"), and the trade site's own stat data gives the line's range as 1-2. The 1.0 export's
    # "Has (1-3) Charm Slot" (data/pob-data-1_0/game-27327997 Bases/belt.lua, 17 belts; 4 new Genesis bases "Has 1 Charm
    # Slot") is the other reading, a labelled row (CHARM_SLOTS_OTHER_10, _charm_slot_rows): possible on higher-level
    # bases, UNVERIFIED (0 of 340 listings, item level <= 53, 5 of 17 belt types seen). (ITEMS3's d18b9e9c8 had made the
    # export's (1-3) the headline at the 18:25 ruling.)
    ("*", "Belt"): [("Has (1-3) Charm Slot", "Has (1-2) Charm Slot")],
    ("Fine Belt", "Belt"): [("Flasks gain 0.17 charges per Second", "Flasks gain (0.25-0.33) charges per Second")],
    ("Rawhide Belt", "Belt"): [("(20-30)% increased Life Recovery from Flasks", "(30-40)% increased Life Recovery from Flasks")],
    ("Linen Belt", "Belt"): [("(20-30)% increased Mana Recovery from Flasks", "(30-40)% increased Mana Recovery from Flasks")],
    ("Serrated Quiver", "Quiver"): [("Attacks have (20-30)% chance to cause Bleeding",
                                     "Attacks have (15-20)% chance to Maim on Hit")],
    ("Toxic Quiver", "Quiver"): [("(20-30)% chance to Poison on Hit with Attacks",
                                  "(15-25)% increased Magnitude of Poison you inflict")],
    # (lines 1460-1464: MECHBC1's FOR; r10_mechb3.rain_projectiles reads the Rain line) crossbows; None: a new implicit on a
    # base that had none (added). Blackfire's new 6-36 Fire damage (line 1463) is a weapon-damage change: WAITS-1.0-DATA
    **{(n, "Crossbow"): [("Loads an additional bolt", "Rain Skills fire an additional Projectile")]
       for n in ("Dyad Crossbow", "Twin Crossbow", "Gemini Crossbow")},
    # (RECHECK6, 11 Dec: GGG's 11 Dec note edit, checked against the 1.0 export 27312575 BaseItemTypes Implicit_Mods and
    # PoB's 1.0 overlay Bases/crossbow.lua, whose wording is used) Construct / Desolate: Cooldown Recovery, NOT an extra
    # bolt (an OVERCOUNT of a bolt a magazine before); Bleak: the export keeps "Loads an additional bolt"
    # (CrossbowImplicitAdditionalAmmo1) though the notes list it with the Cooldown ones: the game data kept (UNVERIFIED
    # against live listings); Varnished / Engraved: a bolt (new; an UNDERCOUNT before)
    **{(n, "Crossbow"): [(None, "(15-25)% increased Cooldown Recovery Rate")]
       for n in ("Construct Crossbow", "Desolate Crossbow")},
    **{(n, "Crossbow"): [(None, "Loads an additional bolt")]
       for n in ("Bleak Crossbow", "Varnished Crossbow", "Engraved Crossbow")},
    ("Alloy Crossbow", "Crossbow"): [(None, "(10-15)% reduced Movement Speed Penalty from using Skills while moving")],
    **{(n, "Crossbow"): [("(20-30)% chance to Pierce an Enemy", "Bolts Pierce 1 additional target")]  # (ITEMS14: the export's wording, which implicit_10 now gives; PoB reads neither: ITEMS15's ledger items15-bolts-pierce adds its PoB wording)
       for n in ("Piercing Crossbow", "Elegant Crossbow")},
    # (RECHECK6) Blackfire: "20% more Ignite duration" (the export's local_blackfire_implicit_ignite_duration_+%_final 20;
    # its other stat, 35% of base damage as Fire, is the weapon's damage row), not 30-40% Ignite Magnitude (an OVERCOUNT
    # before); Trarthan Cannon: 25-35% (was 15-25: an UNDERCOUNT)
    ("Blackfire Crossbow", "Crossbow"): [(None, "20% more Ignite duration")],
    ("Trarthan Cannon", "Crossbow"): [(None, "(25-35)% increased Cooldown Recovery Rate for Grenade Skills")],
    # (RECHECK6; GGG's 11 Dec bow / quarterstaff / spear implicits, new items only: the export's rows in the overlay's
    # wording; 0.5's lines replaced where there were any, PoB 0.5 Bases)
    **{(n, "Bow"): [("50% reduced Projectile Range", "Bow Rain Skills fire 50% increased number of Projectiles")]
       for n in ("Artillery Bow", "Obliterator Bow")},
    ("Tribal Bow", "Bow"): [(None, "Targets can be affected by +1 of your Poisons at the same time")],
    ("Double Limb Bow", "Bow"): [(None, "Repeatable Attacks have (20-25)% chance to Repeat an additional time")],
    ("Heavy Bow", "Bow"): [(None, "Mark Skills have +1 to Limit")],
    **{(n, "Staff"): [(None, "Freeze you inflict can be Consumed +1 times before being removed")]
       for n in ("Crescent Quarterstaff", "Lunar Quarterstaff")},
    **{(n, "Staff"): [(None, "Fissures Branch an additional time")] for n in ("Slicing Quarterstaff", "Razor Quarterstaff")},
    **{(n, "Staff"): [(None, "50% increased Broken Stance Magnitude")]
       for n in ("Smooth Quarterstaff", "Dreaming Quarterstaff")},
    **{(n, "Spear"): [(None, "Final Strikes can be performed twice in succession")] for n in ("Forked Spear", "Pronged Spear")},
    **{(n, "Spear"): [(None, "Strikes are Ancestrally Boosted, no more than once every 6 seconds")]
       for n in ("Seaglass Spear", "Akoyan Spear")},
    **{(n, "Spear"): [(None, "(15-20)% of Blood Loss on enemies Leeched as Life on Killing Blow")]
       for n in ("Bladed Spear", "Sword Spear")},
    ("Striking Spear", "Spear"): [(None, "+20 to Spirit")],
    ("Helix Spear", "Spear"): [(None, "Physical Damage with Hits is Lucky")],
    # (lines 1496-1502, maces; 1497 is MECHB3's row, 1500-1501 MECH-A's: those lanes read the lines, the bases are here)
    **{(n, "One Hand Mace"): [(None, "25% increased Melee Strike Range with this weapon")]
       for n in ("Spiked Club", "Runeforged Spiked Club")},
    **{(n, "One Hand Mace"): [(None, "(20-25)% chance for Empowered Slams to cause an Aftershock")]
       for n in ("Plated Mace", "Marching Mace", "Runeforged Marching Mace", "Crown Mace")},
    ("Brigand Mace", "One Hand Mace"): [(None, "Hits Break (15-25) Armour")],
    ("Marauding Mace", "One Hand Mace"): [(None, "Hits Break (150-250) Armour")],
    ("Morning Star", "One Hand Mace"): [(None, "(15-20)% chance to Sunder Fully Broken Armour on Hit")],
    **{(n, t): [("40% chance to Daze on Hit", "25% chance for Slam Skills to create Jagged Ground")]
       for n, t in (("Construct Hammer", "One Hand Mace"), ("Fortified Hammer", "One Hand Mace"))},
    **{(n, t): [("Always Hits", "Generate 1 Glory when you kill an enemy")]
       for n, t in (("Jade Club", "One Hand Mace"), ("Akoyan Club", "One Hand Mace"))},
    # (R10 UNIQ10) the Commander Sword's 1.0 implicit (game 27312575 Mods 1829 / 1830 SwordImplictRallyAura1 / 2;
    # data/pob-data-1_0 Bases/sword.lua 134; PoB 0.5's base has none). The Imperial Sword carries it too (sword.lua 231)
    # but isn't in 0.5's base list. PoB reads no "Rallies" line and a rare's implicit gets no ledger pass (only uniques'
    # lines do: Context.corrected_raw), so the ledger entry uniq10-rally's PoB form follows it as a stand-in line, as a
    # unique's corrected text carries its stand-ins (allies in your Presence: minions; the wielder gains nothing)
    ("Commander Sword", "One Hand Sword"): [(None, "Rallies for (10-12)% of Weapon Damage"),
                                            (None, RALLY_STANDIN_10)],
}


# (GAP2 G2-04; 1.0.0 line 1432 "Targes now grant Parry instead of Raise Shield") the Targes: every base named "... Targe"
# (PoB's 41, their Runeforged / Runemastered forms included), a base whose class is Targe(s) (shieldClass, from 1.0 data),
# and the Venerable Defender family (Armour/Evasion, RESEARCH101 shield-class-split-1-0-r101.md: Targe by defence type,
# MEDIUM, RE-CHECK at the 1.0 ItemClasses).
TARGE_PARRY_10 = ("Grants Skill: Raise Shield", "Grants Skill: Parry")
TARGE_NAMES_10 = frozenset({"Venerable Defender"})


def is_targe_10(base: dict) -> bool:
    name = str(base.get("name") or "")
    for prefix in ("Runeforged ", "Runemastered "):
        name = name[len(prefix):] if name.startswith(prefix) else name
    return (base.get("shieldClass") in ("Targe", "Targes") or base.get("type") in ("Targe", "Targes")
            or (is_shield(base.get("type")) and (name.endswith(" Targe") or name in TARGE_NAMES_10)))


# (R10 ITEMS14, the manager 13 Dec 07:06) The 1.0 implicit of every base the export's Bases files hold (AUDIT92 A67-289:
# no ring, claw or jewel files there, so those keep their 0.5 implicit; the 29 rings checked against live are unchanged)
# from the 1.0 export (builder/data/base_implicits_10.json,
# tools/gen_base_implicits10.py: PoB's 0.5 Bases/*.lua against the export game-27335028's, the game's own files). Before,
# with the PoB data overlay off (current.txt held until release day), GameData.bases were 0.5's plus the notes' swaps
# above, so 189 bases kept a 0.5 implicit: Assassin Garb's "5% increased Movement Speed" (gone in 1.0) let a build pass
# THE USER's 25% movement-speed floor falsely (an OVERCOUNT), Artillery Bow / Greatbow had each other's lines, Revered
# Vestments kept "+1% to all Maximum Elemental Resistances" (1.0: "Immune to Curses"), the 1.0 spears / maces / daggers'
# new implicits were missing (Helix Spear's "Physical Damage with Hits is Lucky": an UNDERCOUNT). With the overlay on,
# GameData.bases already hold the export's text, so this changes nothing there. Second source: poe.ninja's 13 Dec unique
# listings show the export's implicit on every base checked (scratch/items14/stale.md: Artillery Bow, Greatbow, Heavy
# Belt, Revered Vestments, Assassin Garb, Helix Spear, Forked Spear) and poe2db's base pages (Heavy Belt, Revered
# Vestments). The swaps above still apply after it (the live game outranks the export: belts' (1-2) Charm Slots), an
# added line only when the export lacks it.
_IMPLICITS_10: dict | None = None
_TAG_ONLY = re.compile(r"\{[^}]*\}")


def implicits_table_10() -> dict:
    """builder/data/base_implicits_10.json ({"0.5": {name: text}, "1.0": {...}, "renames": {0.5 name: 1.0 name}})."""
    global _IMPLICITS_10
    if _IMPLICITS_10 is None:
        import json
        from pathlib import Path

        path = Path(__file__).resolve().parents[1] / "data" / "base_implicits_10.json"
        from builder import live_build

        table = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"0.5": {}, "1.0": {}}
        _IMPLICITS_10 = live_build.with_changes(path.name, table)
    return _IMPLICITS_10


def export_implicit_10(name: str | None) -> tuple[bool, str | None]:
    """(the export holds this base, its 1.0 implicit text or None): by name, else by the export's rename of it."""
    table = implicits_table_10()
    new = table.get("1.0", {})
    for key in (name, table.get("renames", {}).get(name)):
        if key and key in new:
            return True, _pob_grant_names(new[key])
    return False, None


GRANT_LINE = re.compile(r"^((?:\{[^}]*\})*Grants? Skill: (?:Level \S+ )?)(.+?)\s*$")


def _pob_grant_names(text: str | None) -> str | None:
    """(ITEMS14) With PoB's 0.5 data (the overlay off) a renamed skill in a "Grants Skill" line takes its 0.5 name, the
    only one 0.5 PoB's skill table knows (renames_1_0.yaml): Perching Staff's "Spiralling Conspiracy" (1.0's spelling)
    stays "Spiraling Conspiracy", or the grant goes unread and The Raven's Flock loses its skill (test_cov66). With the
    overlay on the 1.0 name stands. A skill new in 1.0 (Frigid Wand's Shard of Winter) has no 0.5 name: left as it is."""
    from builder import renames10
    from builder.pob import data10

    if not text or data10.active():
        return text
    out = []
    for line in text.split("\n"):
        m = GRANT_LINE.match(line)
        old = m and renames10.old_name(m.group(2))
        out.append(m.group(1) + old if old else line)
    return "\n".join(out)


def implicit_10(base: dict) -> dict:
    """A base with its 1.0 implicit lines (the 1.0 export's, then BASE_IMPLICITS_10; a Targe's Parry); 0.5 and others:
    as it is."""
    if not rules10.on():
        return base
    held, text = export_implicit_10(base.get("name"))
    text = (text or "") if held else (base.get("implicit") or "")
    swaps = BASE_IMPLICITS_10.get(("*", base.get("type")), []) + BASE_IMPLICITS_10.get((base.get("name"), base.get("type")), [])
    if is_targe_10(base):
        swaps = swaps + [TARGE_PARRY_10]
    for old, new in swaps:
        if old is None and held and new not in IMPLICIT_STANDINS_10:
            # (ITEMS14, AUDIT92 HOLD A67-286, an OVERCOUNT) the 1.0 export holds the base: its text IS the 1.0 implicit,
            # so a notes row's added line would be a second copy in other words (Morning Star's "... on hit" / "... on
            # Hit", both summed by conditions.SUNDER_ON_HIT; Brigand / Marauding Mace's "Breaks N Armour on Hit" /
            # "Hits Break N Armour"; the Plated Mace family's Aftershock lines). Only the tool's own stand-ins, which
            # PoB reads in place of a line it can't, still go on
            continue
        if old is None:
            # (R10 UNIQ10, AUDIT82 R1) an added line the base already carries isn't added again: under the PoB 1.0
            # overlay (data10) the Commander Sword's base implicit already IS "Rallies for (10-12)% of Weapon Damage"
            # (pob-data-1_0 Bases/sword.lua 134), and a second Rally stand-in from the same item would be SUMMED by PoB
            # (CalcOffence 825). The overlay brings data only (no ModCache), so PoB still can't read "Rallies": the
            # stand-in is still added, once
            if new in text.split("\n"):
                continue
            text = (text + "\n" + new) if text else new
        else:
            text = text.replace(old, new)
    text = _ledger_standins_10(text)
    if text == (base.get("implicit") or ""):
        return base  # (nothing changed: as it is)
    return {**base, "implicit": text or None}


def _base_lines(text: str | None) -> list[str]:
    return [line for line in (text or "").split("\n") if line.strip()]


_HEADER = re.compile(r"^(?:Rarity|Variant|Selected Variant|Selected Variant Group|Base Variant|Selected Base Variant|"
                     r"Requires|League|Source|Quality|Sockets|LevelReq|Radius|Limited to|Item Level|Has Alt Variant|"
                     r"Selected Alt Variant)\b|^\{base:[\d,]+\}")


def _header_end(lines: list[str]) -> int | None:
    """The index after a PoB unique text's header (its Rarity line, name, base, then Variant / League / LevelReq / ...
    and {base:N} base-name lines), where its "Implicits:" line goes; None for a text too short to have one."""
    k = 1 if lines and lines[0].startswith("Rarity:") else 0
    k += 2  # (the name and base lines)
    if len(lines) < k:
        return None
    while k < len(lines) and _HEADER.search(lines[k]):
        k += 1
    return k


def unique_implicits_10(unique: dict, moves: dict | None = None) -> dict:
    """(ITEMS14) A unique's base implicit lines rebuilt from the 1.0 export (implicit_10's note): in its "Implicits: N"
    block, a line that is one of its base's 0.5 implicit lines and not a 1.0 one is dropped, and each 1.0 line its base
    lacks is put first, tagged {base:N} for the base variants it belongs to (PoB's base-variant rows: "{base:N}<name>").
    The unique's own implicit lines (granted skills, its own implicits) are kept as they are. `moves`: BASE_MOVES_10's
    {0.5 base: 1.0 base} for the unique. 0.5, an unknown base, or a base whose implicit carries variants: as it is."""
    if not rules10.on() or not unique.get("raw"):
        return unique
    lines = unique["raw"].split("\n")
    start = next((k for k, line in enumerate(lines) if line.startswith("Implicits:")), None)
    if start is None:
        # (ITEMS16, an UNDERCOUNT: a unique whose PoB text has no "Implicits:" line, its 0.5 base having none, lost its
        # base's new 1.0 implicit: Lioneye's Glare's Heavy Bow "Mark Skills have +1 to Limit", Matsya, Nebuloch,
        # Collapsing Horizon, The Fallen Formation; every one on its live listings, poe.ninja 13 Dec) an empty
        # "Implicits: 0" block after the text's header, so the lines below go in as for any other unique
        start = _header_end(lines)
        if start is None:
            return unique
        lines = lines[:start] + ["Implicits: 0"] + lines[start:]
    try:
        count = int(lines[start].split(":")[1])
    except ValueError:
        return unique
    moves = moves or {}
    variants = {}
    for line in lines[:start]:
        found = re.match(r"^\{base:(\d+)\}(.+)$", line)
        if found:
            variants[found.group(1)] = found.group(2).strip()
    if not variants:
        variants = {"": str(unique.get("base") or "")}
    table = implicits_table_10()
    old_of, new_of = {}, {}
    for key, name in variants.items():
        held, new = export_implicit_10(moves.get(name, name))
        old = table.get("0.5", {}).get(name)
        if not held or "{variant" in (new or "") or "{variant" in (old or ""):
            return unique
        strip = lambda text: [_TAG_ONLY.sub("", x).strip() for x in _base_lines(text)]  # noqa: E731
        old_of[key], new_of[key] = set(strip(old)) - set(strip(new)), _base_lines(new)
    shape = lambda text: re.sub(r"\(?-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?\))?", "#", text.lower())  # noqa: E731
    block = lines[start + 1:start + 1 + count]
    kept, have = [], {key: set() for key in variants}
    full = {key: {shape(x) for x in strip(table.get("0.5", {}).get(name))} for key, name in variants.items()}
    carried = {key: False for key in variants}
    for line in block:
        tags = _TAGS.match(line).group(1)
        text = _TAG_ONLY.sub("", line).strip()
        found = re.search(r"\{base:([\d,]+)\}", tags)
        keys = [k for k in found.group(1).split(",") if k in variants] if found else list(variants)
        for k in keys:
            carried[k] = carried[k] or shape(text) in full[k]
        keep = [k for k in keys if text not in old_of[k]]
        if keys and not keep:
            continue  # (a 0.5 base implicit 1.0 removed or renumbered)
        if found and len(keep) < len(keys):  # (kept on some base variants only: Runemastered Assassin Garb's Movement Speed)
            line = line.replace(found.group(0), "{base:" + ",".join(keep) + "}")
            keys = keep
        for k in keys:
            have[k].add(shape(text))  # (a line of the same shape, e.g. the unique's own (1-2) Charm Slots: kept, not doubled)
        kept.append(line)
    # A 1.0 base line is added only where the unique carried its base's 0.5 implicit (replacing it), or where the base
    # had none in 0.5 (a new 1.0 implicit: Helix Spear's Lucky, the Final Strike spears); never a base skill grant the
    # unique left out (Shrine Sceptre's Purity of Lightning, Frigid Wand's Shard of Winter: not on those uniques live).
    adds: dict[str, list[str]] = {}
    for key, new in new_of.items():
        bare = not _base_lines(table.get("0.5", {}).get(variants[key]))
        for line in new:
            if shape(_TAG_ONLY.sub("", line).strip()) in have[key]:
                continue
            if carried[key] or (bare and not line.startswith("Grants Skill")):
                adds.setdefault(line, []).append(key)
    added = []
    for line, keys in adds.items():
        tag = "" if keys == list(variants) or keys == [""] else "{base:" + ",".join(keys) + "}"
        # (ITEMS14, A67-287) PoB's wording of a 1.0 line its 0.5 parser can't read follows it, with the same tag: PoB's
        # gaps hold the 0.5 text, so Context.corrected_raw's ledger pass never sees this line
        added += [tag + x for x in _ledger_standins_10(line).split("\n")]
    # (and after a kept implicit line: PoB's gaps rows hold no implicit lines, e.g. Drillneck's Pierce line)
    kept = [x for line in kept for x in [line] + [
        _TAGS.match(line).group(1) + extra for extra in _ledger_standins_10(_TAG_ONLY.sub("", line).strip()).split("\n")[1:]
        if extra not in {_TAG_ONLY.sub("", k).strip() for k in kept}]]
    if not added and kept == block:
        return unique
    out = lines[:start] + [f"Implicits: {len(added) + len(kept)}"] + added + kept + lines[start + 1 + count:]
    return {**unique, "raw": "\n".join(out)}


# (R10 ITEMS1; 1.0.0 line 1434) "Two-handed Martial Weapons now deal roughly 1.3 times the damage of a One-handed Martial
# Weapon (previously roughly 1.4 times) ... Quarterstaves, Two-hand Maces, and Crossbows". (RECHECK1B, AUDIT81 A80-24)
# The flat x 1.3/1.4 that stood in for it is gone: each base's 1.0 damage comes from the export (weapon_bases_10 above),
# set as absolute values, so it holds whether PoB's data is 0.5's or the 1.0 overlay (a factor was applied twice on the
# overlay: once by the bridge, again here on a dump the bridge had already scaled). The type list stays for the
# two-hand added-damage rows (line 1435).
TWO_HAND_MARTIAL_10 = ("Two Hand Mace", "Crossbow")  # and Staff bases of subType Warstaff (the Quarterstaves)


def two_hand_martial_10(base_type: str | None, sub_type: str | None) -> bool:
    return base_type in TWO_HAND_MARTIAL_10 or (base_type == "Staff" and sub_type == "Warstaff")


def base_10(base: dict, pob10: bool | None = None) -> dict:
    """A base with its 1.0 weapon numbers (base_overrides_10: a whole 1.0 row clears the damage types it lacks),
    implicits (BASE_IMPLICITS_10) and shield class (shield_base_10); 0.5: as it is.
    (PBEXPORT2, the manager's ruling 11 Dec 12:13) pob10: PoB's data is the 1.0 overlay (builder.pob.data10.active(), the
    same decision that sets the bridge's BRIDGE_POB_DATA_10; asked here when None). Our game-data dump is then read from
    PoB under the overlay, whose weapon bases already carry 1.0's speed / crit / reload and base damage from the game
    files, so the table is not applied again (the game files win where they differ: Gemini
    Crossbow reload, Runeforged Bombard Crossbow rate / reload). (AUDIT83 A80-27) Nor are the notes' implicits
    (implicit_10): the overlay's bases carry the game files' own 1.0 implicit lines (and, from gemmap-1 d348945ae, the
    shields' / targes' / traps' "Grants Skill:" lines), so implicit_10's added rows would give a Spiked Club its strike
    range twice, a Bleak Crossbow a second bolt, a Plated Mace two Aftershock lines. Shield class as before."""
    if pob10 is None:
        from builder.pob import data10

        pob10 = data10.active()
    if pob10:
        # (ITEMS15, the manager 13 Dec 16:25, an UNDERCOUNT) the overlay's base implicit is the export's 1.0 wording,
        # which PoB's parser (the overlay brings data, no ModCache) can't read either: Penetrating Quiver's "+100%
        # Surpassing chance to Pierce a target", the Warden / Guardian / Protector Bows' "Projectile Attacks have
        # (25-35)% chance to Chain" read 0. IMPLICIT_LEDGER_10's PoB wording goes after them here too (a rare's base
        # implicit gets no other ledger pass; a unique's gets unique_implicits_10's, on both paths)
        if rules10.on() and base.get("implicit"):
            text = _ledger_standins_10(base["implicit"], OVERLAY_LEDGER_10)  # (ITEMS25: + the Rally stand-in)
            if text != base["implicit"]:
                base = {**base, "implicit": text}
        return shield_base_10(live_implicit_10(base))
    over = base_overrides_10().get(base.get("name"))
    if over and isinstance(base.get("weapon"), dict):
        weapon = dict(base["weapon"])
        if full_weapon_row_10(over):
            weapon = {k: (0 if _DAMAGE_KEY.match(k) else v) for k, v in weapon.items()}
        base = {**base, "weapon": {**weapon, **over}}
    return shield_base_10(live_implicit_10(implicit_10(base)))


# (ITEMS21) Bases whose drop implicit the live game shows other than PoB's 1.0 base row: name -> (PoB's, live). PoB's
# 1.0 Bases/sword.lua writes itemBases["Montante"] TWICE (line 411: "(15-20)% increased Area of Effect for Attacks";
# line 451: "Bejewelled"), the second overwriting the first; the game has two Montante rows too (27404403 BaseItemTypes
# FourTwoHandSword13, Implicit_Mods SwordImplicitAttackAreaOfEffect1, and FourTwoHandSword17, the Bejewelled one). Live
# (trade 16 Dec ~10:54, scratch/items21/trade22.json): 10,000 non-unique Montantes listed, the 4 cheapest fetched all
# carry "(15-19)% increased Area of Effect for Attacks" and no jewel socket. So a dropped (rare) Montante is the AoE one:
# with "Bejewelled" it lost its AoE line (an UNDERCOUNT) and, from rares.bejewelled_sockets, took a jewel socket in place
# of its two rune sockets (OVER / UNDER). Which item uses the Bejewelled Montante row: UNVERIFIED (no unique seen).
LIVE_IMPLICITS_10 = {"Montante": ("Bejewelled", "(15-20)% increased Area of Effect for Attacks")}


def live_implicit_10(base: dict) -> dict:
    """(ITEMS21) LIVE_IMPLICITS_10's correction of a base's implicit under the 1.0 rules; others as they are; then
    (ITEMS26) PARRY_BASES_10's Parry grant."""
    fix = LIVE_IMPLICITS_10.get(base.get("name")) if rules10.on() else None
    if fix is not None and (base.get("implicit") or "") == fix[0]:
        base = {**base, "implicit": fix[1]}
    return parry_grant_10(base)


# (ITEMS26; GEMR24 / GEMR25, an UNDERCOUNT for every Parry build on these bases) 1.0 bases that grant Parry through a
# stat implicit: game-27464856 BaseItemTypes Implicit_Mods: Flourished Longsword (FourTwoHandSword7) and Balanced
# Longsword (FourTwoHandSword7Endgame) carry SwordImplicitGrantsTwoHandParry1 (local_grants_skill_parry_two_handed_sword
# 1), Parrying Dagger (FourDagger11) DaggerImplicitGrantsOffHandParry1 (local_grants_skill_parry_dagger_if_offhand 1);
# poe2db's three base cards show "Grants Skill: Parry" (read 17 Dec). Neither stat has a description or a
# ModGrantedSkills row, so PoB's 1.0 export writes no implicit (overlay Bases/sword.lua 353 / 500, dagger.lua 111:
# implicitModTypes {}) and the tool's base_implicits_10.json has none either: no Parry, so no parry plan, no Parried
# debuff, no Parried consumer (Eviscerate) on them. The game grants its OWN Parry per weapon (GrantedEffects
# ParrySwordTwoHandPlayer / ParryDaggerPlayer); PoB's 1.0 data has only the buckler's ParryPlayer, which stands in:
# the same Parried debuff (all carry base_skill_applies_parry), but its own hit is the buckler's: 171% at level 20
# against 145% (two-hand sword) / 87% (dagger) (GrantedEffectStatSetsPerLevel BaseMultiplier 7100 / 4500 / -1300), plus
# added damage per 5 shield armour / evasion (0 with no shield: none is worn with these): shield_skill_level_10 scales
# the hit to the weapon's own table (PARRY_WEAPON_MULT_10) with a Damage MORE, a labelled row. The dagger grants it only
# in the off hand (its stat's "if_offhand"; ActiveSkillTypes OnlyGrantedFromOffhand): rares.rare_text drops it elsewhere.
# STILL AN UNDERCOUNT TODAY (real PoB POE2T31666): PoB lists the granted Parry but DISABLES it, because ParryPlayer's
# statSet carries baseFlags shieldAttack (CalcActiveSkill 500: a Shield must be in Weapon 2), and the parry plan skips
# disabled skills. The grant is the game's and the scaling is ready; PoB needs the weapon's own Parry
# (ParrySwordTwoHandPlayer / ParryDaggerPlayer in the overlay) or a bridge hook clearing shieldAttack for these
# carriers: routed (FOR pbexport-8 / the engine; tests/test_items26_parry_bases.py's tripwire fires when it lands).
# The one-hand swords' display-only off-hand Parry (SwordImplicitDisplayOffHandParry1, 23 bases) stays out, as PBEXPORT2
# left it (tools/pbexport/regen_pob_data.py DISPLAY_SKILLS_LEFT_OUT): PoB can't hold it to the off hand on a sword that
# can be wielded in either. FOR pbexport: adding ParrySwordTwoHandPlayer / ParryDaggerPlayer to the overlay would end the
# stand-in.
PARRY_GRANT_10 = "Grants Skill: Parry"
PARRY_BASES_10 = {"Flourished Longsword": "any", "Balanced Longsword": "any", "Parrying Dagger": "off-hand"}


def parry_grant_10(base: dict) -> dict:
    """A PARRY_BASES_10 base with "Grants Skill: Parry" after its implicit lines (under 1.0, once); others as they are."""
    if not rules10.on() or base.get("name") not in PARRY_BASES_10:
        return base
    lines = [x for x in (base.get("implicit") or "").split("\n") if x]
    if PARRY_GRANT_10 in lines:
        return base
    return {**base, "implicit": "\n".join([*lines, PARRY_GRANT_10])}


def parry_grant_in_slot_10(base: dict, slot: str, lines: list[str]) -> list[str]:
    """The base's implicit lines in `slot`: an off-hand-only Parry grant dropped outside an off-hand weapon slot."""
    if PARRY_BASES_10.get(base.get("name")) != "off-hand" or slot.startswith("Weapon 2"):
        return lines
    return [x for x in lines if x != PARRY_GRANT_10]


# (ITEMS22) Bases the game drops in several versions under ONE name, each with its own implicit: name -> every version's
# implicit text (PoB's wording). PoB keys its bases by name, so the last row written wins (1.0 Bases/body.lua writes
# Tournament / Shrouded Mail and their Runeforged copies three times each, Fire / Cold / Lightning; Runeforged Sacrificial
# Regalia four times; the 0.5 ring.lua, which 1.0 still uses for rings, Two-Stone Ring three times) and the tool offered
# only the last (Lightning Resistance; Cold and Lightning; Chaos Damage per Corrupted Item): an UNDERCOUNT where the build
# wanted another version's resistance, Life or Resistances. The game's own rows (27404403 BaseItemTypes, every row
# droppable, DropLevel 65-70): FourBodyStrDex12a / b / c (Tournament Mail: BodyArmourImplicitFire / Cold /
# LightningResistance1), FourBodyStrDex4a / b / cEndgame (Shrouded Mail), the same with "Verisium" (the Runeforged
# copies), FourRing13a / b / c (RingImplicitFireCold / FireLightning / ColdLightningResistance, 12-16),
# FourBodyStrDexInt2Verisium1-4 (BodyArmourImplicitLevelOfAllCorruptedSkillGems1, alone or with
# VerisiumSacrificialGarbImplicitLifePerCorruptedItem1 (1), ...AllResistancePerCorruptedItem1 (1),
# ...ChaosDamagePerCorruptedItem1 (2-4)). gear._build_rare puts on the version that scores best for the build (PoB's own
# row on a tie). Checked (scratch/items22/gamedups.py, 27404403 BaseItemTypes + Mods): every PoE2 ("Four...") base name the game holds more than once
# with differing implicits; the others: Montante (LIVE_IMPLICITS_10), Golden Blade (the PoE2 row has no implicit, as PoB
# keeps; the other row is OneHandSwordDemigods1, a PoE1 path), Runeforged Shortbow (no implicit, or Fork's extra
# Projectile: PoB keeps the Fork row, a real drop; the bare row adds nothing a build could prefer, so not offered),
# Runeforged Kalguuran Forgehammer (Has 3 Sockets, alone or with +(100-150) Runic Ward: PoB keeps the Ward row, a real
# drop; the bare row likewise not offered), the Runemastered bases (hidden: unique
# bases, each unique's own text carries its lines), Shrine Sceptre (PoB's own "(Purity of Fire / Cold / Lighting)" bases
# offer all three; the plain row is hidden).
_RES_3 = tuple(f"+(20-25)% to {e} Resistance" for e in ("Fire", "Cold", "Lightning"))
_CORRUPTED_GEMS = "+1 to Level of all Corrupted Skill Gems"
DROP_VARIANTS_10: dict[str, tuple[str, ...]] = {
    "Tournament Mail": _RES_3, "Shrouded Mail": _RES_3,
    "Runeforged Tournament Mail": _RES_3, "Runeforged Shrouded Mail": _RES_3,
    "Two-Stone Ring": tuple(f"+(12-16)% to {pair} Resistances"
                            for pair in ("Fire and Cold", "Fire and Lightning", "Cold and Lightning")),
    "Runeforged Sacrificial Regalia": (
        _CORRUPTED_GEMS,
        _CORRUPTED_GEMS + "\n1% increased Maximum Life for each Corrupted Item Equipped",
        _CORRUPTED_GEMS + "\n+1% to all Resistances for each Corrupted Item Equipped",
        _CORRUPTED_GEMS + "\n(2-4)% increased Chaos Damage for each Corrupted Item Equipped"),
}


def drop_variants_10(base: dict) -> tuple[str, ...]:
    """(ITEMS22) Every dropped version's implicit of `base` (DROP_VARIANTS_10) under the 1.0 rules, while the base's own
    implicit is one of them (PoB's row); () otherwise (0.5, other bases, or data that has moved on)."""
    texts = DROP_VARIANTS_10.get(base.get("name")) if rules10.on() else None
    if not texts or (base.get("implicit") or "") not in texts:
        return ()
    return texts


# (R10 ITEMS1) 1.0's unique reworks whose new text the notes give line by line: under 1.0 GameData.uniques carries the
# changed text (a removed line is dropped with its variant / range tags; a changed line keeps its tags; an added line
# goes at the end). What the notes don't give in full stays as 0.5 and is said here, never dropped:
# - Aerisvane's Wings (1.0.0 lines 190-194; renamed Pledge of Absolution: FOR REL1's rename table): lines 192-194.
# - Idle Hands (264-265): the line 265 swap (written "while on Full Mana", the form PoB's other Full Mana lines
#   take; the notes say "when"); the granted Idle Hands Skill (264) waits for 1.0's skill data
#   (WAITS-1.0-DATA: GrantedEffects / ActiveSkills, 11 Dec): an UNDERCOUNT until then.
# - Nightscale (290-292): lines 291-292; the Siren's Scales Skill (290): WAITS-1.0-DATA, as above.
# - Powertread (307-309): line 308 (both variant copies of the per-Power-Charge line); the Power Leylines Skill (307):
#   WAITS-1.0-DATA. "Existing items will not be affected": a 1.0 drop / purchase is the new text.
# - Doedre's Tenure (400): the cast-speed line becomes "+0.1 second to Total Cast Time" ("Existing versions ... not
#   affected": the new text, as above). PoB 0.5 has no parse for that line (UNVERIFIED: the ledger's item gap audit names
#   it): the 0.5 penalty is gone either way, so an unread line is an OVERCOUNT of up to the 0.1 s.
# name -> (notes lines, [(a line's text without its tags, matched exactly, -> its 1.0 text or None to drop)], [added])
UNIQUE_TEXT_10 = {
    "Aerisvane's Wings": ("190-194", [
        ("Decimating Strike", None),
        ("+(20-30) to Intelligence", None),
        ("(50-70)% increased Armour and Evasion", "(80-120)% increased Armour and Evasion"),
        ("(5-10)% increased Attack Speed", "(8-14)% increased Attack Speed")], [
        "Gain Deflection Rating equal to 100% of Missing Armour",
        "(80-100)% increased Armour Break Duration",
        "Break your Armour equal to 1% of Physical Damage you deal with Hits"]),
    # Fairgraves' Curse "200-300% increased Flammability Magnitude (previously 30-50%); 75-100% increased Ignite Magnitude
    # (previously 10-20%)": UniqueIgniteChanceIncrease4 (ignite_chance_+% 200-300) / UniqueIgniteEffect3 (75-100) (an
    # UNDERCOUNT before)
    "Fairgraves' Curse": ("11 Dec edit", [
        ("(30-50)% increased Flammability Magnitude", "(200-300)% increased Flammability Magnitude"),
        ("(10-20)% increased Ignite Magnitude", "(75-100)% increased Ignite Magnitude")], []),
    # Original Sin "Chaos Resistance of Enemies in your Presence is 0" (UniqueLoreweaveOriginalSin2,
    # enemies_in_presence_have_no_chaos_resistance; the export's other Original Sin row is the conversion): it replaces the
    # wearer's "Chaos Resistance is zero" (no such unique row in the export, checked: Mods with "OriginalSin" in the id).
    # PoB's text holds "Chaos Resistance is zero" on the old Pre 0.1.1 variant only (variant 1), so the new line is ADDED
    # untagged, as AUDIT85 asked, and variant 1's own line is left as it is (A80-38: the swap had put it on variant 1).
    # PoB parses no form of the new line (checked: vendor ModParser "in your presence"): FOR the ledger lane, a gap row
    # (an UNDERCOUNT for Chaos damage against a boss with Chaos Resistance)
    "Original Sin": ("11 Dec edit", [], ["{tags:chaos}Chaos Resistance of Enemies in your Presence is 0"]),
    # Redblade Banner (the notes' 10 Dec rework; 1.0.0.md 1906-1907): "(20-30)% increased Block chance (previously
    # 10-15%)", and the 1.0 PoB overlay's text (made from the 1.0 export's mod rows: Uniques/shield.lua) reads (80-120)%
    # increased Armour where 0.5 has (60-100)% (one source for the Armour: the overlay; the notes give none). Its new Redblade
    # Ferocity (UniqueShieldRedbladeFerocity1: Shield attacks always Crit for 8 s once a Warcry counts 20 Power, not
    # refreshed while active) has no line PoB reads; (ITEMS19, the manager 16 Dec 07:22) its line is ADDED here
    # (game row UniqueShieldRedbladeFerocity1: power threshold 20, duration 8000 ms; poe.ninja Conquerors 16 Dec, 244
    # listings, every one carries it) so PARSE6's model (ee34fc04d) reads it on the real item.
    "Redblade Banner": ("10 Dec edit", [("(10-15)% increased Block chance", "(20-30)% increased Block chance"),
                                        ("(60-100)% increased Armour", "(80-120)% increased Armour")],
                        ["Gain Redblade Ferocity for 8 seconds when your Warcry counts at least 20 Power"]),
    # (ITEMS19, the manager 16 Dec 07:22) Death's Harp's 1.0 line (game row UniqueProjectileAttacksAdvanceDeathsChords1,
    # stat local_unique_projectile_attacks_advance_deaths_chords; poe.ninja Conquerors 16 Dec, 398 listings, every one
    # carries it), which PoB's text lacks: ADDED so PARSE6's model (ee34fc04d) reads it.
    "Death's Harp": ("16 Dec live", [], ["Projectile Attacks with this weapon advance Death's Chords"]),
    "Idle Hands": ("264-265", [
        ("25% increased Attack Speed while on Full Mana", "12% increased Skill Speed while on Full Mana"),
        # (ITEMS18) the live lines (poe.ninja Conquerors, 13 Dec, 2,210 listings: +(30-50) Evasion Rating, +(30-50)
        # maximum Energy Shield, +(15-25) Intelligence; none shows "% increased Evasion Rating" or Accuracy (checked:
        # every line of poe.ninja's 2,210-listing Idle Hands entry; 1.0.0 notes 264-266 name neither)), over both
        # PoB's 0.5 text and its 1.0 overlay (27404403), which keep the older two (R10 11 Dec 18:55: live outranks the
        # export). The notes (264-266) don't name them: an Accuracy OVERCOUNT on attack builds while it stood.
        ("(40-60)% increased Evasion Rating", "+(30-50) to Evasion Rating"),
        ("+(60-100) to Accuracy Rating", "+(30-50) to maximum Energy Shield"),
        ("+(5-10) to Intelligence", "+(15-25) to Intelligence")], []),
    # (ITEMS19) Grip of Kulemak's two downsides, on every live listing (trade, 16 Dec: 20 fetched; poe.ninja Conquerors
    # 13 Dec, 2,360 listings, both non-optional), which PoB's generated text lacks: "(20-30)% reduced Presence Area of
    # Effect" / "(20-30)% reduced Light Radius" (the trade site's ranges -30..-20 for both). Its pool lines:
    # pool_uniques.py.
    "Grip of Kulemak": ("live 16 Dec", [], ["(20-30)% reduced Presence Area of Effect", "(20-30)% reduced Light Radius"]),
    "Nightscale": ("290-292", [
        ("Cannot Regenerate Mana if you haven't dealt a Critical Hit Recently", None),
        ("150% increased Mana Regeneration Rate if you've dealt a Critical Hit Recently",
         "100% increased Mana Regeneration Rate if you've dealt a Critical Hit Recently"),
        ("(30-50)% increased Critical Hit Chance", "(30-40)% increased Critical Hit Chance")], []),
    "Powertread": ("307-309", [
        ("8% increased Critical Damage Bonus per Power Charge", None),
        ("12% increased Critical Damage Bonus per Power Charge", None)], []),
    # (AUDIT67 A67-36, the manager 9 Dec 00:04: one owner) Doedre's Tenure's line 400 is COV75's text; the cast-time row
    # (_cast_time_rows) stays here and reads the line from COV75's text after the merge
    # (AUDIT67 A67-28's ruling: unique TEXT is COV75's one place: Beetlebite 207, Candlemaker 234, Quatl's Molt 312,
    # Irongrasp 432 and Killjoy 443 are COV75's (dropped here; their BASE_MOVES_10 rows stay); Lifesprig's 283
    # came back below (A67-32; Killjoy's 442 went to COV75's entry, the manager 23:24). Pragmatism 295 and Treefingers 527 are mine
    # (the manager 22:05: COV75's overlay carries neither))
    # (POBA3F sweep) 1515: "The Against the Darkness Unique Jewel Modifier now grants Notable Passive Skills in Radius also
    # grant +6-8 to Spirit (previously +8-12)" (its Spirit variant; the other variants unchanged)
    "Against the Darkness": ("1515", [("Notable Passive Skills in Radius also grant +(8-12) to Spirit",
                                       "Notable Passive Skills in Radius also grant +(6-8) to Spirit")], []),
    # (R10 UNIQ10, lines 296-298; game 27312575 Mods 18088-18090 UniqueCannotUseCharms1 / UniqueGlobalAdditionalCharm2 /
    # UniqueWildwoodEmpowerment1) the rework's other lines. The game renders "Charms cannot be Used": written in the
    # wording PoB parses (ModParser 5664 "cannot use charms": CharmLimit OVERRIDE 0), the same rule. Its Wildwood line is
    # read by builder/search/wildwood10.py and the bridge (BRIDGE_R10.wildwood). Its base (294): BASE_MOVES_10 (U705)
    "Pragmatism": ("295-298", [("(200-300)% increased Armour and Evasion", "(200-260)% increased Armour and Evasion"),
                               ("-17% to Chaos Resistance", "+17% to Chaos Resistance"),
                               ("Charms use no Charges", None)],
                   ["Cannot use Charms", "+(1-3) Charm Slots",
                    "Grants Wildwood Empowerment Bonuses based on your Charms"]),
    "Treefingers": ("527", [], ["Ignore Strength requirements of main hand Weapon"]),
    # (AUDIT67 A67-32; the manager 23:24: ONE entry per unique, so Killjoy's 442 is in COV75's Killjoy entry, not here)
    # Lifesprig's line is read by models.OVERGROW_MANA from the build's Mana spend (5880f5a89)
    "Lifesprig": ("283", [], ["After spending 200 Mana your next plant skill will be Overgrown"]),
    # (ITEMS23, 17 Dec) PoB's 1.0 overlay text (game-27434897 Uniques/) still holds lines the live items lack, or lacks
    # lines they hold: the live listings (poe.ninja Conquerors of Wraeclast, fetched 17 Dec; scratch/items23/ninja,
    # sweep2.py) outrank it (the manager's 11 Dec 18:55 rule), each checked against the 1.0 Mods rows too:
    # - Apron of Emiran: no live item (2,786) carries "(40-60)% reduced Duration of Bleeding on You" (PoB reads it: an
    #   OVERCOUNT of bleed taken, POE2T31650); its live lines are the rest of PoB's text + unique_lines10's.
    # - The Eternal Spark: every live item (1,913) has "100% more Mana Recovery from Flasks" (UniqueMoreManaFlaskRecovery1,
    #   the_eternal_spark_flask_mana_to_recover_+%_final 100) where PoB's variant 2 has "40% increased Mana Regeneration
    #   Rate while stationary" (UniqueManaRegenerationWhileStationary1 is still a 1.0 row, but on no live Spark). PoB read
    #   the stale line with the boss fight's Stationary condition: Spark's DPS x1.40 through Mana sustain (POE2T31650: an
    #   OVERCOUNT); the new line parses (FlaskManaRecovery MORE).
    # - The Black Insignia: no live item (1,001) has "Lose all Tailwind when Hit" (UniqueLoseTailwindOnHit1 is still a 1.0
    #   row, on no live item): dropped. No score moves: PoB ignores it and the tool's reader (ledger items-cov37
    #   model-read-lose-tailwind-when-hit) adds nothing, since models.tailwind_model already drops every stack at each
    #   boss hit by the keyword's own rule (KeywordPopups Tailwind).
    # - Bloodbarrier: every live item (733) has "Deal Physical damage equal to 5% of target's Corrupted Blood when
    #   inflicting Parried" (UniqueParryDealsPercentOfCorruptedBloodDamage1, 5): added (PoB reads none of it, POE2T31650;
    #   MISSING13 U238: missing13.blood_parry reads it, from the build's own Blocks and Parries).
    "Apron of Emiran": ("ITEMS23 live 17 Dec", [("(40-60)% reduced Duration of Bleeding on You", None)], []),
    "The Eternal Spark": ("ITEMS23 live 17 Dec", [("40% increased Mana Regeneration Rate while stationary",
                                                   "100% more Mana Recovery from Flasks")], []),
    "The Black Insignia": ("ITEMS23 live 17 Dec", [("Lose all Tailwind when Hit", None)], []),
    "Bloodbarrier": ("ITEMS23 live 17 Dec", [],
                     ["Deal Physical damage equal to 5% of target's Corrupted Blood when inflicting Parried"]),
}
# The base moves the notes give whose new base is in 0.5's base data (checked: GameData.bases, each name and its
# Runeforged / Runemastered copy; a copy 0.5 lacks reads as the plain base): name -> ({0.5 base: 1.0 base}, level req).
# Pragmatism's Maji Platemail (line 294) isn't in 0.5's data (NEW_BASES_10): its row applies over PoB's 1.0 data. Zerphi's Serape's
# rework lines (365-366) are MECHC1's rows; its base move (364) is here.
BASE_MOVES_10 = {
    "Beetlebite": ({"Velour Shoes": "Threaded Shoes", "Runemastered Velour Shoes": "Runemastered Threaded Shoes"}, 16),
    "Zerphi's Serape": ({"Scalper's Jacket": "Torment Jacket", "Runeforged Scalper's Jacket": "Runeforged Torment Jacket",
                         "Runemastered Scalper's Jacket": "Torment Jacket"}, 65),
    "Irongrasp": ({"Vagabond Armour": "Knight Armour", "Runeforged Vagabond Armour": "Runeforged Knight Armour",
                   "Runemastered Vagabond Armour": "Runemastered Knight Armour"}, 45),
    "Killjoy": ({"Linen Wraps": "Buckled Wraps", "Runeforged Linen Wraps": "Runeforged Buckled Wraps",
                 "Runemastered Linen Wraps": "Buckled Wraps"}, 45),
    # (line 459; the manager 23:24: mine) "Is now found on the Linen Belt base item type" (its other lines are COV75's
    # text). Belts carry no level requirement in the data: None (no LevelReq line to change)
    "Midnight Braid": ({"Rawhide Belt": "Linen Belt"}, None),
    # (ITEMS2, line 356) "It is now found on the Rawhide Belt base item type" (its other lines: tool_uniques.json raw_1_0)
    "Umbilicus Immortalis": ({"Linen Belt": "Rawhide Belt"}, None),
    # (FIX5, U704; RCK1's find of 31 Dec 2026, an OVERCOUNT of Arcane Surge's effect and an UNDERCOUNT of Infusions held) the base that
    # PoB's text names, Enlightened Robe, is the other one of two that swapped names in 1.0: every live Silks is an Arcane Raiment ("+1 to
    # maximum number of Elemental Infusions"; checked: poe.ninja 31 Dec, 2,585 plus 13 Runemastered, none on Enlightened Robe; second
    # source: the trade site's own item list, scratch/items22/trade4.json). No other unique with a card on poe.ninja stands on another
    # base there than in our data (checked: all of ours against the cards of 31 Dec, 1.0's renamed bases included). The level is the
    # base's (67): None. POE2_SILKS_BASE=0: as before
    "Silks of Veneration": ({"Enlightened Robe": "Arcane Raiment"}, None),
    # (FIX5, U705; RCK1's find of 31 Dec 2026, an UNDERCOUNT: about half of the item's own Armour and Evasion) 1.0.0's line on
    # Pragmatism: "Is now found on the Maji Platemail base item type"; PoB's 1.0 text still names Explorer Armour (149 / 132, level
    # 33) where the base has 303 / 276, level 65, 67 Str and 67 Dex (27643583 FourBodyStrDexUnique1; PoB's 1.0 Bases/body.lua the
    # same, hidden: only its unique uses it). Second source: poe.ninja 31 Dec: 4,850 listed on Maji Platemail (level 65, Armour
    # 909-1200, Evasion 828-1093), 123 on the Runemastered one, and 2 old ones on Runemastered Explorer Armour, which no new
    # character can make (1.0.1 line 218). PoB's data has no Runemastered Maji Platemail (v0.23.1's Bases/body.lua), so that one of
    # the listed ones isn't offered (an UNDERCOUNT, small). POE2_PRAGMATISM_BASE=0: as before
    "Pragmatism": ({"Explorer Armour": "Maji Platemail"}, 65),
}
# (U705) the new bases that PoB's 0.5 data lacks: over that data the unique stays on its old base
NEW_BASES_10 = frozenset({"Maji Platemail"})
# A moved unique's old base implicit lines -> the new base's (0.5 text; BASE_IMPLICITS_10 then gives the 1.0 numbers)
BASE_MOVE_IMPLICITS_10 = {
    "Midnight Braid": [("(20-30)% increased Life Recovery from Flasks", "(20-30)% increased Mana Recovery from Flasks")],
    "Umbilicus Immortalis": [("(20-30)% increased Mana Recovery from Flasks", "(20-30)% increased Life Recovery from Flasks")],
    # (FIX5, U704: PoB's 1.0 text has the 1.0 line of the base it names)
    "Silks of Veneration": [("(25-35)% increased effect of Arcane Surge on you", "+1 to maximum number of Elemental Infusions")],
}
if os.environ.get("POE2_SILKS_BASE", "1") == "0":
    del BASE_MOVES_10["Silks of Veneration"], BASE_MOVE_IMPLICITS_10["Silks of Veneration"]
if os.environ.get("POE2_PRAGMATISM_BASE", "1") == "0":
    del BASE_MOVES_10["Pragmatism"]
_TAGS = re.compile(r"^((?:\{[^}]*\})*)(.*)$")

# (GAP4) The 1.0 files rename the base Zerphi's Serape moves to (1.0.0 line 65 "Torment Jacket"): BaseItemTypes
# FourBodyDexInt11 is "Torment Jacket" in 26744644 and "Reckoner Jacket" in 27312575 (its Runeforged copy likewise), and
# 1.0.0 adds "Runemastered Torment Jacket" (FourBodyDexInt11VerisiumUnique1), which 1.0.1 (27643583) names "Runemastered Reckoner Jacket". Over PoB's 1.0 data (models.pob_data_05()
# False) a move names the base as that data does, else PoB finds no such base; over 0.5 data the notes' names stay.
# Not a general base alias: 1.0 also swaps names (Enlightened Robe <-> Arcane Raiment, FourBodyInt14 / 15) and gives two
# bases one name (Montante, Studded Boots), so only the moves listed here are renamed.
POB_BASE_NAMES_10 = {"Torment Jacket": "Reckoner Jacket", "Runeforged Torment Jacket": "Runeforged Reckoner Jacket"}
POB_RUNEMASTERED_10 = {("Runemastered Scalper's Jacket", "Torment Jacket"): "Runemastered Reckoner Jacket"}


def pob_base_names_10(moves: dict[str, str]) -> dict[str, str]:
    """`moves` ({old base: new base}) with each new base named as PoB's data holds it (note above)."""
    from builder.search import models

    if not moves or models.pob_data_05():
        return moves
    return {old: POB_RUNEMASTERED_10.get((old, new), POB_BASE_NAMES_10.get(new, new)) for old, new in moves.items()}


# (RECHECK6, GGG's 11 Dec note edit; AUDIT85's nit) Sunsplinter "+2/+1/+1 to Fire/Cold/Lightning skills at random
# (previously +3/+2/+1)": the 1.0 export's UniqueAdditionalElementalGemLevels1-6 give (Fire, Cold, Lightning) per level
# variant, in PoB's order (variants 7-12, as the 1.0 overlay's Uniques numbers them): each variant's three level lines and
# its "Variant: Level: ..." label are SET from its row, so the text reads the export's row at each number and applying it
# twice changes nothing (an OVERCOUNT of 2 levels before).
SUNSPLINTER_LEVELS_10 = {7: (1, 1, 2), 8: (1, 2, 1), 9: (2, 1, 1), 10: (1, 2, 1), 11: (2, 1, 1), 12: (1, 1, 2)}
_SUN_LINE = re.compile(r"^\{variant:(\d+)\}\+\d+ to Level of all (Fire|Cold|Lightning) Skills$")


def sunsplinter_10(raw: str) -> str:
    """Sunsplinter's text with each level variant's lines and label set from SUNSPLINTER_LEVELS_10 (1.0)."""
    lines, labels = raw.split("\n"), 0
    for k, line in enumerate(lines):
        found = _SUN_LINE.match(line)
        if found and int(found.group(1)) in SUNSPLINTER_LEVELS_10:
            values = dict(zip(("Fire", "Cold", "Lightning"), SUNSPLINTER_LEVELS_10[int(found.group(1))]))
            lines[k] = f"{{variant:{found.group(1)}}}+{values[found.group(2)]} to Level of all {found.group(2)} Skills"
        elif line.startswith("Variant: Level: "):
            labels += 1
            fire, cold, light = SUNSPLINTER_LEVELS_10.get(6 + labels, (None,) * 3)
            if fire is not None:
                lines[k] = f"Variant: Level: {cold} Cold, {fire} Fire, {light} Lightning"
    return "\n".join(lines)


# (ITEMS5, the manager 12 Dec 05:41) PoB 0.5 uniques whose 1.0 name differs while no 1.0 text for them is confirmed: under
# the 1.0 rules the row takes the 1.0 name (so the 1.0 market's price, keyed by it, finds the row, and the result names
# the item a 1.0 player can search for), text unchanged. Each pair is a renames_1_0.yaml row (renames10: lanes match
# both names), in the game's spelling: GAP3's 06837eda0 (Words.Text2, REL2), which TRAIN179 brings with this lane.
# - Horns of Bynden -> Horns of Brynden: the game's own 1.0 spelling (data/pob-data-1_0/game-27335028 ModRunes.lua
#   "Legacy of Horns of Brynden"; 0.5's rune data and poe.ninja's 0.5 line say "Bynden") and the trade site's 1.0 unique
#   list (scratch/research109/dl/trade/items.json: "Horns of Brynden", no "Bynden"); the notes don't list it. Its 1.0
#   lines aren't confirmed (no live listing read; RESEARCH111's page: the 0.5 text): kept.
# - The Dancing Mirage -> Vow of Naoma (1.0.0 lines 337-339; the notes spell it "Noama", the trade site's list "Naoma"):
#   "Now grants the Dancing Mirages Skill" (line 338). ITEMS16 (13 Dec): 4 live listings confirm its 1.0 text, now
#   tool_uniques.json's only_1_0 "Vow of Naoma" (replaces_1_0 The Dancing Mirage: PoB's row leaves the 1.0 pool, so this
#   rename no longer reaches it there; kept for the runeforging recipes and renames10's name matching).
# Mjolner / Mjölner needs no rename: PoB drops the accent the trade site keeps, and the price payload keys every price
# under its accent-free name too (context.make_payload, liveness.plain; base_variants.ascii_name for the recipes).
UNIQUE_NAMES_10 = {"Horns of Bynden": "Horns of Brynden", "The Dancing Mirage": "Vow of Naoma"}


def unique_name_10(unique: dict) -> dict:
    """A PoB unique under its 1.0 name (UNIQUE_NAMES_10) under the 1.0 rules: its name, key and the raw text's name line;
    0.5, or a unique not listed: as it is."""
    from builder import rules10

    new = UNIQUE_NAMES_10.get(unique.get("name"))
    if new is None or not rules10.on():
        return unique
    old = unique["name"]
    raw = "\n".join(new if line == old else line for line in unique.get("raw", "").split("\n"))
    key = unique.get("key")
    return {**unique, "name": new, "raw": raw, **({"key": new + key[len(old):]} if key and key.startswith(old) else {})}


def _pob_05() -> bool:
    from builder.search import models

    return models.pob_data_05()


def unique_10(unique: dict) -> dict:
    """A unique with its 1.0 text (UNIQUE_TEXT_10); 0.5, or a unique not listed: as it is."""
    from builder import rules10

    name = unique.get("name")
    if not rules10.on() or not unique.get("raw"):
        return unique
    if name == "Sunsplinter":  # (RECHECK6: set from the export's rows, above)
        unique = {**unique, "raw": sunsplinter_10(unique["raw"])}
    _, swaps, added = UNIQUE_TEXT_10.get(name, ("", [], []))
    table = dict(swaps)
    moves, level = BASE_MOVES_10.get(name, ({}, None))
    if NEW_BASES_10.intersection(moves.values()) and _pob_05():
        moves, level = {}, None  # (U705)
    unique = unique_implicits_10(unique, moves)  # (ITEMS14: the base lines from the 1.0 export, first)
    moves = pob_base_names_10(moves)  # (GAP4: the base names PoB's data holds)
    # (the manager 23:24) the base's 1.0 implicit changes reach a unique on that base too (its "Implicits: N" lines): the
    # moved base's own lines first (BASE_MOVE_IMPLICITS_10), then BASE_IMPLICITS_10's swaps for the (new) base and its
    # type, in order (belts' "+1-2 Charm Slots" on every unique belt: best judgment, the note says "Implicit Modifiers on
    # Belts"; RE-CHECK at 1.0)
    base = moves.get(unique.get("base"), unique.get("base"))
    implicit = list(BASE_MOVE_IMPLICITS_10.get(name, []))
    for (key, kind), pairs in BASE_IMPLICITS_10.items():
        if kind == unique.get("type") and key in ("*", base):
            implicit += [(old, new) for old, new in pairs if old is not None]
    if is_targe_10({"name": base, "type": unique.get("type")}):  # (GAP2 G2-04) a unique Targe grants Parry too
        implicit.append(TARGE_PARRY_10)
    if not table and not added and not moves and not implicit:
        return unique
    raw_lines = unique["raw"].split("\n")
    start = next((k for k, line in enumerate(raw_lines) if line.startswith("Implicits:")), None)
    count = int(raw_lines[start].split(":")[1]) if start is not None else 0
    out = []
    for k, line in enumerate(raw_lines):
        tags, text = _TAGS.match(line).groups()
        if start is not None and start < k <= start + count and implicit:
            for old, new in implicit:
                text = new if text == old else text
            line = tags + text
        if text in table:
            if table[text] is None:
                continue
            line = tags + table[text]
        elif text in moves:
            line = tags + moves[text]
        elif level is not None and text.startswith("LevelReq: "):
            line = f"LevelReq: {level}"
        out.append(line)
    # (AUDIT67's guard, the manager 9 Dec 00:04) an added line the item's text already holds isn't added again (an
    # overlay that already carries it, e.g. Killjoy's 442 in COV75's)
    held = {_TAGS.match(line).group(2).strip() for line in out}
    added = [line for line in added if _TAGS.match(line).group(2).strip() not in held]
    if out == raw_lines and not added and unique.get("base") not in moves:
        return unique
    moved = {**unique, "raw": "\n".join(out + list(added))}
    if unique.get("base") in moves:
        moved["base"] = moves[unique["base"]]
    return moved


CHARM_SLOTS_OTHER_10 = ("possible on higher-level bases, UNVERIFIED: 0 of 340 listings, item level <= 53, 5 of 17 belt "
                        "types seen")


def _charm_slot_rows(equipped: dict) -> list[dict]:
    """(ITEMS4, the manager's 11 Dec 18:55 ruling) The 1.0 export's belt Charm Slots "Has (1-3) Charm Slot" as a labelled
    row beside the headline's (1-2) (BASE_IMPLICITS_10's belt swap: the live game's range). Not scored: the row says so."""
    belt = equipped.get("Belt")
    raw = getattr(belt, "raw", "") if belt is not None else ""
    if not raw or "Has (1-2) Charm Slot" not in raw.split("\n"):
        return []  # (a belt with a fixed Charm Slot line, e.g. "Has 1 Charm Slot", has no other reading)
    return [{"label": "Belt Charm Slots (1.0): 3 under the game export's reading",
             "value": "up to +1 Charm Slot under the other reading (not scored)",
             "basis": ("Headline: 'Has (1-2) Charm Slot' (1.0.0 note line 1534; the live game: RESEARCH110, 11 Dec, 0 of "
                       "340 live 1.0 belts show 3, the trade site's stat range is 1-2). Other reading: the 1.0 export's "
                       "'Has (1-3) Charm Slot' (game-27327997 Bases/belt.lua), " + CHARM_SLOTS_OTHER_10 + "."),
             "confidence": "LOW"}]


# (ITEMS27; RESEARCH126 C7, ROLLCHECK1) Grand Spectrum Sapphire: the headline keeps PoB's current "+6% to all Elemental
# Resistances per socketed Grand Spectrum". The game holds a second row at 7% (Mods AllResistancePerStackableJewelUnique__1,
# Domain 11, the same stat and trade hash 242161915 as the 6% row; checked: Mods 27464856 'PerStackableJewel', PoB
# ModItemExclusive 2868 / 4452; poe.ninja lists '+(6-7)%'), so some live copies show 7 (MEDIUM); whether it still drops
# is UNSETTLED. A labelled row, not scored: +1% per Sapphire per socketed Grand Spectrum (an UNDERCOUNT at most).
GRAND_SPECTRUM_SAPPHIRE = re.compile(r"^(?:\{[^}]*\})*\+6% to all Elemental Resistances per socketed Grand Spectrum$")


def _grand_spectrum_rows(equipped: dict) -> list[dict]:
    """The 7% Grand Spectrum Sapphire row (the note above), with the count of worn Grand Spectrums."""
    worn = [o for o in equipped.values() if o is not None and getattr(o, "name", None) == "Grand Spectrum"]
    sapphires = sum(1 for o in worn if any(GRAND_SPECTRUM_SAPPHIRE.match(x.strip())
                                           for x in (getattr(o, "raw", "") or "").split("\n")))
    if not sapphires:
        return []
    return [{"label": f"Grand Spectrum Sapphire at 7% (row): +{sapphires * len(worn)}% to all Elemental Resistances",
             "value": (f"{sapphires} Sapphire(s) x {len(worn)} socketed Grand Spectrum(s) x 1%: not scored (the "
                       "headline keeps 6%; an UNDERCOUNT at most)"),
             "basis": ("the game's second Sapphire row AllResistancePerStackableJewelUnique__1 (7%, same stat and trade "
                       "hash as the 6% row; poe.ninja '+(6-7)%'); whether it still drops UNSETTLED (RESEARCH126 C7)"),
             "confidence": "MEDIUM"}]


def result_rows_10(build, equipped: dict, mods: dict) -> list[dict]:
    """(AUDIT67 A67-24; the manager's 20:02 ruling) The build result's 1.0 item rows (inner.finalize's assumptions):
    for each staff / wand / focus holding an increased
    damage prefix the label plus the assumption row SCORED: the item re-scored with each such line as MORE at
    MORE_SPELL_SHARE_10 (an item what-if, build.item_deltas). 0.5: none."""
    from builder import rules10

    if not rules10.on():
        return []
    rows = _charm_slot_rows(equipped) + _grand_spectrum_rows(equipped)  # (ITEMS27: the 7% Sapphire row) (RECHECK1B: no Fists of Stone PROVISIONAL row: its 1.0 lines are the export's,
    #   stonefist.lines_10; ITEMS4: the export's belt Charm Slots, a labelled row)
    for slot, option in equipped.items():
        raw = getattr(option, "raw", "") if option is not None else ""
        if not raw:
            continue
        lines = raw.split("\n")
        start = next((k for k, line in enumerate(lines) if line.startswith("Implicits:")), None)
        if start is None:
            continue
        label = more_spell_label_10(option.type, lines[start + 1 + int(lines[start].split(":")[1]):])
        text = more_spell_text_10(option.type, raw)
        if not label or text is None:
            continue
        before = build.objective.dps(build.stats)
        try:
            (_, stats), = build.item_deltas([{"slot": slot, "raw": text}])
            after = build.objective.dps(stats)
            value = (f"{after / before - 1:+.1%} DPS if 1.0's MORE lines are half the 0.5 value ({before:,.0f} -> "
                     f"{after:,.0f}); the headline keeps the 0.5 value") if before > 0 else "not scored: no DPS"
        except Exception as exc:  # (a row must never stop the result; the failure is said in the row)
            value = f"not scored ({type(exc).__name__}: {exc})"
        rows.append({"label": f"{slot}: 1.0 MORE damage prefixes (assumption)", "value": value, "basis": label,
                     "confidence": "LOW"})
    rows += _cast_time_rows(build, equipped)
    # (RECHECK1B) no "other reading" row for line 1434 any more: each base's 1.0 damage is the export's (weapon_bases_10)
    return rows


# (AUDIT67 A67-25) Doedre's Tenure's 1.0 line "Spells have +0.1 second to Total Cast Time" (UNIQUE_TEXT_10): PoB parses no
# "Total Cast Time" line, so nothing reads it until MECHBB1's general added-time mechanism (line 852's, extended to cast
# time) takes it as a source. Until then a labelled row: the main skill's uses per second (PoB's Speed) with 0.1 s added
# to each use, as a share of DPS, if the main skill is a Spell (an OVERCOUNT of that size in the headline)
ADDED_CAST_TIME = re.compile(r"^Spells have \+(\d+(?:\.\d+)?) seconds? to Total Cast Time$")


def _cast_time_rows(build, equipped: dict) -> list[dict]:
    from builder.search import models

    if hasattr(models, "item_use_time_1_0"):  # (MECHBB2's mechanism reads the line once merged: no second count here)
        return []
    rows = []
    for slot, option in equipped.items():
        raw = getattr(option, "raw", "") if option is not None else ""
        added = sum(float(m.group(1)) for line in raw.split("\n")
                    if (m := ADDED_CAST_TIME.match(_TAGS.match(line).group(2).strip())))
        if not added:
            continue
        speed = float((build.stats or {}).get("Speed") or 0)
        if speed > 0:
            slower = 1 / (1 / speed + added)
            value = (f"{slower / speed - 1:+.1%} DPS if the main skill is a Spell ({speed:.2f} -> {slower:.2f} casts a "
                     "second): not in the headline (OVERCOUNT of that size)")
        else:
            value = "not scored: no main-skill speed"
        rows.append({"label": f"{slot}: +{added:g} s to Total Cast Time (1.0)", "value": value,
                     "basis": "Doedre's Tenure's 1.0 line (1.0.0 line 400); PoB reads no Total Cast Time line, so the "
                              "headline doesn't count it until the general added-time mechanism reads it (MECHBB1)",
                     "confidence": "MEDIUM"})
    return rows


# (R10 ITEMS1; 1.0.0 line 558, MECHC103's FOR) "You can now have up to a maximum of 6 Charm Slots (previously 3)": the
# engine has Charm 4-6 and counts up to 6 under 1.0 (bridge.lua BRIDGE_R10.installCharmCap / addCharmSlots), and the
# search's flasks.CHARM_SLOTS reads this list (the manager 22:05: granted): each charm within the belt's limit is scored
# by its own charges / uptime (CHARM_SLOTS[:charm_limit], Gear.sync_flasks / counts), never as always on
CHARM_SLOTS_10 = 6


def charm_slots() -> list[str]:
    """The charm slots under the rules in force: Charm 1-6 in 1.0, Charm 1-3 in 0.5."""
    from builder import rules10

    return [f"Charm {i}" for i in range(1, (CHARM_SLOTS_10 if rules10.on() else 3) + 1)]
