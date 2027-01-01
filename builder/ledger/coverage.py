"""Coverage audit: every mechanic source in the game data, and whether our numbers count it.

PoB's own gap list (gaps.json) only holds the passive and unique lines its parser admits it can't
read. This audit doesn't take its word for it. It covers:

  a. passive and unique lines PoB ignores (gaps.json);
  b. item affixes, runes / Soul Cores / Idols and jewel mods (coverage.json from the bridge's
     `auditCoverage`: each line through PoB's parser, ranges at their maximum);
  c. skill and support gem stats PoB never reads: every stat of every stat set (all levels share
     one stat list; quality and constant stats included) against the stat set's stat map, the
     test PoB's own skills tab uses to mark a stat unsupported;
  d. silent no-ops: lines PoB parses into modifier names that no calculation asks for. The
     calculation side is read from PoB's Lua source (Modules/Calc*.lua and the rest of Modules/,
     Classes/Mod*.lua, the skill data's functions): every name a modifier query (Sum, More, Flag,
     Override, List, Max, Tabulate, HasMod, calcLib.mod/val, ...) is called with, names built by
     concatenation counted as wildcards (word characters and spaces: slot names). This reads PoB's code as text for an audit only; no game
     data comes from it.

Every line gets one status: `pob` (counted by PoB), `ledger` (translated by a ledger entry,
including entries that record "no effect on what's calculated"), `model` (fed to a custom model)
or `none` (not counted). What isn't counted is ranked by impact: the kind of mechanic (damage,
defence, recovery and speed before flavour), the kind of source (keystones, ascendancy passives
and notables before small passives; popular uniques by poe.ninja listing counts, an economy
endpoint), and how many sources share the line.

    uv run python -m builder.ledger.coverage            # report from the last dump
    uv run python -m builder.ledger.coverage --refresh  # re-run the bridge part first (one engine)

Writes data/pob-<commit>/coverage-report.json and prints a summary.
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from builder import ROOT
from builder.ledger import checked_parse, entries, model_entry, parse_audit, parsed_unused, play_row_entry, translate, wrong
from builder.search.recovery import EVENT_UNREAD

POB_SRC = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src"
BRIDGE = ROOT / "engine" / "bridge.lua"
QUERIES = ("Sum", "More", "Flag", "Override", "List", "Max", "Min", "Tabulate", "HasMod", "GetCondition",
           "GetMultiplier", "GetStat", "SumInternal", "MoreInternal", "FlagInternal", "ListInternal")
QUERY = re.compile(r"(?::(?:%s)|calcLib\.(?:mod|val|mods)|\bcalcLocal)\(" % "|".join(QUERIES))
STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
CHAIN = re.compile(r'(?:"[^"]*"|[\w.\[\]]+)(?:\s*\.\.\s*(?:"[^"]*"|[\w.\[\]:()]+))+')
RANGE_TEXT = re.compile(r"\(-?\d+(?:\.\d+)?-\d+(?:\.\d+)?\)")
NUMBER = re.compile(r"[+-]?\(?-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?\)?")

STATUSES = ("pob", "ledger", "model", "none", "unreachable")
# Timeless jewel factions (PoB's legion node id prefix) that no 0.5 jewel conquers for: their conquered passives can't
# be on a character, so they're "unreachable", out of the not-counted totals and the ranking (COVB7; RESEARCH23 #140,
# checked: PoB's Data/Uniques/jewel.lua Timeless section holds Heroic Tragedy (Kalguur) and Undying Hate (Abyssals)
# only; poe2db Timeless_Jewel lists those two items only (its misc conquest mods for these five factions sit on no
# item); poe2wiki's Timeless jewel pages agree. Recheck when a patch adds a Timeless jewel.)
NO_JEWEL_FACTIONS = frozenset({"vaal", "eternal", "karui", "maraketh", "templar"})


def no_jewel_faction(line: dict) -> bool:
    """A conquered passive of a faction no 0.5 Timeless jewel conquers for (NO_JEWEL_FACTIONS)."""
    return str(line.get("id", "")).split("_")[0] in NO_JEWEL_FACTIONS


# PoE1 leftovers among PoB's unique-only mods (ModItemExclusive; COV19, the user 13 Nov 2026: "pretty sure that jewel is
# from PoE1, not PoE2"). PoB's mod pool and the game's Mods table both keep PoE1 uniques' mods that no PoE2 item
# carries. A unique-only mod is "unreachable" when one of its lines names a PoE1-only mechanic below AND none of its
# lines has the template of any line of any unique in PoB-PoE2's Data/Uniques (every file, every variant; checked again
# at each audit, so a PoB update that adds a carrier reopens it). Evidence for every group (COV19, 13 Nov 2026):
# - no game table points at any of these mod rows (every Mods-referencing column the dat-schema names: Essences,
#   EssenceMods, BaseItemTypes implicits, Characters, QuestRewards, GemEffects, Expedition2Runes, ModGrantedSkills,
#   Mods.ArchnemesisMinionMod), none has a spawn weight, all are GenerationType 3 (unique);
# - the group's keyword is on no PoE2 source: PoB-PoE2's unique lines, PoB's other item mod pools (affixes, runes,
#   jewels, desecrated, corruption, essences), passive and ascendancy lines (parsed and ignored), Timeless passives, base
#   implicits; game BaseItemTypes / ActiveSkills / PassiveSkills names hold only unrelated uses (Heist items, the
#   bear skill "Rampage", Atlas passives); KeywordPopups defines none of them (items hold Augments; support gems
#   socket into skill gems);
# - second source: poe2db's Unique_item page (all ~496 current uniques) holds none of these lines; its Jewels page lists
#   no Abyss jewel and no threshold jewel.
# Settled by COV21: fishing lines are "no effect" (ledger no-effect-fishing: they roll on the Fishing Rod), golems
# are a group below, and Grand Spectrum's lines are PoB's (Item.lua sets Multiplier:GrandSpectrum; the audit saw no
# setter before, parse_audit.calc_setters). Left OPEN (not marked; UNVERIFIED): Reflect (live PoE2 carriers:
# Bramblejack's "reflected to Attacker", Shackles of the Wretched's curse reflection, Vaal-mutated Hand Wraps' "Poison
# you inflict is Reflected to you"; PoB's ModItem keeps "Reflects N Physical Damage to Melee Attackers" Essence mods,
# whose PoE2 reach is unchecked), and the ~500 other
# unique-only mods no PoB-PoE2 unique carries: many are PoE2 content PoB lacks (Vaal-mutated uniques, Hand Wraps,
# Runic Ward lines), so "no PoB carrier" alone proves nothing: their reason says so. Recheck the groups when a patch
# adds uniques.
POE1_ONLY_GROUPS = {
    "Abyss jewels": r"Eye Jewel|\bAbyss Jewel",
    "Shaper / Elder items": r"\b(?:Shaper|Elder) Items?\b",
    "socket colours": r"\b(?:Red|Green|Blue|White) Sockets?\b|Socket Colour|socket of each colour",
    "gem sockets on items": r"Socketed (?:[A-Z][a-z]+(?:-[A-Z][a-z]+)? )*(?:Gems?|Spells|Bow Skill|Skills)\b"
                            r"|Gems can be Socketed|supported by Level \d+",
    "Rampage": r"Rampage",
    "Vaal Souls": r"Vaal Souls?\b|consumed Souls",
    "Heist, Bestiary and Synthesis": r"Heist|Lockdown|Rogue Equipment|Beasts to hunt|Synthesiser"
                                     r"|Bestial (?:Minion|Rhoa|Snake|Ursa)|Summoning Circle",
    "Searing Exarch / Eater of Worlds": r"Searing Exarch|Eater of Worlds",
    "attribute-threshold jewels": r"^With (?:at least )?\d+ (?:total )?(?:Strength|Dexterity|Intelligence)",
    "cosmetic effects": r"Footprints$|Hoofprints$|^Extra gore$|^Golden Radiance$|golden glow",
    # (COV21) PoE2 has no player Golem: no SkillGems / BaseItemTypes gem summons one (BaseItemTypes' only "Golem" is a
    # DNT quest item), PoB-PoE2's Data/Skills has no golem skill, no PoE2 tree node (PoB tree.json) or ascendancy names
    # one (PassiveSkills' "Golems" nodes golems1_-golems10 are in no PoB tree; no PassiveSkills row uses a golem stat),
    # KeywordPopups defines none, PoB-PoE2's affix / rune / jewel pools hold no golem line (ModScalability's templates
    # aren't a pool); the 24 Mods rows using a golem / Primordial stat are all GenerationType 3, no spawn weight, no
    # other table points at them (scratch/cov19/reach.json). The monster Skitter Golem (a spectre in PoB's spectre.lua)
    # carries none of these mods. Second source: poe2db's Unique_item page (both halves, 13 Nov) holds no "Golem" or
    # "Primordial"; poe2db's search for "golem" returns only that DNT quest item and Skitter Golem.
    "golems": r"\bGolems?\b",
    # (COV41) PoE1's Harbinger uniques' "Grants Summon [Greater] Harbinger of X Skill": their stat
    # local_display_summon_harbinger_x_on_equip is on the 12 HarbingerSkillOnEquipUnique* Mods only (GenerationType 3, no
    # spawn weight), ModGrantedSkills grants no skill from them, GrantedEffects holds no Summon Harbinger effect (its one
    # Harbinger is HarbingerOfMadnessPlayer, a different skill, which these lines don't name), PoB-PoE2 has no unique or
    # skill for them (checked: game 26650308 Stats / Mods / ModGrantedSkills / GrantedEffects; PoB Data/Uniques and
    # Data/Skills). Second source: poe2db's Unique_item page (434 uniques, 18 Nov) has no "Harbinger of" line; the
    # patch-notes archive has no "Harbinger" entry (no hit is not proof alone).
    "Harbinger summons": r"\bSummon (?:Greater )?Harbinger of\b",
}
_POE1_ONLY = [(name, re.compile(rx)) for name, rx in POE1_ONLY_GROUPS.items()]
# Unique-only mods GGG marks unused (COV20): their own game text starts "DNT-UNUSED" (or, for Obliterated, "DNT" and a
# placeholder number). Seven in game 26476662: Blasphemy has no Reservation, Gain Edict Declaration when you disable a
# rare monster mod, chance to disable a Rare's Modifier on hit, Break Armour from Physical Spell damage, Lightning
# against Bleeding enemies adds Electrocute buildup, Bleeding on Shocked enemies is Aggravated, "DNT Obliterated #233763".
# This marks these mods only, never the mechanics they name (other sources of Aggravated Bleeding or Electrocute
# buildup stay counted on their own lines). (checked 13 Nov, COV20: every line of coverage.json and gaps.json holding
# "DNT" is one of these seven Exclusive mods; each mod's GenerationType 3 (unique), no spawn weight; no PoB-PoE2 unique
# (Data/Uniques, every file and variant) has a line holding "DNT"; scratch/cov19/reach.py: no game table other than
# Mods points at six of them; the seventh, TheFlawedEdictUnique__1, is the only mod ModGrantedSkills grants
# TriggeredShockingRiftPlayer from, and no "Flawed Edict" name is in Words or UniqueStashLayout; second source: poe2db's
# unique lists (COV19, both halves) carry none of the seven lines, and poe2db has no The_Flawed_Edict page (404).)
DNT_UNUSED = re.compile(r"^DNT\b")
# Research that settled a DNT mod on its own (cited in its record's reason).
DNT_RESEARCHED = {
    "UniqueBleedingInflictedOnShockedEnemiesIsAggravated1": (
        "RESEARCH35 R35-3, MEDIUM-HIGH (research/bleed-on-shocked-aggravated-dnt.md): the game's English text is "
        "\"[DNT-UNUSED] ...\", no table refers to the mod (alone in its ModFamily), not in PoB's uniques or poe2db's "
        "Aggravated Bleeding entries, no patch-note hit; recheck at 1.0; "),
}

# Cultivated uniques (A32-10, COV27): the game's "UniqueMutatedVaal*" mods (Mods GenerationType 3) are the Vaal
# Cultivation Orb's outcomes, which replace 1-2 lines of a Corrupted Vaal unique. Fate of the Vaal moved to core in 0.5.0
# (patch-notes archive 0.5.0, "Fate of the Vaal Moving To Core"), so they're obtainable in a new league (AUDIT32 A32-10;
# the user chose to offer them, 14 Nov). No PoB-PoE2 unique carries them in its text, so the leftover pass below would
# call them "a PoE1 leftover or PoE2 content PoB lacks": they're live and labelled as Cultivated outcomes instead.
CULTIVATED = re.compile(r"^UniqueMutatedVaal")
# Of those, the ones that sit on none of the Cultivated uniques poe2db's orb page lists: the list's own words
# (outcome_mods_on_no_listed_unique in builder/data/cultivated_10.json, 0.5's in cultivated.json; FIX2, U347: before, 0.5's 28 written
# out here, one of which Atziri's Acuity has by now). Outcomes the patch notes removed (Shackles' reflected ailments), duplicates and
# the two HiddenNonStat dummies. "No current carrier" rests on poe2db alone: UNVERIFIED, so they stay counted, only labelled.
def cultivated_no_carrier() -> frozenset[str]:
    from builder import rules10
    from builder.search import cultivated

    return frozenset((cultivated.load_10() if rules10.on() else cultivated.load())["_about"]["outcome_mods_on_no_listed_unique"])


# The 28 "HandWrapsUniqueMutatedVaal*" mods (GenerationType 1 / 2, spawn weight 0; PoB ModItemExclusive): a different set
# from the 28 above (COV27: no id in common). None of their distinctive texts is among poe2db's cultivation outcomes and
# no PoE2 base is named "Hand Wraps" (AUDIT32 A32-10): no carrier found, UNVERIFIED (one source), so counted and labelled.
HANDWRAPS_MUTATED = re.compile(r"^HandWraps\w*MutatedVaal")


def cultivated_label(mod_id: str) -> str | None:
    """The audit's note for a Cultivated (Mutated Vaal) mod, or None for any other mod (A32-10, COV27)."""
    if mod_id in cultivated_no_carrier() or HANDWRAPS_MUTATED.match(mod_id):
        return ("no current carrier (UNVERIFIED): a Mutated Vaal mod on none of the Cultivated uniques poe2db lists "
                "(one source; kept counted, not dropped)")
    if CULTIVATED.match(mod_id):
        return "a Cultivated outcome (Vaal Cultivation Orb, core since 0.5.0): live"
    return None


@lru_cache(maxsize=1)
def pob_unique_templates(src: Path = POB_SRC) -> frozenset[str]:
    """The template of every line of every unique in PoB-PoE2's Data/Uniques (tags like {variant:1} stripped)."""
    tag = re.compile(r"\{[^}]*\}")
    found = set()
    for path in (src / "Data" / "Uniques").rglob("*.lua"):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = tag.sub("", line).strip()
            if line:
                found.add(template(line))
    return frozenset(found)


# (COV42, RESEARCH32 R32-3) The game's text for a unique-only mod can hold a placeholder where the item names a skill:
# Prism of Belief's UniqueJewelSpecificSkillLevelBonus1 / 2 read "+(1-3) to Level of all 0 Skills", while PoB builds the
# unique with one variant per skill gem (Data/Uniques/Special/Generated.lua 91-104: "+(1-3) to Level of all <gem>
# Skills"), so its template never matched. The placeholder "all # Skills" matches any capitalised skill name there.
# (COV42, RESEARCH32 R32-3, research/unique-only-open38.md) unique-only mods on no PoB-PoE2 unique that ARE live: open
# rows (PoB lacks them), no longer labelled "a PoE1 leftover or PoE2 content PoB lacks (UNVERIFIED)"
R32_3_OBTAINABLE = {
    # (COV43, the manager 18:15: RESEARCH32 R32-6 R-d corrects R32-3's HIGH, research/uniques16-and-rite-variant.md)
    "UniqueCharmRandomPossess1": ("obtainability UNVERIFIED (RESEARCH32 R32-6 R-d, correcting R32-3's HIGH; MEDIUM-LOW "
                                  "that it can drop): Rite of Passage's variant \"Possessed by a random Spirit for 20 "
                                  "seconds on use\" is listed on poe2db only (no date or note; poe2db keeps deprecated "
                                  "entries unmarked), left out of poe2wiki's page, and named in no patch note; the mod is "
                                  "real (PoB ModItemExclusive 2405). PoB's Rite of Passage has the nine named Spirits "
                                  "only (and parses no possession line), so the search can't offer this one"),
    "DemigodsVirtue1": ("Demigod's Virtue's \"Virtuous\" (RESEARCH32 R32-3, HIGH: no gameplay effect; a race reward, "
                        "drop disabled); not in PoB-PoE2's uniques"),
}
# (COV48, the manager 14:45: the "carrier unverified" rows) Carriers found for unique-only ("Exclusive") mods no PoB-PoE2
# unique lists: a base's implicit (game 26650308 BaseItemTypes.Implicit_Mods holds the mod: checked by scanning every
# exported table's mod columns for the mod's index, scratch/cov48/carrier.py), or a unique gloves line Way of the
# Stonefist transforms (poe2db's texts, builder/data/stonefist_uniques.json; builder/search/stonefist.py). Real carriers:
# the row stays open for its lane's model; the reason names the carrier instead of "UNVERIFIED".
_BASE_CARRIER = "a real carrier: the {} base's implicit (game 26650308 BaseItemTypes {}.Implicit_Mods); {}"
_STONEFIST_CARRIER = ("a real carrier: {}'s line as Way of the Stonefist transforms it (poe2db's transformed text, "
                      "builder/data/stonefist_uniques.json; stonefist.py applies it); a model in {}'s topic")
R32_3_OBTAINABLE.update({
    "CharmImplicitUseOnCurse1": _BASE_CARRIER.format("Cleansing Charm", "FourCharm13",
                                                     "flasks.py reads it: none against a pinnacle boss (RESEARCH #33)"),
    "FlailImplicitIgnoreBlock1": _BASE_CARRIER.format("Stone Flail", "FourFlail7",
                                                      "no pinnacle preset can Block (RESEARCH37 R37-2): ledger entry "
                                                      "items-cov49-unblockable-no-effect"),
    "ItemCanHaveBaseAndCatalystQuality": _BASE_CARRIER.format("Grasping Mail", "FourBodyStrDexInt3",
                                                              "catalysts: the search applies none (SEARCH)"),
    "RingImplicitMaximumQualityAdditional1": _BASE_CARRIER.format("Breach Ring", "FourRingBreach",
                                                                  "catalyst quality: the search applies none (SEARCH)"),
    "RingImplicitMaximumQualityAdditional2": _BASE_CARRIER.format("Refined Breach Ring", "FourRingBreach2",
                                                                  "catalyst quality: the search applies none (SEARCH)"),
    "TwistedEmpyreanVerisiumImplicitAdditionalFissures1": _BASE_CARRIER.format(
        "Runemastered Aberrant Sledge (a Verisium unique's)", "FourTwoHandMaceUnique1VerisiumUnique2", "Fissures: MECH-B"),
    "WaistgateVerisiumImplicitRunicWardCanOverflow1": _BASE_CARRIER.format(
        "Runemastered Heavy Belt (a Verisium unique's)", "FourBelt9VerisiumUnique3", "Runic Ward: MECH-C"),
    "UniqueRandomKeystoneFromTable1": ("a real carrier: Flesh Crucible (Diamond; Atziri's Vault), \"(1-33)\" is its "
                                       "random keystone's table index, which PoB models as one variant per keystone "
                                       "(Data/Uniques/Special/Generated.lua fleshCrucible): no effect of its own"),
    # (COV48's helper, poe2db 20 Nov: Rite of Passage's "Local Rite of Passage Modifiers /10" lists it beside the nine
    # named Spirits, no legacy tag; 0.5.0 fixed and buffed the player's Azmeri possessions; MEDIUM; roll weights unseen)
    "UniqueCharmRandomPossess1": ("a real carrier: Rite of Passage (Golden Charm) can roll \"Possessed by a random "
                                  "Spirit for 20 seconds on use\" (poe2db's current modifier list, no legacy tag; patch "
                                  "0.5.0; MEDIUM; supersedes R32-6 R-d's MEDIUM-LOW). PoB's Rite of Passage has only the "
                                  "nine named Spirits, so the search can't offer this variant: a charm model, MECH-C"),
    # (The three Orb of Sacrifice "Corrupted Upgrade" mods: settled by RESEARCH37 R37-1, now in NOT_OBTAINABLE; COV49)
    "UniqueRecoupLifeOpenWeakness1": ("a real carrier: The Master's Reach (poe2db; builder/data/stonefist_uniques.json "
                                      "lists the unique's lines); a recovery model in MECH-C's topic"),
    **{mod: _STONEFIST_CARRIER.format(unique, lane) for mod, unique, lane in (
        ("HandWrapsUniqueImmobiliseIncreasedDamageTaken1", "Sine Aequo", "MECH-C"),
        ("HandWrapsUniqueGainArmourEqualToStrength1", "Facebreaker", "MECH-B"),
        ("HandWrapsUniqueIncreasedAttackSpeed8", "Deathblow", "MECH-A"),
        ("HandWrapsUniqueRecoupLifeEnergyShieldOpenWeakness1", "The Master's Reach", "MECH-C"),
        ("HandWrapsUniqueLightningDamageCanElectrocute1", "Kitoko's Current", "MECH-A"),
        ("HandWrapsUniqueIncreasedPhysicalDamagePercent1", "Empire's Grasp (before 1.0)", "MECH-A"),
        ("HandWrapsUniqueSunderOnKnockback1", "Empire's Grasp", "MECH-A"),
        ("HandWrapsUniqueDecimatingStrike1", "Aerisvane's Wings", "MECH-A"),
        ("HandWrapsUniqueStrengthSatisfiesAllWeaponRequirements1", "Jarngreipr", "SEARCH (attribute requirements)"),
        ("HandWrapsUniqueElementalPenetrationBelowZero1", "Leopold's Applause", "MECH-A"),
        ("HandWrapsUniqueGainFearIncarnateOnCulling1", "Horror's Flight", "MECH-C"),
        ("HandWrapsUniqueGainChargesOnMaximumRage1", "Hateforge", "MECH-C"),
        ("HandWrapsUniqueNoManaRegenIfNotCritRecently1", "Nightscale", "MECH-C"))},
})


def dumped_unique_templates(data_dir: Path) -> frozenset[str]:
    """The template of every line of every unique in the dumped uniques.json (generated uniques expanded)."""
    path = data_dir / "uniques.json"
    if not path.exists():
        return frozenset()
    tag = re.compile(r"\{[^}]*\}")
    return frozenset(template(tag.sub("", line).strip()) for item in json.loads(path.read_text(encoding="utf-8"))["uniques"]
                     for line in item["raw"].splitlines() if tag.sub("", line).strip())


def placeholder_carried(text: str, carried: frozenset[str]) -> bool:
    """Whether a line whose skill name is the game's placeholder ("all 0 Skills") is carried with a real skill name."""
    t = template(text)
    if "all # Skills" not in t:
        return False
    rx = re.compile("^" + re.escape(t).replace(re.escape("all # Skills"), r"all [A-Z][\w' -]* Skills") + "$")
    return any(rx.match(c) for c in carried)


def poe1_leftover_mods(affixes: list[dict], carried: frozenset[str] | None = None) -> dict[str, str]:
    """Unique-only mods (pool "Exclusive") no PoB-PoE2 unique carries, by mod id -> the POE1_ONLY_GROUPS name that
    marks it a PoE1 leftover, or "" when none does (then whether a PoE2 source carries it is UNVERIFIED)."""
    carried = pob_unique_templates() if carried is None else carried
    lines: dict[str, list[str]] = defaultdict(list)
    for affix in affixes:
        if affix["pool"] == "Exclusive" and affix.get("line"):
            lines[affix["id"]].append(affix["line"])
    out = {}
    for mod, texts in lines.items():
        if any(template(t) in carried or placeholder_carried(t, carried) for t in texts):
            continue
        out[mod] = ""  # carried by no PoB-PoE2 unique, no PoE1-only group: stays open, labelled UNVERIFIED
        for name, rx in _POE1_ONLY:
            if any(rx.search(t) for t in texts):
                out[mod] = name
                break
    return out


# What PoB's calculations read -------------------------------------------------------------------

def unread_recovery(line: str) -> str | None:
    """The recovery.EVENT_UNREAD name this line is (a recovery line no rate reads yet), or None."""
    return next((name for name, pattern in EVENT_UNREAD.items() if pattern.search(line)), None)




def _strip_comments(text: str) -> str:
    text = re.sub(r"--\[(=*)\[.*?\]\1\]", "", text, flags=re.S)
    return re.sub(r"--[^\n]*", "", text)


def _call_args(text: str, start: int) -> str:
    depth, i = 1, start
    while i < len(text) and depth:
        c = text[i]
        if c == '"':
            j = text.find('"', i + 1)
            while j > 0 and text[j - 1] == "\\":
                j = text.find('"', j + 1)
            i = j if j > 0 else len(text)
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        i += 1
    return text[start:i - 1]


@lru_cache(maxsize=1)
def _param_built_names(text: str) -> set[str]:
    """Names a local helper builds from a parameter and the literal its callers pass: CalcPerform's
    `local function calcBuffRadius(actor, key)` queries key .. "Radius" / key .. "Area" through local variables, called
    as calcBuffRadius(actor, "Presence") (COVB1: PresenceArea / SurroundedArea lines were listed as no-ops)."""
    names: set[str] = set()
    for m in re.finditer(r"local function (\w+)\(([^)]*)\)(.*?)\n(?:end|\S)", text, re.S):
        name, params, body = m.group(1), [p.strip() for p in m.group(2).split(",")], m.group(3)
        suffixes = {param: re.findall(r'\b%s\s*\.\.\s*"(\w+)"' % re.escape(param), body) for param in params if param}
        if not any(suffixes.values()) or not QUERY.search(body):
            continue
        for call in re.finditer(r"(?<![\w.:])%s\(([^()]*)\)" % re.escape(name), text):
            args = [a.strip() for a in call.group(1).split(",")]
            for param, arg in zip(params, args):
                if suffixes.get(param) and (lit := re.fullmatch(r'"(\w+)"', arg)):
                    names.update(lit.group(1) + suffix for suffix in suffixes[param])
    return names


# Stats PoB reads by their modifier's tag, not its name (COV45, MECHB41's warcry stats): SkillStatMap 2958-2960 maps
# warcry_count_power_from_enemies to flag UsesWarcryPower under { type = "GlobalEffect", effectType = "Warcry" }. Only the
# Configuration page reads the name (ConfigOptions 726-727, ifFlag), but CalcActiveSkill 1053-1080 makes the skill's
# Warcry buff from any GlobalEffect-tagged modifier, and CalcPerform 2197-2284 gives that buff its Power from the enemies
# (WarcryPower, the boss's 20), its Empowered attacks (Num<Name>Empowers) and its uptime. Arctic Howl, whose stat sets lack
# the stat, gets no Warcry buff and 0 Empowers in PoB (GEM14 / MECHB33's find, models.py's Arctic Howl note). PROBE
# POE2T3939 (COV45, the manager's 16:00 ask; scratch/cov45/probe_warcry.py, probe3939.log): Infernal Cry alone, Warrior
# 90: with the stat PoB builds the buff "Infernal Cry: Warcry"; with the stat renamed to a dummy in PoB's skill data, no
# buff at all. (checked: every SkillStatMap entry holding a GlobalEffect-tagged flag: this one.)
BUFF_MAKING_STATS = {
    "warcry_count_power_from_enemies": (
        "PoB makes the skill's Warcry buff from it (its GlobalEffect Warcry tag, CalcActiveSkill 1053-1080) and gives that "
        "buff Power from the enemies, Empowers and uptime (CalcPerform 2197-2284); probe POE2T3939: Infernal Cry with it has "
        "the Warcry buff, without it none"),
}
# (COV56, the calibration's build 6) Names PoB maps a gem stat to that only show a Configuration box. Malice's
# critical_chance_against_aura_apply_brittle_every_x_ms ("Applies Critical Weakness to enemies every {0} seconds", PoB's
# malice.lua stat description; "brittle" is the game files' id for Critical Weakness) maps to flag ApplyCriticalWeakness
# (act_int.lua MalicePlayer statMap). Its only readers: CalcPerform 2592-2593 (copies the skill's flag to the player)
# and ConfigOptions 1908-1912 (ifFlag shows "Is the enemy Critically Weak"; the +0.5% crit a stack sits under
# Condition:ApplyCriticalWeakness, which only that box sets; no default). The audit called it read because ConfigOptions
# is among calc_reads' files. Checked both ways: grep of "ApplyCriticalWeakness" over PoB's Modules, Classes and Data
# (vendor PathOfBuilding-PoE2): those two places and the flag's writers (ModParser 4636-4640, the statMap). Other
# ifFlag-gated names are NOT listed: several are read another way (UsesWarcryPower by its tag, above; the ailments'
# "CanStack" and "inflict" flags by concatenation, CalcOffence 5230-5637), so each needs its own check.
# (COV56, the manager's 09:13 item 2) Conditions a gem stat's statMap puts its modifier under that only a Configuration box
# sets, which the optimizer never ticks: the stat's name is read, but under a condition that never holds, so nothing is
# counted. The coverage dump gives a gem stat's mod names, not their tags, so gem_stat_box_conditions reads the tags from
# PoB's skill files. Checked both ways (grep over PoB's Modules, Classes and Data, ModCache aside; and builder/ + bridge.lua
# for the box names): Moved2m is set only by ConfigOptions 499-502 (Momentum's "Moved 2m during Skill use?", ifFlag
# CanPerformSkillWhileMoving); HitProjectileRecently only by ConfigOptions 1146-1147 (conditionHitProjectileRecently) and
# the ModParser tag for item lines (which models.projectile_hit_recently_model reads by their text, not by the condition).
# NOT listed: conditions a model sets or replaces (Elemental Discharge's Freeze / Ignite / ShockConsumed boxes,
# models.DISCHARGE_BOXES; the Whirlwind buff, bridgeConditionWhirlwindBuff), enemy-side ones the generic check misreads (Enfeeble's Unique) and skill-part
# ones (ReturningProjectile): scratch/cov56/gemcond.py lists the 25 candidates.
GEM_BOX_CONDITIONS = {
    "Moved2m": "Momentum's \"Moved 2m during Skill use?\" box (ConfigOptions 499-502)",
    "HitProjectileRecently": "\"Have you Hit with a Proj. Att. Recently?\" (ConfigOptions 1146-1147)",
}


