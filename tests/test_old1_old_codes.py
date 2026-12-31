"""(OLD1, U278: E3's findings 1, 2, 3) A build saved before 1.0 is read as the live game has it: on the live passive tree, its
items on renamed bases under their new names, its Penetration supports as Elemental Penetration. The bridge's own function in
plain Lua, without Path of Building; test_old1_engine.py loads such a build into the real one."""
from __future__ import annotations

import json
import re

import pytest

from builder import ENGINE_DIR, POB_DIR, ROOT
from builder.pob import codes
from builder.renames10 import base_renames
from builder.search import import10

_RUN = """
local source, renames, bases, known, tree, switch, xml = ...
bridge = { }
bridge_env = function(name) return name == "POE2_OLD_CODES" and switch or nil end
rules10_on = function() return true end
BRIDGE_TREE10 = { version = "1_0", loaded = true }
latestTreeVersion = tree
data = { itemBases = { }, gemsByGameId = { } }
for name in bases:gmatch("[^\\n]+") do data.itemBases[name] = { } end
for name in known:gmatch("[^\\n]+") do data.gemsByGameId[name] = { } end
BRIDGE_BASE_RENAMES = { }
for old, new in renames:gmatch("([^\\n=]+)=([^\\n]+)") do BRIDGE_BASE_RENAMES[old] = new end
assert(loadstring(source, "=oldCode"))()
local said = { }
local out = bridge.oldCode(xml, said)
local told = { "tree=" .. tostring(said.tree) }
for _, row in ipairs(said.bases or { }) do told[#told + 1] = row.old .. ">" .. row.new end
for _, gem in ipairs(said.gems or { }) do told[#told + 1] = gem end
return out, table.concat(told, "\\n")
"""
PEN = "Metadata/Items/Gems/SupportGem{}Penetration"
SPEC = ('<Spec title="x" treeVersion="0_5" classId="6" ascendClassId="1" classInternalId="6" ascendancyInternalId="Warrior1" '
        'nodes="10,20"></Spec>')


def live_bases() -> list[str]:
    """Today's base names, as the rename table leaves them: every new name, and the old ones that are another base now."""
    names = base_renames()
    moved = [old for old in names if old in names.values()] + ["Falchion", "Messer", "Regalia Longsword", "Spike Trap", "Dark Blade"]
    return sorted({*names.values(), *moved, "Vaal Cuirass", "Coat"})


def read(xml, tree="1_0", switch="1", known=(PEN.format("Elemental"),), bases=None):
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("bridge.OLD_CODES = {"):text.index("-- (GGG1) Which tree new builds get")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        out, told = lua.run(_RUN, "=test", source, "\n".join(f"{o}={n}" for o, n in base_renames().items()),
                            "\n".join(bases or live_bases()), "\n".join(known), tree, switch, xml)
    finally:
        lua.close()
    told = told.decode("utf-8").split("\n")
    return out.decode("utf-8"), None if told[0] == "tree=nil" else told[0][5:], told[1:]


def item(rarity, *lines):
    return f'<Item id="1">\n\t\t\tRarity: {rarity}\n' + "".join(f"\t\t\t{line}\n" for line in lines) + "\t\t\tItem Level: 80\n\t\t</Item>"


def test_an_old_builds_passives_are_read_on_the_live_tree():
    xml, tree, rest = read(f"<Tree>{SPEC}</Tree>")
    assert tree == "0_5" and rest == []
    assert xml == f"<Tree>{SPEC}</Tree>".replace("0_5", "1_0")


@pytest.mark.parametrize("version, place, ascendancy, want", [
    ("0_1", 2, 1, ("9", "Mercenary2")),  # (Witchhunter was the Mercenary's first then: Tactician came with 0.2)
    ("0_2", 3, 1, ("9", "Mercenary1")), ("0_3", 4, 4, ("1", "Witch3b")), ("0_3", 1, 2, ("8", "Huntress3")),
    ("0_1", 0, 2, ("2", "Ranger3")), ("0_1", 5, 0, ("10", "")), ("0_4", 10, 1, ("10", "Monk2")), ("0_5", 10, 1, ("10", "Monk1"))])
def test_the_first_codes_have_no_ids_so_the_class_goes_by_its_place(version, place, ascendancy, want):
    xml, tree, _ = read(f'<Spec treeVersion="{version}" classId="{place}" ascendClassId="{ascendancy}" nodes="10"/>')
    assert tree == version and 'treeVersion="1_0"' in xml and xml.endswith("/>")
    assert (re.search(r'classInternalId="(\d+)"', xml)[1], re.search(r'ascendancyInternalId="(\w*)"', xml)[1]) == want


