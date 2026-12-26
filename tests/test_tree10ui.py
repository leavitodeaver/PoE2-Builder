"""(TREE10UI) GGG's 1.0 tree export -> our tree shape (builder/data/tree10.py), the POE2_TREE switch, the page payload, and
the look-only server's refusal to search. Pure: a small made-up export, no PoB."""

from __future__ import annotations

import json
import math

import pytest

from builder.data import tree10

GGG = {
    "tree": "Default",
    "classes": [
        {"name": "Marauder", "ascendancies": []},
        {"name": "Witch", "overridePairs": {"20": 900},
         "ascendancies": [{"id": "Witch3", "name": "Lich", "overridePairs": []},
                          {"id": "Witch3b", "name": "Abyssal Lich", "overridePairs": {"31": 901}}]},
        {"name": "Ranger", "ascendancies": [{"id": "Ranger2", "name": None}]},
    ],
    "groups": {"7": {"x": 0, "y": 0, "orbits": [2], "nodes": ["21", "22"]}},
    "nodes": {
        "root": {"group": 0, "orbit": 0, "orbitIndex": 0, "out": ["10"], "in": []},
        "10": {"id": "start", "skill": 10, "name": "WITCH", "icon": "", "stats": [], "classStartIndex": [1], "x": 0, "y": -100,
               "group": 1, "orbit": 0, "out": ["20"], "in": ["root"]},
        "20": {"id": "n20", "skill": 20, "name": "Spell Damage", "icon": "a.png", "stats": ["10% increased [Spell] Damage"],
               "x": 0, "y": -300, "group": 2, "orbit": 0, "out": ["21"], "in": ["10"]},
        "21": {"id": "n21", "skill": 21, "name": "Arc One", "icon": "b.png", "isNotable": True, "stats": ["[Hit|Hits] hurt"],
               "x": 100, "y": 0, "group": 7, "orbit": 2, "out": ["22"], "in": ["20"]},
        "22": {"id": "n22", "skill": 22, "name": "Arc Two", "icon": "b.png", "stats": [], "x": 0, "y": 100, "group": 7,
               "orbit": 2, "out": [], "in": ["21"]},
        "23": {"id": "k", "skill": 23, "name": "Big Key", "icon": "k.png", "isKeystone": True, "stats": ["Thing"], "x": 9, "y": 9,
               "group": 3, "orbit": 0, "out": [], "in": ["22"]},
        "24": {"id": "jewel_slot1", "skill": 24, "name": "[Jewel] Socket", "icon": "m.png", "isJewelSocket": True, "stats": [],
               "x": 5, "y": 5, "group": 3, "orbit": 0, "out": [], "in": ["23"]},
        "25": {"id": "mastery", "skill": 25, "name": "Bow Mastery", "icon": "bm.png", "isMastery": True, "stats": [], "x": 1,
               "y": 1, "group": 3, "orbit": 0, "out": [], "in": ["24"]},
        "26": {"id": "DeliriumAnoint_Paragon", "skill": 26, "name": "Paragon", "icon": "p.png", "isNotable": True,
               "isBlighted": True, "stats": ["+5% to Quality"], "x": 0, "y": 0, "group": 4, "orbit": 0, "out": [], "in": []},
        "30": {"id": "AscStart", "skill": 30, "name": "Lich", "icon": "", "isAscendancyStart": True, "ascendancyId": "Witch3",
               "stats": [], "x": 5000, "y": 5000, "group": 5, "orbit": 0, "out": ["31", "32"], "in": []},
        "31": {"id": "L1", "skill": 31, "name": "Rupture", "icon": "r.png", "isNotable": True, "ascendancyId": "Witch3",
               "stats": ["Grants Skill: <underline>{Covenant of Beidat}"], "x": 5000, "y": 4800, "group": 5, "orbit": 0,
               "out": [], "in": ["30"]},
        "32": {"id": "Gems", "skill": 32, "name": "Implanted Gems", "icon": "g.png", "isNotable": True, "ascendancyId": "Witch3",
               "isMultipleChoiceVariant": True, "stats": [], "x": 5200, "y": 5000, "group": 5, "orbit": 0, "out": [], "in": ["30"],
               "variantEffects": [{"effect": 801, "stats": ["+2 to Level of all Skills with a [Strength] requirement"]},
                                  {"effect": 802, "stats": ["+2 to Level of all Skills with a [Dexterity] requirement"]}]},
        "40": {"id": "R2", "skill": 40, "name": "", "icon": "", "isAscendancyStart": True, "ascendancyId": "Ranger2", "stats": [],
               "x": 9000, "y": 9000, "group": 6, "orbit": 0, "out": [], "in": []},
        "50": {"id": None, "skill": 50, "name": "", "icon": "", "ascendancyId": "Marauder1", "stats": [], "x": 0, "y": 0,
               "group": 8, "orbit": 0, "out": [], "in": []},
    },
    "skillOverrides": {"900": {"skill": 900, "name": "Witch Damage", "icon": "w.png", "stats": ["[Minion|Minions] hurt"]},
                       "901": {"skill": 901, "name": "Abyssal Rupture", "icon": "ar.png", "stats": ["more"]}},
    "jewelSlots": [24],
}