# (COV66, AUDIT47 A47-13, the manager 30 Nov 17:27) The list is no longer only the hand-written two above: it is COMPUTED
# from PoB's files, so a new gem stat behind a box can't go unread again (the hand list missed Spiraling Conspiracy's
# ravens, Multiplier:MistRavenCount, and Rising Tempest's Multiplier:DifferentElementalSkillUsedRecently). A box-only
# variable is a "Condition:X" / "Multiplier:X" that a ConfigOptions option's apply sets (NewMod) and that nothing else in
# PoB's Modules / Classes sets (no NewMod / AddMod of that name, no conditions["X"] / multipliers["X"] assignment); it
# stays listed only while OUR code never names it either: not its mod name ("Multiplier:MistRavenCount", as a model's
# raw_mod), not one of its boxes' names ("scavengedPlatingStacks", as conditions.py's Condition entries), not a box name
# with its element cut off (conditions.py builds "eyeOfWinter" + element), not the bridge's "bridgeCondition<X>" input.
# Not box-only either: a variable a LIST box sets (PoB applies its default entry untouched, ConfigTab 718-727: Elemental
# Conflux's "Average", Blood's Sand Stance) or a box with a default (defaultState true / a number). A named box is taken as
# set: whether OUR value is right is the setter's own model, not this check (a gap of this check: a box we name but leave
# off still reads as set). A stat whose every statMap modifier needs such a variable is "PoB counts it only under a box the
# optimizer never ticks", open unless a ledger entry claims it (that check runs first). Against AUDIT47's hand check
# (scratch/audit47/gem_box_only.txt): Moved2m and HitProjectileRecently stay listed; MistRavenCount (models.py's Spiraling
# Conspiracy flock sets it) and Rising Tempest (GEM54's model) are read now. Audit on 0293736a (scratch/cov66): 4 rows
# pob -> none, open 2,744 / 7,758.1 -> 2,748 / 7,766.1: Crackling Barrier's channelling retaliation (Condition:Channelling),
# Defy I / II's Lucky attacks while Surrounded, Innervate's added Lightning (Condition:KilledShockedLast3Seconds, set only
# by ConfigOptions' box; an old note here said a crit-uptime model replaced it: that model is Blazing Critical's,
# CritRecently). (COV67, GEM63's find, the manager 4 Dec 04:51) GEM63 modelled Innervate (models.innervate_model: the
# boss preset's add kills x the boss's Shock uptime, 0 against a lone boss), NOT on main at 10e73bef (checked: git grep
# -i innervate over builder / engine / ledger at origin/main; GEM's patch scratch/gem63/snap_innervate.patch): until it
# lands nothing of ours sets the condition and the row stays open; once it lands its ledger entry closes the row (the
# ledger check runs before this one), so this list needs no change then.
_ELEMENT_TAIL = re.compile(r"(Cold|Fire|Lightning|Chaos|Physical)$")


