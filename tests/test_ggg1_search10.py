"""(GGG1, the manager 22:42) The search on PoB tree 1_0: its tree data keyed by tree, and the 0.5-tree adjustments
standing down there (builder/preview's virtual classes and nodes; builder/search/tree.py's 1.0 shims; coverage.py's
switch options). Pure: tree10.active() is patched; the real-export cases skip without data/pob-tree-1_0."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.pob import tree10

_DIR = tree10.ensure()  # (built here when GGG's exports are in data/ggg-tree)
REAL = (_DIR / "tree.json") if _DIR is not None else tree10.OUT_DIR / "missing"
needs_real = pytest.mark.skipif(not REAL.is_file(), reason="no data/pob-tree-1_0 (GGG's export isn't in data/ggg-tree)")


@pytest.fixture
def on_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(tree10, "active", lambda: True)


def test_active_unless_the_old_tree_is_asked_for(monkeypatch):
    """(MISSING13, U255) Unset is the live tree; before TRAIN196 it was PoB's old one."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(tree10, "ensure", lambda *a: Path("."))
    monkeypatch.delenv("POE2_TREE", raising=False)
    assert tree10.active()
    monkeypatch.setenv("POE2_TREE", "0.5")
    assert not tree10.active()


def test_virtual_classes_stand_down(on_1_0):
    from builder.preview import master_at_arms

    build = SimpleNamespace(virtual_ascendancy="Master at Arms")
    for cls, asc in (("Duelist", "Master at Arms"), ("Duelist", "Knight"), ("Shadow", "Assassin")):
        kwargs = {"className": cls, "ascendancy": asc}
        assert master_at_arms.before_call(build, "setClass", kwargs) == kwargs  # (PoB gets the real class)
        assert build.virtual_ascendancy is None and build.class_ascendancy == asc
    assert master_at_arms.after_call(build, "summary", {"className": "Duelist"}) == {"className": "Duelist"}
    tree = {"classes": [{"name": "Mercenary", "startNode": 1, "ascendancies": []}]}
    data = SimpleNamespace(tree=tree)
    assert master_at_arms.add_class(data).tree is tree  # (no virtual Duelist / Shadow added)


def test_virtual_classes_still_work_on_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(tree10, "active", lambda: False)
    from builder.preview import master_at_arms

    build = SimpleNamespace()
    out = master_at_arms.before_call(build, "setClass", {"className": "Duelist", "ascendancy": "Master at Arms"})
    assert out["className"] == master_at_arms.HOST_CLASS and build.virtual_ascendancy == "Master at Arms"


def test_new_nodes_read_the_real_nodes(on_1_0):
    from builder.preview import new_nodes

    passives = [{"id": 10694, "name": "Loyal Pack"}, {"id": 1, "name": "Loyal Hellhound"}]
    build = SimpleNamespace(new_nodes=["Vassal of K'Tash"],  # (a virtual pick left over: ignored on 1_0)
                            call=lambda method, **kw: {"ascendClassName": "Infernalist", "passives": passives})
    assert new_nodes.taken(build, "Infernalist") == ["Loyal Pack"]
    assert new_nodes.points(build, "Infernalist") == 0  # (PoB's own allocation pays for the real node)
    assert new_nodes.choose(SimpleNamespace(build=build)) is False  # (the ascendancy round allocates it)


@needs_real
def test_tree_shims_stand_down_on_the_real_tree(on_1_0):
    """removed_10 finds none of its 0.5 names on 1_0 and relinked_10 changes nothing (no Inner Turmoil): checked on the
    real 1_0 tree's Acolyte of Chayula graph."""
    from builder.search import tree as search_tree

    nodes = {int(k): n for k, n in json.loads(REAL.read_text(encoding="utf-8"))["nodes"].items()}
    acolyte = {i for i, n in nodes.items() if n.get("ascendancyName") == "Acolyte of Chayula"}
    adjacency = {i: sorted({c["id"] for c in nodes[i]["connections"] if c["id"] in acolyte}
                           | {j for j in acolyte if any(c["id"] == i for c in nodes[j]["connections"])}) for i in acolyte}
    assert search_tree.removed_10(adjacency, nodes) == set()
    assert search_tree.relinked_10(adjacency, nodes) == adjacency
    assert not {search_tree.INNER_TURMOIL} & {n.get("name") for n in nodes.values()}


@needs_real
def test_switch_options_read_the_1_0_tree(on_1_0):
    from builder.ledger import coverage

    options = coverage.class_switch_options()
    assert options and all(kind in ("ascendancy", "notable", "small") for *_x, kind in options)
    assert all(isinstance(line, str) and line for _n, _o, line, _k in options)