@pytest.fixture(scope="module")
def tree():
    return tree10.convert(json.loads(json.dumps(GGG)))


def by_name(tree, name):
    return next(n for n in tree["nodes"] if n["name"] == name)


def test_plain_strips_ggg_markup():
    assert tree10.plain("[Hit|Hits] deal [Fire] damage") == "Hits deal Fire damage"
    assert tree10.plain("Grants Skill: <underline>{Covenant of Beidat}") == "Grants Skill: Covenant of Beidat"


def test_types_links_and_classes(tree):
    kinds = {n["name"]: n["type"] for n in tree["nodes"]}
    assert kinds["WITCH"] == "ClassStart" and kinds["Arc One"] == "Notable" and kinds["Big Key"] == "Keystone"
    assert kinds["Jewel Socket"] == "Socket" and kinds["Bow Mastery"] == "OnlyImage" and kinds["Spell Damage"] == "Normal"
    # links on both ends, the root pseudo-node dropped
    assert by_name(tree, "Spell Damage")["linked"] == [10, 21] and by_name(tree, "WITCH")["linked"] == [20]
    witch = next(c for c in tree["classes"] if c["name"] == "Witch")
    assert witch["startNode"] == 10
    assert [(a["name"], a["startNode"]) for a in witch["ascendancies"]] == [("Lich", 30), ("Abyssal Lich", 30)]
    assert tree["treeVersion"] == "1_0" and tree["label"] == tree10.LABEL and tree10.SOURCE_COMMIT in tree["source"]


def test_placeholders(tree):
    # (UIBREAK2 T2) an ascendancy GGG hasn't named (Ranger2) isn't offered; one no class lists (Marauder1) neither; both
    # lose their nodes, counted, and the page says so
    assert next(c for c in tree["classes"] if c["name"] == "Ranger")["ascendancies"] == []
    assert {50, 40}.isdisjoint({n["id"] for n in tree["nodes"]})
    assert tree["notes"]["dropped_nodes_of_unlisted_ascendancies"] == {"Marauder1": 1, "Ranger2": 1}
    assert "Ranger2" in tree["pageNotes"][0]
    assert next(c for c in tree["classes"] if c["name"] == "Marauder")["ascendancies"] == []


def test_class_and_ascendancy_versions(tree):
    assert by_name(tree, "Spell Damage")["variants"]["Witch"] == {"id": 900, "name": "Witch Damage", "stats": ["Minions hurt"], "statsMarkup": ["[Minion|Minions] hurt"],
                                                                   "icon": "w.png"}
    assert by_name(tree, "Rupture")["variants"]["Abyssal Lich"]["name"] == "Abyssal Rupture"
    assert by_name(tree, "Rupture")["stats"] == ["Grants Skill: Covenant of Beidat"]
    # (THE USER 10 Dec: skill names didn't underline) the lines with GGG's markup kept beside the plain ones
    assert by_name(tree, "Rupture")["statsMarkup"] == ["Grants Skill: <underline>{Covenant of Beidat}"]
    assert by_name(tree, "Spell Damage")["variants"]["Witch"]["statsMarkup"] == ["[Minion|Minions] hurt"]
    assert "statsMarkup" not in by_name(tree, "Big Key")  # no markup: no second copy


def test_choice_options_become_pickable_nodes(tree):
    strength, dexterity = by_name(tree, "Implanted Gems: Strength"), by_name(tree, "Implanted Gems: Dexterity")
    for option in (strength, dexterity):
        assert option["type"] == "Notable" and option["ascendancy"] == "Lich" and option["linked"] == [32]
        assert 300 < math.dist((option["x"], option["y"]), (5200, 5000)) < 360
    assert {801, 802} <= set(by_name(tree, "Implanted Gems")["linked"])


def test_markup_lines_line_up_with_added_plain_lines():
    ggg = json.loads(json.dumps(GGG))
    ggg["nodes"]["21"]["isFree"] = True
    ggg["nodes"]["21"]["grantedSkill"] = {"typeLine": "Hurt"}
    ggg["nodes"]["21"]["stats"] = ["[Hit|Hits] hurt", "Grants Skill: <underline>{Hurt}"]
    node = by_name(tree10.convert(ggg), "Arc One")
    # the granted skill isn't listed twice; the plain lines this module adds stay plain in the markup copy
    assert node["stats"] == ["Hits hurt", "Grants Skill: Hurt", "Free: allocating it costs no passive point"]
    assert node["statsMarkup"] == ["[Hit|Hits] hurt", "Grants Skill: <underline>{Hurt}", "Free: allocating it costs no passive point"]


