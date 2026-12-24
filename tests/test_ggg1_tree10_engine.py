"""(GGG1) Real PoB on the 1_0 tree made from GGG's 1.0.0 preview export (builder/pob/tree10.py, ggg_tree.py and the
GGG1 block at the end of engine/bridge.lua). Needs the export in data/ggg-tree (data/ is not committed): skipped
without it. POE2_TREE is read once, when an engine boots (bridge_env); the 0_5 default is tests/test_ggg1_tree10_default_engine.py.

First run: probe server POE2T19650-19659 (the manager's 21:44 note; one slot)."""
from __future__ import annotations

import os

import pytest

from builder.pob import tree10

SOURCES = (tree10.GGG_TREE_DIR / tree10.SOURCE_10 / "data.json", tree10.GGG_TREE_DIR / tree10.SOURCE_05 / "data.json")
pytestmark = pytest.mark.skipif(not all(p.is_file() for p in SOURCES),
                                reason="GGG's 1.0 export is not in data/ggg-tree (data/ is not committed)")
FIELDS = ["Life", "Str", "Dex", "Int", "TotalDPS"]


@pytest.fixture(scope="module")
def engine10():
    """An engine booted with POE2_TREE=1.0 (and the 1.0 rules), the variable kept for the whole module: the replay
    store's fingerprint (replay.rules_tag: "r10t10-...") keeps these answers apart from a 0_5 engine's."""
    import faulthandler

    from builder.pob.engine import PobEngine

    old = {k: os.environ.get(k) for k in ("POE2_TREE", "POE2_RULES")}
    os.environ.update({"POE2_TREE": "1.0", "POE2_RULES": "1.0"})
    faulthandler.disable()
    # (TRAIN176D) the engine boots INSIDE the try: without real PoB its boot skips the test, and a boot before the
    # try left POE2_TREE=1.0 set for every later test in that process (the Knight / Master at Arms / Shadow tests)
    eng = None
    try:
        eng = PobEngine()
        yield eng
    finally:
        if eng is not None:
            eng.close()
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_a_new_build_is_on_1_0_with_the_new_classes(engine10):
    assert engine10.call("newBuild")["treeVersion"] == "1_0"
    state = engine10.call("treeVersion10")
    assert state["loaded"] and state["latest"] == "1_0" and state.get("prompt") is None  # (no error PoB kept quiet)
    classes = engine10.call("classes")
    assert sorted(classes["Duelist"]) == ["Knight", "Master at Arms"]
    assert sorted(classes["Shadow"]) == ["Assassin", "Infiltrator"]


def test_every_class_and_ascendancy_calculates_on_1_0(engine10):
    """(PATCH101) The tree in use, GGG's or a patch's interim one, loads and calculates for each of them."""
    classes, seen = engine10.call("classes"), 0
    for name, ascendancies in sorted(classes.items()):
        for ascendancy in sorted(ascendancies):
            engine10.call("newBuild")
            summary = engine10.call("setClass", className=name, ascendancy=ascendancy)
            assert (summary["className"], summary["treeVersion"]) == (name, "1_0"), (name, ascendancy)
            assert engine10.call("allocate", add=[], fields=FIELDS)["stats"]["Life"] > 0, (name, ascendancy)
            assert engine10.call("treeVersion10").get("prompt") is None, (name, ascendancy)
            seen += 1
    assert len(classes) >= 10 and seen >= 26  # (1.0's: Marauder and Templar aren't out; GGG names 26)


def test_the_nodes_a_patch_added_can_be_taken(engine10):
    """(PATCH101) Every named passive of the main tree that GGG's export lacks (the interim tree's own) is allocated."""
    import json

    ours = tree10.GGG_TREE_DIR / tree10.source_10() / "data.json"
    theirs, now = (json.loads(p.read_text(encoding="utf-8"))["nodes"] for p in (SOURCES[0], ours))
    fresh = [int(k) for k, n in now.items() if k not in theirs and n.get("stats") and not n.get("ascendancyId")]
    if not fresh:
        pytest.skip("the tree in use is GGG's own export")
    engine10.call("newBuild")
    engine10.call("setClass", className="Shadow", ascendancy="Infiltrator")
    for node in fresh:
        engine10.call("allocate", add=[node], fields=FIELDS)
        assert engine10.call("treeVersion10").get("prompt") is None, node
    taken = {int(n["id"]) for n in engine10.call("allocatedNodes")["nodes"]}
    assert set(fresh) <= taken, sorted(set(fresh) - taken)


def test_a_master_at_arms_calculates_on_1_0(engine10):
    """Duelist (class 3: PoB had no unarmed row for it, the bridge adds the game's 2-6) / Master at Arms: the
    ascendancy's start path and a choice option, then a main-tree keystone path. PoB calculates every step."""
    engine10.call("newBuild")
    summary = engine10.call("setClass", className="Duelist", ascendancy="Master at Arms")
    assert summary["className"] == "Duelist" and summary["treeVersion"] == "1_0"
    base = engine10.call("allocate", add=[], fields=FIELDS)["stats"]
    asc = engine10.call("allocate", add=[50042], fields=FIELDS)  # Manifold Master (via Passive Points)
    assert asc["summary"]["ascendancyAllocated"] >= 2
    choice = engine10.call("allocate", add=[635, 19007, 52449], fields=FIELDS)  # Lessons in War -> Redblade -> Forged in Pain
    assert choice["summary"]["ascendancyAllocated"] > asc["summary"]["ascendancyAllocated"]
    keystone = engine10.call("allocate", add=[33255], fields=FIELDS)["stats"]  # Emergency Aid, a Strength path
    assert keystone["Str"] > base["Str"] and keystone["Life"] > base["Life"]
    assert base["TotalDPS"] > 0  # (the unarmed row: PoB stopped at CalcSetup 2120 without it)
    assert engine10.call("treeVersion10").get("prompt") is None
