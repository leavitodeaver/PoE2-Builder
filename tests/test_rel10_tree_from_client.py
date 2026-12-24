"""(REL10, 1.0.1) tools/tree_from_client.py: GGG's tree export with a patch's changes carried over from the client's own
files. Made-up trees; the real-export case runs only where data/ holds both (data/ is not committed)."""
import copy
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import tree_from_client as T  # noqa: E402

from builder.pob import tree10  # noqa: E402


class Fake(T.Client):
    """A client build made of {node: (group xy, orbit, position, links, name, lines, flags)}."""

    def __init__(self, nodes: dict):
        self.graph = {g: {"x": n[0][0], "y": n[0][1], "radius": n[1], "position": n[2], "links": n[3]}
                      for g, n in nodes.items()}
        self.rows = {g: {"Id": f"id{g}", "Name": n[4], **n[6]} for g, n in nodes.items()}
        self.texts = {g: n[5] for g, n in nodes.items()}
        self.ascendancies, self.unrendered, self.tables = {}, {}, {}

    def table(self, name):
        return self.tables.get(name, [])

    def values(self, gid):
        return {}

    def lines(self, gid):
        return list(self.texts[gid])


OLD = {1: ((0.0, 0.0), 0, 0, {2: 0}, "Hub", ["10% increased Damage"], {"IsNotable": True}),
       2: ((0.0, 0.0), 2, 0, {3: 3}, "Left", ["5% increased Fire Damage"], {}),
       3: ((0.0, 0.0), 2, 6, {}, "Right", ["5% increased Cold Damage"], {}),
       4: ((900.0, 0.0), 0, 0, {}, "Socket", [], {"IsJewelSocket": True})}


def export(client: Fake) -> dict:
    """GGG's export of that build."""
    nodes = {"root": {"group": 0, "orbit": 0, "orbitIndex": 0, "out": [], "in": []}}
    places = sorted({(n["x"], n["y"]) for n in client.graph.values()})
    for g, n in client.graph.items():
        nodes[str(g)] = {**client.node(g), "group": places.index((n["x"], n["y"])) + 1, "in": [],
                         "out": [str(o) for o in n["links"]]}
        if arcs := [c for o in n["links"] if (c := client.connection(g, o))]:
            nodes[str(g)]["connections"] = arcs
    for g, n in client.graph.items():
        for o in n["links"]:
            nodes[str(o)]["in"].append(str(g))
    nodes["1"]["stats"] = ["10% increased [Damage|Damage]"]  # (GGG's own markup, kept where the patch changes nothing)
    groups = {str(i + 1): {"x": x, "y": y, "orbits": sorted({v["orbit"] for v in nodes.values() if v["group"] == i + 1}),
                           "nodes": [k for k, v in nodes.items() if v["group"] == i + 1]}
              for i, (x, y) in enumerate(places)}
    return {"nodes": nodes, "groups": groups, "jewelSlots": [4], "classes": [], "skillOverrides": {}}


def test_nothing_changed_gives_ggg_s_export_back():
    old = Fake(OLD)
    ggg = export(old)
    tree, log = T.patch(ggg, old, Fake(copy.deepcopy(OLD)))
    assert log == [] and tree == ggg


def test_a_patch_s_changes_are_carried_and_the_rest_stays_ggg_s():
    new = copy.deepcopy(OLD)
    new[2] = (*OLD[2][:5], ["7% increased Fire Damage"], {})  # a line
    new[3] = ((0.0, 0.0), 2, 12, {5: 0}, "Right", OLD[3][5], {})  # moved, and linked to a new node
    new[5] = ((0.0, 500.0), 0, 0, {}, "New", ["3% increased Speed"], {"IsNotable": True})
    del new[4]  # the socket goes
    old = Fake(OLD)
    ggg = export(old)
    tree, log = T.patch(ggg, old, Fake(new))
    nodes = tree["nodes"]
    assert nodes["1"]["stats"] == ["10% increased [Damage|Damage]"] and nodes["1"]["out"] == ["2"]
    assert nodes["2"]["stats"] == ["7% increased Fire Damage"]
    assert (nodes["3"]["orbitIndex"], nodes["3"]["x"], nodes["3"]["y"]) == (12, 0.0, 164.0)
    assert nodes["3"]["out"] == ["5"] and nodes["5"]["in"] == ["3"] and nodes["5"]["isNotable"]
    assert "4" not in nodes and tree["jewelSlots"] == []
    assert tree["groups"][str(nodes["5"]["group"])] == {"x": 0.0, "y": 500.0, "orbits": [0], "nodes": ["5"]}
    assert all(k in tree["groups"][str(n["group"])]["nodes"] for k, n in nodes.items() if k != "root")
    assert any(x.startswith("REMOVED 4") for x in log) and any(x.startswith("ADDED 5") for x in log)
    assert ggg == export(old)  # (the source is not written on)


