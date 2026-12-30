"""(GGG1) GGG's 1.0 tree export -> PoB tree "1_0" (builder/pob/ggg_tree.py, builder/pob/tree10.py). Pure: no PoB.
The real-export checks run only where data/ggg-tree holds GGG's files (data/ is not committed)."""
from __future__ import annotations

import json
import math

import pytest

from builder import POB_DIR
from builder.pob import ggg_tree, tree10

TEMPLATE = POB_DIR / "src" / "TreeData" / "0_5" / "tree.json"


def test_escape_matches_pobs_escapeGGGString():
    assert ggg_tree.escape_ggg("Grants Skill: <underline>{Blood of the Arena}") == "Grants Skill: Blood of the Arena"
    assert ggg_tree.escape_ggg("[Strike|Strikes] deal [MeleeSplash|Splash Damage]") == "Strikes deal Splash Damage"
    assert ggg_tree.escape_ggg("20% more [Ignite] duration") == "20% more Ignite duration"


def test_link_orbit_follows_pobs_converter():
    a, b = {"x": 0.0, "y": 0.0}, {"x": 10.0, "y": 0.0}
    assert ggg_tree.link_orbit(a, b, None) == 0  # a straight link (1.0 lists only arcs in `connections`)
    assert ggg_tree.link_orbit(a, b, {"to": 1, "orbit": 0}) == ggg_tree.STRAIGHT_ORBIT
    up = {"to": 1, "orbit": 4, "orbitX": 5.0, "orbitY": -5.0}
    down = {"to": 1, "orbit": 4, "orbitX": 5.0, "orbitY": 5.0}
    assert {ggg_tree.link_orbit(a, b, up), ggg_tree.link_orbit(a, b, down)} == {5, -5}


def test_lua_literal():
    text = ggg_tree.lua({"a": [1, 2.5, "x\"y\n"], 7: True, "skip": None})
    assert '["a"]={' in text and '"x\\"y\\n"' in text and "[7]=true" in text and "skip" not in text


def _tiny_export():
    """A 1.0-shaped export: one class with one named ascendancy (start, a choice node with two variants, an unlocked
    notable) and one unnamed placeholder ascendancy (no ids), plus a main-tree node with an arc link."""
    nodes = {
        "root": {"group": 0, "orbit": 0, "orbitIndex": 0, "out": ["10"], "in": []},
        "10": {"id": "START", "name": "START", "classStartIndex": [0], "group": 1, "orbit": 0, "orbitIndex": 0,
               "x": 0.0, "y": 0.0, "out": ["11", "10"], "in": [], "connections": [{"to": "11", "orbit": 2, "orbitX": 0.0,
                                                                            "orbitY": 100.0}], "stats": []},
        "11": {"id": "n11", "name": "Life", "group": 1, "orbit": 1, "orbitIndex": 3, "x": 82.0, "y": 0.0,
               "out": ["12"], "in": ["10"], "stats": ["+10 to maximum [Life]"],
               "recipe": ["DilutedLiquidGreed", "LiquidDisgust", "ConcentratedLiquidFear"]},
        "12": {"id": "n12", "name": "Oracle's", "group": 1, "orbit": 1, "orbitIndex": 4, "x": 70.0, "y": 41.0,
               "out": [], "in": ["11"], "stats": ["+5 to maximum [Life]"], "unlockConstraint": {"nodes": [900]}},
        "20": {"id": "AscStart", "name": "Hero", "ascendancyId": "Cls1", "isAscendancyStart": True, "group": 2,
               "orbit": 0, "orbitIndex": 0, "x": 5000.0, "y": 0.0, "out": ["21"], "in": ["10"], "stats": []},
        "21": {"id": "AscChoice", "name": "Lessons", "ascendancyId": "Cls1", "isNotable": True,
               "isMultipleChoiceVariant": True, "group": 2, "orbit": 0, "orbitIndex": 0, "x": 5000.0, "y": 0.0,
               "out": [], "in": ["20"], "stats": ["Pick one"],
               "variantEffects": [{"effect": 900, "stats": []}, {"effect": 901, "stats": ["15% more [Damage]"]}]},
        "22": {"id": "AscLocked", "name": "Forged", "ascendancyId": "Cls1", "isNotable": True, "group": 2,
               "orbit": 0, "orbitIndex": 0, "x": 5000.0, "y": 0.0, "out": ["21"], "in": [],
               "unlockConstraint": {"nodes": [900]}, "stats": ["Locked line"]},
        "30": {"group": 3, "orbit": 0, "orbitIndex": 0, "ascendancyId": "Cls2", "out": [], "in": []},  # placeholder
    }
    return {
        "tree": "Default",
        "classes": [{"name": "Ranger", "base_str": 7, "base_dex": 15, "base_int": 7,
                     "ascendancies": [{"id": "Cls1", "name": "Hero"}, {"id": "Cls2", "name": None}]}],
        "groups": {"1": {"x": 0.0, "y": 0.0, "orbits": [0, 1], "nodes": ["10", "11"]},
                   "2": {"x": 5000.0, "y": 0.0, "orbits": [0], "nodes": ["20", "21", "22"]},
                   "3": {"x": 9000.0, "y": 0.0, "orbits": [0], "nodes": ["30"]}},
        "nodes": nodes,
        "skillOverrides": {
            "900": {"id": "Opt1", "name": "Redblade", "icon": "a.png", "stats": ["Grants Skill: <underline>{Forge}"]},
            "901": {"id": "Opt2", "name": "Mutewind", "icon": "b.png", "stats": ["Pick one", "15% more [Damage]"]},
            "26297": {"name": "Strength", "icon": "s.png", "stats": ["+5 to [Strength]"]},
            "14927": {"name": "Dexterity", "icon": "d.png", "stats": ["+5 to [Dexterity]"]},
            "57022": {"name": "Intelligence", "icon": "i.png", "stats": ["+5 to [Intelligence]"]},
        },
        "jewelSlots": [],
    }


