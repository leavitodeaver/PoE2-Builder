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


# --- the live tree's paths -------------------------------------------------------------------------------------------------

_JOIN = """
local source, links, old, ids, class, socket = ...
bridge = { }
BRIDGE_TREE10 = { version = "1_0" }
local loaded = 0
local function made(text)
	local nodes = { }
	for id, kind, name, to in text:gmatch("(%d+)|([^|]*)|([^|]*)|([^\\n]*)") do
		local node = { id = tonumber(id), type = kind, dn = name, linkedId = { } }
		if kind == "Ascendancy" then node.type, node.ascendancyName = "Normal", "Titan" end
		if kind == "Locked" then node.type, node.unlockConstraint = "Normal", { nodes = { 1 } } end
		for other in to:gmatch("%d+") do node.linkedId[#node.linkedId + 1] = tonumber(other) end
		nodes[node.id] = node
	end
	return { nodes = nodes, classStartNodeNameMap = { Sorceress = 7000 } }
end
local main = { tree = { ["1_0"] = made(links) } }
function main:LoadTree(v) loaded = loaded + 1; return made(old) end
__mainObject__ = { main = main }
assert(loadstring(source, "=rejoin"))()
local out, said = bridge.rejoinPassives(ids, "0_5", class ~= "" and { [class] = tonumber(socket) } or nil)
return out, said and string.format("%d %d %d %s", said.cut, said.added, said.given, table.concat(said.lost, "/")) or "", tostring(loaded)
"""


def graph(*rows):
    """"1 ClassStart Start 2 3": number, kind, name, links (both ways)."""
    nodes, links = {}, {}
    for row in rows:
        i, kind, name, *to = row.split()
        nodes[int(i)] = (kind, name)
        for j in map(int, to):
            links.setdefault(int(i), []).append(j)
            links.setdefault(j, []).append(int(i))
    return "".join(f"{i}|{k}|{n}|{','.join(map(str, links.get(i, [])))}\n" for i, (k, n) in nodes.items())


def rejoin(live, old, ids, also=("", 0), start=7000):
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("bridge.PASSIVE_WORTH = {"):text.index("-- (GGG1) Which tree new builds get")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        out, said, loaded = lua.run(_JOIN.replace("7000", str(start)), "=test", source, live, old, ",".join(map(str, ids)), also[0], str(also[1]))
    finally:
        lua.close()
    return [int(i) for i in out.decode().split(",")], said.decode().strip(), loaded.decode()


OLD_TREE = graph("1 ClassStart Start 2", "2 Normal A 3", "3 Normal B 4", "4 Notable Big 5", "5 Normal C 6", "6 Notable Bigger", "50 Ascendancy X",
                 "30 Normal Path", "31 Normal Path", "9 Normal Air")


def test_a_part_the_live_tree_cuts_off_is_joined_and_the_least_makes_room():
    # 3 -> 4 is gone; from 2 to 4 it is 30 and 31 now, a longer way over 40 to 42, and a shorter one that is locked
    live = graph("1 ClassStart Start 2", "2 Normal A 3 30 40 45", "3 Normal B", "30 Normal Path 31", "31 Normal Path 4", "4 Notable Big 5",
                 "5 Normal C 6", "6 Notable Bigger", "40 Normal Far 41", "41 Normal Far 42", "42 Normal Far 4", "45 Locked Secret 4", "50 Ascendancy X")
    got, said, loaded = rejoin(live, OLD_TREE, [1, 2, 3, 4, 5, 6, 50])
    # five points (A, B, Big, C, Bigger) and seven wanted: B goes first (worth 1 for its point), then Bigger (5; with C it is 6 for one)
    assert got == [1, 2, 4, 5, 50, 30, 31] and said == "3 2 2 Bigger" and loaded == "1"


def test_a_jewels_second_start_counts_and_its_socket_stays():
    # Split Personality: the whole tree hangs on the Sorceress's start (70), its socket is the far end, and one point is missing
    old = graph("1 ClassStart Own", "70 ClassStart Other 2", "2 Normal A 3", "3 Notable Big 4", "4 Socket Socket", "5 Notable Side 3")
    live = graph("1 ClassStart Own", "70 ClassStart Other 2", "2 Normal A 30", "30 Normal Path 3", "3 Notable Big 4", "4 Socket Socket", "5 Notable Side 3")
    got, said, _ = rejoin(live, old, [1, 2, 3, 4, 5], ("Sorceress", 4), 70)
    assert got == [1, 2, 3, 4, 30] and said == "3 1 1 Side"
    # (without the jewel nothing reached the start on the old tree either: as saved)
    assert rejoin(live, old, [1, 2, 3, 4, 5])[0] == [1, 2, 3, 4, 5]


def test_the_code_tells_which_jewel_opens_which_start(monkeypatch):
    jewel = "<Item id=\"4\">\nRarity: UNIQUE\nSplit Personality\nRuby\nCan Allocate Passive Skills from the Sorceress&apos;s starting point\n</Item>"
    spec = SPEC.replace("></Spec>", '><Sockets><Socket itemId="0" nodeId="9"/><Socket itemId="4" nodeId="20"/></Sockets></Spec>')
    monkeypatch.setitem(globals(), "_RUN", _RUN.replace("local said = { }", "bridge.rejoinPassives = function(ids, v, also) return ids .. ',' .. "
                                                        "tostring(also.Sorceress) .. v, { } end\nlocal said = { }"))
    assert 'nodes="10,20,200_5"' in read(jewel + spec)[0] and 'nodes="10,20,nil0_5"' in read(spec)[0]


