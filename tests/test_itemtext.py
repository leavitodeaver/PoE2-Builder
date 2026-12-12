"""Reading any pasted item (UI4; THE USER, 10 Dec: "I copied an item directly from PoB into it, hit 'Read', and it says
it can't use it because there's no rarity line ... it should be able to figure that out on its own"). Pure: PoB's item
data only, no PoB run. The samples are real: the game's copy format from PoB's own parse tests
(vendor/PathOfBuilding-PoE2/spec/System/TestItemParse_spec.lua, which hold pastes from the game), PoB's export from the
repo's reference builds (benchmarks/reference/2b75a.txt / 2b75c.txt), and PoB's unique list (data.uniques' raw)."""
from __future__ import annotations

import pytest

from builder.data import GameData
from builder.request.itemtext import infer_rarity, catalogue, parse
from builder.request.owned import read_item

# PoB's unique list, copied with Ctrl+C in its Uniques tab (ItemDBControl:OnSelCopy copies item.raw): no Rarity line
ANVIL_POB_UNIQUE_LIST = """The Anvil
Bloodstone Amulet
Variant: Pre 0.2.0
Variant: Pre 0.4.0
Variant: Current
Implicits: 1
{tags:life}+(30-40) to maximum Life
{tags:speed}10% reduced Movement Speed
{tags:speed}10% reduced Skill Speed
{tags:defences}(25-50)% increased Armour
{variant:1}20% increased Block chance
{variant:2,3}25% increased Block chance
{variant:1,2}+(3-5)% to maximum Block chance
{variant:3}+(5-10)% to maximum Block chance"""

# PoB's export of a rare (benchmarks/reference/2b75a.txt's helmet, as PoB's item list copies it)
AEGIS_CROWN_POB = """Rarity: RARE
Aegis Crown
Cryptic Crown
Armour: 875
Energy Shield: 244
Item Level: 82
Quality: 30
Sockets: S S S
Rune: Raven-Touched Shard
Rune: Idol of Eeshta
Rune: None
LevelReq: 75
Implicits: 4
{enchant}{rune}15% increased Cost Efficiency
{enchant}{rune}Bonded: Meta Skills have 15% increased Reservation Efficiency
{enchant}{rune}Raven-Touched
+30 to Spirit
+170 to Armour
+48 to maximum Energy Shield
79% increased Armour and Energy Shield
+149 to maximum Life
+43% of Armour also applies to Elemental Damage
+31% of Armour also applies to Chaos Damage
+27% to Chaos Resistance
Corrupted"""

# The game's Ctrl+C (PoB's parse test "Pasted separated base granted skills stay implicit")
BROOD_EDGE_GAME = """Item Class: Spears
Rarity: Rare
Brood Edge
Jagged Spear
--------
Physical Damage: 33-61
Elemental Damage: 39-62 (fire), 9-14 (cold)
Critical Hit Chance: 8.70% (augmented)
Attacks per Second: 1.74 (augmented)
--------
Requires: Level 59, 33 Str, 81 (unmet) Dex
--------
Item Level: 76
--------
Bleeding you inflict deals Damage 11% faster (implicit)
--------
Grants Skill: Spear Throw
--------
Adds 39 to 62 Fire Damage
Adds 9 to 14 Cold Damage
+2.7% to Critical Hit Chance
16% increased Attack Speed
+22 to Dexterity"""

# The game's Ctrl+Alt+C (PoB's parse test "infers helmet augments from an advanced copy of Darkness Enthroned")
DARKNESS_ENTHRONED_ADVANCED = """Item Class: Belts
Rarity: Unique
Darkness Enthroned
Fine Belt
--------
Requires: Level 62
--------
Sockets: S S
--------
Item Level: 83
--------
28% increased Armour, Evasion and Energy Shield (rune)
12% increased Skill Effect Duration (rune)
12% increased Cooldown Recovery Rate (rune)
--------
{ Implicit Modifier }
Flasks gain 0.17 charges per Second
{ Implicit Modifier — Charm }
Has 1(1-3) Charm Slot
--------
{ Unique Modifier }
This item gains bonuses from Socketed Items as though it was a Helmet — Unscalable Value
{ Unique Modifier }
61(50-100)% increased effect of Socketed Augment Items — Unscalable Value
--------
Kulemak sat triumphant, raising the crown.
Darkness coiled the world in eternal night.
Victory, a mere moment, came crashing down.
No conqueror, no conquered, only searing Light.
--------
Corrupted
--------
Note: ~b/o 40 exalted"""

