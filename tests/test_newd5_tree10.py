"""(R10 NEWD5; the manager 10 Dec 23:42, TREAD1's rows) On PoB's tree 1_0 (GGG's 1.0.0 preview export 73854d1, GGG1's
loader) the Master at Arms, the Knight and the six new nodes read the passives the build has ACTUALLY taken; the virtual
path (tree 0_5) is unchanged. Real PoB on tree 1_0: the last test (needs data/ggg-tree; skipped without it)."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from builder.preview import knight
from builder.preview import master_at_arms as maa

MAA_IDS = [62386, 30726, 19496, 34566, 49874, 635, 20051, 2349, 50042, 34463, 13437, 8478]
KNIGHT_IDS = [39383, 3731, 36189, 20710, 30474, 52121, 48839, 60949, 7040]


class _Real:
    """A build on tree 1_0 (no virtual ascendancy): facts from a list of node ids."""

    def __init__(self, ascendancy, ids, weapon="Spear"):
        self.virtual_ascendancy = None
        self.class_ascendancy = None
        self.equipped = {"Weapon 1": SimpleNamespace(type=weapon, sub_type=None, base="")}
        self.facts = {"ascendClassName": ascendancy,
                      "passives": [{"id": i, "name": str(i), "ascendancy": ascendancy} for i in ids]}
        self.calls = []

    def call(self, method, **_):
        self.calls.append(method)
        if method == "facts":
            return self.facts
        raise KeyError(method)


@pytest.fixture
def tree10(monkeypatch):
    import builder.preview as preview

    monkeypatch.setattr(preview, "real_tree", lambda: True)


def test_the_master_at_arms_allocation_is_read_from_the_real_nodes(tree10):
    build = _Real("Master at Arms", MAA_IDS)
    assert maa.is_master(build) and build.class_ascendancy == "Master at Arms"
    alloc = maa.allocation(build)
    assert alloc == {"formative": "Blades of the Blackguard", "tradition": "Karui", "defence": None,
                     "lessons": "Conduit of the Stormy Seas", "fan": ["Deadly Current"], "manifold": True,
                     "mastery": "Conviction", "masteries": ["Malice", "Conviction"], "real": True}
    assert not hasattr(build, "maa_alloc")  # (read each call, never stored)
    dagger = _Real("Master at Arms", MAA_IDS, weapon="Dagger")
    assert maa.allocation(dagger)["mastery"] == "Malice"  # (the Mastery for the main skill's weapons)
    assert not maa.is_master(_Real("Knight", KNIGHT_IDS)) and not knight.is_knight(_Real("Infernalist", []))


def test_a_known_other_ascendancy_skips_the_facts_call(tree10):
    build = _Real("Master at Arms", MAA_IDS)
    build.class_ascendancy = "Infernalist"
    assert not maa.is_master(build) and build.calls == []


def test_off_tree_1_0_the_virtual_path_is_unchanged(monkeypatch):
    import builder.preview as preview

    monkeypatch.setattr(preview, "real_tree", lambda: False)
    build = _Real("Master at Arms", MAA_IDS)
    assert not maa.is_master(build) and build.calls == []
    build.virtual_ascendancy = maa.ASCENDANCY
    assert maa.is_master(build) and maa.allocation(build) == maa.default_allocation()


def test_the_knight_allocation_and_its_picks(tree10):
    alloc = knight.allocation(_Real("Knight", KNIGHT_IDS))
    assert alloc["nodes"] == ["Banner Duration", "Bannerlord", "Glory Generation", "Glorious Entrance", "Banner Area",
                              "Lead the Crusade"]
    assert alloc["standard"] == "Maraketh Standard" and alloc["crusade"] == 1 and alloc["real"]
    bare = knight.allocation(_Real("Knight", [39383, 3731, 36189]))
    assert bare["standard"] is None and bare["crusade"] is None


def test_on_tree_1_0_the_lines_pob_holds_are_not_sent_again(tree10, monkeypatch):
    """PoB applies its own nodes' parsed lines, and TREAD1's ledger the Crusade's: neither model sends them again; the
    choice rounds stand down (the search's own ascendancy round allocates the real nodes)."""
    from builder.search import conditions

    monkeypatch.setattr(conditions, "boss_in_presence", lambda build, _: {"_boss_in_presence": True,
                                                                          "_boss_presence_how": "inside"})
    build = _Real("Knight", [39383, 55891, 39210, 52121, 48839])
    mods, notes, _ = knight.knight_model(build, SimpleNamespace(name="Boneshatter", attack=True), {"Speed": 1.0})
    assert not any(m.get("line") == "15% increased Armour and Evasion Rating" for m in mods)
    assert not any(m.get("name") == "Damage" and m.get("type") == "MORE" for m in mods)  # (Crusade: PoB's, via TREAD1)
    crusade = next(n for n in notes if n["label"].startswith("Lead the Crusade"))
    assert crusade["value"] == "option 1" and "TREAD1" in crusade["basis"]
    assert knight.choose(SimpleNamespace(build=build)) is False
    assert maa.choose(SimpleNamespace(build=_Real("Master at Arms", MAA_IDS))) is False


def test_karuis_life_cost_physical_is_counted_once(tree10):
    """Its line is in sourceLines, where the shared reader (model-r10-mechbc1-life-cost-physical) adds it: maa_model
    no longer adds it too (an OVERCOUNT fixed, both paths)."""
    build = _Real("Master at Arms", [62386, 34566, 49874])
    mods, notes, _ = maa.maa_model(build, SimpleNamespace(name="Boneshatter"), {"LifeCost": 40.0, "Speed": 1.0})
    assert not any("Physical Damage to Attacks" in str(m.get("line")) for m in mods)
    row = next(n for n in notes if n["label"].startswith("Karui Artefacts' added Physical"))
    assert row["value"] == "+6.0" and "counted once" in row["basis"]


# Real PoB on tree 1_0 --------------------------------------------------------------------------------------------

def _sources():
    from builder.pob import tree10

    return (tree10.GGG_TREE_DIR / tree10.SOURCE_10 / "data.json",)


@pytest.fixture(scope="module")
def engine10():
    import faulthandler

    from builder.pob.engine import PobEngine

    if not all(p.is_file() for p in _sources()):
        pytest.skip("GGG's 1.0 export is not in data/ggg-tree")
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


class _Engine:
    def __init__(self, engine):
        self.call = engine.call
        self.virtual_ascendancy = None
        self.class_ascendancy = None
        self.equipped = {}


def test_the_real_1_0_nodes_reach_the_models_on_real_pob(engine10):
    from builder.preview import new_nodes, real_tree

    assert real_tree()
    engine10.call("newBuild")
    engine10.call("setClass", className="Duelist", ascendancy="Master at Arms")
    engine10.call("allocate", add=[30726, 19496, 34566, 49874, 635, 20051, 2349, 50042, 13437], fields=[])
    build = _Engine(engine10)
    assert maa.is_master(build) and not knight.is_knight(build)
    alloc = maa.allocation(build)
    assert (alloc["formative"], alloc["tradition"], alloc["lessons"], alloc["fan"], alloc["mastery"]) == (
        "Blades of the Blackguard", "Karui", "Conduit of the Stormy Seas", ["Deadly Current"], "Conviction")
    stats = engine10.call("stats", fields=["AverageHit", "HitChance", "Speed", "LifeCost", "LedgerBaseMultiplier"])
    _mods, notes, _ = maa.maa_model(build, SimpleNamespace(name="Boneshatter", attack=True), stats)
    assert any(n["label"].startswith("Blades of the Blackguard") for n in notes)
    assert any("PoB's 1.0 tree" in n["basis"] for n in notes if n["label"].startswith("Master at Arms"))

    engine10.call("newBuild")
    engine10.call("setClass", className="Duelist", ascendancy="Knight")
    engine10.call("allocate", add=[36189, 20710, 52121, 48839, 7040, 39210, 14460], fields=[])
    build = _Engine(engine10)
    alloc = knight.allocation(build)
    assert alloc["standard"] == "Maraketh Standard" and alloc["crusade"] == 1
    assert {"Glorious Entrance", "Honourbound", "Oathsworn", "Bannerlord", "Lead the Crusade"} <= set(alloc["nodes"])
    stats = engine10.call("stats", fields=["AverageHit", "HitChance", "Speed", "CritChance", "CritMultiplier",
                                           "LedgerBaseMultiplier"])
    _mods, notes, _ = knight.knight_model(build, SimpleNamespace(name="Boneshatter", attack=True), stats)
    labels = [n["label"] for n in notes]
    assert any(x.startswith("Liberator's Chariot") for x in labels)
    assert any(x.startswith("Honourbound's Waves") for x in labels)
    assert any("Maraketh" in x for x in labels)

    engine10.call("newBuild")
    engine10.call("setClass", className="Monk", ascendancy="Acolyte of Chayula")
    engine10.call("allocate", add=[34817], fields=[])
    build = _Engine(engine10)
    assert new_nodes.taken(build, "Acolyte of Chayula") == ["Herald of the Dreamer"]
    _mods, notes, _ = new_nodes.new_nodes_model(build, SimpleNamespace(name="Quarterstaff Strike", attack=True),
                                                {"Speed": 2.0, "HitChance": 90.0, "TotalDPS": 100.0})
    assert any(n["label"].startswith("Herald of Chayula: Decay") for n in notes)
