"""(GGG3) Choose-one passives in a request: UIBREAK3 G1 / G2 / G3 (the request check refuses what the game can't give)
and BUILDTEST7 F1 (Infiltrator's four options all named "Target: Cadigan's Forge" get a name each). Pure: no engine."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from builder import data as game_data
from builder.request import constraints


def _tree():
    """Knight's Bannerlord (4) with options 5 / 6; Lead the Crusade (8) with option 9; Infiltrator's Target (10) with
    three options all named like it, two granting a skill and one with no lines."""
    nodes = [
        {"id": 4, "type": "Notable", "name": "Bannerlord", "isMultipleChoice": True, "linked": [3, 5, 6], "stats": []},
        {"id": 5, "type": "Normal", "name": "Bannerlord of the Karui", "isMultipleChoiceOption": True, "linked": [4]},
        {"id": 6, "type": "Normal", "name": "Bannerlord of the Vaal", "isMultipleChoiceOption": True, "linked": [4]},
        {"id": 3, "type": "Normal", "name": "Attack Damage", "linked": [4]},
        {"id": 8, "type": "Notable", "name": "Lead the Crusade", "isMultipleChoice": True, "linked": [9]},
        {"id": 9, "type": "Normal", "name": "Crusade of Faith", "isMultipleChoiceOption": True, "linked": [8]},
        {"id": 10, "type": "Notable", "name": "Target: Forge", "isMultipleChoice": True, "linked": [11, 12, 13]},
        {"id": 11, "type": "Normal", "name": "Target: Forge", "isMultipleChoiceOption": True, "linked": [10],
         "stats": ["Grants Skill: Leylines"]},
        {"id": 12, "type": "Normal", "name": "Target: Forge", "isMultipleChoiceOption": True, "linked": [10],
         "stats": ["Grants Skill: Conductive Runes"]},
        {"id": 13, "type": "Normal", "name": "Target: Forge", "isMultipleChoiceOption": True, "linked": [10]},
    ]
    return {"nodes": nodes, "classes": []}


class _Data:
    """A hashable stand-in for GameData (the choice tables are lru_cached by data, as passive_rules is)."""

    def __init__(self, tree: dict) -> None:
        self.tree = tree


def _data():
    return _Data(game_data.name_same_named_options(_tree()))


def test_same_named_options_get_a_name_each():
    tree = game_data.name_same_named_options(_tree())
    names = {n["id"]: n["name"] for n in tree["nodes"]}
    assert names[11] == "Target: Forge (Leylines)" and names[12] == "Target: Forge (Conductive Runes)"
    assert names[13] == "Target: Forge (node 13)"
    assert names[10] == "Target: Forge"  # (the parent keeps its name)
    assert {n["id"] for n in tree["nodes"] if n.get("pobName")} == {11, 12, 13}
    assert names[5] == "Bannerlord of the Karui"  # (distinct names untouched)


def _errors(data, required, forbidden=()):
    return [i.message for i in constraints.choice_issues(data, list(required), list(forbidden))]


def test_g1_two_options_of_one_node_refused():
    data = _data()
    msgs = _errors(data, ["Bannerlord of the Karui", "Bannerlord of the Vaal"])
    assert len(msgs) == 1 and "Only one of Bannerlord's 2 options" in msgs[0]
    assert not _errors(data, ["Bannerlord of the Karui", "Crusade of Faith"])  # (two different nodes: fine)
    assert not _errors(data, ["Bannerlord of the Karui"])
    # (F1) two of the renamed Forge options are two options of one node too
    assert _errors(data, ["Target: Forge (Leylines)", "Target: Forge (Conductive Runes)"])


def test_g2_option_with_its_parent_banned_refused():
    msgs = _errors(_data(), ["Bannerlord of the Karui"], ["Bannerlord"])
    assert len(msgs) == 1 and "which this request bans" in msgs[0]
    assert not _errors(_data(), ["Bannerlord of the Karui"], ["Bannerlord of the Vaal"])


def test_g3_parent_with_every_option_banned_warns_not_refuses():
    """(GGG4, the manager's ruling 11 Dec 09:50: CLAUDE.md rule 5) allowed, with the UNVERIFIED assumption as a warning
    the page's Check box shows (a rules.* field) and the result repeats (run.choice_no_option_notes)."""
    issues = constraints.choice_issues(_data(), ["Bannerlord"], ["Bannerlord of the Karui", "Bannerlord of the Vaal"])
    assert [(i.level, i.field) for i in issues] == [("warning", constraints.CHOICE_NO_OPTION_FIELD)]
    assert constraints.CHOICE_NO_OPTION_FIELD.startswith("rules.")  # (app.js showProblems shows only rules.* warnings)
    assert "UNVERIFIED" in issues[0].message and "PoB charges the passive 1 point" in issues[0].message
    assert not _errors(_data(), ["Bannerlord"], ["Bannerlord of the Karui"])  # (one option left: fine)


def test_g3_the_round_takes_the_parent_with_no_option_and_the_result_says_so():
    from builder.search import run
    from builder.search.tree import ascendancy_choices

    core = {1: [4], 4: [1]}
    core2, options, required = ascendancy_choices(core, {4: [5, 6]}, {4}, {5, 6})
    assert options == {4: []} and required == {4} and core2 == core  # (the parent stays, no option left to pick)
    issues = constraints.choice_issues(_data(), ["Bannerlord"], ["Bannerlord of the Karui", "Bannerlord of the Vaal"])
    ctx = SimpleNamespace(compiled=SimpleNamespace(issues=issues))
    notes = run.choice_no_option_notes(ctx)
    assert len(notes) == 1 and notes[0].startswith("Assumption: Bannerlord is a choose-one passive")
    assert run.choice_no_option_notes(SimpleNamespace()) == []  # (no compiled request: nothing, no crash)


def test_compile_request_runs_the_choice_check():
    text = (game_data.ROOT / "builder" / "request" / "constraints.py").read_text(encoding="utf-8")
    assert 'issues += choice_issues(data, required["passives"], forbidden["passives"])' in text


def test_the_end_check_reads_a_renamed_option_by_id():
    """PoB's facts name the option "Target: Forge"; the request names it "Target: Forge (Leylines)"."""
    text = (game_data.ROOT / "builder" / "request" / "constraints.py").read_text(encoding="utf-8")
    assert 'renamed.get(p.get("id"), p["name"])' in text


def _dump_1_0():
    found = sorted((game_data.ROOT / "data").glob("pob-*/tree-1_0-*.json"))
    return found[-1] if found else None


@pytest.mark.skipif(_dump_1_0() is None, reason="no 1_0 tree dump here")
def test_real_1_0_tree_cadigans_forge():
    """GGG's 1.0.0 preview: Infiltrator's 'Target: Cadigan's Forge' (15622) has four same-named options; after naming,
    no choose-one node has two options of one name (checked: every isMultipleChoice parent of the dump)."""
    tree = game_data.name_same_named_options(json.loads(_dump_1_0().read_text(encoding="utf-8")))
    nodes = {n["id"]: n for n in tree["nodes"]}
    if 15622 not in nodes:
        pytest.skip("not the 1.0.0 preview tree")
    names = sorted(nodes[i]["name"] for i in (9043, 51605, 53147, 53928))
    assert names == ["Target: Cadigan's Forge (Conductive Runes)", "Target: Cadigan's Forge (Fragments Of The Past)",
                     "Target: Cadigan's Forge (Leylines)", "Target: Cadigan's Forge (Remnants of Kalguur)"]
    for parent in nodes.values():
        if parent.get("isMultipleChoice"):
            opts = [nodes[j]["name"] for j in parent["linked"] if nodes[j].get("isMultipleChoiceOption")]
            assert len(opts) == len(set(opts)), parent["name"]
    data = SimpleNamespace(tree=tree)
    assert "Target: Cadigan's Forge (Leylines)" in constraints.passive_names(data)


def test_the_page_says_an_assassin_passive():
    """(UIBREAK3 nit) the removal note read "a Assassin passive"."""
    text = (game_data.ROOT / "builder" / "web" / "static" / "live.js").read_text(encoding="utf-8")
    assert '/^[aeiou]/i.test(where) ? "an" : "a"' in text