def test_every_markup_form_in_the_real_export_is_handled():
    """Every markup form GGG's 1.0 export uses ([Key|Shown], [Word], <tag>{X}) leaves nothing raw in the plain text."""
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "data" / f"tree-1_0-{tree10.SOURCE_COMMIT[:7]}" / "tree.json"
    if not source.exists():
        pytest.skip("the converted 1.0 tree isn't on this machine")
    converted = json.loads(source.read_text(encoding="utf-8"))
    import re

    for node in converted["nodes"]:
        for look in [node, *(node.get("variants") or {}).values()]:
            for line in look["stats"] + [look["name"]]:
                assert not re.search(r"<[A-Za-z]+>\{|\[[^\]]*\]", line), line


def test_off_tree_and_arcs(tree):
    assert by_name(tree, "Paragon")["offTree"] == "anoint-only"
    assert [21, 22, 0, 0] in tree["arcs"]  # same group, same orbit: round the group's centre


def test_payload_carries_label_notes_offtree_and_arcs(tree):
    from builder.web.treedata import tree_payload

    payload = tree_payload(tree)
    assert payload["label"] == tree10.LABEL and payload["notes"]
    rows = {row[4]: row for row in payload["nodes"]}
    assert rows["Paragon"][12] == {"offTree": "anoint-only"} and rows["Arc One"][12] == {"markup": ["[Hit|Hits] hurt"]}
    assert len(rows["Big Key"]) == 12
    assert rows["Spell Damage"][11][0] == ["Witch", "Witch Damage", ["Minions hurt"], rows["Spell Damage"][11][0][3], ["[Minion|Minions] hurt"]]
    assert [21, 22, 0, 0] in payload["edges"] and [10, 20] in payload["edges"]


def test_payload_of_a_pob_tree_is_unchanged():
    from builder.web.treedata import tree_payload

    pob = {"classes": [], "treeVersion": "0_5", "nodes": [
        {"id": 1, "x": 0, "y": 0, "type": "Notable", "name": "A", "stats": [], "linked": [2]},
        {"id": 2, "x": 1, "y": 1, "type": "Normal", "name": "B", "stats": [], "linked": [1]}]}
    payload = tree_payload(pob)
    assert "label" not in payload and "notes" not in payload and payload["edges"] == [[1, 2]]
    assert all(len(row) == 12 for row in payload["nodes"])


def test_tree_switch(monkeypatch, tmp_path):
    from builder.data import DATA_ROOT, tree_file_override

    monkeypatch.setenv("POE2_TREE", "0.5")
    monkeypatch.delenv("POE2_TREE_FILE", raising=False)
    assert tree_file_override() is None
    monkeypatch.delenv("POE2_TREE")
    own = tmp_path / "tree.json"
    monkeypatch.setenv("POE2_TREE_FILE", str(own))
    assert tree_file_override() == own
    monkeypatch.delenv("POE2_TREE_FILE")
    monkeypatch.setenv("POE2_TREE", "1.0")
    # (TRAIN193) the live build's own tree where the page has it (REL11: 1.0.1's interim one), else GGG's 1.0.0 one
    from builder.pob import tree10 as pob_tree10

    live = DATA_ROOT / f"tree-1_0-{pob_tree10.source_10()}" / "tree.json"
    ggg = DATA_ROOT / f"tree-1_0-{tree10.SOURCE_COMMIT[:7]}" / "tree.json"
    if live.exists() or ggg.exists():
        assert tree_file_override() == (live if live.exists() else ggg)
    else:
        with pytest.raises(FileNotFoundError):
            tree_file_override()


def test_the_page_draws_the_live_builds_tree_else_gggs(monkeypatch, tmp_path):
    """(TRAIN193) The same choice on folders of its own, so it holds whatever build is live."""
    from builder import data
    from builder.pob import tree10 as pob_tree10

    monkeypatch.delenv("POE2_TREE_FILE", raising=False)
    monkeypatch.setenv("POE2_TREE", "1.0")
    monkeypatch.setattr(data, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(pob_tree10, "source_10", lambda: "1.0.1-client-28000000")
    with pytest.raises(FileNotFoundError):
        data.tree_file_override()
    made = []
    for name in (tree10.SOURCE_COMMIT[:7], "1.0.1-client-28000000"):
        made.append(tmp_path / f"tree-1_0-{name}" / "tree.json")
        made[-1].parent.mkdir()
        made[-1].write_text("{}", encoding="utf-8")
        assert data.tree_file_override() == made[-1]


def test_a_preview_tree_server_refuses_to_search(monkeypatch, tmp_path):
    from fastapi import HTTPException

    from builder.web import app as web

    monkeypatch.delenv("POE2_TREE", raising=False)
    monkeypatch.delenv("POE2_TREE_FILE", raising=False)
    web.refuse_on_preview_tree()  # PoB's tree: no refusal
    monkeypatch.setenv("POE2_TREE_FILE", str(tmp_path / "tree.json"))
    with pytest.raises(HTTPException) as refused:
        web.refuse_on_preview_tree()
    # (GGG2) the refusal says why the search can't run on this tree (a POE2_TREE_FILE tree: PoB never loads it)
    assert refused.value.status_code == 409 and "POE2_TREE_FILE" in refused.value.detail
    with pytest.raises(HTTPException):
        web.start_run(web.RunBody(request={}))