def test_a_new_mastery_gets_the_picture_of_its_group_or_icon():
    """(PATCH101) PoB draws every mastery's picture and stops on one without ("table index is nil": 1.0.1's 21855, 61529)."""
    base = {**copy.deepcopy(OLD),
            6: ((0.0, 900.0), 0, 0, {}, "Trap Mastery", [], {"IsJustIcon": True, "MasteryGroup": 75, "Icon_DDSFile": "T.dds"}),
            7: ((0.0, 950.0), 0, 0, {}, "Fire Mastery", [], {"IsJustIcon": True, "MasteryGroup": 40, "Icon_DDSFile": "F.dds"}),
            8: ((0.0, 960.0), 0, 0, {}, "Fire Mastery", [], {"IsJustIcon": True, "MasteryGroup": 40, "Icon_DDSFile": "F.dds"})}
    new = {**copy.deepcopy(base),
           10: ((0.0, 700.0), 0, 0, {}, "Trap Mastery", [], {"IsJustIcon": True, "MasteryGroup": 75, "Icon_DDSFile": "F.dds"}),
           11: ((0.0, 710.0), 0, 0, {}, "Trap Mastery", [], {"IsJustIcon": True, "MasteryGroup": 99, "Icon_DDSFile": "T.dds"}),
           12: ((0.0, 720.0), 0, 0, {}, "Odd Mastery", [], {"IsJustIcon": True, "MasteryGroup": 98, "Icon_DDSFile": "O.dds"}),
           13: ((0.0, 730.0), 0, 0, {}, "Small", ["1% increased Speed"], {})}
    old = Fake(base)
    ggg = export(old)
    for key, picture in (("6", "TrapPattern.png"), ("7", "FirePattern.png"), ("8", "FirePattern.png")):
        ggg["nodes"][key]["activeEffectImage"] = picture
    tree, log = T.patch(ggg, old, Fake(new))
    got = {k: tree["nodes"][k].get("activeEffectImage") for k in ("10", "11", "12", "13")}
    assert got == {"10": "TrapPattern.png", "11": "TrapPattern.png", "12": "FirePattern.png", "13": None}
    assert [x for x in log if "stand-in" in x] == [
        "  CHECK BY HAND 12 Odd Mastery: no mastery of GGG's shares its group or icon; its picture is a stand-in"]


def _choices(line, name="Path", points=0):
    """The build with a row that is no node: 9, a choice of the Hub (node 1)."""
    c = Fake(copy.deepcopy(OLD))
    c.rows[9] = {"Id": "id9", "Name": name, "SkillPointsGranted": points}
    c.texts[9] = [line]
    return c


def test_a_changed_choice_or_class_version_is_carried_and_said():
    # (AUDIT111 A67-579) one of these rows changed on purpose: the list of changes stayed empty
    old = _choices("+1 to Level")
    ggg = export(old)
    ggg["skillOverrides"] = {"9": {"id": "id9", "skill": 9, "name": "Path", "stats": ["+1 to [Level|Level]"]}}
    ggg["nodes"]["1"]["variantEffects"] = [{"effect": 9, "stats": ["+1 to [Level|Level]"]}]
    assert T.patch(ggg, old, _choices("+1 to Level")) == (ggg, [])
    tree, log = T.patch(ggg, old, _choices("+2 to Level", "Road", 4))
    row = tree["skillOverrides"]["9"]
    assert (row["stats"], row["name"], row["grantedPassivePoints"]) == (["+2 to Level"], "Road", 4)
    assert tree["nodes"]["1"]["variantEffects"] == [{"effect": 9, "stats": ["+2 to Level"]}]
    assert len(log) == 3 and all("choice / class version 9" in x for x in log)
    ggg["nodes"]["1"]["variantEffects"][0]["stats"] = ["Level up"]  # (its own words for the choice: said, left alone)
    tree, log = T.patch(ggg, old, _choices("+2 to Level"))
    assert tree["nodes"]["1"]["variantEffects"][0]["stats"] == ["Level up"] and any("CHECK BY HAND 9" in x for x in log)


def test_a_changed_class_version_table_is_said():
    old, new = Fake(OLD), Fake(OLD)
    old.tables = {"ClassPassiveSkillOverrides": [{"_index": 0, "From": 1, "To": 9}]}
    new.tables = {"ClassPassiveSkillOverrides": [{"_index": 0, "From": 2, "To": 9}, {"_index": 1, "From": 1, "To": 9}]}
    _, log = T.patch(export(old), old, new)
    assert log == ['  CHECK BY HAND + ClassPassiveSkillOverrides {"From": 2, "To": 9}']


