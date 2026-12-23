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
        self.ascendancies, self.unrendered = {}, {}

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


def test_a_result_on_the_interim_tree_says_so(monkeypatch):
    monkeypatch.setattr(tree10, "active", lambda: True)
    assert "game's own files" not in tree10.preview_note()
    monkeypatch.setattr(tree10, "SOURCE_10", "1.0.1-client-28000000")
    note = tree10.preview_note()
    assert "GGG's 1.0 tree" in note and "1.0.1-client-28000000" in note and "until GGG publishes" in note