def _tiny_template():
    art = {"HeroFrameLargeAllocated": 1, "HeroFrameSmallAllocated": 1, "TacticianFrameLargeAllocated": 1,
           "TacticianFrameSmallAllocated": 1, "LichFrameSmallAllocated": 1, "LichFrameLargeAllocated": 1,
           ggg_tree.ORACLE_FRAME % ("passive", "active"): 1, ggg_tree.ORACLE_FRAME % ("notable", "active"): 1,
           "ClassesRanger": 1}
    return {"classes": [], "groups": [], "nodes": {}, "assets": {}, "ddsCoords": {"x.dds": art},
            "constants": {"orbitRadii": [0, 82, 162], "orbitAnglesByOrbit": [[0, 6.28], [i * math.pi / 6 for i in range(13)],
                                                                             [0] * 25]},
            "nodeOverlay": {}, "connectionArt": {}}


def test_convert_makes_pobs_choice_shape_and_skips_placeholders():
    export = _tiny_export()
    tree, notes = ggg_tree.convert(export, _tiny_template(), export)
    nodes = tree["nodes"]
    assert 30 not in nodes  # the unnamed ascendancy's placeholder (no id)
    parent = nodes[21]
    assert parent["isMultipleChoice"] and {c["id"] for c in parent["connections"]} == {900, 901}
    # option 900 has no variant lines: its override's lines not already on the parent; 901: its variant lines
    assert nodes[900]["isMultipleChoiceOption"] and nodes[900]["stats"] == ["Grants Skill: Forge"]
    assert nodes[901]["stats"] == ["15% more Damage"] and nodes[901]["ascendancyName"] == "Hero"
    assert nodes[22]["unlockConstraint"]["nodes"] == [900]  # resolves to the option node made for 900
    assert nodes[10]["connections"] == [{"id": 11, "orbit": 3 * ggg_tree.arc_direction(
        export["nodes"]["10"], export["nodes"]["11"], export["nodes"]["10"]["connections"][0])}]
    assert nodes[11]["stats"] == ["+10 to maximum Life"]
    assert nodes[11]["recipe"] == ["Greed", "Disgust", "Fear"]  # (PoB's short names, as anoints.EMOTIONS keys them)
    assert [c["name"] for c in tree["classes"]] == ["Ranger"]
    assert [a["name"] for a in tree["classes"][0]["ascendancies"]] == ["Hero"]
    assert any("made 2 option nodes" in n for n in notes)
    # (PoB has no "Orbit0" art: links inside one group's centre are drawn straight; a self-link is dropped)
    assert {c["orbit"] for c in parent["connections"]} == {ggg_tree.STRAIGHT_ORBIT}
    assert nodes[20]["connections"] == [{"id": 21, "orbit": ggg_tree.STRAIGHT_ORBIT}]
    assert 10 not in {c["id"] for c in nodes[10]["connections"]}
    # a main-tree node an Oracle unlocks: the Oracle screen's frames PoB's 0_5 art has
    assert nodes[12]["nodeOverlay"]["alloc"] == ggg_tree.ORACLE_FRAME % ("passive", "active")
    # a new ascendancy without its own background art draws with its class's
    assert tree["classes"][0]["ascendancies"][0]["background"]["image"] == "ClassesRanger"


