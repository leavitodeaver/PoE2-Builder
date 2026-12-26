"""(GGG2, the manager 11 Dec 01:56) ggg-1 + tree10-ui: one reader of POE2_TREE (AUDIT76 A67-124), the data dump never
writing 1_0 into 0.5's folder, every search entry refusing a tree PoB can't build on (AUDIT75 A67-121), the page's tree
named as the search names it, and the 1.0-preview note in the PoB code. Pure: no engine."""
from __future__ import annotations

import json

import pytest

from builder import data as game_data
from builder.pob import codes, tree10


@pytest.fixture
def clean(monkeypatch):
    for key in ("POE2_TREE", "POE2_TREE_FILE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("POE2_RULES", "1.0")
    return monkeypatch


@pytest.mark.parametrize("value, wanted", [("1.0", True), ("1_0", True), ("1", True), (" 1.0 ", True),
                                           ("", True), (None, True), ("0.5", False), ("1.1", False)])
def test_one_reader_of_poe2_tree(clean, value, wanted):
    """(MISSING13, U255) Unset or empty is the LIVE tree, as the start files set it; it was PoB's old 0_5 until TRAIN196."""
    from builder.pob import replay

    if value is not None:
        clean.setenv("POE2_TREE", value)
    assert (game_data.tree_switch() == "1.0") is wanted
    assert tree10.wanted() is wanted  # (the search's PoB switch reads the same answer)
    clean.setattr(tree10, "stamp", lambda: "s9")
    # (FIXUP11, the manager's 18 Dec 01:29 overlay-on decision) the PoB data in force follows: "-d10-<stamp>" while
    # the approved 1.0 overlay is active (replay.rules_tag, PBEXPORT1), nothing on PoB's own data
    from builder.pob import data10

    data = ("-d10-" + data10.stamp()) if data10.active() else ""
    assert replay.rules_tag() == ("r10t10-s9" if wanted else "r10") + data


def test_unset_under_the_0_5_rules_is_the_0_5_tree(clean):
    """(U255) The 1_0 tree needs the 1.0 rules: unset steps back to PoB's own tree there, and nothing is refused; an
    asked-for 1.0 still is."""
    clean.setenv("POE2_RULES", "0.5")
    assert game_data.tree_asked() == "live" and game_data.tree_switch() is None and not tree10.wanted()
    assert game_data.search_tree_refusal() is None and game_data.tree_file_override() is None
    clean.setenv("POE2_TREE", "1.0")
    assert game_data.tree_switch() == "1.0" and "1.0 rules" in game_data.search_tree_refusal()


def test_the_bridge_reads_the_one_reader():
    text = (game_data.ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'rawget(_G, "BRIDGE_TREE10_WANTED")' in text
    engine = (game_data.ROOT / "builder" / "pob" / "engine.py").read_text(encoding="utf-8")
    assert "BRIDGE_TREE10_WANTED" in engine and "tree_asked()" in engine
    # (U255) a state booted without the flag reads an unset or empty switch as the live tree too
    assert 'wanted = raw == "" or raw == "1.0" or raw == "1_0" or raw == "1"' in text


def test_search_tree_refusal(clean, tmp_path):
    clean.setattr(tree10, "active", lambda: True)
    assert game_data.search_tree_refusal() is None  # (unset, U255: PoB on 1_0)
    clean.setenv("POE2_TREE", "0.5")
    assert game_data.search_tree_refusal() is None  # PoB's own 0_5 tree
    clean.setenv("POE2_TREE", "1")
    assert game_data.search_tree_refusal() is None  # PoB on 1_0: the search runs
    clean.setattr(tree10, "active", lambda: False)
    assert "no 1_0 tree" in game_data.search_tree_refusal()
    clean.setenv("POE2_RULES", "0.5")
    assert "1.0 rules" in game_data.search_tree_refusal()
    clean.setenv("POE2_RULES", "1.0")
    clean.setattr(tree10, "active", lambda: True)
    clean.setenv("POE2_TREE_FILE", str(tmp_path / "tree.json"))
    assert "POE2_TREE_FILE" in game_data.search_tree_refusal()


def test_every_search_entry_refuses(clean, tmp_path):
    from fastapi import HTTPException

    from builder.request.schema import BuildRequest
    from builder.search import run
    from builder.web import app as web

    clean.setenv("POE2_TREE", "1.0")
    clean.setattr(tree10, "active", lambda: False)
    with pytest.raises(run.SearchTreeRefused, match="no 1_0 tree"):
        run.Run(BuildRequest())  # (the CLI's optimize, the queue's and gate scripts' runs)
    with pytest.raises(HTTPException) as refused:
        web.refuse_on_preview_tree()
    assert refused.value.status_code == 409
    clean.setattr(tree10, "active", lambda: True)
    web.refuse_on_preview_tree()  # (the 409 is lifted with PoB on 1_0)


def test_the_dump_keeps_0_5s_folder_0_5(clean, tmp_path):
    seen = []

    class FakePool:
        def __init__(self, n):
            seen.append(("boot", __import__("os").environ.get("POE2_TREE")))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    import builder.pob.pool as pool_module

    clean.setenv("POE2_TREE", "1.0")
    clean.setattr(pool_module, "EnginePool", FakePool)
    clean.setattr(game_data, "_dump_parts", lambda target, pool: {"tree": {}})
    clean.setattr(game_data, "pin", lambda: {"commit": "x" * 40})
    game_data.dump(tmp_path)
    assert seen == [("boot", "0.5")]  # (engines inherit the env at start: no 1_0 tree in this folder)
    assert __import__("os").environ["POE2_TREE"] == "1.0"  # (put back afterwards)
    clean.delenv("POE2_TREE")
    game_data.dump(tmp_path)
    assert seen[1:] == [("boot", "0.5")] and "POE2_TREE" not in __import__("os").environ  # (U255: unset is the live tree)


def test_the_page_names_nodes_as_the_search_does(clean, tmp_path):
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    page = tmp_path / "page.json"
    page.write_text(json.dumps({"label": "GGG 1.0.0 preview", "assets": "assets", "nodes": [
        {"id": 21650, "name": "Bannerlord: Karui Standard"}, {"id": 5, "name": "Same"}, {"id": 6, "name": "Page only"}]}),
        encoding="utf-8")
    (tmp_path / game_data.tree10_file("s1")).write_text(json.dumps({"treeVersion": "1_0", "tree10Stamp": "s1",
        "passiveGaps": [], "nodes": [{"id": 21650, "name": "Bannerlord of the Karui"}, {"id": 5, "name": "Same"}]}),
        encoding="utf-8")
    clean.setenv("POE2_TREE", "1.0")
    clean.setattr(tree10, "active", lambda: True)
    clean.setattr(tree10, "stamp", lambda: "s1")
    clean.setattr(game_data, "tree_file_override", lambda: page)
    data = game_data.GameData(tmp_path)
    assert data.tree["treeVersion"] == "1_0"  # the search: PoB's dump
    nodes = {n["id"]: n for n in data.page_tree["nodes"]}
    assert data.page_tree["label"] == "GGG 1.0.0 preview"  # the page: TREE10UI's tree
    assert nodes[21650]["name"] == "Bannerlord of the Karui" and nodes[21650]["pageName"] == "Bannerlord: Karui Standard"
    assert nodes[5] == {"id": 5, "name": "Same"} and nodes[6]["name"] == "Page only"
    # without the 1.0 search tree (look-only) the page's own names stay
    clean.setattr(tree10, "active", lambda: False)
    data = game_data.GameData(tmp_path)
    assert {n["id"]: n["name"] for n in data.page_tree["nodes"]}[21650] == "Bannerlord: Karui Standard"


NOTE = "Passive tree: GGG's 1.0 PREVIEW tree <x> & co"


@pytest.mark.parametrize("xml", [
    "<PathOfBuilding2><Build/><Notes/></PathOfBuilding2>",
    "<PathOfBuilding2><Build/><Notes></Notes></PathOfBuilding2>",
    "<PathOfBuilding2><Build/></PathOfBuilding2>\n",
])
def test_the_preview_note_goes_into_the_code(xml):
    out = codes.with_note(xml, NOTE)
    assert "<Notes>Passive tree: GGG's 1.0 PREVIEW tree &lt;x&gt; &amp; co</Notes>" in out
    assert out.rstrip().endswith("</PathOfBuilding2>") and out.count("<Notes>") == 1
    assert codes.with_note(out, NOTE) == out  # not twice
    assert codes.decode(codes.encode(out)) == out


def test_the_preview_note_keeps_the_users_notes():
    out = codes.with_note("<PathOfBuilding2><Notes>my &amp; notes</Notes></PathOfBuilding2>", NOTE)
    assert "co\n\nmy &amp; notes</Notes>" in out


def test_preview_note_only_on_1_0(clean):
    clean.setattr(tree10, "active", lambda: False)
    assert tree10.preview_note() is None
    clean.setattr(tree10, "active", lambda: True)
    assert "GGG's 1.0 tree" in tree10.preview_note() and "PREVIEW" not in tree10.preview_note()  # (UI10; B6: launched)
    clean.setattr(tree10, "source_10", lambda: "1.0.0-abcdef0")
    assert "PREVIEW" not in tree10.preview_note() and "1.0.0-abcdef0" in tree10.preview_note()


def test_choice_options_are_requirable():
    """(GGG2) PoB types a choose-one option Normal (isMultipleChoiceOption); a request may require or ban it by name, as the
    page offers it (the search's ascendancy round keeps a required option)."""
    from types import SimpleNamespace

    from builder.request import constraints

    tree = {"classes": [{"name": "Duelist", "ascendancies": [{"name": "Knight", "startNode": 1}]}], "nodes": [
        {"id": 2, "type": "Normal", "name": "Bannerlord of the Karui", "ascendancy": "Knight", "isMultipleChoiceOption": True},
        {"id": 3, "type": "Normal", "name": "Attack Damage", "ascendancy": "Knight"},
        {"id": 4, "type": "Notable", "name": "Bannerlord", "ascendancy": "Knight", "isMultipleChoice": True}]}
    data = SimpleNamespace(tree=tree)
    names = constraints.passive_names(data)
    assert "Bannerlord of the Karui" in names and "Bannerlord" in names and "Attack Damage" not in names


def _choice_graph():
    """(AUDIT78's a134/prove.py graph) start 1 - 3 - 4 (choose-one parent) - options 5, 6; and 1 - 7 (a notable)."""
    adjacency = {1: [3, 7], 3: [1, 4], 4: [3, 5, 6], 5: [4], 6: [4], 7: [1]}
    nodes = {1: {}, 3: {}, 4: {"isMultipleChoice": True}, 5: {"isMultipleChoiceOption": True},
             6: {"isMultipleChoiceOption": True}, 7: {}}
    options = {i: [j for j in adjacency[i] if nodes[j].get("isMultipleChoiceOption")]
               for i in adjacency if nodes[i].get("isMultipleChoice")}
    core = {i: [j for j in adjacency[i] if not nodes[j].get("isMultipleChoiceOption")]
            for i in adjacency if not nodes[i].get("isMultipleChoiceOption")}
    from builder.search.tree import Tree

    tree = object.__new__(Tree)
    tree.ascendancy_points = lambda: 3
    return tree, adjacency, core, options


def _allocations(required, banned):
    from builder.search.tree import ascendancy_choices

    tree, adjacency, core, options = _choice_graph()
    core, options, required = ascendancy_choices(core, options, set(required), set(banned))
    return [set(a) for a in tree.allocations(1, core, options, required, adjacency)]


def test_a_required_option_is_allocated():
    """(AUDIT78 A67-134) a required choose-one option: every allocation holds it and its parent (before: none at all)."""
    found = _allocations({5}, set())
    assert found and all({4, 5} <= a and 6 not in a for a in found)
    free = _allocations(set(), set())
    assert any(5 in a for a in free) and any(6 in a for a in free)  # (no requirement: both options tried, as before)


def test_banned_passives_leave_the_ascendancy_round():
    """(AUDIT78 A67-135) a banned option is never picked; a banned node is never allocated nor passed through."""
    assert all(6 not in a for a in _allocations(set(), {6})) and any(5 in a for a in _allocations(set(), {6}))
    assert all(not {3, 4, 5, 6} & a for a in _allocations(set(), {3}))  # (3 is the only way to the parent)
    assert all(7 not in a for a in _allocations(set(), {7}))


def test_a_choose_one_parent_is_never_allocated_bare():
    """(GGG5; THE USER, 11 Dec 2026, from play: "No, must pick one"; the manager 11:06) with every option of the parent
    (4) banned, no allocation holds it, so nothing behind it either; the rest of the graph is still allocated. The round
    and finalize's leftover spend (inner.spend_ascendancy -> Tree.ascendancy_round) both build their allocations here."""
    found = _allocations(set(), {5, 6})
    assert found and all(4 not in a and not {5, 6} & a for a in found)
    assert any(7 in a for a in found)
    from builder.search.tree import ascendancy_choices

    core, options, required = ascendancy_choices({1: [4, 7], 4: [1], 7: [1]}, {4: []}, set(), set())
    assert 4 not in core and core[1] == [7] and options == {}  # (a parent with no option in the data: out too)
    # (with an option left, the parent is allocated only with it, as before)
    assert all(5 in a for a in _allocations(set(), {6}) if 4 in a)