# A rare / magic / normal item with its Rarity line taken out (what THE USER's paste lacked)
DOOM_CRUSHER_NO_RARITY = """Doom Crusher
Blacksmith Maul
Item Level: 80
Adds 20 to 40 Physical Damage
+25% to Fire Resistance"""


@pytest.fixture(scope="module")
def data():
    return GameData()


def kinds(item) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for mod in item.mods:
        out.setdefault(mod.kind, []).append(mod.text)
    return out


# THE USER's case: PoB's unique-list copy ------------------------------------------------------------------------------

def test_pobs_unique_list_copy_reads_as_a_unique_without_a_rarity_line(data):
    item = parse(ANVIL_POB_UNIQUE_LIST, data)
    assert item.error is None and not item.rarity_given
    assert (item.rarity, item.name, item.base, item.format) == ("UNIQUE", "The Anvil", "Bloodstone Amulet", "pob-unique-list")
    assert "'The Anvil' is a unique's name" in item.rarity_reason
    found = kinds(item)
    assert found["implicit"] == ["+(30-40) to maximum Life"]
    # the newest variant ("Current", the 3rd) is shown; the older variants' lines are left out
    assert item.variant == "Current"
    assert "25% increased Block chance" in found["explicit"] and "+(5-10)% to maximum Block chance" in found["explicit"]
    assert "20% increased Block chance" not in found["explicit"] and "+(3-5)% to maximum Block chance" not in found["explicit"]
    assert not any("{" in text for text in found["explicit"])  # PoB's tags are taken out
    # PoB reads its own unique-list format as a unique: the text it is given stays as pasted
    assert item.pob_text() == ANVIL_POB_UNIQUE_LIST


def test_every_unique_in_pobs_list_reads_without_its_rarity_line(data):
    problems = []
    for unique in data.uniques:
        lines = [line for line in unique["raw"].split("\n") if not line.startswith("Rarity:")]
        item = parse("\n".join(lines), data)
        if item.error or item.rarity != "UNIQUE" or item.name != unique["name"] or not item.base:
            problems.append((unique["name"], item.error, item.rarity, item.base))
    assert problems == []


def test_owned_read_takes_the_unique_list_copy(data):
    read = read_item(ANVIL_POB_UNIQUE_LIST, data)
    assert read.error is None and (read.rarity, read.name, read.base, read.slot) == ("UNIQUE", "The Anvil",
                                                                                     "Bloodstone Amulet", "Amulet")
    described = read.describe()
    assert described["card"]["name"] == "The Anvil" and described["pob_text"] == ANVIL_POB_UNIQUE_LIST


# Rarity worked out ----------------------------------------------------------------------------------------------------

def test_a_rare_without_its_rarity_line_reads_as_rare_and_pob_gets_the_line(data):
    item = parse(DOOM_CRUSHER_NO_RARITY, data)
    assert (item.error, item.rarity, item.name, item.base) == (None, "RARE", "Doom Crusher", "Blacksmith Maul")
    assert item.pob_text().split("\n")[:2] == ["Rarity: RARE", "Doom Crusher"]
    read = read_item(DOOM_CRUSHER_NO_RARITY, data)
    assert read.error is None and read.text.startswith("Rarity: RARE\n") and read.slot == "Weapon 1"


def test_magic_and_normal_items_without_a_rarity_line(data):
    magic = parse("Sapphire Ring of the Whale\nItem Level: 50\n+12% to Cold Resistance", data)
    assert (magic.rarity, magic.base, kinds(magic)["explicit"]) == ("MAGIC", "Sapphire Ring", ["+12% to Cold Resistance"])
    assert magic.pob_text().startswith("Rarity: MAGIC\n")
    normal = parse("Aegis Buckler", data)
    assert (normal.rarity, normal.base) == ("NORMAL", "Aegis Buckler")
    # with an Item Class line first, the Rarity line goes after it (the game's order, which PoB reads)
    classed = parse("Item Class: Shields\nAegis Buckler", data)
    assert classed.pob_text().split("\n")[:2] == ["Item Class: Shields", "Rarity: NORMAL"]


def test_infer_rarity_rules(data):
    cat = catalogue(data)
    assert infer_rarity("Goldrim", "Felt Cap", cat)[0] == "UNIQUE"
    assert infer_rarity("Goldrim", None, cat)[0] == "UNIQUE"
    assert infer_rarity("Woe Loop", "Amethyst Ring", cat)[0] == "RARE"
    assert infer_rarity("Amethyst Ring", None, cat)[0] == "NORMAL"
    assert infer_rarity("Superior Amethyst Ring", None, cat)[0] == "NORMAL"
    assert infer_rarity("Glowing Amethyst Ring of the Lynx", None, cat)[0] == "MAGIC"
    assert infer_rarity("Woe Loop", "Not A Thing", cat)[0] is None  # (not "... Ring": PoB has a base named "Ring")