def test_convert_refuses_art_pob_lacks():
    """PoB indexes overlay and background art by name and a missing name stops the load (PassiveTree.lua 555) or
    every frame (PassiveTreeView.lua 644): the converter refuses such a tree instead."""
    template = _tiny_template()
    del template["ddsCoords"]["x.dds"][ggg_tree.ORACLE_FRAME % ("passive", "active")]
    with pytest.raises(KeyError):
        ggg_tree.convert(_tiny_export(), template, _tiny_export())
    template = _tiny_template()
    del template["ddsCoords"]["x.dds"]["ClassesRanger"]
    with pytest.raises(KeyError, match="ClassesRanger"):
        ggg_tree.convert(_tiny_export(), template, _tiny_export())


def test_ensure_off_and_missing_override(monkeypatch, tmp_path):
    monkeypatch.setenv(tree10.DIR_VARIABLE, "off")
    assert tree10.ensure() is None
    monkeypatch.setenv(tree10.DIR_VARIABLE, str(tmp_path))
    assert tree10.ensure() is None  # no tree.lua there
    (tmp_path / "tree.lua").write_text("return {}", encoding="utf-8")
    assert tree10.ensure() == tmp_path


def test_wanted_needs_the_1_0_rules_and_no_old_tree(monkeypatch):
    """(MISSING13, U255) Unset is the live tree; before TRAIN196 it was PoB's old one."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setenv("POE2_TREE", "0.5")
    assert not tree10.wanted()
    for value in (None, "1.0"):
        monkeypatch.delenv("POE2_TREE", raising=False)
        if value:
            monkeypatch.setenv("POE2_TREE", value)
        monkeypatch.setenv("POE2_RULES", "1.0")
        assert tree10.wanted()
        monkeypatch.setenv("POE2_RULES", "0.5")
        assert not tree10.wanted()


REAL_10 = tree10.GGG_TREE_DIR / tree10.SOURCE_10 / "data.json"
REAL_05 = tree10.GGG_TREE_DIR / tree10.SOURCE_05 / "data.json"


@pytest.mark.skipif(not (REAL_10.is_file() and REAL_05.is_file() and TEMPLATE.is_file()),
                    reason="GGG's exports are not in data/ggg-tree (data/ is not committed)")
def test_real_export_converts():
    g10 = json.loads(REAL_10.read_text(encoding="utf-8"))
    tree, notes = ggg_tree.convert(g10, json.loads(TEMPLATE.read_text(encoding="utf-8")),
                                   json.loads(REAL_05.read_text(encoding="utf-8")))
    ascs = {c["name"]: [a["name"] for a in c["ascendancies"]] for c in tree["classes"]}
    assert ascs["Duelist"] == ["Master at Arms", "Knight"] and ascs["Shadow"] == ["Assassin", "Infiltrator"]
    nodes = tree["nodes"]
    assert "Gain an additional Weapon Set" in nodes[50042]["stats"][0]  # Manifold Master
    lessons = nodes[635]  # Lessons in War: Redblade / Mutewind / Brinerot as options, which unlock their 4 notables
    assert lessons["isMultipleChoice"] and {19007, 19993, 20051} <= {c["id"] for c in lessons["connections"]}
    assert nodes[52449]["unlockConstraint"]["nodes"] == [19007] and nodes[19007]["isMultipleChoiceOption"]
    assert 14226 not in nodes  # Dance with Death: gone from the preview (GGG1 part 1)
    checks = ggg_tree.check_positions(tree, g10)
    worst = float(checks[0].rsplit("=", 1)[1])
    clear = float(checks[1].rsplit(":", 1)[1])
    assert worst < 0.2  # (SEEDS1, U314) every main-tree node at GGG's own x / y (six digits: a tenth beyond 10,000); it was 7
    assert tree["constants"]["orbitRadii"] == [0, 82, 164, 334, 488, 657, 839, 250, 1076, 1320]
    assert json.loads(TEMPLATE.read_text(encoding="utf-8"))["constants"]["orbitAnglesByOrbit"] == tree["constants"]["orbitAnglesByOrbit"]
    assert clear > 2000  # every ascendancy group stays outside any main-tree jewel socket's largest radius


@pytest.mark.skipif(not (REAL_10.is_file() and REAL_05.is_file() and TEMPLATE.is_file()),
                    reason="GGG's exports are not in data/ggg-tree (data/ is not committed)")
def test_anoint_recipes_on_1_0():
    """anoints.recipes("1_0") reads the 1_0 tree's recipes: GGG's 960, every one of the 0.5 tree's that is still there
    unchanged (checked 11 Dec: 856 of 856), every emotion one the price table knows."""
    from builder.search import anoints

    old, new = anoints.recipes("0_5"), anoints.recipes("1_0")
    assert len(new) == 960
    shared = [k for k in old if k in new]
    assert len(shared) == 856 and all(old[k] == new[k] for k in shared)
    assert {e for r in new.values() for e in r} <= set(anoints.EMOTIONS)