def test_game_data_reads_the_1_0_dump(on_1_0, tmp_path, monkeypatch):
    from builder import data as game_data

    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "tree.json").write_text(json.dumps({"treeVersion": "0_5"}), encoding="utf-8")
    (tmp_path / game_data.tree10_file("s1")).write_text(json.dumps({"treeVersion": "1_0", "tree10Stamp": "s1",
                                                                                    "passiveGaps": []}),
                                                    encoding="utf-8")
    monkeypatch.setattr(tree10, "stamp", lambda: "s1")
    assert game_data.GameData(tmp_path).tree["treeVersion"] == "1_0"
    monkeypatch.setattr(tree10, "active", lambda: False)
    monkeypatch.setenv("POE2_TREE", "0.5")  # (U255: unset is the live tree, which without PoB's 1_0 is the page's look-only one)
    assert game_data.GameData(tmp_path).tree["treeVersion"] == "0_5"
    # a stale stamp re-dumps (here: the dump stands in for the engine)
    monkeypatch.delenv("POE2_TREE")
    monkeypatch.setattr(tree10, "active", lambda: True)
    monkeypatch.setattr(tree10, "stamp", lambda: "s2")
    calls = []

    def fake_dump(target):
        calls.append(target)
        (target / game_data.tree10_file("s2")).write_text(json.dumps({"treeVersion": "1_0", "tree10Stamp": "s2",
                                                                                    "passiveGaps": []}),
                                                    encoding="utf-8")

    monkeypatch.setattr(game_data, "dump_tree10", fake_dump)
    assert game_data.GameData(tmp_path).tree["tree10Stamp"] == "s2" and calls == [tmp_path]


ASLAM = "25% chance for Slam Skills you use yourself to cause an additional Aftershock"  # (a ledger-translated line)


def test_passive_corrections_read_the_1_0_tree(on_1_0, tmp_path, monkeypatch):
    """(GGG1 3c, the manager 23:16) On 1_0 the search's passive-line corrections come from the LOADED 1_0 tree's unread
    lines (the 1_0 dump's passiveGaps), not the 0_5 gaps.json; uniques stay shared; an old dump without them re-dumps."""
    from builder import data as game_data
    from builder.search.context import Context

    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "tree.json").write_text(json.dumps({"treeVersion": "0_5", "nodes": {}}), encoding="utf-8")
    (tmp_path / "gaps.json").write_text(json.dumps({
        "passives": [{"id": 5, "node": "Old", "line": ASLAM}],
        "uniques": [{"unique": "U", "base": "B", "line": "x"}]}), encoding="utf-8")
    monkeypatch.setattr(tree10, "stamp", lambda: "s3")
    calls = []

    def fake_dump(target):  # (the stand-in for the 1_0 engine's dump, with its own unread line on a new id)
        calls.append(target)
        (target / game_data.tree10_file("s3")).write_text(json.dumps({
            "treeVersion": "1_0", "tree10Stamp": "s3", "nodes": {},
            "passiveGaps": [{"id": 777, "node": "New", "line": ASLAM}]}), encoding="utf-8")

    # an older 1_0 dump (no passiveGaps) is re-dumped
    (tmp_path / game_data.tree10_file("s3")).write_text(json.dumps({"treeVersion": "1_0", "tree10Stamp": "s3"}),
                                                    encoding="utf-8")
    monkeypatch.setattr(game_data, "dump_tree10", fake_dump)
    data = game_data.GameData(tmp_path)
    assert [g["id"] for g in data.gaps["passives"]] == [777] and data.gaps["uniques"][0]["unique"] == "U"
    assert calls == [tmp_path]
    ctx = SimpleNamespace(data=data)
    ctx.gaps = Context.gaps.func(ctx)
    fixes = Context.passive_corrections.func(ctx)
    assert [(f["id"], f["entry"]) for f in fixes] == [(777, "aftershock-chance")]
    # 0.5 unchanged: the shared gaps.json
    monkeypatch.setattr(tree10, "active", lambda: False)
    monkeypatch.setenv("POE2_TREE", "0.5")  # (U255: unset is the live tree)
    data = game_data.GameData(tmp_path)
    ctx = SimpleNamespace(data=data)
    ctx.gaps = Context.gaps.func(ctx)
    assert [f["id"] for f in Context.passive_corrections.func(ctx)] == [5]


def test_a_1_0_result_says_which_tree(monkeypatch):
    """(GGG1, the manager 11 Dec 00:20) a 1.0-tree result says plainly it's on GGG's 1.0 tree; 0.5 says nothing. (UI10;
    FRESH_AUDIT B6: no "PREVIEW, subject to change before and at launch" once launched.)"""
    from builder.search.run import preview_tree_note

    monkeypatch.setattr(tree10, "active", lambda: False)
    assert preview_tree_note() is None
    monkeypatch.setattr(tree10, "active", lambda: True)
    assert "GGG's 1.0 tree" in preview_tree_note() and tree10.source_10() in preview_tree_note()
    assert "PREVIEW" not in preview_tree_note() and "subject to change" not in preview_tree_note()