def test_a_paste_that_cant_be_read_says_which_line_and_why(data):
    item = parse("Totally Unknown Thing\nNot A Base\n+10 to maximum Life", data)
    assert item.error.startswith("no Rarity line, and I couldn't work it out")
    assert "'Totally Unknown Thing' or 'Not A Base'" in item.error and "name and then its base type" in item.error
    assert "empty" in parse("   ", data).error
    assert "names no rarity" in parse("Rarity: Shiny\nGoldrim\nFelt Cap", data).error


# The game's copy and PoB's export -----------------------------------------------------------------------------------

def test_the_games_copy_reads_into_the_cards_sections(data):
    item = parse(BROOD_EDGE_GAME, data)
    assert (item.format, item.rarity, item.name, item.base, item.item_class, item.item_level) == (
        "game", "RARE", "Brood Edge", "Jagged Spear", "Spears", 76)
    assert item.requires == {"level": 59, "str": 33, "dex": 81}
    props = {p["name"]: p for p in item.properties}
    assert props["Physical Damage"]["value"] == "33-61" and props["Critical Hit Chance"] == {
        "name": "Critical Hit Chance", "value": "8.70%", "augmented": True}
    found = kinds(item)
    assert found["implicit"] == ["Bleeding you inflict deals Damage 11% faster"]
    assert found["granted"] == ["Grants Skill: Spear Throw"]
    assert found["explicit"][0] == "Adds 39 to 62 Fire Damage" and len(found["explicit"]) == 5
    assert item.pob_text() == BROOD_EDGE_GAME


def test_the_games_advanced_copy_keeps_rolls_affixes_flavour_and_flags(data):
    item = parse(DARKNESS_ENTHRONED_ADVANCED, data)
    assert (item.format, item.rarity, item.base, item.sockets, item.note) == (
        "game-advanced", "UNIQUE", "Fine Belt", 2, "~b/o 40 exalted")
    assert item.flags == ["corrupted"]
    found = kinds(item)
    assert len(found["rune"]) == 3
    assert found["implicit"] == ["Flasks gain 0.17 charges per Second", "Has 1 Charm Slot"]
    assert found["explicit"] == ["This item gains bonuses from Socketed Items as though it was a Helmet",
                                 "61% increased effect of Socketed Augment Items"]
    assert found["flavour"][0] == "Kulemak sat triumphant, raising the crown."
    charm = next(m for m in item.mods if m.text == "Has 1 Charm Slot")
    assert charm.ranges == ["1-3"] and charm.affix.startswith("Implicit Modifier")


def test_pobs_export_reads_runes_implicits_and_corruption(data):
    item = parse(AEGIS_CROWN_POB, data)
    assert (item.format, item.rarity, item.name, item.base, item.item_level, item.quality, item.sockets) == (
        "pob", "RARE", "Aegis Crown", "Cryptic Crown", 82, 30, 3)
    assert item.runes == ["Raven-Touched Shard", "Idol of Eeshta"] and item.requires["level"] == 75
    found = kinds(item)
    assert found["rune"][0] == "15% increased Cost Efficiency" and len(found["rune"]) == 3
    # "Implicits: 4" counts the three rune lines and "+30 to Spirit"
    assert found["implicit"] == ["+30 to Spirit"] and len(found["explicit"]) == 7
    assert item.flags == ["corrupted"]
    assert {p["name"]: p["value"] for p in item.properties if not p.get("base")} == {
        "Quality": "+30%", "Armour": "875", "Energy Shield": "244"}


def test_a_paste_without_properties_shows_the_bases_marked_base(data):
    item = parse(DOOM_CRUSHER_NO_RARITY, data)
    props = {p["name"]: p for p in item.properties}
    assert props["Attacks per Second"] == {"name": "Attacks per Second", "value": "1.10", "augmented": False, "base": True}
    assert item.requires == {"level": 48, "str": 86}