def test_a_link_the_game_dropped_before_the_old_build_goes_too():
    dropped = copy.deepcopy(OLD)
    dropped[2] = (*OLD[2][:3], {}, *OLD[2][4:])  # both builds lack 2 -> 3; GGG's export still shows it
    tree, log = T.patch(export(Fake(OLD)), Fake(dropped), Fake(copy.deepcopy(dropped)))
    assert tree["nodes"]["2"]["out"] == [] and tree["nodes"]["3"]["in"] == [] and "connections" not in tree["nodes"]["2"]
    assert len(log) == 1 and log[0].startswith("LINK - 2 Left -> 3 Right") and "since GGG's export" in log[0]


def test_an_arc_s_centre_is_one_arc_radius_from_both_ends():
    c = Fake(OLD)
    arc = c.connection(2, 3)
    assert (arc["to"], arc["orbit"]) == ("3", 2)  # curve 3 = the arc of orbit 3, written less one
    for g in (2, 3):
        assert math.dist(c.xy(g), (arc["orbitX"], arc["orbitY"])) == pytest.approx(T.RADII[3], abs=0.1)
    assert c.connection(1, 2) is None


GAME = ROOT / "data" / "game-27491293"
EXPORT = tree10.GGG_TREE_DIR / "1.0.0-preview-73854d1" / "data.json"


@pytest.mark.skipif(not (EXPORT.is_file() and (GAME / "tables" / "PassiveSkills.json").is_file()),
                    reason="no game export / GGG tree in data/")
def test_the_client_s_files_give_ggg_s_1_0_0_export():
    count, _ = T.compare(T.Client(GAME), json.loads(EXPORT.read_text(encoding="utf-8")))
    assert count["nodes"] > 5000 and count["links"] > 6000
    for field in ("missing", "name", "id", "icon", "orbit", "orbitIndex", "xy", "arc", *T.FLAGS, *T.GRANTS):
        assert not count[field], field
    assert count["link"] <= 1 and count["stats"] <= 90  # (65 "Grants Skill" / points lines, 20-odd reworded since)
    assert count["choices / class versions"] > 250 and count["choice / class version"] <= 33  # (the same two reasons)


@pytest.mark.skipif(not (EXPORT.is_file() and (GAME / "tables" / "PassiveSkills.json").is_file()),
                    reason="no game export / GGG tree in data/")
def test_the_real_export_loses_the_one_link_the_live_game_no_longer_has():
    ggg = json.loads(EXPORT.read_text(encoding="utf-8"))
    client = T.Client(GAME)
    tree, log = T.patch(ggg, client, client)
    assert [x[:24] for x in log] == ["LINK - 37084 Two Handed "] and "58815" in log[0]
    assert "58815" not in tree["nodes"]["37084"]["out"] and "37084" not in tree["nodes"]["58815"]["in"]
    changed = {k for k in ggg["nodes"] if tree["nodes"][k] != ggg["nodes"][k]}
    assert changed == {"37084", "58815"} and tree["skillOverrides"] == ggg["skillOverrides"]


def test_a_result_on_the_interim_tree_says_so(monkeypatch):
    monkeypatch.setattr(tree10, "active", lambda: True)
    monkeypatch.setattr(tree10, "source_10", lambda: tree10.SOURCE_10)
    assert "game's own files" not in tree10.preview_note()
    monkeypatch.setattr(tree10, "source_10", lambda: "1.0.1-client-28000000")
    note = tree10.preview_note()
    assert "GGG's 1.0 tree" in note and "1.0.1-client-28000000" in note and "until GGG publishes" in note


def _interims():
    return sorted((ROOT / "data" / "ggg-tree").glob("1.0.*-client-*/data.json"))


@pytest.mark.skipif(not (EXPORT.is_file() and _interims()), reason="no interim tree in data/ggg-tree")
def test_every_node_of_the_interim_tree_has_what_ggg_s_nodes_of_its_kind_have():
    """(PATCH101) What all of GGG's masteries, notables, sockets ... carry, the added ones carry too."""
    def kind(n):
        return next((f for f in T.FLAGS if n.get(f)), "small")
    theirs = {k: n for k, n in json.loads(EXPORT.read_text(encoding="utf-8"))["nodes"].items() if n.get("name")}
    must = {}
    for n in theirs.values():
        must[kind(n)] = must.get(kind(n), set(n)) & set(n)
    for path in _interims():
        for k, n in json.loads(path.read_text(encoding="utf-8"))["nodes"].items():
            if k not in theirs and n.get("name"):
                assert must[kind(n)] <= set(n), (path.parent.name, k, n["name"], must[kind(n)] - set(n))
