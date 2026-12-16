"""(QUEST1; THE USER 14 Dec: "your acolyte tree is wrong ... I don't have archon of chayula as an option"; card: "Offer
them, labelled") Quest-locked ascendancy passives: offered, and labelled wherever a result shows them. Pure: no PoB."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.data import quest_nodes

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "data" / "game-27404403" / "tables"
SNAPSHOT = ROOT / "data" / "snapshot-27404403" / "tables"
GGG = ROOT / "data" / "ggg-tree" / "1.0.0-preview-73854d1" / "data.json"


def test_lookup_by_id_and_by_ascendancy_and_name():
    archon = quest_nodes.lock_for(34567)
    assert archon is not None and archon.name == "Archon of Chayula" and archon.flag == "ChayulaAlternateSkin"
    assert quest_nodes.lock_for(None, "Archon of Chayula", "Acolyte of Chayula") is archon
    assert quest_nodes.lock_for("38813").name == "Devotion to the King"
    # a small node's name alone isn't enough: "Chaos Damage" is on many trees
    assert quest_nodes.lock_for(None, "Chaos Damage", None) is None
    assert quest_nodes.lock_for(None, "Chaos Damage", "Acolyte of Chayula").node_id == 60251
    assert quest_nodes.lock_for(12345, "Heart of the Warrior", "Titan") is None


def test_the_label_names_the_quest_plainly():
    text = quest_nodes.label(quest_nodes.lock_for(34567))
    assert text.startswith("Archon of Chayula: needs the quest ") and text.endswith(" first")
    assert "The Dreamer" in text
    ritual = quest_nodes.label(quest_nodes.lock_for(38813))
    assert ritual.startswith("Devotion to the King: needs the quest ") and "Mysterious Rites" in ritual


def test_note_and_guide_rows_list_each_locked_passive_once():
    passives = [{"id": 60251, "name": "Chaos Damage", "ascendancy": "Acolyte of Chayula"},
                {"id": 34567, "name": "Archon of Chayula", "ascendancy": "Acolyte of Chayula"},
                {"id": 34567, "name": "Archon of Chayula", "ascendancy": "Acolyte of Chayula"},
                {"id": 1, "name": "Chaos Damage", "ascendancy": None}]
    note = quest_nodes.note(passives)
    assert note.startswith("Quest-locked passives") and note.count("Archon of Chayula: needs the quest") == 1
    assert note.count("Chaos Damage: needs the quest") == 1
    assert quest_nodes.note([{"id": 1, "name": "Strength"}]) is None
    rows = quest_nodes.guide_rows(passives, 1000.0)
    assert [r["var"] for r in rows] == ["quest:60251", "quest:34567"]
    for row in rows:  # the play guide's row shape (builder/search/play_guide.py)
        assert row["kind"] == "build" and row["counted"] is True and row["change"] == 0.0
        assert row["dps_with"] == row["dps_without"] == 1000.0
        assert "needs the quest" in row["label"] and "ChayulaAlternateSkin" in row["confidence"]


def test_the_result_view_lists_a_locked_node_with_its_label():
    from builder.search.ascendancy_nodes import names

    facts = {"passives": [{"id": 0, "name": "Acolyte of Chayula", "type": "AscendClassStart", "ascendancy": "Acolyte of Chayula"},
                          {"id": 60251, "name": "Chaos Damage", "type": "Normal", "ascendancy": "Acolyte of Chayula"},
                          {"id": 34567, "name": "Archon of Chayula", "type": "Notable", "ascendancy": "Acolyte of Chayula"},
                          {"id": 99, "name": "Grasp of the Void", "type": "Notable", "ascendancy": "Acolyte of Chayula"}]}
    got = names(SimpleNamespace(virtual_ascendancy=None), facts)
    assert [n["name"] for n in got] == ["Chaos Damage", "Archon of Chayula", "Grasp of the Void"]
    assert got[1]["quest"] == quest_nodes.label(quest_nodes.lock_for(34567))
    assert "quest" not in got[2]
    # the saved result's list (names + ascendancy) gives the run's note the same labels
    assert quest_nodes.note(got) == quest_nodes.note(facts["passives"])


def test_the_page_renders_the_quest_label():
    js = (ROOT / "builder" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "n.quest ||" in js and "asc-quest" in js  # (the full render: tests/test_ui1.py questLine)


@pytest.mark.skipif(not (LIVE / "PassiveSkills.json").exists(), reason="no live game export (data/game-27404403)")
def test_the_table_matches_every_quest_flag_on_a_tree_node_in_the_live_data():
    """Every PassiveSkills row with a QuestFlag that is a character-tree node (an ascendancy's, or a node GGG's tree
    export holds) is in QUEST_LOCKED with the same flag; the rest are the campaign's quest-reward passives (the
    QuestFlagRewardPassive* rows, outside GGG's export). A hotfix that adds or moves a lock fails here."""
    passives = json.loads((LIVE / "PassiveSkills.json").read_text(encoding="utf-8"))
    flags = json.loads((SNAPSHOT / "QuestFlags.json").read_text(encoding="utf-8")) if SNAPSHOT.exists() else None
    ggg = set(json.loads(GGG.read_text(encoding="utf-8"))["nodes"]) if GGG.exists() else set()
    locked = [r for r in passives if r.get("QuestFlag") is not None]
    tree = [r for r in locked if r.get("Ascendancy") is not None or str(r["PassiveSkillGraphId"]) in ggg]
    assert {r["PassiveSkillGraphId"] for r in tree} == set(quest_nodes.QUEST_LOCKED)
    for r in tree:
        lock = quest_nodes.QUEST_LOCKED[r["PassiveSkillGraphId"]]
        assert lock.name == r["Name"], (lock, r["Name"])
        if flags is not None:
            assert flags[r["QuestFlag"]]["Id"] == lock.flag
        if ggg:
            assert (str(lock.node_id) in ggg) == lock.in_tree, lock
    for r in locked:
        if r not in tree:
            assert r["Id"].startswith("QuestFlagRewardPassive"), r["Id"]