def test_every_item_in_the_reference_builds_reads(data):
    import html
    import re
    from pathlib import Path

    from builder.pob.codes import decode

    root = Path(__file__).resolve().parents[1] / "benchmarks" / "reference"
    problems, count = [], 0
    for name in ("2b75a.txt", "2b75c.txt", "2b75e.txt"):
        xml = decode((root / name).read_text().strip())
        for raw in re.findall(r"<Item id=\"\d+\"[^>]*>(.*?)</Item>", xml, re.S):
            text = re.sub(r"\s*<ModRange[^>]*/>", "", html.unescape(raw)).strip()
            item = parse(text, data)
            count += 1
            if item.error or not item.base or not item.rarity_given:
                problems.append((text.split("\n")[:3], item.error))
    assert count >= 50 and problems == []


# (UI7; AUDIT74 A67-99; the manager 10 Dec 15:57: tomorrow every new 1.0 unique is one the shipped PoB doesn't list) -----

NEW_UNIQUE_POB_UNIQUE_LIST = """Tomorrow's Promise
Bloodstone Amulet
Variant: Pre 1.0.0
Variant: Current
Implicits: 1
{tags:life}+(30-40) to maximum Life
{variant:1}10% increased Movement Speed
{variant:2}15% increased Movement Speed
+(10-20)% to Fire Resistance"""

UNKNOWN_PLAIN = """Tomorrow's Promise
Bloodstone Amulet
+(30-40) to maximum Life
+(10-20)% to Fire Resistance"""

UNKNOWN_WITH_AFFIXES = """Grim Charm
Bloodstone Amulet
Crafted: true
Prefix: IncreasedLife5
Suffix: FireResist3
+35 to maximum Life
+15% to Fire Resistance"""


def test_an_unknown_unique_in_pob_unique_list_shape_reads_as_unique(data):
    from builder.request.owned import read_item

    item = parse(NEW_UNIQUE_POB_UNIQUE_LIST, data)
    assert item.error is None and item.rarity == "UNIQUE" and item.format == "pob-unique-list"
    assert item.rarity_choices == [] and "a new 1.0 unique?" in item.rarity_reason and "'Variant:' line" in item.rarity_reason
    assert item.pob_text() == item.raw  # PoB reads its own unique-list shape as a unique (no Rarity line put in)
    read = read_item(NEW_UNIQUE_POB_UNIQUE_LIST, data)
    assert read.error is None and read.unique and read.slot == "Amulet"
    assert any("doesn't list a unique named 'Tomorrow's Promise'" in n for n in read.card["notes"])


def test_an_unknown_name_with_no_signs_offers_both_rarities_in_one_click(data):
    from builder.request.owned import read_item

    item = parse(UNKNOWN_PLAIN, data)
    assert item.rarity == "RARE" and item.rarity_choices == ["RARE", "UNIQUE"]
    assert "if it's a unique, read it as one" in item.rarity_reason
    assert item.card()["rarity_choices"] == ["RARE", "UNIQUE"]
    # the page's click: a Rarity line in front of the paste
    read = read_item("Rarity: Unique\n" + UNKNOWN_PLAIN, data)
    assert read.error is None and read.unique and read.card["rarity_choices"] == []


def test_affix_lines_keep_an_unknown_name_rare(data):
    item = parse(UNKNOWN_WITH_AFFIXES, data)
    assert item.rarity == "RARE" and item.rarity_choices == [] and "a rare's shape" in item.rarity_reason


def test_a_unique_only_base_reads_as_unique(data):
    from builder.request.itemtext import unique_only_bases

    bases = unique_only_bases(data)
    assert bases and all(b.startswith(("Runemastered", "Runeforged")) is False for b in bases)
    base = sorted(bases)[0]
    item = parse(f"Tomorrow's Promise\n{base}\n+10% to Fire Resistance", data)
    assert item.rarity == "UNIQUE" and "which only uniques have" in item.rarity_reason


def test_a_base_rares_can_have_is_no_unique_sign(data):
    # (UI7; AUDIT74 A67-108) Shrine Sceptre: a rare template in PoB (Data/Rares.lua 393-397) and droppable game rows
    # (FourSceptre6a/b/c); Timeless Jewel: the game's id isn't a unique's
    from types import SimpleNamespace

    from builder.request import itemtext

    bases = itemtext.unique_only_bases(data)
    assert "Shrine Sceptre" not in bases and "Timeless Jewel" not in bases and "Permafrost Staff" in bases
    item = parse("Tomorrow's Promise\nShrine Sceptre\n+10% to Fire Resistance", data)
    assert item.rarity == "RARE" and item.rarity_choices == ["RARE", "UNIQUE"]
    # without the game's files (a hosted copy): PoB's rare templates take it out
    bare = SimpleNamespace(dir=None, uniques=data.uniques, bases=data.bases)
    assert "Shrine Sceptre" not in itemtext.unique_only_bases(bare)