def _our_sources() -> str:
    """engine/bridge.lua and every builder/ module but the ledger's own (whose notes name boxes, not set them)."""
    texts = [(ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8", errors="replace")]
    for path in sorted((ROOT / "builder").rglob("*.py")):
        if "ledger" not in path.parts:
            texts.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(texts)


@lru_cache(maxsize=1)
def box_only_vars(src: Path = POB_SRC) -> dict[tuple[str, str], tuple[str, ...]]:
    """{(kind, var): its ConfigOptions boxes} for the box-only variables neither PoB nor our code sets (comment above)."""
    config = src / "Modules" / "ConfigOptions.lua"
    if not config.exists():
        return {}
    boxes: dict[tuple[str, str], set[str]] = {}
    by_default: set[tuple[str, str]] = set()  # set with no tick: a list box (PoB applies its default entry, ConfigTab
    # 718-727: list[defaultIndex or 1]) or a check / count with a default (defaultState = true or a number)
    for option in re.split(r"\n\t\{ (?=var = |section = )", config.read_text(encoding="utf-8", errors="replace")):
        if m := re.match(r'var = "(\w+)"', option):
            head = option.split("apply = function", 1)[0]
            default = 'type = "list"' in head or re.search(r"defaultState = (?:true|[1-9])", head)
            for kind, var in re.findall(r'NewMod\("(Condition|Multiplier):(\w+)"', option):
                boxes.setdefault((kind, var), set()).add(m.group(1))
                if default:
                    by_default.add((kind, var))
    pob = "\n".join(path.read_text(encoding="utf-8", errors="replace") for folder in ("Modules", "Classes")
                    for path in sorted((src / folder).glob("*.lua")) if path.name != "ConfigOptions.lua")
    ours = _our_sources()
    # (PERF188 row 2: the finish's "blind spots (index built)" took 36-88 s, most of it here: one whole-text re.search
    # per box variable and pattern, ~2,600 of them, over PoB's modules and our sources) each text is read ONCE into what
    # the patterns ask, and each variable is a set lookup. The same matches as before (tests/test_perf188_index.py runs
    # both on the real files): `"x"` occurs in a text exactly when x is the run between two consecutive quote characters
    # (x holds no quote: the names are \w+); the setter patterns' variable is the \w+ they capture.
    pob_quoted = _quoted(pob, '"')
    pob_set = {m.group(1) or m.group(2)
               for m in re.finditer(r'(?:conditions|multipliers)(?:\["(\w+)"\]|\.(\w+))\s*=', pob)}
    # (COV68) CalcPerform / CalcDefence name modDB.conditions `condList` (CalcPerform 270 / 589):
    # CalcPerform 527 sets condList["Surrounded"] itself (SurroundedMinimum 1 and the enemy in the radius)
    cond_set = set(re.findall(r'condList\["(\w+)"\]\s*=', pob))
    ours_quoted = _quoted(ours, "\"'")
    found = {}
    for (kind, var), names in boxes.items():
        if ((kind, var) in by_default or f"{kind}:{var}" in pob_quoted or var in pob_set
                or (kind == "Condition" and var in cond_set)):
            continue
        # (bridge.lua installBridgeConditions: a config input "bridgeCondition<Name>" sets Condition:<Name> alone)
        bridge = {f"bridgeCondition{var}"} if kind == "Condition" else set()
        names_all = set(names) | bridge
        ours_names = {f"{kind}:{var}", *names_all,
                      *(_ELEMENT_TAIL.sub("", n) for n in names_all if _ELEMENT_TAIL.search(n))}
        if ours_names & ours_quoted:
            continue
        found[(kind, var)] = tuple(sorted(names))
    return found


def _quoted(text: str, quotes: str) -> set[str]:
    """(PERF188) Every run of text between two consecutive quote characters (any of `quotes`): q + x + q' occurs in
    the text, for an x with no quote character in it, exactly when x is one of these."""
    marks = [m.start() for m in re.finditer("[" + re.escape(quotes) + "]", text)]
    return {text[a + 1:b] for a, b in zip(marks, marks[1:])}


@lru_cache(maxsize=1)
def gem_stat_box_conditions(src: Path = POB_SRC) -> dict[str, str]:
    """{gem stat: the box} for stats whose every statMap modifier needs a box-only variable (GEM_BOX_CONDITIONS' two,
    and every one box_only_vars computes from PoB's files), read from PoB's skill files."""
    computed = box_only_vars(src)
    boxed = {("Condition", var) for var in GEM_BOX_CONDITIONS} | set(computed)
    found: dict[str, str] = {}
    for path in [src / "Data" / "SkillStatMap.lua", *sorted((src / "Data" / "Skills").glob("*.lua"))]:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'\["([^"]+)"\]\s*=\s*\{(.*?)\n\t*\},', text, re.S):
            mods = re.findall(r'(?:mod|flag|skill)\((.*?)\)\s*,?\s*$', m.group(2), re.M)
            needs = [set(re.findall(r'type = "(Condition|Multiplier)", var = "(\w+)"', x)) & boxed for x in mods]
            if mods and all(needs):
                kind, var = sorted(needs[0])[0]
                found[m.group(1)] = GEM_BOX_CONDITIONS[var] if kind == "Condition" and var in GEM_BOX_CONDITIONS \
                    else f"PoB's {' / '.join(computed[(kind, var)])} box (ConfigOptions; {kind}:{var})"
    return found


CONFIG_BOX_ONLY = {
    "ApplyCriticalWeakness": (
        "PoB only shows its Configuration box from it (ConfigOptions 1908-1912, ifFlag; no default): nothing counts the "
        "Critical Weakness unless the box is ticked"),
}


# Mods with no league carrier found, not shown unobtainable (UNVERIFIED): a label only, nothing dropped (CLAUDE.md rule 5)
NO_KNOWN_CARRIER = {
    "UniqueTwoHandedWeaponLightningStunMultiplier1": (
        "no league character can be shown to get it (RESEARCH34 R34-6, UNVERIFIED: one unique mod in the game data, the "
        "0.3.0 Abyss block, not a PoE1 leftover (RePoE); on no PoB or poe2db unique; probably an unreleased item). If a "
        "carrier appears: the game scales only the Lightning part of the buildup (MEDIUM-HIGH), PoB the whole hit "
        "(Condition:LightningHasDamage, CalcOffence 4491): an OVERCOUNT on mixed hits to fix then"),
}
# (FIXUP9; test_coverage's lightning-stun label) the 1.0 overlay renames the mod ...1UNUSED (ModItemExclusive.lua 5589):
# the same label under its 1.0 id
NO_KNOWN_CARRIER["UniqueTwoHandedWeaponLightningStunMultiplier1UNUSED"] = \
    NO_KNOWN_CARRIER["UniqueTwoHandedWeaponLightningStunMultiplier1"]

@lru_cache(maxsize=1)
def skill_flag_stats(src: Path = POB_SRC) -> dict[str, str]:
    """Stats PoB maps to a skill flag and no modifier (SkillStatMap.lua, the skills' own statMaps): `skill_can_fire_arrows`
    sets skillFlag "arrow", which CalcActiveSkill turns into KeywordFlag.Arrow (COVC2). The audit called those "maps to
    nothing" because the map holds no modifier; a flag map counts as read."""
    found: dict[str, str] = {}
    files = [src / "Data" / "SkillStatMap.lua", *sorted((src / "Data" / "Skills").glob("*.lua"))]
    for path in files:
        if path.exists():
            text = path.read_text(encoding="utf-8", errors="replace")
            for stat, flag in re.findall(r'\["([^"]+)"\]\s*=\s*\{\s*skillFlag\s*=\s*"(\w+)"', text):
                found[stat] = flag
    return found


UNPROBED_LIMITS = {"HyenaLimit"}  # (COV51: calc_reads' minion-limit note)


def calc_reads(src: Path = POB_SRC) -> dict:
    """Names PoB's calculations query: exact names, wildcard patterns from concatenations, and every
    string literal and skillData key in the code (for condition and skill-data checks)."""
    files = [p for p in (src / "Modules").glob("*.lua") if p.name != "ModParser.lua"]
    files += list((src / "Classes").glob("*.lua"))
    files += list((src / "Data" / "Skills").glob("*.lua")) + [src / "Data" / "Minions.lua", src / "Data" / "Misc.lua"]
    exact: set[str] = set()
    patterns: set[str] = set()
    literals: set[str] = set()
    skill_data: set[str] = set()
    for path in files:
        if not path.exists():
            continue
        text = _strip_comments(path.read_text(encoding="utf-8", errors="replace"))
        literals.update(STRING.findall(text))
        skill_data.update(re.findall(r"skillData\.(\w+)", text))
        skill_data.update(re.findall(r'skillData\["(\w+)"\]', text))
        for m in QUERY.finditer(text):
            args = _call_args(text, m.end())
            for chain in CHAIN.findall(args):
                parts = re.split(r"\s*\.\.\s*", chain)
                # a concatenated part may be a slot name with a space ("EffectOfBonusesFrom" .. slot reads
                # "EffectOfBonusesFromRing 1", CalcPerform 1491; COV41, probe POE2T3858: Ingenuity's left / right ring
                # line moves Life), so a wildcard takes spaces too
                glob = "".join(re.escape(p[1:-1]) if p.startswith('"') else r"[\w ]*" for p in parts)
                if glob.replace(r"[\w ]*", ""):  # not a bare wildcard
                    patterns.add(glob)
            exact.update(STRING.findall(args))
        exact.update(_param_built_names(text))
        # (COV51, PLANS7's gs-triage-behaviour.md rows 58-60) a minion's limit name is read through a variable:
        # Data/Minions.lua gives each minion `limit = "ActiveZombieLimit"` (HyenaLimit, ActiveUnearthBoneConstructLimit,
        # ...), and CalcOffence 1420 / CalcPerform 1352 read calcLib.val(skillModList, minionData.limit): the
        # Raise Zombie / Unearth / Cackling Companions limit stats (SkillStatMap 2576 / 2600 / 2618) were listed as read
        # by nothing (probe POE2T5211: Raise Zombie's ActiveMinionLimit 10 and Unearth's 20 are the gems' stats). Not
        # HyenaLimit: probe POE2T5212 found no hyena minion to read it on (Cackling Companions' main skill "Companion:
        # {0}", no ActiveMinionLimit, with or without a spear), so "PoB reads it" stays unshown and its row open
        if path.name == "Minions.lua":
            exact.update(set(re.findall(r'\blimit\s*=\s*"(\w+)"', text)) - UNPROBED_LIMITS)
    # The tool's own engine reads some names PoB's calculations don't (charm and flask charge gain for the
    # uptime of builder/search/flasks.py, ...): through the same queries, or its local helpers base("X") / inc("X")
    # (COV1, 12 Nov 2026: "Charm Charges gained" lines were listed as no-ops though the charm uptime reads them)
    # The helpers read one type each (bridge.lua: base("X") sums BASE, inc("X") INC): a name only they read counts for
    # those types only ("20% more Charm Charges gained" is a MORE nothing applies; COV1's no-op list, COV4)
    helper_types: dict[str, set[str]] = {}
    if BRIDGE.exists() and src == POB_SRC:
        text = _strip_comments(BRIDGE.read_text(encoding="utf-8", errors="replace"))
        for m in QUERY.finditer(text):
            exact.update(STRING.findall(_call_args(text, m.end())))
        for helper, name in re.findall(r'(?<![\w.:])(base|inc|more|flag)\("(\w+)"\)', text):
            helper_types.setdefault(name, set()).add(helper.upper())
    bridge_types = {name: types for name, types in helper_types.items()
                    if name not in exact and not (patterns and re.match("^(?:%s)$" % "|".join(sorted(patterns)), name))}
    exact.update(helper_types)
    # Conditions and multipliers are read through tags on other modifiers (var = "Name"), which the
    # parser writes too
    parser = _strip_comments((src / "Modules" / "ModParser.lua").read_text(encoding="utf-8", errors="replace"))
    tag_vars = set(re.findall(r'var\s*=\s*"([^"]+)"', parser))
    for blob in re.findall(r"varList\s*=\s*\{([^}]*)\}", parser):
        tag_vars.update(STRING.findall(blob))
    for path in files:
        if path.exists():
            text = path.read_text(encoding="utf-8", errors="replace")
            tag_vars.update(re.findall(r'var\s*=\s*"([^"]+)"', text))
    config = src / "Modules" / "ConfigOptions.lua"
    if config.exists():
        tag_vars.update(re.findall(r'"Condition:(\w+)"', config.read_text(encoding="utf-8", errors="replace")))
    return {"exact": exact, "patterns": re.compile("^(?:%s)$" % "|".join(sorted(patterns))) if patterns else None,
            "literals": literals, "skill_data": skill_data, "tag_vars": tag_vars, "bridge_types": bridge_types}


def name_read(name: str, reads: dict | None = None) -> bool:
    """Does any calculation ask for this modifier name? `Outer>Inner` names (a modifier wrapped for
    an enemy or a minion) need both."""
    reads = reads or calc_reads()
    if ">" in name:
        return all(name_read(part, reads) for part in name.split(">", 1))
    if name.startswith("SkillData:"):
        return name.split(":", 1)[1] in reads["skill_data"]
    if ":" in name:  # Condition:X, Multiplier:X, ... read through tags or by name
        kind, var = name.split(":", 1)
        return var in reads["tag_vars"] or name in reads["exact"] or name in reads["literals"] or \
            bool(reads["patterns"] and reads["patterns"].match(name))
    return name in reads["exact"] or bool(reads["patterns"] and reads["patterns"].match(name))


def typed_names(line: dict, reads: dict) -> list[str]:
    """A parsed line's names, with a name only the bridge's typed helpers read (calc_reads' bridge_types) marked
    "Name (TYPE)" when every one of the line's mods of that name has another type: unread() then lists it."""
    names = list(line.get("names") or [])
    typed = reads.get("bridge_types") or {}
    mods = line.get("mods") or []
    out = []
    for name in names:
        kinds = {m.get("t") for m in mods if m.get("n") == name}
        if name in typed and kinds and not kinds & typed[name]:
            out.append(f"{name} ({'/'.join(sorted(k or '?' for k in kinds))})")
        else:
            out.append(name)
    return out


def unread(names: list[str] | dict, reads: dict | None = None) -> list[str]:
    """The names no calculation reads, when that's all of them (a line also writing a marker
    nothing reads, like "+10 to Strength and Dexterity"'s StrDex, still counts through the rest)."""
    names = list(names.values()) if isinstance(names, dict) else names or []
    missing = sorted({n for n in names if not name_read(n, reads)})
    return missing if names and len(missing) == len(set(names)) else []


# What a line is about, and how much it matters ---------------------------------------------------

# A line is "flavour" (moves none of the tool's numbers: a boss's DPS, EHP, recovery or speed) only when it is
# recognised as such: loot, gold, experience, light radius, fishing, movement speed, item labels. Anything else the
# patterns don't recognise is "unclassified": it may move a build and nobody has read it yet, so it stays in the open
# list. Until 12 Nov 2026 the fallback was "flavour"; a sample of the 1,647 "flavour" templates of the 8 Nov report
# found most of them real (Grants Skill lines, Chain / Fork, Crushing Blows, conversion and trigger-energy gem stats,
# charges, Rage, Volatility, stun, slow, charm charges; COV1's report has the counts).
MECHANICS = (
    ("damage", r"damage|critical|penetrat|crit\b|ignite|shock|bleed|poison|freeze|chill|electrocute|"
               r"exposure|withered|wither|curse|projectile|area of effect|skill effect|accuracy|"
               r"impale|culling|cull\b|overwhelm|power charge|frenzy charge|onslaught|archon|infusion|"
               r"spell|attack|minion|totem|strike|combo|glory|empower|maximum hit|deal|"
               r"\bchain|\bfork|pierce|grants? (skill|level|summon|effect)|trigger|surge|volatility|\brage\b|"
               r"charges?\b|\bpower\b|remnant|infernal flame|crushing blow|weakness|energy|banner|valour|herald|"
               r"golem|spectre|skeleton|zombie|companion|beast|shrine|divinity|madness|lance|kill|shapeshift|slam|"
               r"grenade|crossbow|bolt|spear|arrow|bell|mine|trap|explosive|fear incarnate|mark\b|puppet|plant|"
               r"overgrow|jade|adaptation|tailwind|rhythm|fervour|haunt|abyssal|wasting|surpassing|mage's legacy|"
               r"perfect timing|on hit|hits\b|weapon"),
    ("defence", r"armour|evasion|energy shield|resist|block|damage taken|maximum life|life\b|"
                r"\bward\b|deflect|suppress|endurance charge|avoid|ailment|stun|reduction|"
                r"spirit|reservation|mana\b|darkness|guard|unaffected|dodge|parry|aegis|smoke cloud|phasing|"
                r"slow|maim|blind|debilitat|intimidat|pinn|pin\b|immobilis|regrowth|knock|frozen|thorns|consecrated"),
    ("recovery", r"regenerat|leech|recover|recoup|flask|charm|life on|mana on|refill|restore|on use|used when"),
    ("speed", r"attack speed|cast speed|skill speed|cooldown|duration|warcry speed|reload|use speed|detonation"),
    ("behaviour", r"socket|jewel|modifier|attribute|strength|dexterity|intelligence|level of|passive|"
                  r"ascendancy|keystone|equip|requirement|corpse|conquered|limit|maximum number|ring\b|"
                  r"gloves|boots|helmet|shield|instilled|transformed"),
)
MECHANIC_WEIGHT = {"damage": 4.0, "defence": 3.0, "speed": 3.0, "recovery": 2.5, "behaviour": 1.5,
                   "unclassified": 1.5, "flavour": 0.1}
FLAVOUR = re.compile(r"movement speed|rarity|quantity|light radius|experience|pickup|cosmetic|display|"
                     r"visual|currency|gold\b|fish|footprints|^corrupted$|^mirrored$|^historic$|"
                     r"^raven-touched$|^version:|selected alt variant|^maximum quality|can be modified while|"
                     r"inventory slots|chest which adds", re.I)
SOURCE_WEIGHT = {"keystone": 6.0, "ascendancy": 5.0, "notable": 3.0, "jewel socket": 1.0, "small": 0.5,
                 "unique": 1.0, "affix": 2.0, "rune": 2.0, "jewel": 1.5, "corruption": 1.0, "desecrated": 1.5,
                 "exclusive": 0.3, "flask": 1.0, "charm": 1.0, "limb": 0.5,
                 "active gem": 3.0, "support gem": 2.0, "granted skill": 1.0, "hidden": 0.2,
                 # (COV72) COVU4's PROPOSED weights for its new sources (NEW_SOURCE_WEIGHT, below)
                 "minion skill": 1.0, "spectre skill": 0.5, "beast mod": 0.5}
POOLS = {"Item": "affix", "Runes": "rune", "Jewel": "jewel", "Corruption": "corruption", "Desecrated": "desecrated",
         "Exclusive": "exclusive", "Flask": "flask", "Charm": "charm", "IncursionLimb": "limb"}
DISPLAY_STAT = re.compile(r"(^|_)(display|quality_display|visual|cosmetic|hidden|virtual|"
                          r"skill_is_|is_area_damage|base_deal_no_damage|active_skill_base|level_)|"
                          r"_is_gem$|_display_|global_|_art_|_sound|_vfx|show_average_damage|damage_prediction|"
                          r"hit_effect_index", re.I)


MOVEMENT_SPEED = re.compile(r"movement speed", re.I)
# (COV82) The models that read the build's movement speed (PoB's MovementSpeedMod, or the skill's own movement stats),
# found by grep of builder/search for MovementSpeedMod / "MovementSpeed" / movement_speed, each read by meaning
MOVEMENT_READERS = (
    "models.volt_model (Volt's charge from metres walked)", "models.momentum_model (Momentum's stacks from movement)",
    "models.knockback_model (the walk back after knockbacks, COV78)", "models.melee_catch_up (closing to a moving boss)",
    "models.shield_charge_distance_model / rake_distance_model (travel skills' distance)",
    "models.walking_calamity_buff_model, bear_stance_model, devour_target_model, alignment_seconds (moving time)",
    "models.dodge_roll / recovery.sprint_row (rolls and Sprint)", "recovery.twister_hits (the boss walking out)",
    "assumptions.fight_moves (the fight's moves: Remnant / Bloom collection, defence rolls)",
    "usage.travel_seconds / usage_rules (time walking to the boss)", "objective.with_movement / clear_estimate",
)


def mechanic(text: str) -> str:
    if MOVEMENT_SPEED.search(text) and not re.search(r"rarity|quantity|light radius|experience|pickup", text, re.I):
        # (COV82; the manager's ruling 10 Dec 03:55) movement speed is no longer flavour: MovementSpeedMod moves DPS
        # through MOVEMENT_READERS. A line PoB parses feeds MovementSpeedMod (status pob: covered); one it doesn't is open
        return "behaviour"
    if FLAVOUR.search(text) and not re.search(r"damage|critical|resist|armour|evasion|energy shield|life|"
                                             r"attack|cast speed|skill speed", text, re.I):
        return "flavour"
    if re.search(r"recover|regenerat|leech|recoup", text, re.I):
        return "recovery"
    if re.search(r"taken|on you\b|you take|^take |prevented|hits against you|(?:enemies|targets) hitting you|resistances?\b|"
                 r"armour|evasion|energy shield|block|guard|maximum life|deflect|avoid", text, re.I):
        return "defence"
    for name, pattern in MECHANICS:
        if re.search(pattern, text, re.I):
            return name
    return "unclassified"


# Gem stats that only shape how a skill looks or is aimed: art, sound, animation, indicators, auto-targeting.
FLAVOUR_STAT = re.compile(r"art_variation|_variation$|animation|statset_index|_sound|_vfx|indicator|autotarget|"
                          r"_angle|angle_allowance|ease_in|ease_out|pushiness|turn_duration|visual|recoil|"
                          r"do_not_face|face_target|warp_speed|show_|_art_|knockback|"
                          r"pickup_range|step_distance", re.I)
# ...unless the stat also names something that moves the numbers (a display pattern matched on the way past it)
NOT_FLAVOUR_STAT = re.compile(r"damage(?!_prediction)|life|mana|lose_|glory|instant|not_considered|weakness|"
                              r"per_.*knockback|area_of_effect", re.I)
STAT_BEHAVIOUR = re.compile(r"projectile_(uses|spread|maximum|minimum|distance|ballistic|speed)|spread|angle|offset|"
                            r"animation|channel_|turn_duration|check_for_targets|base_is_projectile|modular|show_|"
                            r"contact_|collide|variation|maintain_|precise_movement|range|action_distance|queue|"
                            r"_delay_ms|spacing|number_of_.*_allowed|cannot_|can_be_|_override$|statset_index|"
                            r"is_|_index|limitation|specifier|movement_speed|stun|knockback|show_|prediction|_distance|"
                            r"repeat_interval|remnant_duration|_debuff_duration_ms|attack_duration_ms|ground_effect_area|"
                            r"radius|area_of_effect", re.I)
# (COV37, GEM15's find: has_freeze_cull, Arctic Howl's "Freeze enemies that are Primed for Freeze", moves Freeze uptime, so
# it's "damage" through STAT_KINDS' "freeze", not behaviour: taken out of STAT_BEHAVIOUR, where it never applied anyway)
STAT_KINDS = (
    ("damage", r"damage|crit|penetrat|exposure|_as_|wither|shock|ignite|poison|bleed|impale|freeze|chill|"
               r"electrocut|cull|additional_projectile|number_of_projectiles|chain|repeat|echo|_final|"
               r"convert|conversion|physical|fire|cold|lightning|chaos|glory|energy|trigger|magnitude|"
               r"effect_\+%|empower|power_charge|frenzy|charge|rage|infusion|stage|maim|herald|consume|"
               r"interval_ms|usages|jagged|ground"),
    ("defence", r"armour|evasion|energy_shield|block|resist|damage_taken|maximum_life|ward|guard|stun|blind|"
                r"slow|dodge|parry"),
    ("recovery", r"leech|regen|recover|recoup|life_gain|mana_gain|remnant|orb"),
    ("speed", r"speed|cooldown|duration"),
)


# Gem behaviour that decides how many hits a use makes on a boss, or how often it's used: counts of projectiles, chains,
# forks, pierces, splits, repeats, beams, waves, totems, minions, corpses, stacks, explosions, and cooldowns
BEHAVIOUR_DAMAGE = re.compile(r"number_of|projectiles?_nova|projectile_count|additional_projectile|chain|fork|pierce|split|"
                              r"hits?_allowed|hit_limit|repeat|_allowed|maximum_number|cooldown(?!_recovery_modifiers)|totem|"
                              r"corpse|stacks|explosion|fissure|beams?\b|waves?\b|pustule|_per_second|per_minute", re.I)


# (COV82, 9 Dec 2026) Flavour closes re-read by meaning and REOPENED: each stat's id matched a flavour pattern
# ("animation", "_angle", "movement_speed", "knockback") but its meaning moves a number; open at that mechanic until a
# model reads it (scratch/manager/workers/COV82.report.md, "Routed" 1-4).
REOPENED_FLAVOUR = {
    "action_attack_or_cast_time_uses_animation_length": "speed",  # the use takes its animation's length (R35-5)
    "cascade_aftershock_angle_offset_override": "behaviour",  # Sunder's wave areas bent off the line (R42-5's 2.5)
    "twister_base_movement_speed": "behaviour",  # the twisters' speed in recovery.twister_hits' pass term
}


def stat_mechanic(stat: str) -> str:
    """What a gem stat is about, from its id. "flavour" only for display stats and stats that shape how a skill
    looks or is aimed (art, animation, indicators, auto-targeting); a stat about where or how a skill lands (radius,
    range, "cannot_...", overrides) is "behaviour", and one no pattern recognises is "unclassified", not flavour."""
    if stat in REOPENED_FLAVOUR:
        return REOPENED_FLAVOUR[stat]
    if stat.endswith("_is_gem") or re.search(r"^(display|quality_display)_|_display_|show_average|cursor_targeting|^base_deal_no_damage", stat) \
            or (DISPLAY_STAT.search(stat) or FLAVOUR_STAT.search(stat)) and not NOT_FLAVOUR_STAT.search(stat):
        return "flavour"
    if BEHAVIOUR_DAMAGE.search(stat):  # how many hits a use makes, or how often: it changes damage on a boss
        return "behaviour"
    for name, pattern in STAT_KINDS:
        if re.search(pattern, stat, re.I):
            return name
    if STAT_BEHAVIOUR.search(stat):
        return "behaviour"
    return "unclassified"


def template(text: str) -> str:
    return NUMBER.sub("#", text).strip()


# (COV63; NINJA1's gap list via the manager 27 Nov 15:22: Zarokh's Gift on 14 of THE USER's 21 builds read as `none`)
# A jewel-socket node's own "stat" is the socket's label, not a modifier: Zarokh's Gift (node 11184, the only
# Socket-type line in gaps.json: checked, gaps.json passives by type Normal 499 / Notable 364 / Keystone 21 / Socket 1)
# carries "Sinister Jewel Socket", which ModCache leaves as text, but PoB's tree makes the node itself a socket
# (TreeData 0_5 tree.json: isJewelSocket, sinister, aliasPassiveSocket DeliriumAnoint_ZarokhsGift_; ItemsTab.lua 2651:
# a Sinister socket takes non-unique jewels), and the jewel in it is counted: probe POE2T6993 (scratch/cov63/
# sinister_probe.py, example build 1): emptying "Jewel 11184" (a rare with 7% increased Attack Speed) moves TotalDPS
# 7,274,670.6 -> 6,543,469.7 and Speed 4.608 -> 4.490. So the label line is PoB's: the socket is read as a socket.
SOCKET_LABEL = re.compile(r"^(?:Sinister )?Jewel Socket$", re.I)
SOCKET_LABEL_WHY = ("the node is a jewel socket in PoB's tree (isJewelSocket; this line is its label): a jewel in it is "
                    "counted (probe POE2T6993)")


def socket_label_status(line: str, kind: str) -> tuple[str, str | None, str] | None:
    """("pob", None, why) for a jewel-socket node's label line (SOCKET_LABEL's note), else None."""
    if kind == "jewel socket" and SOCKET_LABEL.match(line.strip()):
        return "pob", None, SOCKET_LABEL_WHY
    return None


def passive_kind(gap: dict) -> str:
    if gap.get("ascendancy"):
        return "ascendancy"
    return {"Keystone": "keystone", "Notable": "notable", "Socket": "jewel socket"}.get(gap.get("type"), "small")


def unique_popularity(league: str | None = None) -> dict[str, float]:
    """Source weight per unique from poe.ninja's economy cache (listings and price; never fetched here)."""
    from builder.data.prices import PriceFeed

    root = ROOT / "data" / "prices"
    leagues = sorted((p for p in root.iterdir() if (p / "uniques").is_dir()), key=lambda p: p.stat().st_mtime) \
        if root.exists() else []
    if not leagues:
        return {}
    table = PriceFeed(root).table(league or leagues[-1].name, refresh=False)
    weights = {}
    for name in table.uniques:
        price = table.unique(name)
        listings = (price.listings or 0) if price else 0
        value = (price.divine or 0) if price else 0
        weights[name] = 1.0 + math.log10(1 + listings) + (1.0 if value >= 1 else 0.0)
    return weights


# Statuses -----------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def cached_templates(src: Path = POB_SRC) -> dict[str, bool]:
    """PoB's ModCache (its parse of every tree and unique line it has seen), by number template:
    True if some line of that template parses."""
    found: dict[str, bool] = {}
    path = src / "Data" / "ModCache.lua"
    if path.exists():
        for m in re.finditer(r'^c\["(.*)"\]=\{(.*)\}$', path.read_text(encoding="utf-8"), re.M):
            # (COV82, POBA3's finding 5) an EMPTY mod list ({{},nil}: ModParser's `= { }` rules, e.g. "reflects (%d+)
            # physical damage to melee attackers", 5245) is PoB knowingly reading nothing, not a parse: before, 25 lines
            # of 5 such templates counted `pob` through the rolled-line rule (18 of them "Reflects # Physical Damage")
            parsed = (not m.group(2).startswith("nil") and not m.group(2).startswith("{}")
                      and m.group(2).endswith(",nil"))
            key = template(m.group(1))
            found[key] = found.get(key, False) or parsed
    return found


# (COVU3, 5 Dec 2026) The uniques the tool adds where PoB's list has none (builder/data/tool_uniques.json: The Master's
# Reach; GEM59's "replaces" copies of PoB's own uniques are left to PoB's rows) have no rows in PoB's dumped gaps.json, so context.corrected_raw added no ledger
# stand-in for their lines PoB ignores: The Master's Reach's "(80-100)% of damage taken from enemies with an Open Weakness
# Recouped as Life" (COV33's items-recoup-life-open-weakness) was never applied (PoB part-parses it, ModCache 5278:
# leftover text, so nothing). Their ignored lines: each line whose template (at its top roll, and as written) PoB's
# ModCache doesn't parse whole, or doesn't hold, and that Item.lua doesn't read itself (ITEM_TEXT_READS). A line PoB
# never cached but would parse can only gain a stand-in if a ledger entry translates it, and every such entry is a
# pob_gap (PoB ignores the line), so nothing is counted twice.
RANGE_ROLL = re.compile(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)")
TOOL_UNIQUE_SKIP = re.compile(r"^(?:Implicits: \d+|Requires .*|Quality: .*|Variant: .*|Selected Variant: .*|"
                              r"League: .*|Source: .*|Has Alt Variant.*|Item Level: .*|Sockets: .*|Rune: .*|LevelReq: .*|"
                              r"Selected Alt Variant.*|Limited to: \d+|"  # (ITEMS30: Pale Sovereign's Demand)
                              r"(?:Selected )?Base Variant: .*)$")


# (ITEMS5, 12 Dec 2026) Lines of the tool's / the preview's uniques whose exact template no 0.5 ModCache line has, yet
# PoB's own parser reads (the bridge-wrapped modLib.parseMod, tools/engine2/probe_tree.py's Lua): probe POE2T15229
# (scratch/items5/probe_gap_parse.py on the probe server, 12 Dec 06:20; every gap line rolled at its whole-number midpoint;
# 33 of 255 supported; raw: scratch/items5/gap_parse.json). Template -> PoB's parse (modifier name and type).
# "Grants Skill: Level # Unleash", which PoB resolves to SupportUnleashPlayer (the support gem's id: ModParser's
# gem-name lookup holds one id per name), is here since ITEMS6's ledger entry re-maps it to the castable UnleashPlayer.
# (ITEMS7, 12 Dec 2026; AUDIT89 A67-199 / A67-200: PARSE != APPLY) A parse alone retires nothing: every row below was
# MEASURED APPLIED on real PoB, the unique's own text with the line against the same text without it, equipped raw (no
# ledger) on a build where the line should matter, PoB's whole main output diffed (scratch/items7/probe7.py; probe
# server POE2T15237 / POE2T15238 with the 1.0 overlay 27335028, POE2T15239 with 1.0 rules and the overlay off; raw
# scratch/items7/probe7_10.json / probe7_05.json). The number after each row is the measured with / without.
# Three of ITEMS5's 33 were NOT applied and are gap rows again (MEASURED_NOT_APPLIED below). Agnar's three weapon lines
# and Caged Mammoth's Detonation Time moved nothing with the overlay off only because PoB 0.5's data has no skill they
# reach (no sword attack; no melee skill with a detonation time: grep of Data/Skills/act_*.lua weaponTypes /
# base_skill_detonation_time, 12 Dec); with the overlay on they apply.
MEASURED_NOT_APPLIED = {
    # AUDIT89 POE2T11980 / 11981 and here: IgniteDPS x1.000 in both data modes, on Benevolence's own Commander Sword
    # (Charged Slash) and on AUDIT89's Flanged Mace (Boneshatter): PoB tags it ModFlag.Weapon and never applies it.
    # UNIQ10's ledger stand-in (uniq10-ignite-magnitude-this-weapon) applies x3.5 and needs the gap row to be added.
    '#% increased Magnitude of Ignite inflicted with this weapon': 'AilmentMagnitude INC',  # Benevolence
    # GemProperty LIST, keyword "trap": Fire Trap (1.0 overlay) 9.6096 DPS with and without; 0.5 data has no player
    # trap skill. An UNDERCOUNT of +1 level for trap builds until a reader or a stand-in exists.
    '# to Level of all Trap Skills': 'GemProperty LIST',  # Rune Gear
    # CritChance INC tagged SkillType Hazard: Fire Trap (a Hazard in the overlay) moved nothing; Ice Shards (0.5) didn't
    # run. UNVERIFIED either way (no measured effect): kept a gap row.
    '#% increased Hazard Critical Hit Chance': 'CritChance INC',  # The Infinite Pursuit
}
PROBED_PARSES = {
    '#% chance to inflict Bleeding on Critical Hit with Spells': 'BleedChance BASE',  # Shattered Moon: BleedChanceOnCrit 38 / 0
    '#% increased Block chance while Sprinting': 'BlockChance INC',  # Legionstride: BlockChanceOverCap 62 / 6 (Sprinting)
    '#% increased Damage while on Low Life': 'Damage INC',  # Redbeak: CombinedDPS 40.5 / 20.4 (1.0), 176.7 / 88.4 (0.5)
    '#% increased Damage while on Low Mana': 'Damage INC',  # Bluetongue: CombinedDPS 26.3 / 13.1 (1.0), 176.7 / 88.4
    '#% increased Immobilisation Buildup': 'EnemyImmobilisationBuildup INC',  # Agnar: FreezeBuildupAvg 0.0123 / 0.0070
    '#% more Spell Cold Damage': 'ColdDamage MORE',  # Shattered Moon: TotalDPS 197.75 / 126 (both modes)
    '#% more Spell Fire Damage': 'MORE (Fire spells)',  # (ITEMS14) Ashcaller / The Searing Touch: POE2T26001, Fireball AverageHit 293.66 / 195.68 (x1.50, as '50% more Spell Damage')
    '#% more Spell Damage': 'Damage MORE',  # Screamcatcher: TotalDPS 22.19 / 11.68 (spell Physical: it deals no Elemental)
    '#% more Spell Physical Damage': 'PhysicalDamage MORE',  # Ervig's Cane: PhysicalHitAverage 11.6 / 7.5
    '#% of Physical Attack Damage Leeched as Life': 'PhysicalDamageLifeLeech BASE',  # Carnage Heart: LifeLeechRate 23.8 / 0
    'Allies in your Presence deal # to # added Attack Physical Damage': 'ExtraAura LIST; ExtraAura LIST',  # Hand of Weeping Black: Minion.TotalDPS 39.83 / 37.42
    'Cannot be Frozen': 'FreezeImmune FLAG',  # Shiversting: FreezeAvoidChance 100 / 0
    'Cold Damage also Contributes to Bleeding Magnitude': 'ColdCanBleed FLAG',  # Shattered Moon: BleedDPS 77.3 / none
    'Every Rage also Grants #% increased Freeze Buildup': 'EnemyFreezeBuildup INC',  # Nighthowl: FreezeBuildupAvg 0.0041 / 0.0025 (30 Rage)
    'Every Rage also grants #% increased physical Damage Taken': 'PhysicalDamageTaken INC',  # Abyssus: PhysicalTakenHitMult 1.183 / 0.91 (30 Rage)
    'Grants Skill: Level # Archmage': 'ExtraSkill LIST',  # The Thaumic Draw: +ArchmagePlayer
    'Grants Skill: Level # Enduring Legacy': 'ExtraSkill LIST',  # (ITEMS14) The Fallen Formation: POE2T26002, 1.0 overlay, +Enduring Legacy
    'Grants Skill: Level # Galvanic Field': 'ExtraSkill LIST',  # Grasp of Undeath: +GalvanicFieldBuffPlayer
    'Grants Skill: Level # Mana Tempest': 'ExtraSkill LIST',  # The Thaumic Draw: +ManaTempestPlayer
    'Grants Skill: Level # Maul': 'ExtraSkill LIST',  # Dreadroar: +BearMaulPlayer
    'Grants Skill: Level # Rend': 'ExtraSkill LIST',  # Fellflight: +WyvernRendPlayer
    'Grants Skill: Level # Shred': 'ExtraSkill LIST',  # Nighthowl: +WolfShredPlayer
    'Grants Skill: Level # Untether': 'ExtraSkill LIST',  # The Master's Reach: +AbyssalLivingBomb
    'Has # Charm Slots': 'CharmLimit BASE',  # Molten Tenet: CharmLimit 2 / 0
    'Hits with this Weapon have # to # Added Cold Damage per Player Level': 'ColdMin BASE; ColdMax BASE',  # Agnar: CombinedDPS 373.3 / 15.6 (1.0)
    'Leech #% of Physical Attack Damage as Life against Ignited Enemies': 'PhysicalDamageLifeLeech BASE',  # Corona of the Red Sun: LifeLeechRate 4.5 / 0 (enemy Ignited)
    'Life Leech recovers based on your Cold damage as well as Physical damage': 'LifeLeechBasedOnColdDamage FLAG',  # Agnar: LifeLeechRate 76.6 / 0.49 (1.0)
    'Life Leech recovers based on your Fire damage as well as Physical damage': 'LifeLeechBasedOnFireDamage FLAG',  # Corona of the Red Sun: LifeLeechRate 5.63 / 2.21
    'Mana Leech recovers based on Lightning Damage as well as Physical Damage': 'ManaLeechBasedOnLightningDamage FLAG',  # The Thaumic Draw: ManaLeechRate 5.29 / 0.089
    'Melee Skills have #% reduced Detonation Time': 'DetonationTime INC',  # Caged Mammoth: Earthquake DetonationTime 2 / 4 (1.0)
    'You are Cursed with Despair': 'ExtraCurse LIST',  # Coward's Legacy: ChaosResist -35 / 0
    # (ITEMS6, probe POE2T15230: scratch/items6/probe6.py, raw scratch/items6/probe6.json) PoB's parse: PhysicalMin /
    # PhysicalMax BASE, local to the weapon's hits (Condition:{Hand}Attack), PerStat Spirit div 10
    'Hits with this weapon have # to # Added Physical Damage per # Spirit': 'PhysicalMin BASE; PhysicalMax BASE',  # Ancestral Arbalest: CombinedDPS 128.3 / 85.5 (1.0)
    # (ITEMS6) PoB parses it to an ExtraSkill of the support's id; the ledger's pob_wrong granted-roaring-staff-unleash
    # (items-items6.yaml) re-maps it to UnleashPlayer through installLedgerSkill, so it is no longer a gap row. (ITEMS7)
    # Raw, it moves nothing (POE2T15238 / 15239: no skill added); applied through the re-map: POE2T15232 / POE2T15236
    # (the corrected text adds UnleashPlayer)
    'Grants Skill: Level # Unleash': 'ExtraSkill LIST (re-mapped: granted-roaring-staff-unleash)',  # Screamcatcher
    # (ITEMS7: the 5 new uniques of 12 Dec, probe POE2T15240, scratch/items7/probe7b.py, 1.0 overlay: the skill appears)
    'Grants Skill: Level # Blood Sacrifice': 'ExtraSkill LIST',  # Viper's Pledge: +Blood Sacrifice
    'Grants Skill: Level # Suspend in Time': 'ExtraSkill LIST',  # The Sands of Time: +Suspend in Time
    'Grants Skill: Level # Transience': 'ExtraSkill LIST',  # The Sands of Time (Chronal Sceptre's own): +Transience
    # (ITEMS9: the reworked uniques' 1.0 lines, builder/search/unique_lines10.py; probe POE2T24106, scratch/items9/probe9.py,
    # 1.0 overlay 27335028: each line with vs without on its unique; every grant adds its skill, the Regeneration line
    # LifeRegen 0 -> 7.5 (the mid roll; Spark's casts make "cast a Spell Recently" true)). Under PoB 0.5 the grants find
    # no skill (no 0.5 data): they move nothing there, as Beetlebite's Beetle Swarm.
    'Grants Skill: Level # Guillotine': 'ExtraSkill LIST',  # Apron of Emiran
    'Grants Skill: Level # Oaksworn Flame': 'ExtraSkill LIST',  # Ashrend
    'Grants Skill: Level # Storm Caster': 'ExtraSkill LIST',  # Byrnabas
    "Grants Skill: Level # Candlemaker's Incinerate": 'ExtraSkill LIST',  # Candlemaker
    'Grants Skill: Level # Shadow Illusion': 'ExtraSkill LIST',  # Gloomform
    'Grants Skill: Level # Arctic Tomb': 'ExtraSkill LIST',  # Icetomb
    'Grants Skill: Level # Idle Hands': 'ExtraSkill LIST',  # Idle Hands
    'Grants Skill: Level # Geyser': 'ExtraSkill LIST',  # Keelhaul
    'Grants Skill: Level # Self Sacrifice': 'ExtraSkill LIST',  # Ligurium Talisman
    "Grants Skill: Level # Siren's Scales": 'ExtraSkill LIST',  # Nightscale
    'Grants Skill: Level # Bastion of Light': 'ExtraSkill LIST',  # Obern's Bastion
    'Grants Skill: Level # Power Leylines': 'ExtraSkill LIST',  # Powertread
    'Grants Skill: Level # Empower Medallion': 'ExtraSkill LIST',  # Rondel of Fragility
    'Grants Skill: Level # Bonespear Field': 'ExtraSkill LIST',  # The Infinite Pursuit
    'Grants Skill: Level # Anchor Drop': 'ExtraSkill LIST',  # Tidebreaker
    'Grants Skill: Level # Stone Ward': 'ExtraSkill LIST',  # Titanrot Cataphract
    'Regenerate # Life per second if you have cast a Spell Recently': 'LifeRegen BASE (CastSpellRecently)',  # Lifesprig
}


@lru_cache(maxsize=1)
def tool_unique_gaps() -> dict[str, frozenset[str]]:
    """(COVU3, above) {tool unique name: its lines (variant tags stripped) PoB ignores}. (ITEMS2, R10) And a replacing
    entry's 1.0 text ("raw_1_0"): PoB's gaps.json rows hold its 0.5 text only, so a line the 1.0 text adds that PoB
    ignores ("Hits against Frozen Enemies treat ... as inverted", The Pandemonius) had no row: no ledger stand-in, no
    audit line. Its 1.0-only lines are read as a tool unique's, whatever the rules (under 0.5 no text holds them)."""
    from builder.data import tool_uniques

    rows = tool_uniques()
    found = _unique_gaps_of(rows)
    tag = re.compile(r"\{[^}]*\}")
    newer = []
    for row in rows:
        if row.get("replaces") and row.get("raw_1_0"):
            old = {tag.sub("", line).strip() for line in row["raw"].splitlines()}
            body = row["raw_1_0"].splitlines()
            body = body[1:] if body and body[0].startswith("Rarity:") else body  # (name and base first, as below)
            newer.append({"name": row["name"], "raw": "\n".join(
                body[:2] + [line for line in body[2:] if tag.sub("", line).strip() not in old])})
    for name, lines in _unique_gaps_of(newer).items():
        found[name] = found.get(name, frozenset()) | lines
    from builder.search.unique_lines10 import ignored_lines  # (ITEMS9: the 1.0 lines added to PoB's own uniques)

    for name, lines in ignored_lines().items():
        found[name] = found.get(name, frozenset()) | lines
    return found


# (COV81, 9 Dec 2026; coverage ColdDamageIgnitesUnique__1) The 1.0 preview uniques (builder/preview/uniques.json: new in
# 1.0, or "changed": their 1.0 text replaces PoB's 0.5.5 one; preview.add_uniques, in the search under the 1.0 rules)
# have no rows in PoB's dumped gaps.json for their 1.0 text either, so context.corrected_raw added no ledger stand-in for
# their lines PoB ignores: Blueflame Bracers' 1.0 rework (1.0.0 line 222) "Cold Damage from Hits also Contributes to
# Flammability and Ignite Magnitudes" (items-cold-contributes-to-ignite: "Your Cold Damage can Ignite") was never applied.
# Their ignored lines are read as the tool uniques' (_unique_gaps_of). Added for every row whatever the rules: a name the
# search's unique list doesn't hold (0.5 without the preview switch) is never looked up, and a changed unique's 0.5.5
# gap lines aren't in its 1.0 text.
@lru_cache(maxsize=1)
def preview_unique_gaps() -> dict[str, frozenset[str]]:
    """{preview unique name: its 1.0 lines (variant tags stripped) PoB ignores} (the note above)."""
    from builder import preview

    return _unique_gaps_of(preview.unique_rows())


def _unique_gaps_of(uniques: list[dict]) -> dict[str, frozenset[str]]:
    """{unique name: its lines PoB ignores} for uniques with no rows in PoB's gaps.json (COVU3's reading)."""
    cached = cached_templates()
    tag = re.compile(r"\{[^}]*\}")
    out: dict[str, set[str]] = {}
    for unique in uniques:
        if unique.get("replaces"):  # (GEM59's newer copies of PoB's own uniques: PoB's gaps rows hold those)
            continue
        body = unique["raw"].splitlines()
        body = body[1:] if body and body[0].startswith("Rarity:") else body  # (COV81: preview rows open with a Rarity line)
        for line in body[2:]:
            text = tag.sub("", line).strip()
            if not text or TOOL_UNIQUE_SKIP.match(text) or any(rx.match(text) for rx, _ in ITEM_TEXT_READS):
                continue
            rolled = RANGE_ROLL.sub(lambda m: m.group(2), text)
            if cached.get(template(rolled)) or cached.get(template(text)) or template(rolled) in PROBED_PARSES:
                continue
            out.setdefault(unique["name"], set()).add(text)
    return {name: frozenset(lines) for name, lines in out.items()}


# Lines ModParser ignores but PoB's Classes/Item.lua reads from the item text itself (COV36), each with its probe:
# - "This item gains bonuses from Socketed Items as though it was <type>" (Darkness Enthroned's five variants, The Bringer
#   of Rain, Grasping Ring): Item.lua 1279 captures <type> into socketedAugmentTypeOverride and GetSocketedAugmentTypes
#   applies the augments' <type> lines. Probe POE2T2594 (tests/test_as_though_body_armour.py): The Bringer of Rain takes
#   Amanamu's Gaze's body armour line (more Armour than without the line), Darkness Enthroned (a belt) Desert Rune's.
# - "This item gains bonuses from Socketed Soul Cores as though it was also <type>" (Atziri's Splendour's four variants,
#   their Vaal Cultivated outcomes): Item.lua 1280 captures <type> into socketedSoulCoreType and 1527 applies a Soul
#   Core's <type> line too. Probe POE2T2599 (tests/test_as_though_soul_core.py): Atziri's Splendour (Helmet) with a Soul
#   Core of Zalatl, whose only line is its helmet "5% increased maximum Mana": Mana 444 with the line, 424 without, 424
#   with no core.
ITEM_TEXT_READS = [
    (re.compile(r"^This item gains bonuses from Socketed Items as though it was a? ?.+$", re.I),
     "PoB's Item.lua reads it from the item text (socketedAugmentTypeOverride, Item.lua 1279; probe POE2T2594)"),
    (re.compile(r"^This item gains bonuses from Socketed Soul Cores as though it was also a? ?.+$", re.I),
     "PoB's Item.lua reads it from the item text (socketedSoulCoreType, Item.lua 1280 / 1527; probe POE2T2599)"),
    # (COV41) Kalandra's Touch's "Reflects opposite Ring": ModParser leaves it unparsed (display only, 3467), but
    # CalcSetup 1637-1650 copies the other ring's mods onto it by the item's name (and CalcPerform 1493 / ModStore 810
    # swap ring-slot lookups). Probe POE2T3865 (scratch/cov41/probe_kalandra.py): a +100 Life / Mana rare in Ring 1, a
    # blank rare in Ring 2: Life 1355; Kalandra's Touch in Ring 2: Life 1460 (the ring counted twice).
    (re.compile(r"^Reflects opposite Ring$", re.I),
     "PoB copies the opposite ring onto Kalandra's Touch by the item's name (CalcSetup 1637; probe POE2T3865)"),
    # (ITEMS30) Pale Sovereign's Demand: the bridge turns an Affinity into the bonuses the worn items reach (builder/search/
    # affinity.py; tests/test_items30_affinity_pob.py on real PoB). What each bonus counts is the result's own row
    (re.compile(r"^Grants (?:Lesser|Moderate|Greater) .+ Affinity$", re.I),
     "the tool counts the worn items and adds the bonuses they reach (bridge.lua BRIDGE_R10.affinityJewel)"),
    # (COV83; the manager 10 Dec 05:39 (1), R104-22) The Unborn Lich's "(60-80)% increased Desecrated Modifier
    # magnitudes": ModParser leaves it unparsed, but Item.lua 1251-1340 collects it (modMagnitudeMods) and 1649-1700
    # raises the item's {desecrated} lines by it on an item PoB treats as crafted, which the unique's text is
    # ("Crafted: true"); ours adds nothing (ledger.items.magnitude_lines reads only "Explicit <type>" lines, and only on
    # non-unique items), so it applies once. Carriers (checked: PoB Data/Uniques grep "Modifier magnitudes": staff.lua,
    # The Unborn Lich alone; its mod UniqueDesecratedModEffect1). Probe POE2T17414 (tests/test_engine_cov83.py): its
    # Spirit with the line above without.
    (re.compile(r"^(?:\(\d+-\d+\)|\d+)% increased Desecrated Modifier magnitudes$", re.I),
     "PoB's Item.lua raises the crafted unique's {desecrated} lines by it (modMagnitudeMods, Item.lua 1649; "
     "probe POE2T17414)"),
]


# (COV77, 9 Dec 2026; probe POE2T16311, tests/test_engine_cov77_tribute.py pins both sets) Undying Hate's Tribute
# notables (timeless.json historic_overrides) through PoB's own parser: these lines parse whole with their "if you have
# at least N Tribute" (ModParser's StatThreshold on stat Tribute, PoB's output.Tribute from the conquered small passives'
# +3 / +5); TRIBUTE_BRIDGE_READS' bare lines parse only without the suffix, so the bridge's overrideNode adds the same
# tag to the bare mods.
TRIBUTE_SUFFIX = re.compile(r",? if you have at least \d+ Tribute$")
TRIBUTE_POB_READS = frozenset({
    "+1% to all maximum Resistances if you have at least 100 Tribute",
    "+1 to Maximum Endurance Charges if you have at least 100 Tribute",
    "+1 to Maximum Power Charges if you have at least 100 Tribute",
    "+1 to Maximum Frenzy Charges if you have at least 100 Tribute",
    "+40% of Armour also applies to Elemental Damage if you have at least 100 Tribute",
    "5% of Thorns Damage Leeched as Life if you have at least 100 Tribute",
    "50% increased Curse Duration if you have at least 100 Tribute",
    "15% increased Aura Magnitudes if you have at least 100 Tribute",
    "20% increased Block chance if you have at least 100 Tribute",
    "8% increased Spirit if you have at least 100 Tribute",
    "5% increased maximum Life if you have at least 100 Tribute",
    "5% increased Maximum Mana if you have at least 100 Tribute",
    "50% increased Damage with Hits against Rare and Unique Enemies if you have at least 100 Tribute",
})
TRIBUTE_BRIDGE_READS = frozenset({
    "Ignore all Movement Penalties from Armour", "Warcries Empower an additional Attack",
    "Targets can be affected by +1 of your Poisons at the same time", "Minions Revive 20% faster", "+1 Charm Slot",
    "Charms gain 1 charges per Second", "Leech Life 35% faster",
})


def ignored_line_status(line: str, on_passive: bool) -> tuple[str, str | None, str]:
    """Status of a line PoB's parser ignores: a ledger translation, a custom model, or nothing."""
    if RANGE_TEXT.search(line) and cached_templates().get(template(line)):
        # A unique's roll range like "+(-40-40)%" fails at its middle roll ("0%"); rolled, PoB parses it
        return "pob", None, "PoB parses the rolled line (only the range text fails)"
    if not on_passive and (read := next((why for rx, why in ITEM_TEXT_READS if rx.match(line.strip())), None)):
        return "pob", None, read
    if entry := model_entry(line):
        return "model", entry.id, f"fed to the {entry.raw['model']} model"
    if translated := translate(line, tree=on_passive):  # (TREAD4: items_only entries skipped on passives)
        entry, lines = translated
        if not entry.on_items and not on_passive:
            # (a `share:` line has an item form since COV17: ledger.item_lines; flag:, if: and mult: lines don't)
            return "none", entry.id, "ledger entry is conditional, which applies on passives only"
        if not lines and entry.raw.get("absorbed_by"):
            return "ledger", entry.id, "absorbed by an assumption: " + entry.raw["absorbed_by"]
        return "ledger", entry.id, "no effect on what's calculated" if not lines else "translated"
    if condition := resolver_condition(line):
        return "model", f"condition:{condition.var}", f"a source of {condition.label} for the condition resolver"
    if entry := play_row_entry(line):
        return "model", entry.id, f"read by the {entry.raw['model']} play row (0 in the headline: part-time)"
    return "none", None, "PoB ignores the line"


def noop_status(line: str, missing: list[str], on_item: bool) -> tuple[str, str | None, str]:
    """Status of a line PoB parses into names no calculation reads (a no-op; COVD1, 12 Nov 2026: no ledger route could
    close one, the audit added them as "none" unconditionally). What closes one, and only where it really applies:
    - a custom model or the condition resolver reads the line (bridge.sourceLines gives every line, parsed or not);
    - a `pob_wrong` entry replaces the line with one PoB calculates: applied on items (uniques' text, rares' affixes
      and implicits, runes: context.corrected_raw, ledger/items.corrected_item), not on passives or Timeless passives;
    - a ledger entry that records "no effect" (no replace lines): nothing to apply.
    A `pob_gap` translation isn't applied to a line PoB parses (only to lines it ignores), so it doesn't close one."""
    unread_why = "parsed, but no calculation reads " + ", ".join(missing)
    if entry := model_entry(line):
        return "model", entry.id, f"{unread_why}; fed to the {entry.raw['model']} model"
    if condition := resolver_condition(line):
        return "model", f"condition:{condition.var}", f"{unread_why}; a source of {condition.label} for the condition resolver"
    if fixed := wrong(line):
        if on_item and fixed[1] is None:
            return "ledger", fixed[0].id, f"{unread_why}; switched off on items, a model reads it (pob_wrong)"
        if on_item:
            return "ledger", fixed[0].id, f"{unread_why}; replaced by a line PoB calculates (pob_wrong)"
        return "none", fixed[0].id, f"{unread_why}; a pob_wrong entry replaces it, but only on items, not passives"
    if translated := translate(line):
        entry, lines = translated
        if not lines:
            return "ledger", entry.id, f"{unread_why}; recorded as no effect on what's calculated"
        return "none", entry.id, f"{unread_why}; a ledger entry translates it, but translations apply only to lines PoB ignores"
    if unused := parsed_unused(line):
        return "none", unused.id, f"{unread_why}; {unused.title} (routed to {unused.raw.get('owner', '?')})"
    if entry := play_row_entry(line):
        return "model", entry.id, f"{unread_why}; read by the {entry.raw['model']} play row (0 in the headline: part-time)"
    return "none", None, unread_why


def unused_status(line: str, entry) -> tuple[str, str | None, str]:
    """Status of a line PoB parses and whose names are read, but which a `parsed_unused` entry records as moving none of
    the tool's numbers (COV27; ledger/__init__'s notes): not counted, unless a model now reads the line."""
    if model := model_entry(line):
        return "model", model.id, f"fed to the {model.raw['model']} model"
    return "none", entry.id, (f"parsed and read by PoB, but not applied where the tool counts it: {entry.title} "
                              f"(routed to {entry.raw.get('owner', '?')})")


APPLIED_POOLS = {"Item", "Jewel", "Flask", "Charm", "Runes", "implicit"}


def not_applied(status: str, entry: str | None, reason: str, pool: str = "Item", bonded: bool = False,
                unique_templates: frozenset[str] = frozenset(), line: str = "") -> tuple[str, str | None, str]:
    """Whether the search applies a ledger translation of this item line (COV1's finding, 12 Nov 2026: until then
    only passive lines and unique items' text got them, and the audit counted 64 item lines covered that no build got).
    Since COV2 (builder/ledger/items.py) the search applies them to rare, magic and normal items' affix and implicit
    lines and to socketed runes (`pool` "Item", "Jewel", "Flask", "Charm", "Runes", "implicit"); since COV13 a rune's
    or Idol's Bonded line too, under PoB's own Bonded switch (items.py: it counts only with a Bonded source, Wisdom of
    the Maji or an Idol in an item that lets Idols use their Bonded lines; `bonded` is kept for callers). Still not
    applied: corruption and limb mods (the search never rolls them), a unique's own mod
    ("Exclusive": applied through the unique's text when PoB lists the line among the unique's ignored ones, so it
    is counted there), and Timeless jewels' passives ("legion"). Desecrated ones are rolled only with SEARCH's switches
    on (OFF by default): counted covered since COV82 (THE USER's ruling, 10 Dec), listed apart (switch_off). An entry
    recording "no effect" needs nothing applied."""
    if status != "ledger" or reason != "translated":
        return status, entry, reason
    if pool in APPLIED_POOLS:
        return status, entry, reason
    if pool == "Exclusive" and template(line) in unique_templates:
        return status, entry, "translated in the unique's own text (its unique record)"
    if pool == "Exclusive" and template(line) in stonefist_templates():
        # (COV46) a hand-wraps line of a unique Way of the Stonefist transforms (poe2db's text, builder/search/
        # stonefist.py): its translation is applied there (stonefist.ledger_corrected)
        return status, entry, "translated in Way of the Stonefist's transformed unique text (stonefist.ledger_corrected)"
    if pool == "Desecrated":
        # (COV82; THE USER's ruling, 10 Dec 00:46: COVERED, modelled, the search rolls them only with the switch on)
        # since train 99 (SEARCH30 / 31, builder/search/desecrated.py) the search can roll one Desecrated affix on a rare,
        # through rares.py's corrected_item (so the translation applies), but only with its switches on (all OFF by
        # default; SEARCHB24 owns making them pay). Covered, and listed apart (report["switch_off"]) so it stays visible.
        return "ledger", entry, SWITCH_OFF_WHY + DESECRATED_SWITCHES
    why = {"Exclusive": "a unique's mod PoB doesn't list among the unique's ignored lines",
           "legion": "a Timeless jewel's passive (the tree side)",
           }.get(pool, f"the search never rolls {pool} mods")
    return "none", entry, f"{NOT_APPLIED_WHY}{why}"


NOT_APPLIED_WHY = "a ledger entry translates it, but the search doesn't apply it: "
SWITCH_OFF_WHY = "modelled, search switch off: "
DESECRATED_SWITCHES = ("a ledger entry translates it; the search rolls Desecrated mods only with POE2_SEARCH_DESECRATED / "
                       "_BREACH / _JEWEL on (all OFF by default, builder/search/desecrated.py; SEARCHB24 owns making them "
                       "pay)")


def switch_off(records: list[dict]) -> list[dict]:
    """(COV82) Lines counted covered whose model the search uses only with a switch on (SWITCH_OFF_WHY): by template,
    with their sources, so the report and progress_metrics print them apart from what every search applies."""
    rows: dict[str, dict] = {}
    for record in records:
        if record["status"] == "ledger" and record["reason"].startswith(SWITCH_OFF_WHY):
            row = rows.setdefault(record["template"], {"template": record["template"], "mechanic": record["mechanic"],
                                                       "sources": [], "why": record["reason"][len(SWITCH_OFF_WHY):]})
            if record["source"] not in row["sources"]:
                row["sources"].append(record["source"])
    return sorted(rows.values(), key=lambda r: (-len(r["sources"]), r["template"]))


@lru_cache(maxsize=1)
def stonefist_templates() -> frozenset[str]:
    """Templates of the explicit lines of the uniques Way of the Stonefist transforms (poe2db's Fists of Stone text)."""
    from builder.search import stonefist

    return frozenset(template(line) for unique in stonefist.unique_texts().values()
                     for line in [*unique["explicit"], *unique.get("explicit_10", [])])


@lru_cache(maxsize=1)
def cultivated_scored_mods() -> frozenset[str]:
    """Mod ids of the Cultivated outcomes the search offers on some cultivatable unique (cultivated.outcomes: not
    marked not_offered, and every line PoB doesn't read has an item stand-in, cultivated.outcome_lines)."""
    from builder.search import cultivated

    return frozenset(o["mod"] for name in cultivated.uniques() for o in cultivated.outcomes(name))


def resolver_condition(line: str):
    """The condition resolver (builder/search/conditions.py) reads every line of the build as
    evidence, ignored lines included: one that grants Onslaught or a charge switches it on."""
    from builder.search import conditions as c

    for condition in c.CONDITIONS:
        positive, negative = c._PATTERNS[condition.var]
        if any(p.search(line) for p in positive) and not any(p.search(line) for p in negative):
            return condition
    # The sources Conditions.could_source rates by an uptime model rather than a text rule (COV5; before, the audit called
    # every Maim / Blind / Hinder / Exposure / Arcane Surge / Armour Break line uncounted): the line at its low roll, and
    # not a debuff line whose event the model rates 0 (a kill, a Heavy Stun, ...: _debuff_source), which stays open
    rolled = re.sub(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)", r"\1", line)
    for condition in c.CONDITIONS:
        var = condition.var
        if var in c.DEBUFFS and (m := c._debuff_pattern(var).search(rolled)) and not c.DEBUFF_NOT_SOURCE.search(rolled):
            # (COV48, train 102's b9c1c49d) the crafted jewels' "while you have a <X> and a <Y> socketed in your tree":
            # conditions._debuff_source strips the clause (socketed_pair) and rates the rest when both are socketed, so
            # the audit reads the rest the same way
            if (pair := getattr(c, "SOCKETED_PAIR", None)) and pair.search(rolled):
                if not (m := c._debuff_pattern(var).search(pair.sub("", rolled))):
                    continue
            when = (m.group(2) if m.group(2) is not None else f"{m.group(3)} {m.group(4)}").lower()
            # (the events _debuff_source rates: your hits and crits, the boss's hits on you or your Blocks, your
            # Presence, your curses, Full Breaks; any other wording it rates 0, so the line stays open here). (COV37) And
            # the events it has rated since: your Poisons / Ignites / Shocks (WHEN_YOU_AILMENT, MECH63's Murkshaft line),
            # the boss's Stuns on you (MECHC25's Blinding Flash), a raised shield's Blind (MECHC21's Bastion of Light), and
            # a Warcry-subject line with no "when" (MECH78)
            # (COV47) and the two event kinds conditions._debuff_source rates since MECH85 / MECH92, with its own exclusions:
            # your Heavy Stuns of the boss ("Enemies you Heavy Stun (while Shapeshifted) are Intimidated", models.
            # heavy_stun_rate) and your Immobilises / Pins ending (Fearful Paralysis, Lockdown; models.immobilise_rate)
            if "heavy stun" in when and not re.search(r"\bkill|immobilis|burning|socketed|\bfrozen by\b", when):
                return condition
            if ("immobilis" in when or "unpinned" in when) and not re.search(r"\bkill|shapeshift|burning|socketed", when):
                return condition
            if not re.search(r"\bkill|heavy stun|immobilis|shapeshift|burning|socketed|\bfrozen by\b", when) and (
                    re.search(r"presence|you curse|fully (?:armour )?break|block|hit you|critical|on hit|stun you", when)
                    or c.WHEN_YOU_AILMENT.search(when)
                    # (COV48, train 102's b9c1c49d) Frightening Shield's Debilitate rides Bastion of Light's taps
                    or ("shield is raised" in when and var in ("conditionEnemyBlinded", "conditionEnemyDebilitated"))
                    or (not when.strip() and c.WARCRIES_SUBJECT.search(rolled))):
                return condition
        elif var.endswith("Exposure") and (m := c.EXPOSURE_SOURCE.search(rolled)) and                 m.group(2).lower() in ("elemental", "", var[len("conditionEnemy"):-len("Exposure")].lower()):
            # (COV29: plain "Exposure" is all three elements, as conditions._exposure_uptime reads it since MECH69)
            return condition
        elif var == "buffArcaneSurge" and c.ARCANE_SURGE_SOURCE.search(rolled) and not c.ARCANE_SURGE_NOT_SOURCE.search(rolled):
            return condition
        elif var == "buffOnslaught" and (m := c.ONSLAUGHT_SOURCE.search(rolled)) and \
                not c.ONSLAUGHT_NOT_SOURCE.search(rolled) and (
                    not m.group(2).strip() or re.search(r"\bkill|culling strike|minion|during effect|maximum frenzy|"
                                                        r"\bhit\b|critical", m.group(2), re.I)
                    or c.FLASK_EVENT.search(m.group(2)) or any(p.search(m.group(2)) for p in c.EVENT_WORDS.values())) and \
                not re.search(r"vaal skill", m.group(2), re.I) and not re.match(r"with an? .+ socketed", rolled, re.I):
            # (COV17: conditions._onslaught_source rates these from the build's events; a Vaal skill's line it rates 0,
            # a wording it has no event for gets its flat default (LOW), and a "With a ... Jewel Socketed" line's
            # condition it doesn't check, so those stay open here. COV38: a Warcry, Totem, Mark or Flask event too, which
            # _named_event rates from the build's own skills and flasks (event_rates, MECH48), 0 without one)
            return condition
        elif var == "conditionEnemyArmourBroken" and c.ARMOUR_BREAK_LINE.search(rolled) and                not c.ARMOUR_BREAK_NOT_SOURCE.search(rolled):
            return condition
    return None


def stat_entries() -> dict[str, list[tuple[str, str, frozenset | None]]]:
    """Gem stats a ledger entry covers: `stats` on a model entry (fed to the model), or a
    `gem_stat` entry (`no effect on what's calculated` with an empty replace). An entry's `skill` (a name or a list)
    limits it to those skills (a `model` entry with `stats`, ledger/entries/gem-stats-energy.yaml: the skills whose stat the model reads)."""
    covered: dict[str, list[tuple[str, str, frozenset | None]]] = {}
    for entry in entries():
        skills = entry.raw.get("skill")
        skills = frozenset([skills] if isinstance(skills, str) else skills) if skills else None
        for stat in entry.raw.get("stats") or ():
            covered.setdefault(stat, []).append(("model" if entry.raw.get("model") else "ledger", entry.id, skills))
    return covered


def stat_covered(covered: dict, stat: str, skill: str) -> tuple[str, str] | None:
    """(status, entry id) of the entry in `stat_entries()` covering this skill's stat, if any."""
    for status, entry, skills in covered.get(stat, ()):
        if skills is None or skill in skills:
            return status, entry
    return None


def _values(rows) -> list:
    return list(rows.values()) if isinstance(rows, dict) else list(rows or [])


def read_in_sets(skill: dict, reads: dict) -> dict[str, list[str]]:
    """(GEM59; AUDIT50 A50-20) {stat: the labels of the skill's stat sets whose map PoB reads it through}: a stat is judged
    across ALL of a skill's sets before the audit says PoB never reads it. A QUALITY stat is one value PoB adds to every
    set's stats (CalcTools.buildSkillInstanceStats), so a set that maps it reads it (Falling Thunder's
    lightning_strike_damage_+%_final_per_power_charge, act_int.lua 7090 / 7207). A set's OWN stat acts on that set: another
    set's map doesn't read it, so its row stays open and says which set does (Lightning Spear's Lightning Bolts)."""
    found: dict[str, list[str]] = {}
    for set_ in _values(skill.get("sets")):
        for stat in _values(set_.get("stats")):
            names = _values(stat.get("names"))
            if stat.get("mapped") and names and not unread(names, reads):
                found.setdefault(stat["stat"], []).append(str(set_.get("label") or "its first set"))
    return found


def ledger_names(skill: dict, gems: list) -> list[str]:
    """(COV72; COV78) the names a `skill:`-scoped ledger entry may give a dumped skill by: its name, its gems' names and
    its own id (a hidden spectre / minion skill has no name, "" in PoB's data, so an entry can scope to it only by id:
    gem-mech141-spectre-misc-flags' SkelemancerSkelenado)."""
    return [skill["name"], *[g for g in gems if isinstance(g, str)], skill["id"]]


_PATTERN_ENTRIES: list = [None, ()]  # (PERF188) [the entries tuple read, its gem_stat entries with a pattern, in order]


def gem_stat_pattern_entry(stat: str, skill: str | None = None):
    # (PERF188: the audit index asks this for ~8,350 gem stats; each walked every ledger entry) the gem_stat entries with
    # a pattern are picked once per entries() tuple, in the same order, so the first match is the same entry
    every = entries()
    if _PATTERN_ENTRIES[0] is not every:
        _PATTERN_ENTRIES[:] = [every, tuple(e for e in every if e.kind == "gem_stat" and e.pattern is not None)]
    for entry in _PATTERN_ENTRIES[1]:
        if (entry.pattern.search(stat)
                and (skill is None or not entry.raw.get("skill") or skill in (
                    [entry.raw["skill"]] if isinstance(entry.raw["skill"], str) else entry.raw["skill"]))):
            return entry
    return None



# Item-pool mods (PoB "Item": the essence-style mods) that no league character can get, each settled by research with
# its evidence (COV40; memory poe1-leftovers.md: check that a PoE2 source carries a line before counting it as work).
# Not a rule for every "...Essence1" mod: a mod id is listed only after research (Way of the Stonefist's HandWraps twins
# of Essence mods, e.g., have no EssenceMods row of their own yet are obtainable, RESEARCH30 R30-3).
# (COV67) context.GONE_GEMS reasons that mean no league character can get the gem (its gem stats' open rows go
# "unreachable"): removed, drop-disabled, or no longer engraved. Checked against all 29 GONE_GEMS reasons on 10e73bef.
GONE_GEM_REASONS = ("removed in", "drop-disabled", "can't be engraved")


# (COV75, R10; GEM77's note 8 Dec 20:21) Under the 1.0 rules the gems 1.0 takes away: GEM77's context.GONE_GEMS_10 (51
# names, its reasons "can no longer be obtained in 1.0 ..." / "deleted at login in 1.0 ..."). Read only if the search has it
# (GEM77's branch until the train merges it): before that the 0.5 list alone, as before.
GONE_GEM_REASONS_10 = ("can no longer be obtained", "deleted at login")


def gone_gems() -> dict[str, str]:
    """(COV67) The gems no league character can get, with the search's reason: context.GONE_GEMS's rows whose reason is
    one of GONE_GEM_REASONS; (COV75) under rules10, also GONE_GEMS_10's rows (GONE_GEM_REASONS_10)."""
    from builder import rules10
    from builder.search import context

    out = {**{name: why for name, why in context.GONE_GEMS.items() if why.startswith(GONE_GEM_REASONS)}, **LEGACY_GONE_GEMS}
    if rules10.on():
        out.update({name: why for name, why in (getattr(context, "GONE_GEMS_10", None) or {}).items()
                    if why.startswith(GONE_GEM_REASONS_10)})
        for name in getattr(context, "BACK_IN_1_0", None) or {}:  # (GAP6: lineage supports again in 1.0)
            out.pop(name, None)
    return out


# (COV68) Gems PoB marks legacy (left out of its gem list, so out of context.GONE_GEMS: the search never offers them), whose
# rows the audit still ranked open (Overextend's daze_self_on_critical_hit_for_X_ms, Shock Conduction II's
# always_shock_wet_enemies). Each with two sources that agree, from context.py's PoB-legacy note (COV23 / COV24): the patch
# notes (grep_notes.py --history, the newest entry: 0.5.0 2026-05-29 "Can no longer be obtained" for the first three) and
# poe2db's version history / poe2wiki / PoB's PRs #1935 / #2281 and issue #2253 (the drop-disabled four, which also can't be
# engraved since 0.3.0). NOT Undermine: its drop-disabled claim has one source (PoB issue #2253): UNVERIFIED, its rows stay
# open (CLAUDE.md: never exclude on an unverified claim).
LEGACY_GONE_GEMS = {
    **{name: "removed in 0.5.0 (\"Can no longer be obtained\": patch notes 0.5.0, poe2db's version history; PoB legacy)"
       for name in ("Overextend", "Shock Conduction II", "Infernal Legion III")},
    **{name: ("drop-disabled and can't be engraved since 0.3.0 (poe2wiki, PoB PR #2281 / issue #2253, forum threads "
              "3876247 / 3978747; PoB legacy)")
       for name in ("Murderous Intent", "Bloodlust", "Commandment", "Lasting Ground")},
}


# (COV73) Granted skills (no gem of their own: gem-stat rows with no `gems`) that nothing grants any more, so their open
# rows are "unreachable". Each with the evidence that no grantor exists, by the game tables and a second source.
NO_GRANTOR_SKILLS = {
    "TriggeredCurseZoneHazardExplosionPlayer": (
        "Doedre's Dark Design has no grantor in 0.5 (checked, COV73: no GemEffects GrantedEffect / AdditionalGrantedEffects,"
        " Mods, ItemInherentSkills or PassiveSkills row names GrantedEffects 479 in game 26650308; Doedre's Undoing now "
        "grants ChaosFrogExplosionPlayer 'Dark Consequences', modelled as MECHB8's Witchtoads; patch 0.5.0: 'No longer "
        "causes Cursed Ground created by Supported Skills to become Hazards', the newest of --history \"Doedre's "
        "Undoing\"; RESEARCH93 R93-4, HIGH; PoB keeps the skill in sup_int.lua with no gem naming it)"),
}


NOT_OBTAINABLE = {
    # (COV49, the manager 16:18: RESEARCH37 R37-1, MEDIUM-HIGH, research/orb-of-sacrifice-blank-upgrades.md) the Orb of
    # Sacrifice "Corrupted Upgrade" mods with no item-class weight: the orb only upgrades a Corrupted Enchantment an
    # item already has (patch 0.5.4; latest 0.5.4b, --history "Orb of Sacrifice"), and no base corruption enchant
    # carries these stats (checked there: every game 26650308 Mods row with each stat id; every table's mod columns,
    # COV48's carrier.py; poe2db's unique lists): recheck at 1.0 (a new base enchant would make them live)
    **{mod: (f"an Orb of Sacrifice upgrade of no existing Corrupted Enchantment ({what}; RESEARCH37 R37-1, MEDIUM-HIGH; "
             "checked there: every game 26650308 Mods row with its stat, every table's mod columns, poe2db's unique "
             "lists; patch 0.5.4 / 0.5.4b: the orb upgrades an enchantment the item already has; recheck at 1.0)")
       for mod, what in (("CorruptionUpgradeAdditionalChainChance", "additional Chain chance"),
                         ("CorruptionUpgradeAdditionalFissureChance", "additional Fissure chance"),
                         ("CorruptionUpgradeDeflectDamageTakenRecoupedAsLife", "Deflected-hit damage Recouped as Life"))},
    # (COV51, the manager 23:25 / 00:40 from MECHC48) Ab Aeterno's old downside: patch 0.5.0 (the newest entry, --history
    # "Ab Aeterno": 0.4.0 changed only its defences) "The Ab Aeterno Unique boots no longer grant 10% less Movement and
    # Skill Speed per Dodge Roll in the past 20 seconds ... Existing versions ... will not receive any other changes";
    # PoB's Uniques/boots.lua 268 carries the line on {variant:1,2} (Pre 0.4.0 / Pre 0.5.0) only, so its unique record
    # is already unreachable (the legacy-variant rule); this is the same line's Exclusive mod row. (checked: the stat
    # unique_movement_speed_and_skill_speed_-%_final_per_number_of_times_dodge_rolled_in_past_20_seconds over every game
    # 26650308 table with a stat column, Mods / PassiveSkills / GrantedEffectStatSets / SoulCoreStats included: this one
    # Mods row, GenerationType 3; no other PoB-PoE2 unique holds the line)
    "UniqueSpeedPerDodgeRoll20Seconds1": (
        "Ab Aeterno's pre-0.5.0 downside (patch 0.5.0: \"no longer grant 10% less Movement and Skill Speed per Dodge Roll "
        "in the past 20 seconds\"; PoB's boots.lua gives it to the Pre 0.4.0 / Pre 0.5.0 variants only; its stat is on "
        "this one Mods row, game 26650308): a legacy item only (COV51)"),
    "CrushOnHitChanceEssence1": (
        "\"(15-25)% chance to Crush on Hit\" has no PoE2 Essence behind it (RESEARCH30 R30-1, MEDIUM-HIGH; checked "
        "there: no EssenceMods row (Mod, DisplayMod or OutcomeMods) points at it, spawn weight 0 in game Mods and PoB "
        "ModItem, it sits among PoE1-style Essence leftovers; poe2db Crush / Crushed list no Essence; game 26650308)"),
    # (COV41, RESEARCH30 R30-4, the manager 00:03 18 Nov; research/essence-leftover-mods.md) six more level-63 "of the
    # Essence" suffixes matching PoE1's corrupted-Essence mods. Checked there in game 26650308: no table references them
    # (EssenceMods Mod / DisplayMod / OutcomeMods over all 95 Essences rows incl. the corrupted four, Abyss, Breach and the
    # 13 Alloys; BaseItemTypes.Implicit_Mods; Essences.MonsterMod; ModGrantedSkills), no HandWraps twin, spawn weight 0, no
    # other obtainable Mods row with their stats; poe2db's current Essence page shows none. Omens unchecked (not in the
    # exported tables, UNVERIFIED).
    **{mod: (f"\"{text}\" has no PoE2 Essence behind it (RESEARCH30 R30-4, {conf}; checked there: no game-table "
             "reference (EssenceMods Mod / DisplayMod / OutcomeMods over all 95 Essences rows incl. Perfect, the "
             "corrupted four, Abyss, Breach and the 13 Alloys; BaseItemTypes implicits; Essences.MonsterMod), no "
             f"HandWraps twin, spawn weight 0; poe2db's current Essence page lacks it; a PoE1 corrupted-Essence mod{extra}; "
             "Omens unchecked, UNVERIFIED; game 26650308)")
       for mod, text, conf, extra in (
           ("NearbyEnemiesChilledOnBlockEssence1", "Chill Nearby Enemies when you Block", "MEDIUM-HIGH", ""),
           ("ChanceToRecoverManaOnSkillUseEssence1", "10% chance to Recover 10% of maximum Mana when you use a Skill",
            "MEDIUM-HIGH", ""),
           ("SocketedGemsNonCurseAuraEffectEssence1", "Socketed Non-Curse Aura Gems have 20% increased Aura Effect", "HIGH",
            "; PoE2 item sockets hold augments, not skill gems"),
           ("SocketedAuraGemLevelsEssence1", "+2 to Level of Socketed Aura Gems", "HIGH",
            "; PoE2 item sockets hold augments, not skill gems"),
           ("FireBurstOnHitEssence1", "Cast Level 20 Fire Burst on Hit", "HIGH",
            "; no player Fire Burst skill in ActiveSkills / GrantedEffects"),
           ("SpiritMinionEssence1", "+3 to maximum number of Spectral Spirits", "HIGH",
            "; no Spectral Spirits skill in ActiveSkills / GrantedEffects"))},
    # (COV48, the manager 14:45) Essence display rows: the text an Essence shows for "+N to Strength, Dexterity or
    # Intelligence", never an item's line: the item gets one of the row's OutcomeMods, a single-attribute mod (checked:
    # game 26650308 EssenceMods 87-90 DisplayMod 14308 / 14309 / 14310 / 14312 with OutcomeMods; EssenceDisplayAttributes4
    # (14311) referenced by no exported table's mod column, scratch/cov48/carrier.py; spawn weight 0, unique generation)
    **{mod: (f"an Essence's display text, never an item's line: the item gets one of EssenceMods {row}'s OutcomeMods, "
             "a single-attribute mod (game 26650308; checked: every exported table's mod columns, scratch/cov48/carrier.py)")
       for mod, row in (("EssenceDisplayAttributes1", "87"), ("EssenceDisplayAttributes2", "88"),
                        ("EssenceDisplayAttributes3", "89"), ("EssenceDisplayAttributes5", "90"))},
    "EssenceDisplayAttributes4": ("an Essence display row no Essence uses (checked: game 26650308, no EssenceMods row or "
                                  "other exported table's mod column references it, scratch/cov48/carrier.py; spawn weight 0)"),
    # (COV48, the manager 14:45: the "carrier unverified" unique-only mods) No league carrier today. Checked (COV48's
    # research helper, 20 Nov; scratch/cov48/carrier.py): poe2db's current unique lists (Weapon / Armour / Other /
    # Cultivated), its Fists of Stone page (37), the 31 pages of 1.0's new and changed uniques (poe2db "Deferred"), the
    # patch-notes archive 0.1.0-0.5.5f (no hit is not proof), game 26650308 Mods (spawn weight 0, unique generation; the
    # other mods sharing each stat), PoB-PoE2's unique texts; the search never rolls or offers them (spawn weight 0; on no
    # PoB unique), so no overcount path. Recheck at 1.0 (unrevealed uniques may use some).
    **{mod: f"no league carrier today: {why} ({conf}; checked: poe2db current unique lists incl. Cultivated and Fists of "
            "Stone, the 31 1.0 preview pages, patch notes 0.1.0-0.5.5f, game 26650308 Mods; COV48, 20 Nov; recheck at 1.0)"
       for mod, why, conf in (
           ("FireDamagePercentPerArmourBreakUnique__1", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           ("IncreasedManaLeechRateUnique__1", "on no unique; its stat lives on only as HandWrapsManaLeech1-5", "HIGH"),
           ("MaximumMinionCountUnique__1__", "no Spectres line on any unique (domain 11), a PoE1 leftover", "HIGH"),
           ("MaximumMinionCountUnique__2", "no Spectres line on any unique, a PoE1 leftover", "HIGH"),
           ("ReducedProjectileDamageTakenUniqueAmulet12", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           ("UniqueAttackMinLightningDamage1", "Mind of the Council carries only the maximum line", "HIGH"),
           ("UniqueAttackSpeedPerOvercappedBlock1", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           ("UniqueAttackerTakesLightningDamage1", "on no unique, a PoE1 leftover", "HIGH"),
           ("UniqueCanActiveBlockAllDirections1", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           ("UniqueChaosDamageMaximumLife1", "Plaguefinger's (1-3)% line is another id (HandWrapsUniqueMutatedVaal...)",
            "HIGH"),
           ("UniqueConsumeFrenzyChargeAdditionalProjectile1", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           ("UniqueDamageCannotBypassEnergyShield1", "its stat names Shavronne's Wrappings, which PoE2 doesn't have", "HIGH"),
           ("UniqueDexterityInherentBonusChange1", "no \"Inherent bonus of\" line on any unique", "MEDIUM-HIGH"),
           ("UniqueIntelligenceInherentBonusChange1", "no \"Inherent bonus of\" line on any unique", "MEDIUM-HIGH"),
           ("UniqueStrengthInherentBonusChange1", "no \"Inherent bonus of\" line on any unique", "MEDIUM-HIGH"),
           ("UniqueElementalDamageFromBlockedHits1", "the shields' blocked-hit lines are other mods", "MEDIUM-HIGH"),
           ("UniqueHitsTreatColdResistance1", "no \"Hits are Resisted by\" line on any unique", "MEDIUM-HIGH"),
           ("UniqueHitsTreatFireResistance1", "no \"Hits are Resisted by\" line on any unique", "MEDIUM-HIGH"),
           ("UniqueHitsTreatLightningResistance1", "no \"Hits are Resisted by\" line on any unique", "MEDIUM-HIGH"),
           ("UniqueIgnoreStrengthRequirementsWeapons1", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           ("UniqueLocalFreezeOnFullLife1", "only \"Heavy Stuns Enemies that are on Full Life\" exists, another mod",
            "MEDIUM-HIGH"),
           ("UniqueMinionAddedColdDamageMaximumLife1", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           ("UniqueMinionLifeTiedToOwner1", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           ("UniqueMutatedVaalReflectElementalAilmentsToSelf", "removed in 0.5.0 (\"Shackles of the Wretched can no "
            "longer roll Elemental Ailments other than Freeze you inflict are Reflected to you\"; poe2db's Cultivated "
            "Shackles list lacks it; pre-0.5.0 items may keep it)", "HIGH"),
           ("UniqueNonChannellingAttackLightningDamage1", "Mind of the Council's lines are \"Attacks ...\", other mods",
            "HIGH"),
           ("UniqueNonChannellingAttackManaCost1", "Mind of the Council's \"Attacks cost an additional 6%\" is another id",
            "HIGH"),
           ("UniqueNonChannellingSpellsDoubleManaAndCrit1", "Rathpith Globe's Non-Channelling lines differ", "MEDIUM-HIGH"),
           ("UniquePhysicalDamageTakenUnmetRequirements1", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           ("UniqueReflectCurses1", "no \"Curse Reflection\" line on any unique, a PoE1 leftover", "HIGH"),
           ("UniqueTotemReflectFireDamage1", "on no current or 1.0 unique", "MEDIUM-HIGH"),
           # 1.0 preview only (poe2db "Deferred" tab; 1.0 hasn't started on 20 Nov): obtainable once 1.0 is live
           ("ColdDamageIgnitesUnique__1", "only on Blueflame Bracers' 1.0 rework (poe2db Deferred), not the live item",
            "HIGH"),
           ("UniqueMinionsExplodeAsPercentPhysicalOnDeath1", "only on The Watcher in the Dark, a 1.0 unique (poe2db "
            "Deferred)", "HIGH"))},
    # (COV48, RESEARCH36 R36-8b, the manager 13:50 20 Nov; research/infusion-stack-timer-and-frenzy-bleed-unique.md)
    "FrenzyChargeOnHitWhileBleedingUnique__1": (
        "\"Gain a Frenzy Charge on Hit while Bleeding\" is on no PoE2 unique, a PoE1 leftover (RESEARCH36 R36-8b, "
        "MEDIUM-HIGH; checked there: Mods 10032 (unique generation, stat gain_frenzy_charge_on_hit_while_bleeding) among "
        "PoE1 unique leftovers, no client table references it, on no PoB-PoE2 unique (ModCache parses it only in part), "
        "poe2db's current Bleeding / Frenzy_Charges pages list no item with it; the patch-notes archive: no hit, not proof; "
        "game 26650308)"),
}


def _researched_unique_leftovers() -> dict[str, str]:
    """(COV41, RESEARCH30 R30-6 / R30-7, the manager 01:50 18 Nov) unique-only and Harvest Mods ids no league character
    can get, by evidence family (builder/ledger/unreachable_unique_mods.json, built from research/unique-only-mods-by-id.md:
    329 ids; 284 MEDIUM-HIGH "same id and stats in PoE1 (RePoE); on no PoB-PoE2 / poe2db unique; stats used nowhere live
    in PoE2", 15 MEDIUM older-PoE1-stat ids, 22 MEDIUM whose stat has live PoE2 uses elsewhere, 6 Harvest weapon enchants,
    2 GGG-marked UNUSED). The 38 UNVERIFIED ids stay open."""
    data = json.loads(Path(__file__).with_name("unreachable_unique_mods.json").read_text(encoding="utf-8"))
    out = {}
    for mod, (family, *uses) in data["mods"].items():
        f = data["families"][family]
        evidence = f["evidence"].replace("N live", f"{uses[0]} live") if uses else f["evidence"]
        who = f.get("who") or ("RESEARCH32" if family.startswith("R32") else "RESEARCH30")  # (COV42: R32-3's DNT-UNUSED triggers)
        out[mod] = f"{who} {family.rsplit('-', 1)[0] if family.count('-') > 1 else family}, {f['confidence']}: {evidence}"
    return out


for _mod, _why in _researched_unique_leftovers().items():
    NOT_OBTAINABLE.setdefault(_mod, _why)

# (COV75, R10; NEWS1's note 8 Dec 19:45) Mods on NOT_OBTAINABLE only because their unique is a 1.0 one ("poe2db Deferred"):
# a 1.0 character can get them, so under the 1.0 rules they come off (Blueflame Bracers' rework, 1.0.0 line 222; The Watcher
# in the Dark, a new 1.0 unique, line 184). POE2_RULES=0.5 keeps them on.
OBTAINABLE_10 = frozenset({"ColdDamageIgnitesUnique__1", "UniqueMinionsExplodeAsPercentPhysicalOnDeath1"})


def not_obtainable() -> dict[str, str]:
    """NOT_OBTAINABLE under the rules in force (rules10: OBTAINABLE_10 left out)."""
    from builder import rules10

    return {k: v for k, v in NOT_OBTAINABLE.items() if k not in OBTAINABLE_10} if rules10.on() else NOT_OBTAINABLE

def legacy_variant_templates(data_dir: Path) -> dict[tuple[str, str], list[str]]:
    """(unique, line template) -> the old variants it is on, for lines every copy of which (on that unique) is tagged
    only with "Pre 0.x" variants in PoB's raw text (uniques.json); COV40, see audit's "Legacy unique variants"."""
    path = data_dir / "uniques.json"
    if not path.exists():
        return {}
    tagged: dict[tuple[str, str], list[list[str] | None]] = {}
    for item in json.loads(path.read_text(encoding="utf-8"))["uniques"]:
        lines = item["raw"].splitlines()
        variants = [line[9:] for line in lines if line.startswith("Variant: ")]
        # (COVU1) PoB tags some uniques' patch history as "Version: Pre 0.x" / {version:N} instead of variants (Olroth's
        # Resolve, Idol of Uldurn, Wulfsbane, Controlled Metamorphosis, which has both): a line whose version tag names
        # only "Pre " versions is legacy the same way
        versions = [line[9:] for line in lines if line.startswith("Version: ")]
        for raw_line in lines:
            m = re.match(r"^((?:\{[^}]*\})*)(.*)$", raw_line)
            text = m.group(2).strip()
            if not text:
                continue
            tag = re.search(r"\{variant:([\d,]+)\}", m.group(1))
            names = ([variants[int(v) - 1] if 0 < int(v) <= len(variants) else "?" for v in tag.group(1).split(",")]
                     if tag else None)
            vtag = re.search(r"\{version:([\d,]+)\}", m.group(1))
            vnames = ([versions[int(v) - 1] if 0 < int(v) <= len(versions) else "?" for v in vtag.group(1).split(",")]
                      if vtag else None)
            if vnames and all(n.startswith("Pre ") for n in vnames):
                names = vnames  # (a Pre-only version tag makes the line legacy whatever its variant tag)
            tagged.setdefault((item["name"], template(text)), []).append(names)
    return {key: sorted({n for names in seen for n in names}) for key, seen in tagged.items()
            if all(names and all(n.startswith("Pre ") for n in names) for names in seen)}


# COVU4's new template sources (COV72; the manager's approval 5 Dec 17:32, all six; COVU4's survey
# scratch/covu4/coverage_sources_proposal.md). Until then the audit never looked at: (1) the skills of minions, companions
# and spectres (the gem-stat block skipped every gem-less skill whose id doesn't end in "Player"); (2) alternate gem
# quality (Gemling Legionnaire's Advanced Thaumaturgy: PoB adds a skill's altQualityStats under its GemlingQuality flag,
# CalcSetup 1142 / CalcTools 170-175 / CalcActiveSkill 81, 574); (3) tamed-beast / Bound Undead modifiers the BEAST
# catalog leaves 'object' / 'reported' and models.BEAST_GAPS; (4) stats of a player skill's game stat sets that PoB's skill
# data lacks; (5) uniques the game lists that PoB lacks; (6) class-switch passive options (tree.lua `options`).
# Every record from these sources carries `new_source` (its family) and its own source_kind, so the benchmark can be
# read like-for-like (records without `new_source`: the sources as before) and in total ("benchmark" in the report).
# The WEIGHTS below are COVU4's PROPOSALS (labelled as such by the manager): minion 1.0, spectre 0.5, an alternate-quality
# stat a third of its gem's weight (Gemling Legionnaire only), a beast mod 0.5.
NEW_SOURCE_WEIGHT = {"minion skill": 1.0, "spectre skill": 0.5, "beast mod": 0.5}  # PROPOSALS (COVU4)
ALT_QUALITY_SHARE = 1 / 3  # PROPOSAL (COVU4): only a Gemling Legionnaire with Advanced Thaumaturgy gets these stats
# (COVU4 family 1's monster-side filter) Stats that change the TARGET's side (whether the boss can block / dodge-roll it)
# or the monster's AI and aim, not the damage a player's minion or spectre deals to a boss: "flavour" on these records
# only. Each read from its id (COVU4's minion_stats.json top rows): UNVERIFIED per stat, so the reason says so and the
# rows stay in the report (flavour, not dropped). NOT the stats that also skip Evasion ("..._or_evaded_..."): MECHC96 kept
# base_skill_cannot_be_avoided_by_dodge_roll_or_evaded_or_blocked open (a Spectre's hit skipping the boss's Evasion).
MONSTER_SIDE_STAT = re.compile(r"base_skill_can_be_blocked|avoided_by_dodge_roll|projectile_uses_contact_position|"
                               r"use_scaled_contact_offset|maintain_projectile_direction|check_for_targets_between|"
                               r"maximum_action_distance|does_not_pathfind|monster_penalty_against_minions|"
                               r"damage_hit_effect_index|projectile_speed_variation")
MONSTER_SIDE_WHY = ("; a monster-side stat (the target's Block / dodge roll, or the monster's AI and aim: COVU4's filter, "
                    "UNVERIFIED per stat): flavour")


# (COV79) Quest-reward lines the audit's exact ModCache lookup missed. PoB applies a reward through its Quest Rewards
# config (ConfigOptions.addQuestModsRewardsConfigOptions -> questModsRewards -> modLib.parseMod), and ModParser's scan
# matches the LOWERCASED line (ModParser.lua scan: `local lineLower = line:lower()`; parseMod's special / jewel lists
# the same), so a quest line equal to a parsed ModCache key but for case ("Presence Area Of Effect", "Maximum Mana",
# "Charm Charges Gained"), or but for "reduced" where it holds "increased" (ModParser reads "reduced" as a negative
# "increased": "5% reduced Attributes" -> Str/Dex/Int INC -5), parses: checked on real PoB, tests/test_cov79_engine.py
# (parseLines on the five lines, and
# the default-on Silent Hall box adding its Mana). "+2 Weapon Set Passive Skill Points" isn't a modifier: PoB counts
# each reward's questPoints into both the passive budget and the weapon-set allowance (Build.lua 85-102: acts,
# maxWeaponSets), which engine/bridge.lua pointsOver reads (2375-2376); 12 rewards x 2 = 24 (RESEARCH R54: 99 + 24 = 123
# points, 24 weapon-set points; NINJA1's real builds). PoB parses the line right; whether the SEARCH picks the optional
# rewards ("Options", default None) is a search gap, routed (COV79's report), not a parse one.
QUEST_CASE_WHY = ("PoB parses it (ModCache holds the line in another case or as \"increased\"; ModParser's scan lowercases "
                  "every line and reads \"reduced\" as a negative \"increased\": "
                  "tests/test_cov79_engine.py)")
QUEST_POINTS = re.compile(r"^\+\d+ Weapon Set Passive Skill Points$")
QUEST_POINTS_WHY = ("PoB counts it in the passive budget and each weapon set's allowance (Build.lua acts questPoints / "
                    "maxWeaponSets; engine/bridge.lua pointsOver; R54: 24 points)")


# (COV79; COV77's blind-spot list #4) Innate monster mods PoB leaves untranslated on spectre / companion monsters: its
# Data/Spectres.lua and Minions.lua keep each as a comment in the monster's modList, "-- ModId [stat = value]" (592 rows
# over 86 mod ids, 1.0's vendored PoB). One audit row per (stat, monster), ranked per stat across monsters at the
# beast-mod weight (NEW_SOURCE_WEIGHT, 0.5). The manager's rule (9 Dec 01:15): a stat that changes a boss fight (the
# minion's damage, defence, speed, uptime, an ailment on the boss) counts at its mechanic's weight and is modelled;
# else flavour with its evidence. INNATE_RULINGS: stat -> (status, mechanic, entry, reason); a stat not in it ranks
# "unclassified" (a new PoB data drop surfaces). Obtainability per monster (whether a spectre / Tame Beast can take it):
# UNVERIFIED, as for the spectre-skill family.
INNATE_ROW = re.compile(r"^\s*--\s*(\w+)\s*\[([^\s\]=]+)\s*=\s*(-?[\d.]+)\]\s*$")
_ID_ONLY = "read from its id and the monsters carrying it, UNVERIFIED per stat"
_DROPS = ("the monster's loot / experience as an ENEMY (no one slays your spectre or companion for loot): flavour "
          "(checked: the stat ids' meaning, MonsterUniqueT2Boss / MonsterMapBossT1-2 / BossMinionFlaskChargeIncrease rows "
          "on enemy boss minions; " + _ID_ONLY + ")")
_LOOK = "art, animation or display only: flavour (" + _ID_ONLY + ")"
_AI = ("the monster's AI, pathing or collision, not its damage, defences or speed against a boss: flavour (COVU4's "
       "MONSTER_SIDE_STAT filter, " + _ID_ONLY + ")")
_KIND = ("a type tag (what the monster is); a modifier naming that type is read by PoB from the minion's own data: "
         "flavour (" + _ID_ONLY + ")")
_IMMORTAL = ("on the Manifested Demon (DeliriumDemonColdIceSpear, life 1), which also carries set_cannot_die: a defence "
             "of a minion that cannot die moves nothing (checked: its Spectres.lua modList)")
_OPEN = "; open: nothing in the builder reads it (checked: grep of builder/, ledger/, engine/ for the stat id)"
_BOSS_CURVE = ("no effect on a player minion (MEDIUM, best judgment, RE-CHECK at 1.0): a selector of the BOSS per-level "
               "Life / incremental stat curves (set in Metadata/Monsters/BossBase.ot: BossLifeScalingPerLevel row 6, "
               "use_boss_incremental_stats 1; Semantic 3 / 4 with no stat description). A player-owned monster reads the "
               "ally-Life / minion-damage columns of DefaultMonsterStats instead (PoB: ally life x LifeMultiplier, minion "
               "damage x DamageMultiplier), so the boss curve has nothing to choose (checked by RESEARCH101 R101-86: "
               "BossBase.ot, DefaultMonsterStats columns, PoB Spectres.lua leaves it a comment; 1.0 notes 872+ / 974). "
               "Row (UNVERIFIED): if the boss Life curve did apply, the minion's Life only would rise (no damage stat); "
               "what settles it: an in-game Life readout of a boss-variety spectre against PoB's ally life x "
               "LifeMultiplier")
_CB_WHY = ("the minion's hits inflict Corrupted Blood on the boss (Chetza's Mutant Bird minions): read by "
           "models.minion_corrupted_blood_model (COV80): 10% a second of its hit's average damage a stack (600 a minute), "
           "one stack a landed hit, 4 s, up to 10 (KeywordPopups CorruptedBlood), refresh-all as the tool's Corrupting "
           "Cry (R26-15, MEDIUM-LOW), an added source where the score counts the minion")
_IMPALE_WHY = ("Shakari's minions' innate Impale (50% chance, which PoB zeroes; +50% magnitude; cannot Extract): read by "
               "models.minion_impale_row (COV80) into impale_others' shared pool: the minion's Impales are Extracted by "
               "YOUR Attack hits (and any other Extracting group's), strongest first, beside your own (KeywordPopups "
               "Impale; never expiring on the boss, 0.2.0g)")
INNATE_RULINGS: dict[str, tuple[str, str, str | None, str]] = {
    # --- read by a model: closed
    "global_maim_on_hit": ("model", "defence", "model-beast10-minion-maim",
                           "read by models.minion_maim_data (BEAST10: a minion's innate Maim on the boss)"),
    "maim_on_hit_%": ("model", "defence", "model-beast10-minion-maim",
                      "read by models.minion_maim_data (BEAST10: a minion's innate Maim on the boss)"),
    # --- changes a boss fight: open at its mechanic's weight (to model)
    "non_skill_base_all_damage_%_to_gain_as_random_element": ("pob", "damage", None,
        "the minion gains 25 / 50% of its damage as a random Element (Chimera boss minions): engine/bridge.lua's COV79 innate block puts it in the monster's modList as "
        "DamageGainAsRandom BASE, which PoB scores (checked: real PoB tests/test_cov79_engine.py)"),
    "non_skill_base_physical_damage_%_to_convert_to_lightning": ("pob", "damage", None,
        "half the minion's Physical damage converted to Lightning (Excavator Cleaver): engine/bridge.lua's COV79 innate block puts it in the monster's modList as "
        "PhysicalDamageConvertToLightning BASE 50 (checked: real PoB tests/test_cov79_engine.py)"),
    "elemental_ailment_magnitude_+%": ("pob", "damage", None,
        "+200% magnitude of the minion's Elemental ailments (Chimera Wetlands minions): engine/bridge.lua's COV79 innate block puts it in the monster's modList as "
        "AilmentMagnitude INC under the Ignite keyword plus EnemyShockMagnitude / EnemyChillMagnitude INC, the "
        "ailments PoB sizes by magnitude (CalcOffence 5353 / nonDamagingAilmentsConfig); whether magnitude also raises "
        "Freeze / Electrocute buildup UNVERIFIED, not added (checked: real PoB tests/test_cov79_engine.py)"),
    "corrupted_blood_on_hit_%_average_damage_to_deal_per_minute_per_stack": ("model", "damage",
        "model-cov80-minion-corrupted-blood", _CB_WHY),
    "corrupted_blood_on_hit_duration": ("model", "damage", "model-cov80-minion-corrupted-blood", _CB_WHY),
    "corrupted_blood_on_hit_num_stacks": ("model", "damage", "model-cov80-minion-corrupted-blood", _CB_WHY),
    "impale_magnitude_+%": ("model", "damage", "model-cov80-minion-impale", _IMPALE_WHY),
    "cannot_consume_impale": ("model", "damage", "model-cov80-minion-impale", _IMPALE_WHY),
    "cannot_extract_impale": ("model", "damage", "model-cov80-minion-impale", _IMPALE_WHY),  # (its 1.0 name)
    "monster_gets_item_stats": ("pob", "damage", None,
        "Manifest Weapon's companion fights with a copy of your main hand: PoB's ManifestWeaponPlayer carries "
        "minionHasItemSet / minionUses Weapon 1, so the minion takes the first item set's main hand and its mods "
        "(checked: CalcActiveSkill 990-1031, CalcPerform 1122-1137; real PoB tests/test_cov79_engine.py)"),
    "minion_does_not_equip_quiver": ("flavour", "flavour", None,
        "Manifest Weapon takes no quiver: matches PoB, whose minionUses names Weapon 1 only (checked: Skills/other.lua "
        "ManifestWeaponPlayer)"),
    "set_action_attack_or_cast_time_uses_animation_length": ("pob", "speed", None,
        "every carrier SETS it to 0 (checked: all 30 rows, Minions.lua: the Ancestral Spirits, the Bear, the Wolves, "
        "Manifest Weapon, ...): their use time is NOT their animation's length but the skill's own attack / cast time, "
        "which is what PoB uses"),
    "how_stunning": ("ledger", "behaviour", None,
        "no effect on the tool's numbers (LOW-MEDIUM, best judgment, RE-CHECK at 1.0; RESEARCH101 R101-89): it tunes how "
        "the monster ITSELF reacts when Heavy Stunned (Stats.json row 17192, added beside 17193 base_heavy_stun_duration_ms; "
        "both carriers, the Man o' War and Tallwalker Kin, pair it with their own set_base_heavy_stun_duration_ms), and the "
        "boss's stuns on your minions are read nowhere (checked: no .csd description, no Mods row, PoB doesn't read it, the "
        "only how_ stat in Stats.json). Row (UNVERIFIED): a 75% modifier on its own hits' stun buildup, which could move only "
        "stun-gated lines through that spectre's hits, never damage"),
    "base_heavy_stun_duration_ms": ("ledger", "behaviour", None,
        "no effect on the tool's numbers: it is how long the monster ITSELF stays Heavy Stunned (Monster.ot sets "
        "base_heavy_stun_duration_ms = 2000 on every monster, bossbase.ot set_base_heavy_stun_duration_ms = 4000 for "
        "bosses, playersummoneddjinnbase.ot 5600; the Blood-fevered Hookman's 2333 is its own), not a stun it inflicts; "
        "the boss's stuns on your minions are read nowhere (checked: models.py's Explosive Demise note, no Light / Heavy "
        "Stun reader takes minions; scratch/mech24/gf .ot export), so a longer own stun moves nothing the tool computes "
        "(COV80)"),
    "untargetable_by_monster_ai": ("model", "defence", None,
        "enemies' AI never targets the minion: every carrier among your summons (the Djinns, Corpse Beetles, Living "
        "Lightning, Manifest Weapon) is also typed MinionsAreUndamagable, which assumptions.undamageable_minions keeps "
        "out of the boss-kill model (COV79; the Djinns read 1-Life deaths before, an UNDERCOUNT). Checked: PoB Skills "
        "skillTypes of each summon skill, Minions.lua rows"),
    "set_untargetable_by_monster_ai": ("flavour", "flavour", None, _IMMORTAL),
    "set_cannot_die": ("model", "defence", None,
        "the minion cannot die: the Djinns' summon skills are typed MinionsAreUndamagable, which "
        "assumptions.undamageable_minions keeps out of the boss-kill model (COV79; an UNDERCOUNT before: PoB's data gives "
        "them life 1). The Manifested Demon spectre's row: whether a player can raise it UNVERIFIED; not read"),
    "immune_to_auras_from_other_entities": ("pob", "damage", None,
        "the minion takes none of your auras: PoB reads it through the HiddenMonster flag Minions.lua pairs with it on "
        "the Tactician's, Mist Raven and Azmerian minions; engine/bridge.lua adds the flag to the Corpse Beetle, which "
        "lacked it (an OVERCOUNT before), and to the Manifested Demon spectre (checked: real PoB "
        "tests/test_cov79_engine.py)"),
    # (COV80) RESEARCH101 R101-86 (scratch/manager/research/boss-scaling-innates-on-minions-r101.md, 9 Dec): BEST
    # JUDGMENT, RE-CHECK at 1.0 (scratch/manager/r10/recheck/COV80.md)
    "set_use_boss_incremental_stats": ("ledger", "defence", None, _BOSS_CURVE),
    "set_additional_life_scaling_index": ("ledger", "defence", None, _BOSS_CURVE),
    "i_am_boss_of_tier": ("ledger", "defence", None,
        "no effect on a player minion: a reward tag (experience / item quantity / rarity when the monster is slain as "
        "an enemy), which a minion never pays out (MEDIUM-HIGH; checked by RESEARCH101 R101-86: all 24 Mods rows "
        "carrying it are the boss reward mods MonsterUniqueT2Boss / T3Boss, MonsterQuestBossAct1-10, "
        "MonsterActBossAct1-10, each pairing it only with monster_slain_experience_+% / monster_dropped_item_quantity_+% "
        "/ monster_dropped_item_rarity_+%)"),
    "start_at_zero_energy_shield": ("ledger", "defence", None,
        "no effect on the headline, a bounded row (MEDIUM-LOW, COV80): \"Your Energy Shield starts at zero\" "
        "(stat_descriptions; Mods ElderEnergyShieldStartsAtZero, on the Shielded Transcendent spectre only among PoB's "
        "monster data, checked: grep of Spectres.lua / Minions.lua). A Spectre is summoned before the fight and Recharges "
        "its Energy Shield before it reaches the boss, so the boss-kill model's full Life + ES pool is right for its "
        "first life; a life after a death starts at 0 ES and Recharges only between the boss's hits on it: an OVERCOUNT "
        "of at most its ES share of the pool (0.2 / (1.5 + 0.2) = 12%, Spectres.lua multipliers) on those lives, "
        "labelled, not modelled"),
    "base_presence_radius": ("ledger", "behaviour", None,
        "no effect on the tool's numbers: the Wild Bear Spirit's own Presence radius (80), and nothing it or Wild "
        "Protector does reads it (checked: the stat sets of CompanionBearMaul / Slam / Leap / LeapImpact / LeapImpact2 / "
        "Warcry and WildProtectorPlayer in GrantedEffectStatSets 26650308 carry no presence stat; its Warcry has its own "
        "area radius). Every player stat about a Companion and Presence reads YOUR Presence (\"while your Companion is in "
        "your Presence\", stat_descriptions: damage_+%_while_in_presence_of_companion and the rest of the "
        "*_presence_of_companion* family) (COV80)"),
    "action_speed_cannot_be_reduced_below_base": ("flavour", "flavour", None,
        "slow immunity: the builder models no boss slow on minions (COV77's BEAST_NO_EFFECT ruling for Slow "
        "resistance; a minion-slow model is routed FOR MECH-B), so it moves no number now (UNVERIFIED for the game)"),
    "movement_speed_cannot_be_reduced_below_base": ("flavour", "flavour", None, "movement only: as above"),
    "base_maximum_mana": ("flavour", "flavour", None,
        "a minion's Mana: PoB and the builder charge minion skills no Mana (" + _ID_ONLY + ")"),
    "set_no_mana_cost": ("flavour", "flavour", None, "as base_maximum_mana"),
    "immune_to_auras_from_other_teams": ("flavour", "flavour", None,
        "enemies' auras don't reach the minion; no boss preset carries an aura on minions (" + _ID_ONLY + ")"),
    "set_monster_no_additional_player_scaling": ("flavour", "flavour", None,
        "party-size scaling; the builder scores one player (" + _ID_ONLY + ")"),
    "set_corpse_cannot_be_destroyed": ("flavour", "flavour", None,
        "the monster's corpse as an enemy kill (boss minions); " + _ID_ONLY),
}
for _stat in ("immune_to_bleeding", "cannot_be_poisoned", "set_immune_to_status_ailments", "base_cannot_be_leeched_from",
              "set_cannot_recover_life", "set_unaffected_by_life_modifiers", "cannot_be_converted_or_dominated",
              "set_immune_to_cheats", "set_immune_vaal_lighting_warp", "set_cannot_be_afflicted",
              "set_cannot_have_affliction_mods", "set_monster_no_beyond_portal"):
    INNATE_RULINGS[_stat] = ("flavour", "flavour", None, _IMMORTAL)
for _stat in ("monster_slain_experience_+%", "monster_dropped_item_quantity_+%", "monster_dropped_item_rarity_+%",
              "monster_map_key_of_at_least_same_tier_as_current_map_drop_chance_%", "monster_slain_flask_charges_granted_+%",
              "monster_no_drops_or_experience", "set_monster_no_drops_or_experience", "set_item_drop_slots",
              "drop_no_equipment", "prevent_all_drop_slots_failing", "unique_monster_guarantee_one_rare",
              "set_additional_item_drop_slots_when_deleted_on_death", "set_monster_no_drops_when_not_deleted_on_death",
              "set_monster_do_not_fracture", "set_is_breach_monster", "set_monster_has_second_form", "cant_possess_this"):
    INNATE_RULINGS[_stat] = ("flavour", "flavour", None, _DROPS)
for _stat in ("damage_hit_effect_index", "shock_art_variation", "set_arrow_projectile_variation", "hide_buff_visuals",
              "base_hide_mini_life_bar", "no_blood_on_death", "set_suppress_phasing_visual",
              "set_melee_defer_damage_prediction", "has_quadruped_head_control_while_turning",
              "quadruped_head_turn_duration_ms", "set_has_quadruped_head_control_while_turning",
              "set_quadruped_head_turn_duration_ms", "override_turn_duration_ms", "ignore_actor_scale_from_stats",
              "is_spectre_with_death_action"):
    INNATE_RULINGS[_stat] = ("flavour", "flavour", None, _LOOK)
for _stat in ("set_use_melee_pattern_range", "melee_conditional_step_distance", "attack_maximum_action_distance_+",
              "spell_maximum_action_distance_+%", "set_check_for_targets_between_initiator_and_projectile_source",
              "set_phase_through_objects", "set_projectiles_do_not_collide_with_you", "set_minion_cannot_be_directed",
              "set_skill_can_be_active_blocked_from_all_directions", "set_cannot_be_chained_from",
              "set_cannot_be_splashed_from"):
    INNATE_RULINGS[_stat] = ("flavour", "flavour", None, _AI)
for _stat in ("undead_description", "is_skeleton_minion", "is_daemon", "is_bear_companion"):
    INNATE_RULINGS[_stat] = ("flavour", "flavour", None, _KIND)


def innate_monster_rows(src: Path | None = None) -> list[tuple[str, str, str, str, float]]:
    """(COV79) (file, monster, mod id, stat, value) for each untranslated innate mod comment in PoB's Spectres.lua and
    Minions.lua."""
    rows = []
    for name in ("Spectres.lua", "Minions.lua"):
        path = (src or POB_SRC) / "Data" / name
        if not path.exists():
            continue
        monster = None
        for line in path.read_text(encoding="utf-8").splitlines():
            if m := re.match(r'^minions\["([^"]+)"\]\s*=\s*\{', line.strip()):
                monster = m.group(1)
            elif m := INNATE_ROW.match(line):
                rows.append((name, monster or "?", m.group(1), m.group(2), float(m.group(3))))
    return rows


# (COV79; COV77's blind-spot list #5; the manager 9 Dec 01:45: "they count as open ... weighted by how many builds can
# reach each") Skills the game grants a player (a base item's inherent skill: ItemInherentSkills; a unique's mod:
# ModGrantedSkills; a passive: PassiveSkills.GrantedSkill; each a SkillGems row -> GemEffects -> GrantedEffects) whose
# GrantedEffect PoB's Data/Skills has no entry for. Each is ranked as its "Grants Skill" line, run through the same
# status chain as any ignored line (ModCache -> a model / play-row entry), so an existing model (the djinn Commands,
# Dark Pact, Queen's Procession, His Grave Command) closes it. Reach (the weight): an item grant any character can equip
# 1.0; an ascendancy grant 1 / (PoB's playable ascendancies, 23 in TreeData 0_5) -- the share of builds that can take it.
# A skill the game itself marks "[DNT" (its ActiveSkills name or text, or the granting base's name) is unreachable
# (GEM64's rule: GGG-tagged DNT / UNUSED text is never live). Whether each unique PoB lacks drops: UNVERIFIED (kept open).
GRANT_ASCENDANCIES = 23
# Unique variants PoB scores as their namesake gem (its "Grants Skill: <name>" parse): checked equal to the gem in the
# game's GrantedEffectStatSets (constant and implicit stats; base / incremental / damage effectiveness) and cast time,
# but for trigger and display stats (skill_desired_amount_override, triggered_on_*, trigger_on_X_units_travelled, an art
# variation), whose trigger lines rank as the unique's own lines; Withering Presence's cast 0 vs 1 s (a persistent buff).
# CORRECTION (POBA2B, 10 Dec; scratch/poba2/work/grants_cmp.py): the check left out GrantedEffectsPerLevel and the
# per-level crit. The unique Heralds, Withering Presence and Blink reserve 0 Spirit (the gems 30 / 60: fixed by
# bridge.uniqueGrantNoReservation); Sands of Silk's BlinkSandPlayer is not PoB's BlinkReservationPlayer at all (a 3-use,
# 3.5 s cooldown Travel spell vs a persistent Spirit Blink; neither deals damage); Corpsewade's Decompose Explosion has 0%
# base crit (the gem 8%: a small OVERCOUNT, open).
GRANT_VARIANTS_CHECKED = frozenset({"BlinkSandPlayer", "CorpsewadeCorpseCloudPlayer", "UniqueHeraldOfAshPlayer",
                                    "UniqueHeraldOfIcePlayer", "UniqueHeraldOfThunderPlayer",
                                    "UniqueWitheringPresencePlayer", "UniqueEarthboundTriggeredSparkPlayer",
                                    "UniqueDuskVigilTriggeredBlazingClusterPlayer"})


def granted_skill_rows(tables: Path | None) -> list[dict]:
    """(COV79) Player-granted skills with no PoB Data/Skills entry: {skill, name, line, grantor, kind, reach, dnt}."""
    if tables is None or not (tables / "ModGrantedSkills.json").exists():
        return []

    def load(name: str) -> list:
        data = json.loads((tables / f"{name}.json").read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("rows", [])
    gems, effects, granted, active = load("SkillGems"), load("GemEffects"), load("GrantedEffects"), load("ActiveSkills")
    bases, mods, passives = load("BaseItemTypes"), load("Mods"), load("PassiveSkills")
    pob = set()
    # (FIXUP9; test_cov79: the 1.0 tables were checked against vendor 0.5's skills, so LightlessStalkerPlayer, in the
    # 1.0 overlay's other.lua, read as "PoB lacks it") the skill files PoB itself reads: the overlay's copy where it has one
    from builder.pob import data10

    for path in (POB_SRC / "Data" / "Skills").glob("*.lua"):
        path = data10.pob_data_file(f"Skills/{path.name}")
        pob |= set(re.findall(r'^skills\["([^"]+)"\]', path.read_text(encoding="utf-8"), re.M))
    grants = []
    for row in load("ItemInherentSkills"):
        for gem in row.get("SkillsGranted") or []:
            grants.append(("base item", bases[row["BaseItemType"]]["Name"], gem, None))
    for row in load("ModGrantedSkills"):
        grants.append(("unique mod", mods[row["Mod"]]["Id"], row["Skill"], None))
    for node in passives:
        if node.get("GrantedSkill") is not None:
            grants.append(("ascendancy" if node.get("Ascendancy") is not None else "passive", node["Name"],
                           node["GrantedSkill"], node["Name"]))
    out, seen = [], set()
    for kind, grantor, gem, node in grants:
        for gem_effect in gems[gem].get("GemEffects") or []:
            row = effects[gem_effect]
            for index in [row.get("GrantedEffect")] + list(row.get("AdditionalGrantedEffects") or []):
                if index is None or granted[index]["Id"] in pob or (granted[index]["Id"], grantor) in seen:
                    continue
                seen.add((granted[index]["Id"], grantor))
                skill = active[granted[index]["ActiveSkill"]] if granted[index].get("ActiveSkill") is not None else {}
                name = skill.get("DisplayedName") or granted[index]["Id"]
                gem_base = bases[gems[gem]["BaseItemType"]]["Name"]
                if "{0}" in name:  # a Command's "Command: {0}": the skill gem's own name (Navira's Well; Unleash Hell!'s
                    name = gem_base  # Supporting Fire, as PoB's tree text "Grants Skill: Supporting Fire")
                # [DNT] on the skill's name or text, the granting base, or the skill gem itself (Lightless Stalker's gem
                # "[DNT] Lightless Stalker"; the project's live.json: deprecated, no source; poe2db Lightless_Stalker, 9 Dec
                # 2026: no granting item or drop source, its child skills "[DNT] Dark Visions" / "[DNT] Haunting Chain")
                dnt = (any(str(t).lstrip().startswith("[DNT") for t in (name, skill.get("Description"), gem_base))
                       or "[DNT" in grantor)
                item = kind in ("base item", "unique mod")
                out.append({"skill": granted[index]["Id"], "name": name, "grantor": grantor, "kind": kind, "dnt": dnt,
                            "line": f"Grants Skill: Level (1-20) {name}" if item else f"Grants Skill: {name}",
                            "reach": 1.0 if kind != "ascendancy" else 1 / GRANT_ASCENDANCIES})
    return out


def game_tables_dir(data_root: Path | None = None) -> Path | None:
    """The live game build's tables folder (data/game-*/tables; builder/live_build.py) holding the stat-set tables."""
    from builder import live_build

    folder = live_build.game_dir(data_root or (ROOT / "data"), "GrantedEffectQualityStats")
    return folder / "tables" if folder is not None else None


@lru_cache(maxsize=4)
def _table(tables: Path, name: str) -> list:
    return json.loads((tables / f"{name}.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def minion_skill_ids(src: Path = POB_SRC) -> dict[str, str]:
    """{skill id: "minion skill" / "spectre skill"} for every skill id PoB's Data/Minions.lua (player minions and
    companions) or Data/Spectres.lua (the monsters a player binds or tames) names; Minions.lua wins where both do."""
    found: dict[str, str] = {}
    for name, kind in (("Spectres.lua", "spectre skill"), ("Minions.lua", "minion skill")):
        path = src / "Data" / name
        if path.exists():
            for m in re.finditer(r'"([A-Za-z][A-Za-z0-9_]*)"', path.read_text(encoding="utf-8")):
                found[m.group(1)] = kind
    return found


@lru_cache(maxsize=1)
def _pob_skill_blocks(src: Path = POB_SRC) -> dict[str, str]:
    """{skill id: its block of PoB's Data/Skills/*.lua}."""
    blocks: dict[str, str] = {}
    for path in sorted((src / "Data" / "Skills").glob("*.lua")):
        text = path.read_text(encoding="utf-8")
        starts = [(m.start(), m.group(1)) for m in re.finditer(r'^skills\["([^"]+)"\] = \{', text, re.M)]
        for i, (at, skill_id) in enumerate(starts):
            blocks[skill_id] = text[at:starts[i + 1][0] if i + 1 < len(starts) else len(text)]
    return blocks


def pob_alt_quality_stats(skill_id: str) -> list[str]:
    """The stats of PoB's `altQualityStats` for a skill (empty when PoB's data has none)."""
    block = _pob_skill_blocks().get(skill_id, "")
    m = re.search(r"altQualityStats = \{(.*?)\n\t\},", block, re.S)
    return re.findall(r'\{ "([^"]+)",', m.group(1)) if m else []


@lru_cache(maxsize=1)
def _global_stat_map(src: Path = POB_SRC) -> str:
    path = src / "Data" / "SkillStatMap.lua"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def pob_stat_map_names(stat: str, skill_id: str) -> tuple[list[str], list[str]] | None:
    """How PoB maps a stat for a skill: (mod / flag names, skill-data names) from the skill's own statMap (first) or
    SkillStatMap.lua; None when neither maps it (PoB then never reads the stat)."""
    pattern = re.compile(r'\["%s"\]\s*=\s*\{(.*?)\n\s*\},' % re.escape(stat), re.S)
    for text in (_pob_skill_blocks().get(skill_id, ""), _global_stat_map()):
        if m := pattern.search(text):
            body = m.group(1)
            return re.findall(r'\b(?:mod|flag)\("([^"]+)"', body), re.findall(r'\bskill\("([^"]+)"', body)
    return None


def alt_quality_stats(tables: Path | None) -> dict[str, list[str]]:
    """{granted effect id: its alternate-quality stat ids} from the game's GrantedEffectQualityStats.AltStats."""
    if tables is None:
        return {}
    stats, effects = _table(tables, "Stats"), _table(tables, "GrantedEffects")
    found: dict[str, list[str]] = {}
    for row in _table(tables, "GrantedEffectQualityStats"):
        for index in row.get("AltStats") or ():
            names = found.setdefault(effects[row["GrantedEffect"]]["Id"], [])
            if stats[index]["Id"] not in names:
                names.append(stats[index]["Id"])
    return found


def game_set_stats(tables: Path | None) -> dict[str, list[tuple[str, list[str]]]]:
    """{granted effect id: [(stat set label or id, its stat ids: implicit, constant and per-level, minus ignored)]}."""
    if tables is None:
        return {}
    stats, sets = _table(tables, "Stats"), _table(tables, "GrantedEffectStatSets")
    per_level: dict[int, set[int]] = {}
    for row in _table(tables, "GrantedEffectStatSetsPerLevel"):
        per_level.setdefault(row["StatSet"], set()).update(row.get("AdditionalStats") or (), row.get("FloatStats") or ())
    found: dict[str, list[tuple[str, list[str]]]] = {}
    for effect in _table(tables, "GrantedEffects"):
        out = []
        for index in [effect.get("StatSet"), *(effect.get("AdditionalStatSets") or ())]:
            if index is None:
                continue
            row = sets[index]
            ids = set(row.get("ImplicitStats") or ()) | set(row.get("ConstantStats") or ()) | per_level.get(index, set())
            ids -= set(row.get("IgnoredStats") or ())
            out.append((row.get("Label") or row["Id"], sorted(stats[i]["Id"] for i in ids)))
        found[effect["Id"]] = out
    return found


def pob_unique_names(src: Path = POB_SRC) -> frozenset[str]:
    """Every unique name in PoB's Data/Uniques (each [[ ]] block's first line) and Special/*.lua's quoted names."""
    names: set[str] = set()
    folder = src / "Data" / "Uniques"
    for path in folder.glob("*.lua"):
        names.update(m.group(1).strip() for m in re.finditer(r"\[\[\s*\n?([^\n]+)\n", path.read_text(encoding="utf-8")))
    for path in (folder / "Special").glob("*.lua"):
        names.update(re.findall(r'"([^"\n]{3,60})"', path.read_text(encoding="utf-8")))
    return frozenset(names)


def missing_uniques(tables: Path | None, known: frozenset[str]) -> list[str]:
    """Names the game's unique stash lists (UniqueStashLayout -> Words) that PoB has no unique for.

    (COV73; RESEARCH94 R93-12, HIGH) Words.Text is the INTERNAL name and Words.Text2 the name a player sees (PoB and poe2db
    use Text2): The Immortan = The Road Warrior, Husk of Dreams = Reverie, Brynabas = Byrnabas, Sekhema's Resolve Fire /
    Cold / Lightning = Safrin's Resolve / Eshtera's Path / Zaida's Longevity, Splinter of Loratta = Splinter of Lorrata.
    A unique counts as known when EITHER name is PoB's; a missing one is reported under its shown name."""
    if tables is None or not (tables / "UniqueStashLayout.json").exists():
        return []
    words = _table(tables, "Words")
    missing = set()
    for row in _table(tables, "UniqueStashLayout"):
        word = words[row["WordsKey"]]
        names = {word.get("Text"), word.get("Text2")} - {None, ""}
        if names and not names & known:
            missing.add(word.get("Text2") or word["Text"])
    return sorted(missing)


def class_switch_options(src: Path = POB_SRC) -> list[tuple[str, str, str, str]]:
    """(node, option name, line, "notable" / "small") for every option line of a switchable (not attribute) node in PoB's
    tree (TreeData 0_5 tree.lua `options`; PassiveTree.lua 591-600 parses them as nodes inheriting the parent's kind).
    (GGG1) On PoB's tree 1_0 (builder/pob/tree10.active()) the same, read from that tree's tree.json (its tree.lua is
    laid out by builder/pob/ggg_tree.py, not by PoB's exporter)."""
    from builder.pob import tree10

    if src == POB_SRC and tree10.active():
        return _class_switch_options_10(tree10.ensure() / "tree.json")
    path = src / "TreeData" / "0_5" / "tree.lua"
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    found = []
    for m in re.finditer(r"\n\t\t\toptions=\{", text):
        start = text.rfind("\n\t\t[", 0, m.start())
        end = text.find("\n\t\t},", m.start())
        node = text[start:end]
        if re.search(r"\n\t\t\tisAttribute=true", node):
            continue  # an attribute node's +5 Strength / Dexterity / Intelligence choice, not a class switch
        parent = re.search(r'\n\t\t\tname="([^"]*)"', node)
        # (COV77's blind-spot hunt: an ascendancy node's options are ascendancy lines, weighed as such)
        kind = ("ascendancy" if re.search(r"\n\t\t\tascendancyName=", node) else
                "notable" if re.search(r"\n\t\t\tisNotable=true", node) else "small")
        block = node[node.find("options={", m.start() - start):node.find("\n\t\t\t},", m.start() - start)]
        # (COV77) each option on its own: name= and stats={ read independently (a nodeOverlay={...} between them hid
        # the 13 Abyssal Lich options from the old one-regex read). TRAIN 172: a class switch's option key is a bare name
        # (`Druid={`), an ascendancy's a quoted one (`["Abyssal Lich"]={`): both read (the bare form was lost, 95 -> 15)
        for quoted, bare, option in re.findall(r'\n\t\t\t\t(?:\["([^"]*)"\]|(\w+))=\{(.*?)(?=\n\t\t\t\t(?:\["|\w+=\{)|\Z)',
                                               block, re.S):
            key = quoted or bare
            named = re.search(r'\bname="([^"]*)"', option)
            stats = re.search(r'\bstats=\{(.*?)\n\t\t\t\t\t\}', option, re.S)
            for line in re.findall(r'\]="([^"]*)"', stats.group(1) if stats else ""):
                found.append((parent.group(1) if parent else "?", named.group(1) if named else key, line, kind))
    return found


def _class_switch_options_10(path: Path) -> list[tuple[str, str, str, str]]:
    """class_switch_options from a PoB-shaped tree.json (GGG1's tree 1_0): a switchable node's `options` is a mapping
    {class or ascendancy: {name, stats}}; an attribute node's is a list (its +5 choice), skipped."""
    if not path.is_file():
        return []
    found = []
    for node in json.loads(path.read_text(encoding="utf-8"))["nodes"].values():
        options = node.get("options")
        if not isinstance(options, dict) or node.get("isAttribute"):
            continue
        kind = "ascendancy" if node.get("ascendancyName") else "notable" if node.get("isNotable") else "small"
        for key, option in options.items():
            for line in option.get("stats") or []:
                found.append((node.get("name") or "?", option.get("name") or key, line, kind))
    return found


def joined_unique_templates(gaps: dict) -> frozenset[str]:
    """(SEARCHB21's find) Templates of two consecutive ignored lines of one unique, joined: PoB splits a long unique line
    over two (Yoke of Suffering's "Enemies take ... among / your Ailments on them", Waveshaper's "... Mana Regeneration
    Rate also / apply to Energy Shield Recharge Rate"), while the game's Exclusive mod row holds it whole."""
    found = set()
    rows = gaps.get("uniques") or []
    for a, b in zip(rows, rows[1:]):
        if a["unique"] == b["unique"]:
            found.add(template(f"{a['line']} {b['line']}"))
    return frozenset(found)


def benchmark(records: list[dict]) -> dict:
    """Open templates and ranked impact (flavour left out, as progress_metrics reads them): like-for-like (the sources
    as before COV72) and in total (COVU4's new sources added), with the total's split by new source."""
    def figures(rows):
        ranked = [g for g in rank(rows) if g["mechanic"] != "flavour"]
        return {"open_templates_not_flavour": len(ranked), "open_ranked_impact": round(sum(g["score"] for g in ranked), 1)}
    out = {"like_for_like": figures([r for r in records if not r.get("new_source")]), "total": figures(records)}
    out["new_sources"] = {kind: figures([r for r in records if r.get("new_source") == kind])
                          for kind in sorted({r["new_source"] for r in records if r.get("new_source")})}
    return out


def audit(data_dir: Path | None = None, league: str | None = None) -> dict:
    from builder.data import data_dir as default_dir

    data_dir = data_dir or default_dir()
    gaps = json.loads((data_dir / "gaps.json").read_text(encoding="utf-8"))
    coverage_path = data_dir / "coverage.json"
    raw = json.loads(coverage_path.read_text(encoding="utf-8")) if coverage_path.exists() else None
    reads = calc_reads()
    popularity = unique_popularity(league)
    records: list[dict] = []

    def add(category, source, kind, text, status, entry, reason, weight, group=None, **extra):
        records.append({"category": category, "source": source, "source_kind": kind, "line": text, "status": status,
                        "entry": entry, "reason": reason, "mechanic": extra.pop("mechanic", None) or mechanic(text),
                        "weight": weight, "template": template(text), "group": group or source, **extra})

    def parsed_noop(text: str, line: dict, on_item: bool):
        """A parsed line's no-op status: names nothing reads (noop_status), or a `parsed_unused` entry (COV27); else None."""
        if missing := unread(typed_names(line, reads), reads):
            return noop_status(text, missing, on_item)
        if unused := parsed_unused(text):
            return unused_status(text, unused)
        return None

    # a. lines PoB admits it ignores
    for gap in gaps["passives"]:
        kind = passive_kind(gap)
        status, entry, reason = socket_label_status(gap["line"], kind) or ignored_line_status(gap["line"], True)
        add("passive", gap["node"], kind, gap["line"], status, entry, reason, SOURCE_WEIGHT[kind], node_id=gap["id"],
            ascendancy=gap.get("ascendancy"))
    for gap in gaps["uniques"]:
        status, entry, reason = ignored_line_status(gap["line"], False)
        add("unique", gap["unique"], "unique", gap["line"], status, entry, reason,
            popularity.get(gap["unique"], SOURCE_WEIGHT["unique"]))

    if raw:
        from builder import rules10  # (COV81: the 1.0 preview uniques' lines under the 1.0 rules)
        # (COV72, SEARCHB21's find) and two split lines of one unique joined, as the game's Exclusive row holds them
        unique_templates = frozenset(template(gap["line"]) for gap in gaps["uniques"]) | joined_unique_templates(gaps) | frozenset(
            template(line) for lines in tool_unique_gaps().values() for line in lines) | (  # (COVU3: tool uniques' text)
            frozenset(template(line) for lines in preview_unique_gaps().values() for line in lines)  # (COV81: 1.0's)
            if rules10.on() else frozenset())
        # b. affixes, runes, jewel mods
        for affix in raw["affixes"]:
            kind = POOLS.get(affix["pool"], "affix")
            text = affix["line"]
            if not text:
                continue
            if affix["supported"]:
                noop = parsed_noop(text, affix, affix["pool"] in APPLIED_POOLS)
                status, entry, reason = noop or ("pob", None, "")
                category = "affix-noop" if noop else "affix"
            else:
                category = "affix"
                status, entry, reason = not_applied(*ignored_line_status(text, False), affix["pool"],
                                                    bool(affix.get("bonded")), unique_templates, text)
            group = f"{affix['pool']}:{re.sub(r'\d+$', '', affix['id'])}"
            add(category, f"{affix['pool']} {affix['id']}" + (f" ({affix['slot']})" if affix.get("slot") else ""),
                kind, text, status, entry, reason, SOURCE_WEIGHT[kind], group=group)
        # c. gem stats
        covered = stat_entries()
        tables = game_tables_dir(data_dir.parent)
        alt_stats, game_sets = alt_quality_stats(tables), game_set_stats(tables)
        for skill in raw["skills"]:
            gems = skill.get("gems") or []
            if isinstance(gems, dict):
                gems = list(gems.values())
            new_source = None
            if not gems and not skill["id"].endswith(("Player", "PlayerTwo", "PlayerThree")):
                # (COV72, COVU4 family 1) a minion's, companion's or spectre's skill PoB's Minions.lua / Spectres.lua uses
                kind = new_source = minion_skill_ids().get(skill["id"])
                if kind is None:
                    continue  # used by no minion or spectre PoB knows: a monster's skill
            else:
                kind = ("support gem" if skill.get("support") else "active gem") if gems else \
                    "hidden" if skill.get("hidden") else "granted skill"
            source = f"{skill['name']} ({skill['id']})"
            elsewhere = read_in_sets(skill, reads)  # (GEM59)
            names_for_ledger = ledger_names(skill, gems)

            def ledger_status(name):
                """(COV72, COVU4's find) a ledger entry limited by `skill:` to the gem's name matches too."""
                for who in names_for_ledger:
                    if found_entry := stat_covered(covered, name, who):
                        status, entry = found_entry
                        return status, entry, "fed to a custom model" if status == "model" else "ledger entry"
                    if found := gem_stat_pattern_entry(name, who):
                        return "ledger", found.id, "translated" if found.replace else "no effect on what's calculated"
                return None

            dumped = set()
            for set_ in skill.get("sets") or []:
                stats = set_.get("stats") or []
                if isinstance(stats, dict):
                    stats = list(stats.values())
                for stat in stats:
                    name = stat["stat"]
                    names = stat.get("names") or []
                    dumped.add(name)
                    if found := ledger_status(name):
                        status, entry, reason = found
                    elif not stat.get("mapped") and stat.get("source") == "quality" and elsewhere.get(name):
                        status, entry, reason = "pob", None, (f"a quality stat (added to every set), read through the "
                                                              f"{' / '.join(elsewhere[name])} set's map")
                    elif not stat.get("mapped"):
                        status, entry, reason = "none", None, "PoB never reads this stat" + (
                            f" in this set (its {' / '.join(elsewhere[name])} set's copy is read)" if elsewhere.get(name) else "")
                    elif not names and (flag := skill_flag_stats().get(name)):
                        status, entry, reason = "pob", None, f"PoB sets the skill flag {flag!r} from it"
                    elif not names:
                        status, entry, reason = "none", None, "PoB maps the stat to nothing"
                    elif names and all(n in CONFIG_BOX_ONLY for n in names):
                        status, entry, reason = "none", None, CONFIG_BOX_ONLY[names[0]]
                    elif box := gem_stat_box_conditions().get(name):
                        status, entry, reason = "none", None, (f"PoB counts it only under a condition {box} sets, which "
                                                               "the optimizer never ticks (box_only_vars)")
                    elif name in BUFF_MAKING_STATS:
                        status, entry, reason = "pob", None, BUFF_MAKING_STATS[name]
                    elif missing := unread(names, reads):
                        status, entry, reason = "none", None, "mapped, but no calculation reads " + ", ".join(missing)
                    else:
                        status, entry, reason = "pob", None, ""
                    stat_kind = stat_mechanic(name)
                    if new_source and MONSTER_SIDE_STAT.search(name) and "evaded" not in name:
                        stat_kind, reason = "flavour", reason + MONSTER_SIDE_WHY
                    add("gem-stat", source, kind, name, status, entry, reason, SOURCE_WEIGHT[kind],
                        group=skill["id"], mechanic=stat_kind, stat_set=set_.get("label"), gems=gems,
                        **({"new_source": new_source} if new_source else {}))
            if new_source:
                continue
            # (COV72, COVU4 family 4) stats of the skill's game stat sets that no set of PoB's skill data holds
            for label, set_stats in game_sets.get(skill["id"], ()):
                for name in set_stats:
                    if name in dumped:
                        continue
                    dumped.add(name)
                    status, entry, reason = ledger_status(name) or (
                        "none", None, f"the game's stat set {label!r} holds it; PoB's skill data doesn't (game "
                                      "GrantedEffectStatSets)")
                    add("gem-stat", source, kind, name, status, entry, reason, SOURCE_WEIGHT[kind], group=skill["id"],
                        mechanic=stat_mechanic(name), stat_set=label, gems=gems, new_source="stat set")
            # (COV72, COVU4 family 2) alternate gem quality: Gemling Legionnaire's Advanced Thaumaturgy ("Gem Quality
            # grants Socketed Skills an additional effect"; PoB: flag GemlingQuality -> the skill's altQualityStats)
            pob_alt = pob_alt_quality_stats(skill["id"])
            for name in alt_stats.get(skill["id"], ()):
                if name in dumped:
                    continue  # read (or not) as the stat the skill already has: its own row counts it
                if found := ledger_status(name):
                    status, entry, reason = found
                elif name not in pob_alt:
                    status, entry, reason = "none", None, "PoB's skill data lacks this alternate-quality stat"
                elif (mapped := pob_stat_map_names(name, skill["id"])) is None:
                    status, entry, reason = "none", None, "PoB never reads this stat (no statMap entry)"
                elif not mapped[0] and mapped[1]:
                    status, entry, reason = "pob", None, f"PoB sets skill data {', '.join(mapped[1])} from it"
                elif not mapped[0]:
                    status, entry, reason = "none", None, "PoB maps the stat to nothing"
                elif box := gem_stat_box_conditions().get(name):
                    status, entry, reason = "none", None, (f"PoB counts it only under a condition {box} sets, which "
                                                           "the optimizer never ticks (box_only_vars)")
                elif missing := unread(mapped[0], reads):
                    status, entry, reason = "none", None, "mapped, but no calculation reads " + ", ".join(missing)
                else:
                    status, entry, reason = "pob", None, "PoB reads it under GemlingQuality (CalcActiveSkill 81 / 574)"
                add("gem-stat", source, "alt quality", name, status, entry,
                    reason + " (alternate quality: Gemling Legionnaire's Advanced Thaumaturgy only)",
                    round(SOURCE_WEIGHT[kind] * ALT_QUALITY_SHARE, 3), group=skill["id"], mechanic=stat_mechanic(name),
                    gems=gems, gem_kind=kind, new_source="alt quality")
        # d. passive and unique lines PoB parses into names nothing reads
        for line in raw["passives"]:
            if noop := parsed_noop(line["line"], line, False):
                kind = passive_kind(line)
                add("passive-noop", line["node"], kind, line["line"], *noop, SOURCE_WEIGHT[kind], node_id=line["id"])
        for line in raw["uniques"]:
            if noop := parsed_noop(line["line"], line, True):
                add("unique-noop", line["unique"], "unique", line["line"], *noop,
                    popularity.get(line["unique"], SOURCE_WEIGHT["unique"]))
        # unique lines of variants the item parse didn't select, and Timeless jewels' passives: the same checks
        for line in raw.get("unique_variants", []):
            weight = popularity.get(line["unique"], SOURCE_WEIGHT["unique"])
            if not line["supported"]:
                status, entry, reason = ignored_line_status(line["line"], False)
                add("unique", line["unique"], "unique", line["line"], status, entry, reason, weight, variant=line.get("variants"))
            elif noop := parsed_noop(line["line"], line, True):
                add("unique-noop", line["unique"], "unique", line["line"], *noop, weight)
        for line in raw.get("base_implicits", []):  # base items' implicit lines
            if not line["supported"]:
                status, entry, reason = not_applied(*ignored_line_status(line["line"], False), "implicit")
                add("base-implicit", line["base"], "affix", line["line"], status, entry, reason, SOURCE_WEIGHT["affix"])
            elif noop := parsed_noop(line["line"], line, True):
                add("base-implicit-noop", line["base"], "affix", line["line"], *noop, SOURCE_WEIGHT["affix"])
        for line in raw.get("legion", []):
            kind = "notable" if line.get("notable") or line.get("kind") == "nodes" else "small"
            if no_jewel_faction(line):
                add("timeless-no-jewel", line["node"], kind, line["line"], "unreachable", None,
                    "no 0.5 jewel conquers for this faction (RESEARCH23 #140)", SOURCE_WEIGHT[kind] * 0.5,
                    node_id=line["id"])
            elif not line["supported"]:
                status, entry, reason = not_applied(*ignored_line_status(line["line"], False), "legion")
                add("timeless", line["node"], kind, line["line"], status, entry,
                    reason + " (a Timeless jewel's passive)", SOURCE_WEIGHT[kind] * 0.5)
            elif noop := parsed_noop(line["line"], line, False):
                add("timeless-noop", line["node"], kind, line["line"], *noop, SOURCE_WEIGHT[kind] * 0.5)
        # f. parsed lines whose condition nothing can switch on; g. parsed lines whose parse lost something
        setters = parse_audit.Setters(raw)
        parsed = ([("passive", l, passive_kind(l), SOURCE_WEIGHT[passive_kind(l)], l["node"]) for l in raw["passives"]]
                  + [("unique", l, "unique", popularity.get(l["unique"], 1.0), l["unique"])
                     for l in [*raw["uniques"], *[v for v in raw.get("unique_variants", []) if v["supported"]]]]
                  + [("affix", l, POOLS.get(l["pool"], "affix"), SOURCE_WEIGHT[POOLS.get(l["pool"], "affix")],
                      f"{l['pool']} {l['id']}") for l in raw["affixes"] if l["supported"]]
                  + [("timeless", l, "small", 0.5, l["node"]) for l in raw.get("legion", [])
                     if l["supported"] and not no_jewel_faction(l)])
        for source_type, line, kind, weight, source in parsed:
            mods = line.get("mods") or []
            if blocked := parse_audit.never_on(mods, setters):
                why = "parsed, but its condition can't switch on: " + "; ".join(f"{need} ({detail})" for need, _, detail in blocked)
                # (COV35) a model or the condition resolver may count the line itself (bridge.sourceLines gives it every
                # line, parsed or not), as ignored_line_status / noop_status already ask: "You gain Onslaught for 3
                # seconds on Kill" is parsed under Condition:KilledRecently, which nothing sets, but conditions.
                # onslaught_uptime rates it at the build's kills and sets PoB's Onslaught box itself
                if model := model_entry(line["line"]):
                    status, entry, why = "model", model.id, f"{why}; fed to the {model.raw['model']} model"
                elif model := play_row_entry(line["line"]):
                    status, entry, why = ("model", model.id, f"{why}; read by the {model.raw['model']} play row "
                                          "(0 in the headline: part-time)")
                elif condition := resolver_condition(line["line"]):
                    status, entry, why = ("model", f"condition:{condition.var}",
                                          f"{why}; a source of {condition.label} for the condition resolver")
                elif source_type in ("unique", "affix") and (fixed := wrong(line["line"], line.get("unique"))):
                    # (COV36) a pob_wrong entry replaces the line on items (context.corrected_raw, items.corrected_item),
                    # as noop_status already asks: Indigon's "for each 200 total Mana Spent Recently" lines (PoB's
                    # Multiplier:ManaSpentRecently only by its Configuration box) are COV32's shares at the build's own
                    # Mana spent (uniques-cov32.yaml)
                    status, entry = "ledger", fixed[0].id
                    why += ("; switched off on items, a model reads it (pob_wrong)" if fixed[1] is None
                            else "; replaced on items by a line PoB calculates (pob_wrong)")
                else:
                    status, entry = "none", None
                add("never-on", source, kind, line["line"], status, entry, why, weight, of=source_type,
                    needs=[need for need, _, _ in blocked], config_only=all(st == "config-off" for _, st, _ in blocked))
            for finding in parse_audit.lost(line["line"], mods):
                checked = checked_parse(line["line"], line.get("unique") or line.get("node"))
                add("misparse", source, kind, line["line"], "ledger" if checked else "none", checked and checked.id,
                    f"PoB's parse read by hand and right: {checked.title}" if checked else
                    f"PoB counts it, but its parse looks wrong ({finding['kind']}: {finding['detail']})",
                    weight * (1.5 if finding["inflates"] else 1.0), of=source_type, finding=finding["kind"],
                    inflates=finding["inflates"])
        # PoE1 leftovers among the unique-only mods: out of the open work (POE1_ONLY_GROUPS); GGG-marked unused ones
        # (DNT_UNUSED) first
        # (COV42, R32-3) with the uniques PoB builds in code (Data/Uniques/Special/Generated.lua: Prism of Belief,
        # Megalomaniac, ...) as uniques.json holds them expanded: the source file has them only as Lua strings
        carried = pob_unique_templates() | dumped_unique_templates(data_dir)
        leftovers = poe1_leftover_mods(raw["affixes"], carried)
        for record in records:
            if (record["status"] == "none" and record["source"].startswith("Exclusive ")
                    and placeholder_carried(record["line"], carried)):
                record["status"] = "pob"
                record["reason"] = ("carried by a unique PoB builds with one variant per skill (Prism of Belief, "
                                    "Generated.lua 91-104: \"+(1-3) to Level of all <gem> Skills\", parsed as GemProperty "
                                    "level, ModCache 629); the game's text holds a placeholder for the skill name "
                                    "(RESEARCH32 R32-3, HIGH; was: " + record["reason"] + ")")
                continue
            if record["source"].startswith(("Exclusive ", "Item ")) and (
                    label := cultivated_label(record["source"].split()[1])):
                # (A32-10, COV27: Cultivated outcomes are live, never a "PoE1 leftover"; the no-carrier ones are labelled)
                record["cultivated"] = "no carrier" if label.startswith("no current") else "live"
                mod_id = record["source"].split()[1]
                if (record["status"] == "none" and record["reason"].startswith(NOT_APPLIED_WHY)
                        and mod_id in cultivated_scored_mods()):
                    # (COV45, from MECH90's catalog note) the search's Cultivation trial gives an outcome's lines the
                    # same ledger stand-ins (cultivated.outcome_lines), so a translated outcome line is applied there
                    record["status"] = "ledger"
                    record["reason"] = ("translated in the Cultivated outcome (cultivated.outcome_lines, the gear "
                                        "round's Cultivation trial); " + label)
                    continue
                if record["status"] != "pob":
                    record["reason"] += "; " + label
                continue
            if (record["status"] == "none" and record["source"].startswith("Exclusive ")
                    and DNT_UNUSED.match(record["line"])):
                record["status"] = "unreachable"
                record["reason"] = ("GGG-marked unused (DNT): the game's own text for this unique-only mod starts "
                                    "\"DNT\" and no PoE2 item carries it (DNT_UNUSED's evidence, COV20); "
                                    + DNT_RESEARCHED.get(record["source"].split()[1], "") + "was: " + record["reason"])
                continue
            if record["status"] == "none" and record["source"].startswith("Exclusive "):
                group = leftovers.get(record["source"].split()[1])
                if group:
                    record["status"] = "unreachable"
                    record["reason"] = (f"a PoE1 leftover ({group}): no PoE2 unique carries this mod "
                                        "(POE1_ONLY_GROUPS' evidence, COV19); was: " + record["reason"])
                elif group == "" and (settled := R32_3_OBTAINABLE.get(record["source"].split()[1])):
                    record["reason"] += "; " + settled
                elif group == "":
                    record["reason"] += ("; no PoB-PoE2 unique carries this mod: a PoE1 leftover or PoE2 content PoB "
                                         "lacks (UNVERIFIED)")
    # Legacy unique variants (COV40): PoB's item parse and gap audit load every variant's lines, so a line only an old
    # "Pre 0.x" variant carries (Bones of Ullr's pre-0.3.0 "20% reduced Reservation Efficiency of Skills which create
    # Undead Minions"; patch 0.3.0: "Existing items will have reduced Reservation Efficiency but can be updated with a
    # Divine Orb") ranked as open work, though no new item rolls it: the search offers only what a new league character
    # can get (the user, 13 Nov 2026) and PoB equips a unique's current variant. builder/data's unique_variant_lines
    # already leaves these variants out. Such a line is "unreachable" when every line of that unique with its template
    # is tagged only with "Pre " variants (uniques.json raw; a template any current or untagged line also holds stays).
    # (COVU3, 5 Dec 2026) Flesh Crucible's keystone INDEX lines ("(1-33)", template "#"): the plain mod
    # (UniqueRandomKeystoneFromTable1, local_vivisection_random_keystone_index) and its Vaal Cultivation outcome
    # (UniqueMutatedVaalRandomKeystoneFromTable, local_additional_vivisection_random_keystone_index) only name a keystone
    # by its row in PassiveKeystoneList: no effect of their own. PoB builds Flesh Crucible as one variant per keystone
    # with an alt variant for the second (Data/Uniques/Special/Generated.lua 141-169: "Variant: <keystone>", "Has Alt
    # Variant: true"), each keystone line read whole; the search offers the cultivated one as 33 outcomes
    # (cultivated.KEYSTONE_TABLE, CULT5: the game's 33 rows and PoB's 33 versions compared, none missing either way).
    for record in records:
        mod_id = record["source"].split()[1] if record["source"].startswith("Exclusive ") else ""
        if record["status"] == "none" and mod_id in KEYSTONE_INDEX_MODS:
            record["status"], record["reason"] = KEYSTONE_INDEX_MODS[mod_id]
    legacy = legacy_variant_templates(data_dir)
    for record in records:
        if (record["status"] == "none" and record["source_kind"] == "unique"
                and (record["source"], record["template"]) in legacy):
            record["status"] = "unreachable"
            record["reason"] = (f"a legacy variant's line ({', '.join(legacy[record['source'], record['template']])} "
                                "only): no new item carries it (league-obtainable only; PoB equips the current "
                                "variant); was: " + record["reason"])
    # Mods research found no league carrier for, but couldn't show unobtainable (COV45, R34-6): labelled, status kept
    for record in records:
        if why := NO_KNOWN_CARRIER.get(record["source"].split()[-1]):
            record["no_known_carrier"] = True
            record["reason"] = (record["reason"] + "; " if record["reason"] else "") + why
    # Item mods no league character can get (COV40), each settled by research, by mod id (NOT_OBTAINABLE)
    unobtainable = not_obtainable()  # (COV75: under the rules in force)
    for record in records:
        # (COV48) a "model" row too: a resolver reading a line no character can carry isn't work either (R36-8b's Frenzy
        # line, which the condition resolver reads as a Frenzy source)
        if (record["status"] in ("none", "model") and record["source"].startswith(("Item ", "Exclusive "))
                and (why := unobtainable.get(record["source"].split()[1]))):
            record["status"] = "unreachable"
            record["reason"] = f"not league-obtainable: {why}; was: " + record["reason"]
    # Gem stats of gems no league character can get (COV67; the manager 3 Dec 18:53 from RESEARCH88 R88-5: Reverberate
    # removed since 0.3.0, MEDIUM-HIGH, research\reverberate-live-r88.md). The search's own list, context.GONE_GEMS, by its
    # reasons: removed, drop-disabled or no longer engraved (a gem kept only in Early Access Standard); NOT its "X's own
    # skill, not a gem" or "never obtainable" rows, whose skills an item may still grant (Solar Orb's Pyrophyte Staff).
    # Only open rows ("none"); a row read by PoB, the ledger or a model keeps its status (an imported build is still scored).
    gone = gone_gems()
    for record in records:
        if (record["status"] == "none" and record["category"] == "gem-stat" and record.get("gems")
                and all(g in gone for g in record["gems"])):
            record["status"] = "unreachable"
            record["reason"] = (f"not league-obtainable: {', '.join(record['gems'])} "
                                f"{'; '.join(dict.fromkeys(gone[g] for g in record['gems']))} (context.GONE_GEMS); "
                                "was: " + record["reason"])
    for record in records:  # (COV73) granted skills nothing grants any more (NO_GRANTOR_SKILLS' evidence)
        if (record["status"] == "none" and record["category"] == "gem-stat" and not record.get("gems")
                and (why := NO_GRANTOR_SKILLS.get(record.get("group") or ""))):
            record["status"] = "unreachable"
            record["reason"] = f"no player source: {why}; was: " + record["reason"]
    # Recovery lines no rate reads yet (recovery.EVENT_UNREAD, MECH-C's list; AUDIT27 A27-32, COV20): named as routed
    # undercounts, so no recovery line is dropped silently (the user's every-recovery-source rule)
    for record in records:
        if record["status"] == "none" and (name := unread_recovery(record["line"])):
            record["routed"] = "MECH-C"
            record["undercount"] = True
            record["reason"] += (f"; a recovery source no rate reads yet ({name}, recovery.EVENT_UNREAD): an UNDERCOUNT "
                                 "in the sustain share and the recovery floor, routed to MECH-C")
    # Lines a `parsed_unused` entry records (COV27): routed to its owner as an undercount, as above
    # (an entry with `direction: overcount`, COV28, records a downside nothing counts: an OVERCOUNT, not an undercount)
    unused_owner = {e.id: e.raw.get("owner") for e in entries() if e.kind == "parsed_unused"}
    overcounts = {e.id for e in entries() if e.kind == "parsed_unused" and e.raw.get("direction") == "overcount"}
    for record in records:
        if record["status"] == "none" and record["entry"] in unused_owner:
            record["routed"] = unused_owner[record["entry"]]
            if record["entry"] in overcounts:
                record["overcount"] = True
                if "OVERCOUNT" not in record["reason"]:
                    record["reason"] += f"; an OVERCOUNT (a downside nothing counts), routed to {record['routed']}"
                continue
            record["undercount"] = True
            if "UNDERCOUNT" not in record["reason"]:
                record["reason"] += f"; an UNDERCOUNT, routed to {record['routed']}"
    # e. skills that calculate 0 alone on a plain character (data/pob-*/skill_zero.json, scratch/zero_skills.py)
    for skill in zero_skills(data_dir):
        add("skill-zero", skill["name"], "active gem", skill["name"], skill["status"], skill.get("entry"), skill["reason"],
            SOURCE_WEIGHT["active gem"], mechanic="damage")
    new_source_records(data_dir, raw, add)

    # (COV29; PERF23's item 2) coverage.json's lists come in an order that changes from one PoB process to the next, and
    # a ranked row's example is the first record met, as are the catalog's lines: sorted, two regenerations give the
    # same text. The totals never depended on it (PERF23: summarize equal across two dumps).
    records.sort(key=record_order)
    return {"data_dir": str(data_dir), "bridge_part": bool(raw), "records": records,
            "summary": summarize(records), "ranking": rank(records), "benchmark": benchmark(records),
            "switch_off": switch_off(records)}


# (COV72, batch 5) What each 'object' / 'reported' beast modifier does, read from its label and object file (builder/data/
# beast_mods.json): objects that hit or burn the boss "damage"; auras and shields for you or your minions "defence" /
# "recovery"; what changes only the beast's or minions' behaviour, or acts on enemies' own recovery and flasks (a boss has
# none to lose: UNVERIFIED per mod), "behaviour". A label not listed is "unclassified" (never "damage" by default: batch 1
# tagged every object "damage", over-weighting the auras).
BEAST_MOD_MECHANIC = {
    "Abyssal Crystal Mine Wall": "damage", "Detonate Corpses": "damage", "Elemental Waller": "damage",
    "Fire Mortar": "damage", "Flame Beacon": "damage", "Flamewaller": "damage", "Lightning Mirage": "damage",
    "Shocked Ground Trail": "damage", "Soul Eater": "damage", "Storm Herald": "damage", "Volatile Plants": "damage",
    "Volatile Rocks": "damage", "Stronger Minions": "damage",
    "Benevolent Guardian": "defence", "Proximal Tangibility": "defence", "Magma Barrier": "defence",
    "Minions Take Life Instead": "defence", "Hinder Aura": "defence",
    "Healing Aura": "recovery", "Mana Siphon Aura": "recovery",
    "Revives Minions": "behaviour", "Shroud Walker": "behaviour", "Final Gasp": "behaviour",
    "Prevent Recovery Aura": "behaviour", "Remove Flask Charge Aura": "behaviour",
    # (MON1, U325) the modifiers 1.0 added (game 27643583): "damage" where a skill of theirs hits (GSMonsterModVolatileBramble-
    # ExplodePlayer, GAGhostCannonDaemonImpactPlayer, GAInfestationHit, GSDivineRelicPulse, GSWatcherMonsterModBeam,
    # GSSmokeCloneExplode, the Vampire daemons' hits; Corpse Revenge's mortar and the Corrupted Blood aura by their object
    # files), "defence" / "recovery" by their buff (monster_bone_armour "Take no Hit Damage until broken", ivory_legion_immunity,
    # vampiric_enrage_leech). "unclassified": no skill, stat or buff text found that says what it does
    "Bramble Volatiles": "damage", "Blood Pustules": "damage", "Ghost Cannon": "damage", "Infestation": "damage",
    "Divine Relic": "damage", "Spawning Watchers": "damage", "Smoke Clone": "damage", "Vampire Bat Swarms": "damage",
    "Vampire Bat Walker": "damage", "Vampire Blood Fusillade": "damage", "Vampire Blood Moon": "damage",
    "Vampire Spinning Scythes": "damage", "Vampire Corpse Revenge": "damage", "Vampire Corrupted Blood Aura": "damage",
    "Bone Armour": "defence", "Ivory Legion Immunity Aura": "defence", "Blind Aura": "defence",
    "Vampire Enraged Leech": "recovery",
    "Ice Prison": "behaviour", "Smoke Split": "behaviour", "Vampire Hypnotic Gaze": "behaviour",
    "Jade Shards": "unclassified", "Twilight Order Chains": "unclassified", "Vampire Revengeance": "unclassified",
}


def _ledger_texts() -> str:
    """Every ledger entry's raw fields as one text (to find an entry naming a beast mod or its twin)."""
    return chr(10).join(json.dumps(entry.raw, default=str) for entry in entries())


def new_source_records(data_dir: Path, raw: dict | None, add) -> None:
    """(COV72) COVU4's families 3, 5 and 6 (families 1, 2 and 4 are in the gem-stat block): each record carries
    `new_source`."""
    tables = game_tables_dir(data_dir.parent)
    # 3. tamed-beast / Bound Undead modifiers whose effect nothing reads: the BEAST catalog's 'object' (an object file's
    # effect: Lightning Mirage, Volatile Rocks, Flamewaller, ...) and 'reported' (players report them not working) kinds,
    # and models.BEAST_GAPS's stats. Open unless a ledger entry names the mod or its player twin.
    path = ROOT / "builder" / "data" / "beast_mods.json"
    if path.exists():
        ledger = _ledger_texts()
        for mod_id, mod in sorted(json.loads(path.read_text(encoding="utf-8"))["mods"].items()):
            if mod.get("kind") not in ("object", "reported"):
                continue
            named = next((n for n in (mod_id, mod.get("twin")) if n and n in ledger), None)
            label = mod.get("label") or mod_id
            why = ("an object file's effect (a beast's object hits or acts; models.py reads none: 0, 'not read')"
                   if mod["kind"] == "object" else "players report it not working: kept at its data value, unread")
            add("beast", f"Beast {mod_id}", "beast mod", label, "ledger" if named else "none", named,
                f"a tamed beast's / Bound Undead's modifier: {why}" + (f"; named by a ledger entry ({named})" if named else ""),
                NEW_SOURCE_WEIGHT["beast mod"], mechanic=BEAST_MOD_MECHANIC.get(label, "unclassified"),
                group=f"Beast:{mod_id}", new_source="beast mod")
    try:
        from builder.search.models import BEAST_GAPS
    except Exception:  # pragma: no cover (models import failure: the family is skipped, said in the record count)
        BEAST_GAPS = {}
    for stat, (what, kind) in sorted(BEAST_GAPS.items()):
        add("beast", f"Beast stat {stat}", "beast mod", stat, "none", None,
            f"a tamed beast's modifier stat nothing reads (models.BEAST_GAPS: {what})", NEW_SOURCE_WEIGHT["beast mod"],
            mechanic=kind, group=f"BeastGap:{stat}", new_source="beast mod")
    try:  # (COV77) the stats ruled to move no number, closed under their ledger entry
        from builder.search.models import BEAST_NO_EFFECT, BEAST_NO_EFFECT_ENTRY
    except Exception:  # pragma: no cover
        BEAST_NO_EFFECT, BEAST_NO_EFFECT_ENTRY = {}, ""
    for stat, (what, kind, why) in sorted(BEAST_NO_EFFECT.items()):
        add("beast", f"Beast stat {stat}", "beast mod", stat, "ledger", BEAST_NO_EFFECT_ENTRY,
            f"a tamed beast's modifier stat ruled no effect (models.BEAST_NO_EFFECT: {what}; {why})",
            NEW_SOURCE_WEIGHT["beast mod"], mechanic=kind, group=f"BeastGap:{stat}", new_source="beast mod")
    # 5. uniques the game's unique stash lists that PoB has no record of: no lines to read, so one row each, open
    known = pob_unique_names() | frozenset(line["unique"] for line in (raw or {}).get("uniques", ()))
    for name in missing_uniques(tables, known):
        add("unique-missing", name, "unique", f"PoB has no unique {name}", "none", None,
            "the game's UniqueStashLayout lists it; PoB's Data/Uniques has no such unique (its lines unknown); "
            "obtainability UNVERIFIED (matched on Words.Text and Text2: RESEARCH94 R93-12)", SOURCE_WEIGHT["unique"], mechanic="unclassified",
            new_source="unique-missing")
    # 6. class-switch passive options: lines PoB's tree gives a switchable node per class (its ModCache parses them)
    cache = cached_templates()
    # 7. (COV77's blind-spot hunt) Undying Hate's Tribute notables: a desecrated Historic override mod
    # (HistoricAbyssJewelNotableOverride1 / 2) swaps a conquered notable for one of 25 PassiveSkills rows
    # AbyssJewelHistoricOverrideNotable_T_T_*, whose lines no audit source held (builder/data/timeless.json
    # historic_overrides, which the Timeless search already uses). Weighed as Timeless (legion) notables.
    from builder.search import timeless as timeless_data  # (MECHR24: the rules in force' file, timeless10.json under 1.0)

    timeless_path = timeless_data.data_file()
    if timeless_path.exists():
        for row in json.loads(timeless_path.read_text(encoding="utf-8")).get("historic_overrides") or []:
            for line in row.get("lines") or []:
                bare = TRIBUTE_SUFFIX.sub("", line)
                if cache.get(template(line)) or line in TRIBUTE_POB_READS:
                    status, entry, reason = "pob", None, ("PoB parses it with its Tribute threshold (ModParser's "
                                                          "StatThreshold Tribute; checked: probe POE2T16311)")
                elif bare in TRIBUTE_BRIDGE_READS:
                    status, entry, reason = "pob", None, (
                        "PoB parses the bare line, not with the Tribute suffix: the bridge's override notable "
                        "(TIMELESS2 overrideNode, COV77) gives its mods PoB's own StatThreshold Tribute tag "
                        "(checked: probe POE2T16311)")
                else:
                    status, entry, reason = ignored_line_status(line, True)
                    if status == "none":
                        status, entry, reason = ignored_line_status(bare, True)
                        reason = (f"{reason} (the bare line's; the Tribute threshold not applied by it)"
                                  if status != "none" else "PoB parses neither the line nor its bare form (checked: "
                                  "probe POE2T16311)")
                add("timeless", f"Undying Hate tribute notable {row.get('name')}", "notable", line, status, entry,
                    reason + " (an Undying Hate Tribute notable)", SOURCE_WEIGHT["notable"] * 0.5,
                    new_source="historic override")
    # 8. (COV77's blind-spot hunt) Campaign quest rewards (PoB's Data/QuestRewards.lua "Stat" / "Options" strings, each
    # option's lines split on "\n\t"): a few templates no other source holds ("+2 Weapon Set Passive Skill Points",
    # "30% increased Charm Charges Gained", the Presence and Attribute choices). Weight 1.0 (the nearest: corruption's).
    quest_path = POB_SRC / "Data" / "QuestRewards.lua"
    if quest_path.exists():
        quest = quest_path.read_text(encoding="utf-8")
        strings = re.findall(r'\["Stat"\] = "([^"]*)"', quest)
        for block in re.findall(r'\["Options"\] = \{(.*?)\n\t\t\}', quest, re.S):
            strings += re.findall(r'"([^"]*)"', block)
        quest_lower = {k.lower(): v for k, v in cache.items()}  # (COV79)
        seen = set()
        for text in strings:
            for line in (x.strip() for x in text.replace("\\n\\t", "\n").replace("\\n", "\n").split("\n")):
                if not line or line in seen or not re.search(r"\d", line):
                    continue
                seen.add(line)
                if cache.get(template(line)):
                    status, entry, reason = "pob", None, "PoB parses it (ModCache)"
                elif quest_lower.get(template(line).lower().replace("% reduced ", "% increased ")):  # (COV79: see QUEST_CASE_WHY)
                    status, entry, reason = "pob", None, QUEST_CASE_WHY
                elif QUEST_POINTS.match(line):
                    status, entry, reason = "pob", None, QUEST_POINTS_WHY
                else:
                    status, entry, reason = ignored_line_status(line, True)
                add("quest", f"Quest reward: {line}", "quest reward", line, status, entry, reason + " (a quest reward)",
                    1.0, new_source="quest reward")
    # 9. (COV79; COV77's blind-spot list #4) innate monster mods PoB leaves untranslated (INNATE_RULINGS)
    for name, monster, mod_id, stat, value in innate_monster_rows():
        status, kind, entry, why = INNATE_RULINGS.get(stat, ("none", "unclassified", None, "not ruled yet" + _OPEN))
        add("innate", f"Innate {mod_id} on {monster.split('/')[-1]}", "beast mod", stat, "none" if status == "flavour"
            else status, entry, (f"{why.split(':')[0]}: " if status == "ledger" else "") +
            f"an innate monster mod PoB doesn't translate ({mod_id} [{stat} = {value:g}], {name}): {why}", NEW_SOURCE_WEIGHT["beast mod"], mechanic=kind, group=f"Innate:{monster}",
            new_source="innate monster mod")
    # 10. (COV79; COV77's blind-spot list #5) skills the game grants that PoB has no skill for (granted_skill_rows)
    from builder.data import tool_gems  # (COV79)
    tool_names = {g.get("name") for g in tool_gems()}
    for row in granted_skill_rows(tables):
        if row["dnt"]:
            status, entry, reason = "unreachable", None, ("the game marks it [DNT] (its ActiveSkills name / text, "
                                                          "the granting base's name or its skill gem's base name; "
                                                          "GEM64's rule: never live)")
        elif row["name"] in tool_names:
            status, entry, reason = "pob", None, "the bridge adds it to PoB (builder/data/tool_gems.json, COV35)"
        elif cache.get(template(row["line"])):
            status, entry, reason = "pob", None, "PoB parses the grant by the skill's name (ModCache) and scores its " + (
                "namesake gem: the variant's stat sets match it (checked: GRANT_VARIANTS_CHECKED)"
                if row["skill"] in GRANT_VARIANTS_CHECKED else "namesake gem; the variant's own stats UNVERIFIED")
        else:
            status, entry, reason = ignored_line_status(row["line"], True)
        add("granted", f"Granted {row['skill']} ({row['grantor']})", "granted skill", row["line"], status, entry,
            f"a {row['kind']}'s granted skill PoB has no Data/Skills entry for ({row['skill']}; reach "
            f"{row['reach']:.3g} of builds): " + reason, SOURCE_WEIGHT["granted skill"] * row["reach"], mechanic="damage",
            group=f"Granted:{row['skill']}", new_source="granted skill")
    for node, option, line, kind in class_switch_options():
        if cache.get(template(line)):
            status, entry, reason = "pob", None, "PoB parses it (ModCache)"
        else:
            status, entry, reason = ignored_line_status(line, True)
        add("passive", f"{node} ({option})", kind, line, status, entry, reason + " (a class-switch option)",
            SOURCE_WEIGHT[kind], new_source="class-switch option")


def record_order(record: dict) -> tuple[str, ...]:
    """A fixed order for the audit's records, independent of the order PoB's dump lists them in."""
    return tuple(str(record.get(k, "")) for k in ("category", "template", "line", "source", "status", "entry", "reason"))


# Skills our own models give damage, or an assumption gives a trigger rate (builder/search/models.py, assumptions.py)
MODELED_SKILLS = {"Iron Ward": "iron-ward-store", "Elemental Expression": "elemental-expression-trigger",
                  # (COVU3, 5 Dec 2026) the two Warcries' own stat sets carry display_statset_no_hit_damage
                  # (InfernalCryPlayer, FortifyingCryPlayer; game 26650308 GrantedEffectStatSets): their damage is the
                  # granted Combust (InfernalCryCorpseExplosionPlayer: MECHB46 / MECHB79's side_trigger_keep, at the
                  # preset's adds dying within reach) and Shield Wave (FortifyingCryShockwavePlayer: MECHB46's
                  # shield_wave_model, from the main Shield Attack's hits and the boss's Power)
                  "Infernal Cry": "model-mechb46-warcry-side-triggers",
                  "Fortifying Cry": "model-mechb46-fortifying-cry-shield-wave",
                  "Transmutation Explosion": "assumption:remnants",
                  # (COV66; MECHB80 row 49 and MECHC76) no hit of their own: their Buffs are rated by a model (Sigil of
                  # Power's spell-damage stages, conditions.sigil_stages, MECHC29 / 64; Rite of Restoration's per-stage
                  # regeneration and defences, models RITE_*, MECHC76 / 79)
                  "Sigil of Power": "model-gem53-sigil-of-power-mana-per-stage",
                  "Rite of Restoration": "model-mechc76-rite-of-restoration",
                  # (COV45, train 94: MECHB42's bae8fb78: engine/bridge.lua adds the Manifestation minion and its attack,
                  # models.verisium_model the number alive from the main Attack's hits and the Runic Ward paid)
                  "Verisium Manifestations": "model:verisium",
                  # (COV46, MECHB44 23:28) models.tempest_caller_model (MECHB37)
                  "Elemental Storm": "model-read-tempest-caller-elemental-storm",
                  # (COV46, train 97: MECHB44's bridge raven minion and models.mist_raven_model; The Auspex: its level-20
                  # roll since 09 Dec, granted_rolls.TOP_LEVEL; R35-7's 15 kept in KNOWN_LEVELS as a record)
                  "Mist Raven": "model-mechb44-mist-raven",
                  # (COV47) MECHB44's runic_tempering_model (train 98): the backlash, your Thorns hit per plated hit
                  "Runic Tempering": "model-mechb44-runic-tempering",
                  # (COV47) GEM26's Repulsion Wave (train 100): the detonation's Physical wave; the curse itself deals none
                  "Repulsion": "model-gem26-repulsion-wave",
                  # (COV48) The audit's sweep scores a skill's first stat set; these deal their damage in another set or
                  # skill of the same gem, which the search scores and a model on main rates (game 26650308
                  # GrantedEffects / GrantedEffectStatSets, per set: scratch/cov47/zero_sets2.py; PoB Gems.lua the same):
                  # FrostflameNovaPlayer, FrozenLocusPlayer, ElementalSunderingPlayer carry base_deal_no_damage and their
                  # FrostflameNovaColdHit / FrozenLocusExplode / ElementalSundering{Cold,Fire,Lightning} sets deal it.
                  # (COV53, after SEARCH35's fc0f9efa, train 121: the bridge now skips a base_deal_no_damage SET in Full
                  # DPS and the chooser never picks one; the sweep's reading is unchanged, as it reads any of
                  # DAMAGE_STATS and the rule only wraps Full DPS's skill count, so these reasons still hold.)
                  "Frostflame Nova": "model-gem8-frostflame-volatile-ice",
                  "Frozen Locus": "model-gem20-frozen-locus-crystal-breaks",
                  "Elemental Sundering": "model-gem17-elemental-sundering-ailments",
                  # PoB fires it once per Cooldown whatever you take, or never beside a main skill; valako_model rates it
                  "Valako's Charge": "model-read-valakos-charge-lightning-taken",
                  # PoB has no calc for its recorded-damage stat; inevitable_agony_model gives 25% of the main hit DPS
                  "Inevitable Agony": "model-gem13-inevitable-agony-read",
                  # totems: the summon (no damage of its own, though its set has no marker) and its attack a second
                  # granted effect of the gem (ShockwaveTotemQuakePlayer, DarkEffigyProjectilePlayer: Gems.lua
                  # additionalGrantedEffectId1), which PoB scores and totem_count_model scales by the totems up
                  "Shockwave Totem": "model:totem_count",
                  "Dark Effigy": "model-mechb43-dark-effigy-volley",
                  # bridge.lua installSpiritVessel: its companion uses copies of the socketed Bear / Werewolf / Wyvern
                  # skills (0 with none socketed, as the sweep has it); the search fills its group (gems.granted_meta_round)
                  "Spirit Vessel": "bridge:spirit-vessel",
                  # (COVP1) the sweep's plain character holds no monster for them (PoB scores 0, probe POE2T4728); the
                  # search gives each group a monster (Assumptions.choose_monsters, MECHB50 / MECHB51: the best of
                  # models.monster_candidates by PoB's minion DPS; tests/test_mechb51_engine.py asserts Full DPS rises)
                  "Summon Spectre": "model-mechb50-monster-choice",
                  "Tamed Companion": "model-mechb50-monster-choice",
                  # (COVP1) the sweep scores their first stat set (the corpse consumption, no damage); their damage is in
                  # their other sets (BitterDeadExplosionPlayer / ...ChillAuraPlayer / ...RuneAuraPlayer,
                  # VolatileDeadExplosionPlayer / ...IgniteAuraPlayer: game 26650308 GrantedEffects.AdditionalStatSets;
                  # PoB Data/Skills the same), which PoB scores in the search (probe POE2T12504: Bitter Dead 121.75 DoT
                  # DPS from its Rune set, Volatile Dead 5.30 average damage from its Core set, at the search's start),
                  # and models.corpse_model rates their uses at the build's corpse supply (0 on a lone boss with no corpse
                  # source: said in the result, "nothing to target")
                  "Bitter Dead": "model:corpse",
                  "Volatile Dead": "model:corpse"}
# Skills whose 0 in PoB is right: they deal no damage of their own (COV46, from MECHB44 23:28). (checked: game 26650308
# GrantedEffectStatSets: SacrificePlayer and EternalMarchPlayer carry base_deal_no_damage; SummonSkeletalClericsPlayer
# carries display_statset_no_hit_damage and its minion's skills are HealSkeletonClericMinion /
# ResurrectSkeletonClericMinion; PoB's other.lua / act_int.lua the same stats, Minions.lua Skeletal Cleric: Heal,
# Resurrect, DoLiterallyNothing.) What they do for other skills (a sacrificed or revived minion) is the models' business.
NO_OWN_DAMAGE_SKILLS = {
    "Eternal March": "its stat set carries base_deal_no_damage (game GrantedEffectStatSets EternalMarchPlayer; PoB other.lua)",
    "Sacrifice": "its stat set carries base_deal_no_damage (game GrantedEffectStatSets SacrificePlayer; PoB act_int.lua)",
    "Skeletal Cleric": ("its summon's stat set shows no hit damage (display_statset_no_hit_damage) and its minion only "
                        "heals and resurrects (HealSkeletonClericMinion, ResurrectSkeletonClericMinion; PoB Minions.lua)"),
}
# (COV47) Every stat set of these skills' player effect carries base_deal_no_damage or display_statset_no_hit_damage
# (checked per stat set, not merged: game 26650308 GrantedEffects -> GrantedEffectStatSets, scratch/cov47/zero_sets2.py;
# second source: the same stat in PoB's Data/Skills entry of each; the game's ActiveSkills descriptions agree: curses,
# buffs, a meta trigger, totems whose bolts are their own skills). Not here, though they carry it on one set: Elemental
# Sundering, Frostflame Nova, Frozen Locus (their other sets deal damage); Fortifying Cry and Infernal Cry (no hit damage
# of their own, but the Shield Waves / Combust they cause aren't all counted yet: left open so the row isn't hidden).
_NO_DAMAGE_SET = "every stat set of its player effect carries {} (game GrantedEffectStatSets {}; PoB Data/Skills the same)"
NO_OWN_DAMAGE_SKILLS.update({
    "Despair": "a curse: " + _NO_DAMAGE_SET.format("base_deal_no_damage", "DespairPlayer"),
    "Elemental Weakness": "a curse: " + _NO_DAMAGE_SET.format("base_deal_no_damage", "ElementalWeaknessPlayer"),
    "Enfeeble": "a curse: " + _NO_DAMAGE_SET.format("base_deal_no_damage", "EnfeeblePlayer"),
    "Temporal Chains": "a curse: " + _NO_DAMAGE_SET.format("base_deal_no_damage", "TemporalChainsPlayer"),
    "Vulnerability": "a curse: " + _NO_DAMAGE_SET.format("base_deal_no_damage", "VulnerabilityPlayer"),
    "Artillery Ballista": ("the totem: " + _NO_DAMAGE_SET.format("base_deal_no_damage", "ArtilleryBallistaPlayer")
                           + "; its bolts are their own skill, which PoB scores and models.totem_count_model scales"),
    "Siege Ballista": ("the totem: " + _NO_DAMAGE_SET.format("base_deal_no_damage", "SiegeBallistaPlayer")
                       + "; its bolts are their own skill, which PoB scores and models.totem_count_model scales"),
    "Cast on Minion Death": ("a meta trigger: " + _NO_DAMAGE_SET.format("base_deal_no_damage", "MetaCastOnMinionDeathPlayer")
                             + "; the spells it triggers are their own skills"),
    "Grim Feast": _NO_DAMAGE_SET.format("base_deal_no_damage", "GrimFeastPlayer"),
    "Tame Beast": _NO_DAMAGE_SET.format("base_deal_no_damage", "TameBeastPlayer"),
    "Bone Offering": _NO_DAMAGE_SET.format("display_statset_no_hit_damage", "BoneOfferingPlayer"),
    "Pain Offering": _NO_DAMAGE_SET.format("display_statset_no_hit_damage", "PainOfferingPlayer"),
    "Soul Offering": _NO_DAMAGE_SET.format("display_statset_no_hit_damage", "SoulOfferingPlayer"),
    "Navira, the Last Mirage": ("restorative spells on Command: "
                                + _NO_DAMAGE_SET.format("display_statset_no_hit_damage", "SummonWaterDjinnPlayer")),
})
# (COVP1) No damage stat in any stat set of the player effect, and the game's own words say what it does instead (checked:
# game 26650308 GrantedEffects -> GrantedEffectStatSets of StaffConsecratePlayer / WitherPlayer, implicit and constant
# stats; PoB Data/Skills act_str.lua StaffConsecratePlayer and act_int.lua WitherPlayer: their constant stats, stats and
# level rows hold no damage stat). What they do for the build is read elsewhere: Wither's Withered debuff by conditions'
# WITHER_ON_HIT_SKILLS (as the main skill) and SIDE_WITHER (MECH110, from another group); Consecrated Ground's life
# regeneration is a recovery source (MECH-C's).
NO_OWN_DAMAGE_SKILLS.update({
    "Consecrate": ("its stat set holds only consecrated_ground_effect_+%, its duration, radius and movement stats "
                   "(StaffConsecratePlayer); ActiveSkills: \"Create an area of Consecrated Ground around you\" "
                   "(life regeneration and less curse effect)"),
    "Wither": ("a hex: its stat set holds chaos_damage_taken_+% (6, the Withered debuff a stack) and movement / area "
               "stats (WitherPlayer), no damage of its own; its Withered is read by conditions (WITHER_ON_HIT_SKILLS, "
               "SIDE_WITHER)"),
})
KEYSTONE_INDEX_MODS = {  # (COVU3; the audit loop's note)
    "UniqueRandomKeystoneFromTable1": ("pob", "a keystone index, no effect of its own: PoB builds Flesh Crucible as one "
                                       "variant per keystone (Generated.lua 141-169), each read whole"),
    "UniqueMutatedVaalRandomKeystoneFromTable": ("model", "a keystone index, no effect of its own: the search offers "
                                                 "the Cultivated keystone as 33 outcomes (cultivated.KEYSTONE_TABLE), "
                                                 "each read whole, and PoB's alt variant holds the second keystone"),
}
DAMAGE_STATS = ("CombinedDPS", "TotalDPS", "TotalDotDPS", "FullDPS", "AverageDamage")


def zero_skills(data_dir: Path) -> list[dict]:
    """Audit item (e): active skills that calculate no damage alone on a plain level-90 character (bridge auditSkills, in
    coverage.json). Each attack is calculated with a plain weapon of the first kind it allows, and a minion skill by its
    minion's damage; buffs, auras, curses and meta gems deal none of their own and aren't listed. An attack with no weapon
    kind of its own (it uses whatever you hold) isn't checked."""
    path = data_dir / "coverage.json"
    if not path.exists():
        return []
    sweep = json.loads(path.read_text(encoding="utf-8")).get("skill_sweep") or []
    # (COV32) one row per active skill id (bridge auditSkills): a name two ids share (Lightning Bolt, Mace Strike, Spear
    # Stab, Unleash) is told apart by its id
    shared = Counter(skill["name"] for skill in sweep)
    found = []
    for skill in sweep:
        name = skill["name"] if shared[skill["name"]] < 2 or not skill.get("skillId")             else f"{skill['name']} ({skill['skillId']})"
        if skill.get("error"):
            found.append({"name": name, "skillId": skill.get("skillId"), "status": "none",
                          "reason": "PoB failed to calculate it: " + skill["error"][:120]})
            continue
        stats, types = skill.get("stats") or {}, set(skill.get("types") or [])
        if any((stats.get(k) or 0) > 0 for k in (*DAMAGE_STATS, "MinionDPS")):
            continue
        minion = bool(types & {"Minion", "CreatesMinion"})
        if ("Attack" in types and not stats.get("weapon") and not minion) \
                or (not minion and types & {"Aura", "Buff", "Persistent", "HasReservation", "Meta"}) \
                or not (minion or types & {"Damage", "DamageOverTime", "Projectile", "AreaSpell", "Nova", "SummonsTotem",
                                           "SummonsAttackTotem", "Attack"}):
            continue
        if why := NO_OWN_DAMAGE_SKILLS.get(skill["name"]):
            found.append({"name": name, "skillId": skill.get("skillId"), "status": "pob", "entry": None,
                          "reason": "0 in PoB is right: no damage of its own: " + why})
        elif entry := MODELED_SKILLS.get(skill["name"]):
            found.append({"name": name, "skillId": skill.get("skillId"), "status": "model", "entry": entry,
                          "reason": "0 in PoB alone; a custom model or assumption gives it damage"})
        else:
            found.append({"name": name, "skillId": skill.get("skillId"), "status": "none",
                          "reason": "a damaging skill that calculates 0 on its own in PoB (types: %s)" % ", ".join(sorted(types)[:8])})
    return found


def summarize(records: list[dict]) -> dict:
    summary: dict[str, dict] = {}
    for record in records:
        row = summary.setdefault(record["category"], {s: 0 for s in STATUSES})
        row[record["status"]] += 1
        if record["status"] == "ledger" and record["reason"].startswith("no effect"):
            row["ledger_no_effect"] = row.get("ledger_no_effect", 0) + 1
        if record["status"] == "none":
            by_kind = row.setdefault("none_by_source_kind", Counter())
            by_kind[record["source_kind"]] += 1
            by_mech = row.setdefault("none_by_mechanic", Counter())
            by_mech[record["mechanic"]] += 1
    for row in summary.values():
        for key in ("none_by_source_kind", "none_by_mechanic"):
            if key in row:
                row[key] = dict(row[key].most_common())
    return summary


def rank(records: list[dict], top: int | None = None) -> list[dict]:
    """What isn't counted, grouped by line template and ranked by impact."""
    groups: dict[tuple, dict] = {}
    for record in records:
        if record["status"] != "none":
            continue
        key = (record["category"].split("-")[0] if record["category"] != "gem-stat" else "gem-stat", record["template"])
        group = groups.setdefault(key, {"category": record["category"], "template": record["template"],
                                        "mechanic": record["mechanic"], "sources": {}, "reason": record["reason"],
                                        "example": record["line"]})
        group["sources"][record["group"]] = max(group["sources"].get(record["group"], 0), record["weight"])
        group.setdefault("source_kinds", Counter())[record["source_kind"]] += 1
        group.setdefault("names", [])
        if len(group["names"]) < 6 and record["source"] not in group["names"]:
            group["names"].append(record["source"])
    ranked = []
    for group in groups.values():
        weights = sorted(group["sources"].values(), reverse=True)
        # the strongest source counts in full, each further source a little less
        spread = sum(w / (1 + 0.5 * i) for i, w in enumerate(weights))
        score = MECHANIC_WEIGHT[group["mechanic"]] * spread
        ranked.append({"score": round(score, 2), "category": group["category"], "mechanic": group["mechanic"],
                       "template": group["template"], "sources": len(weights),
                       "source_kinds": dict(group["source_kinds"]), "examples": group["names"],
                       "reason": group["reason"], "example": group["example"]})
    ranked.sort(key=lambda g: -g["score"])
    return ranked[:top] if top else ranked


def print_summary(report: dict, top: int = 40) -> None:
    print(f"coverage audit of {report['data_dir']}" + ("" if report["bridge_part"] else
          " (no coverage.json: run with --refresh for affixes, gem stats and no-ops)"))
    print(f"{'category':14} {'pob':>7} {'ledger':>7} {'(no eff.)':>9} {'model':>7} {'none':>7} {'unreach.':>8}")
    totals = Counter()
    for category, row in report["summary"].items():
        print(f"{category:14} {row['pob']:7} {row['ledger']:7} {row.get('ledger_no_effect', 0):9} {row['model']:7} "
              f"{row['none']:7} {row['unreachable']:8}")
        totals.update({s: row[s] for s in STATUSES})
        totals["no_effect"] += row.get("ledger_no_effect", 0)
    print(f"{'total':14} {totals['pob']:7} {totals['ledger']:7} {totals['no_effect']:9} {totals['model']:7} "
          f"{totals['none']:7} {totals['unreachable']:8}")
    print("(ledger includes entries recording no effect on what's calculated; model includes the condition resolver)")
    for category, row in report["summary"].items():
        if row.get("none_by_source_kind"):
            print(f"  {category} not counted by source: {row['none_by_source_kind']}")
            print(f"  {category} not counted by mechanic: {row['none_by_mechanic']}")
    if report.get("switch_off"):
        print(f"\nmodelled, search switch off ({len(report['switch_off'])} templates, counted covered):")
        for row in report["switch_off"]:
            print(f"  {row['template'][:90]}  ({len(row['sources'])} sources: {', '.join(row['sources'][:3])})")
    print(f"\ntop {top} not counted, by impact:")
    for i, group in enumerate(report["ranking"][:top], 1):
        print(f"{i:3}. [{group['score']:6.1f}] {group['category']:12} {group['mechanic']:8} {group['template'][:90]}"
              f"  ({group['sources']} sources: {', '.join(group['examples'][:3])})")


AREAS = (
    ("A. Keystones and ascendancy passives PoB ignores",
     lambda g: g["category"] == "passive" and bool(set(g["source_kinds"]) & {"keystone", "ascendancy"})),
    ("B. Notables and small passives PoB ignores", lambda g: g["category"] == "passive"),
    ("C. Uniques PoB ignores (popular first, by poe.ninja listings)", lambda g: g["category"] == "unique"),
    ("D. Gem stats PoB never reads", lambda g: g["category"] == "gem-stat"),
    ("E. Affixes, runes and jewels PoB ignores", lambda g: g["category"] == "affix"),
    ("F. Lines whose condition never switches on (item f)", lambda g: g["category"] == "never-on"),
    ("G. Lines PoB parses but lost part of (item g; check each by hand)", lambda g: g["category"] == "misparse"),
    ("H. Parsed into nothing a calculation reads", lambda g: g["category"].endswith("-noop")),
    ("I. Damaging skills that calculate 0 alone (item e)", lambda g: g["category"] == "skill-zero"),
    ("J. Timeless jewel passives", lambda g: g["category"].startswith("timeless")),
    # (COV72: COVU4's new sources; minion / spectre skills, alternate quality and stat sets rank under D, options under B)
    ("K. Tamed-beast / Bound Undead modifiers nothing reads", lambda g: g["category"] == "beast"),
    ("L. Uniques the game lists that PoB lacks", lambda g: g["category"] == "unique-missing"),
)


def areas_markdown(report: dict, top: int = 25) -> str:
    """The ranked open list split by area (each can go to a different worker), flavour left out."""
    used, out = set(), ["# Coverage audit: what nothing counts, by area", "",
                        "Score = mechanic weight x sources, strongest first. "
                        "From `python -m builder.ledger.coverage --areas FILE`.", ""]
    for title, test in AREAS:
        rows = [(i, g) for i, g in enumerate(report["ranking"]) if i not in used and g["mechanic"] != "flavour" and test(g)]
        used.update(i for i, _ in rows)
        out.append(f"## {title} ({len(rows)} open)")
        out += [f"- [{g['score']:.1f}] {g['mechanic']}: `{g['template'][:110]}` ({g['sources']} sources: "
                f"{', '.join(g['examples'][:3])})" for _, g in rows[:top]]
        out.append("")
    return "\n".join(out)


def main(argv: list[str]) -> None:
    from builder.data import data_dir

    if "--refresh" in argv:
        from builder.data import dump_coverage

        dump_coverage()
    report = audit()
    out = data_dir() / "coverage-report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    print_summary(report, top=int(argv[argv.index("--top") + 1]) if "--top" in argv else 40)
    print(f"\nwrote {out}")
    if "--areas" in argv:
        areas = Path(argv[argv.index("--areas") + 1])
        areas.write_text(areas_markdown(report), encoding="utf-8")
        print(f"wrote {areas}")


if __name__ == "__main__":
    main(sys.argv[1:])


# The blind spots of one build (the result's "not modeled" list) --------------------------------

@lru_cache(maxsize=2)
def _build_index(data_dir: str) -> dict:
    """From the bridge part of the audit: the templates of lines PoB parses into names nothing
    reads, and each gem's stats PoB never reads (damage, defence, recovery or speed ones)."""
    path = Path(data_dir) / "coverage.json"
    if not path.exists():
        return {"noops": {}, "gems": {}, "mods": {}, "setters": None}
    raw = json.loads(path.read_text(encoding="utf-8"))
    reads = calc_reads()
    noops: dict[str, list[str]] = {}
    mods: dict[str, list[dict]] = {}  # template -> a parse of it, for the build's own condition checks
    for line in [*raw["passives"], *raw["uniques"], *raw["affixes"], *raw.get("unique_variants", []), *raw.get("legion", [])]:
        if line.get("supported", True) and (missing := unread(typed_names(line, reads), reads)):
            noops.setdefault(template(line["line"]), missing)
        if line.get("supported", True) and line.get("mods"):
            mods.setdefault(template(line["line"]), line["mods"])
    covered = stat_entries()
    gems: dict[str, list[tuple[str, str]]] = {}
    for skill in raw["skills"]:
        names = skill.get("gems") or []
        names = list(names.values()) if isinstance(names, dict) else names
        if not names and skill["id"].endswith(("Player", "PlayerTwo", "PlayerThree")):
            names = [skill["name"]]  # (COV56) an item-granted skill (Malice) is listed by its own name in a build
        elsewhere = read_in_sets(skill, reads)  # (GEM59)
        for set_ in skill.get("sets") or []:
            stats = set_.get("stats") or []
            for stat in list(stats.values()) if isinstance(stats, dict) else stats:
                name = stat["stat"]
                if stat_mechanic(name) in ("flavour", "unclassified") or stat_covered(covered, name, skill["name"]) or gem_stat_pattern_entry(name, skill["name"]):
                    continue
                boxed = bool(stat.get("names") and all(n in CONFIG_BOX_ONLY for n in stat["names"])) or \
                    name in gem_stat_box_conditions()  # (COV56; COV66: computed from PoB's files)
                if stat.get("mapped") and stat.get("names") and not unread(stat["names"], reads) and not boxed:
                    continue
                if not stat.get("mapped") and stat.get("source") == "quality" and elsewhere.get(name):
                    continue  # (GEM59: read through another set's map)
                reason = "PoB never reads this gem stat" if not stat.get("mapped") else \
                    "PoB counts this gem stat only behind a Configuration box nothing ticks" if boxed else \
                    "PoB maps this gem stat to nothing a calculation reads"
                for gem in names:
                    entry = gems.setdefault(gem, [])
                    if (name, reason) not in entry:
                        entry.append((name, reason))
    gems = {gem: sorted(stats) for gem, stats in sorted(gems.items())}  # (COV29: the dump's order varies; PERF23)
    return {"noops": noops, "gems": gems, "mods": mods, "setters": parse_audit.Setters(raw)}


def _off_in_build(mods: list[dict], setters, own: set[str], config_on: set[str]) -> list[str]:
    """For a line of a build: its needs this build doesn't meet, when every modifier of the line has one."""
    off_all, checked = [], 0
    for mod in mods:
        needs = [n for n in parse_audit.needs([mod]) if "{" not in n]
        if not needs:
            return []  # a part of the line counts unconditionally
        checked += 1
        off = []
        for need in needs:
            status, detail = setters.status(need)
            if status == "calc":
                continue  # PoB decides it from the build itself
            if any(alt in own for alt in setters.alternatives(need)):
                continue  # a line of this build sets it
            if any(o in config_on or setters.options[o]["default"] for o in setters.options_for(need)):
                continue  # a Configuration option that's on for this build
            off.append(f"{need.split(':')[-1]} is on (" + ("nothing in this build sets it" if status in ("line", "never")
                                                           else detail.replace("which the optimizer turns on",
                                                                               "off for this build")) + ")")
        if not off:
            return []
        off_all += [o for o in off if o not in off_all]
    return off_all if checked else []


def build_blind_spots(source_lines: list[dict], gem_names: list[str], data_dir: Path | None = None,
                      config_on: set[str] | None = None, stats: dict | None = None) -> list[dict]:
    """What a build has that nothing counts beyond the lines PoB's parser ignores (bridge
    `unsupportedInBuild`): lines PoB parses into modifiers no calculation reads; lines whose condition is off in this
    build (no line of it sets the condition, or only a Configuration option the optimizer has off: Guided Hand's
    "Ancestrally Boosted Attacks" without a source of Ancestral Boost); and stats of its gems PoB never reads. Each comes
    with the reason, for the result's "not modeled" list. config_on: the Configuration options on for this build (the
    condition resolver's)."""
    from builder.data import data_dir as default_dir

    index = _build_index(str(data_dir or default_dir()))
    found = []
    build_mods = [{"mods": index["mods"].get(template(line["text"])) or []} for line in source_lines]
    own = parse_audit.line_setters(build_mods)
    setters = index.get("setters")
    for line in source_lines:
        if not line["source"].startswith(("passive:", "item:")):
            continue
        where = line["source"].replace(":", ": ", 1)
        if missing := index["noops"].get(template(line["text"])):
            found.append({"source": where, "line": line["text"], "kind": "no-op",
                          "reason": "PoB parses this line, but no calculation reads " + ", ".join(missing)})
        elif (need := parse_audit.gated(index["mods"].get(template(line["text"])) or [], stats or {})) and stats is not None:
            found.append({"source": where, "line": line["text"], "kind": "condition off",
                          "reason": f"PoB counts this line only while {need}; this build has none"})
        elif setters is not None and (off := _off_in_build(index["mods"].get(template(line["text"])) or [], setters, own,
                                                             config_on or set())):
            found.append({"source": where, "line": line["text"], "kind": "condition off",
                          "reason": "PoB counts this line only while " + "; ".join(off)})
    for gem in dict.fromkeys(gem_names):
        for stat, reason in index["gems"].get(gem, []):
            found.append({"source": f"gem: {gem}", "line": stat, "kind": "gem stat", "reason": reason})
    return found