def test_nothing_cut_off_changes_nothing_and_loads_no_old_tree():
    assert rejoin(OLD_TREE, OLD_TREE, [1, 2, 3, 4, 50]) == ([1, 2, 3, 4, 50], "", "0")


def test_a_passive_that_is_gone_gives_its_point_to_the_path():
    live = graph("1 ClassStart Start 2", "2 Normal A 30", "30 Normal Path 4", "4 Notable Big 5", "5 Normal C 6", "6 Notable Bigger")
    got, said, _ = rejoin(live, OLD_TREE, [1, 2, 3, 4, 5, 6])  # (3 is no longer on the tree; its number stays in the code, as before)
    assert got == [1, 2, 3, 4, 5, 6, 30] and said == "3 1 0"


def test_a_passive_a_jewel_holds_in_the_air_stays_as_it_was_saved():
    live = graph("1 ClassStart Start 2", "2 Normal A 3", "3 Normal B", "30 Normal Path 4", "4 Notable Big", "9 Normal Air")
    assert rejoin(live, OLD_TREE, [1, 2, 3, 9])[:2] == ([1, 2, 3, 9], "1 0 0")


def test_the_public_builds_keep_their_notables():
    """On the real trees: no more points than before, every passive reaching the start, at least 70% of the notables."""
    from builder.pob import tree10

    folder, old_file = tree10.ensure(), POB_DIR / "src" / "TreeData" / "0_5" / "tree.json"
    if folder is None or not (folder / "tree.json").exists() or not old_file.exists():
        pytest.skip("no live tree")

    def kind(n):
        return ("ClassStart" if n.get("classesStart") else "Ascendancy" if n.get("ascendancyName") else "OnlyImage" if n.get("isOnlyImage")
                else "Locked" if n.get("unlockConstraint") else "Socket" if n.get("isJewelSocket") else "Keystone" if n.get("isKeystone")
                else "Notable" if n.get("isNotable") else "Normal")

    def read_tree(path):
        rows = {n["skill"]: n for n in json.loads(path.read_text(encoding="utf-8"))["nodes"].values() if "skill" in n}
        links = {i: [] for i in rows}
        for i, n in rows.items():
            for c in n.get("connections") or []:
                if c["id"] in rows and c["id"] != i:
                    links[i].append(c["id"])
                    links[c["id"]].append(i)
        kinds = {i: kind(n) for i, n in rows.items()}
        return kinds, links, "".join(f"{i}|{kinds[i]}|{rows[i]['name']}|{','.join(map(str, links[i]))}\n" for i in rows)
    kinds, links, live = read_tree(folder / "tree.json")
    old = read_tree(old_file)[2]
    for path in sorted((ROOT / "benchmarks" / "reference").glob("2b75?.txt")) + sorted((ROOT / "benchmarks" / "builds").glob("*.xml")):
        text = path.read_text(encoding="utf-8")
        xml = text if path.suffix == ".xml" else codes.decode(text.strip())
        before = [int(i) for i in re.search(r'<Spec[^>]*\snodes="([^"]*)"', xml).group(1).split(",") if i]
        socket = re.search(r'<Socket itemId="4" nodeId="(\d+)"', xml) if "Skills from the Sorceress" in xml else None
        got, said, _ = rejoin(live, old, before, ("Sorceress", socket[1]) if socket else ("", 0), 54447)
        here = [i for i in got if i in kinds]
        start = next(i for i in here if kinds[i] == "ClassStart")
        stack = [start, 54447] if socket else [start]
        seen = set(stack)
        while stack:
            for j in links[stack.pop()]:
                if j in here and j not in seen:
                    seen.add(j)
                    stack.append(j)
        cut = [i for i in here if i not in seen and kinds[i] != "Ascendancy"]
        big = [i for i in before if kinds.get(i) in ("Notable", "Keystone")]
        kept = [i for i in big if i in got]
        print("PROBE", path.stem, len(before), len(here), "notables", len(kept), "of", len(big), said)
        assert len(got) == len(set(got)) and len(before) - 6 <= len(here) <= len(before), (path.stem, len(here), len(before))
        assert len(cut) <= 1 and len(kept) >= 0.7 * len(big), path.stem


def test_the_result_says_what_was_joined():
    joined = {"cut": 90, "added": 22, "given": 22, "lost": ["Raw Mana"]}
    note = import10.old_code_notes({"oldCode": {"tree": "0_5", "passives": joined}})[1]
    assert "90 of its passives" in note and "among them Raw Mana" in note
    dropped = [{"id": 1, "name": "Raw Mana"}]
    assert import10.radius_notes(dropped) and not import10.radius_notes(dropped, {"oldCode": {"passives": joined}})


def test_the_result_says_what_was_read_anew():
    notes = import10.old_code_notes({"oldCode": {"tree": "0_5", "bases": [{"old": "Mail Coat", "new": "Belted Coat"}] * 2,
                                                 "gems": ["Cold Penetration"]}})
    assert len(notes) == 3 and "passive tree 0.5" in notes[0] and notes[1].endswith("Mail Coat is Belted Coat now")
    assert import10.old_code_notes({"level": 90}) == import10.old_code_notes(None) == []