def test_every_class_and_ascendancy_of_the_old_trees_is_told_right():
    """Against Path of Building's own old trees."""
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    ids = {"Ranger": 2, "Huntress": 8, "Warrior": 6, "Mercenary": 9, "Witch": 1, "Sorceress": 7, "Monk": 10, "Druid": 11}
    asked = 0
    for version in ("0_1", "0_2", "0_3"):
        file = POB_DIR / "src" / "TreeData" / version / "tree.json"
        if not file.exists():
            pytest.skip("no old trees")
        for place, row in enumerate(json.loads(file.read_text(encoding="utf-8"))["classes"]):
            for at, ascendancy in enumerate(row["ascendancies"], start=1):
                xml, _, _ = read(f'<Spec treeVersion="{version}" classId="{place}" ascendClassId="{at}" nodes="1"/>')
                assert f'classInternalId="{ids[row["name"]]}"' in xml, (version, row["name"])
                assert f'ascendancyInternalId="{ascendancy.get("internalId") or ascendancy["id"]}"' in xml, (version, ascendancy)
                asked += 1
    assert asked > 35 and "OLD_CODES" in text


@pytest.mark.parametrize("before, after", [
    (item("RARE", "Grim Shell", "Mail Coat"), item("RARE", "Grim Shell", "Belted Coat")),
    (item("UNIQUE", "Some Name", "Plated Raiment"), item("UNIQUE", "Some Name", "Scholar's Raiment")),
    (item("MAGIC", "Seething Pious Sceptre of the Bear"), item("MAGIC", "Seething Chronal Sceptre of the Bear")),
    (item("NORMAL", "Runeforged Mail Coat"), item("NORMAL", "Runeforged Belted Coat")),
    # a name that is another base today: an old code means the old one
    (item("RARE", "Rage Song", "Greatbow"), item("RARE", "Rage Song", "Double Limb Bow")),
    (item("RARE", "Mail Coat", "Vaal Cuirass"), None),  # (a title is no base)
])
def test_an_item_on_a_renamed_base_keeps_its_place(before, after):
    xml, _, bases = read(before + SPEC)
    assert xml == (after or before) + SPEC.replace("0_5", "1_0") and len(bases) == (after is not None)


def test_a_name_that_changed_places_is_left_alone_in_a_code_of_today():
    bow = item("RARE", "Rage Song", "Greatbow")
    now = SPEC.replace("0_5", "1_0")
    assert read(bow + now) == (bow + now, None, [])  # (the live tree: byte for byte)
    # an old tree, but a base only 1.0 has: saved by this tool since 1.0, from an old code
    mixed = bow + item("RARE", "Grim Shell", "Belted Coat") + SPEC
    assert read(mixed)[2] == [] and "Greatbow" in read(mixed)[0]
    # and a base that no longer exists is renamed whatever the tree says
    assert read(item("RARE", "Grim Shell", "Mail Coat") + now)[2] == ["Mail Coat>Belted Coat"]


def test_a_penetration_support_is_elemental_penetration():
    gem = '<Gem gemId="%s" nameSpec="Cold Penetration" level="1"/><Gem gemId="%s"/>' % (PEN.format("Cold"), PEN.format("Fire") + "Two")
    gem = gem.replace("PenetrationTwo", "PenetrationTwo")
    xml, _, said = read(gem)
    assert said == ["Cold Penetration"] and PEN.format("Elemental") in xml and PEN.format("Fire") + "Two" in xml
    assert read(gem, known=(PEN.format("Elemental"), PEN.format("Cold")))[2] == []  # (a gem list that has it)


def test_the_switch_and_an_engine_on_the_old_tree():
    whole = item("RARE", "Grim Shell", "Mail Coat") + SPEC
    assert read(whole, switch="0") == (whole, None, [])
    xml, tree, bases = read(whole, tree="0_5")  # (POE2_TREE=0.5: the items' names go by the data, the tree stays)
    assert tree is None and bases == ["Mail Coat>Belted Coat"] and 'treeVersion="0_5"' in xml


def test_the_saved_public_builds_change_in_their_tree_and_bases_alone():
    folder = ROOT / "benchmarks"
    builds = {p.stem: p.read_text(encoding="utf-8") for p in sorted((folder / "builds").glob("*.xml"))}
    builds |= {p.stem: codes.decode(p.read_text(encoding="utf-8")) for p in sorted((folder / "reference").glob("2*.txt"))}
    assert len(builds) == 9
    for name, xml in builds.items():
        new, tree, _ = read(xml)
        assert tree == "0_5", name
        assert re.sub(r'treeVersion="[^"]*"', "", new).count("\n") == re.sub(r'treeVersion="[^"]*"', "", xml).count("\n")
        assert re.findall(r'\bnodes="([^"]*)"', new) == re.findall(r'\bnodes="([^"]*)"', xml)


def test_the_result_says_what_was_read_anew():
    notes = import10.old_code_notes({"oldCode": {"tree": "0_5", "bases": [{"old": "Mail Coat", "new": "Belted Coat"}] * 2,
                                                 "gems": ["Cold Penetration"]}})
    assert len(notes) == 3 and "passive tree 0.5" in notes[0] and notes[1].endswith("Mail Coat is Belted Coat now")
    assert import10.old_code_notes({"level": 90}) == import10.old_code_notes(None) == []
