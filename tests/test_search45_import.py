"""SEARCH45: an imported build's gems keep their own level / quality when the search re-sets its main group (SPEED8's
no-change re-commit), and gate4's reference takes the import path first (COV63 / SPEED8). Pure, no PoB."""
from __future__ import annotations

import pytest

import types

from builder.search.context import GEM_LEVEL, GEM_QUALITY
from builder.search.gems import Gems


def test_a_new_main_gem_goes_in_at_the_defaults_and_supports_by_name():
    assert Gems.gem_list(["Spark", "Arcane Tempo"]) == [
        {"name": "Spark", "level": GEM_LEVEL, "quality": GEM_QUALITY}, {"name": "Arcane Tempo"}]


def test_a_gem_the_group_holds_keeps_its_level_quality_and_skill_id():
    current = [{"name": "Spark", "level": 20, "quality": 23, "skillId": "SparkPlayer", "support": False},
               {"name": "Arcane Tempo", "level": 1, "quality": 0, "support": True},
               {"name": "Resonating Shield", "level": 19, "quality": 0, "support": False}]
    assert Gems.gem_list(["Spark", "Arcane Tempo", "Inspiration"], current) == [
        {"name": "Spark", "level": 20, "quality": 23, "skillId": "SparkPlayer"},  # (quality 23 kept: not 20)
        {"name": "Arcane Tempo", "level": 1, "quality": 0},
        {"name": "Inspiration"}]  # (a support the search adds: PoB's defaults, as before)
    assert Gems.gem_list(["Resonating Shield"], current)[0] == {"name": "Resonating Shield", "level": 19, "quality": 0}
    # (a new main skill the group doesn't hold: the defaults)
    assert Gems.gem_list(["Comet"], current)[0] == {"name": "Comet", "level": GEM_LEVEL, "quality": GEM_QUALITY}


def test_two_gems_of_one_name_keep_their_own_fields_in_order():
    current = [{"name": "Lightning Bolt", "level": 18, "quality": 5, "skillId": "A"},
               {"name": "Lightning Bolt", "level": 20, "quality": 0, "skillId": "B"}]
    out = Gems.gem_list(["Lightning Bolt", "Lightning Bolt"], current)
    assert [g["skillId"] for g in out] == ["A", "B"] and out[0]["level"] == 18


def test_commit_keeps_the_main_groups_own_gems():
    seen = {}

    class FakeBuild:
        def groups(self):
            return [{"index": 2, "main": True, "gems": [{"name": "Spark", "level": 19, "quality": 23}]}]

        def set_group(self, index, gems):
            seen[index] = gems

    gems = Gems.__new__(Gems)
    gems.build, gems.resolve, gems.conditions = FakeBuild(), None, None
    gems.commit(2, ["Spark", "Arcane Tempo"])
    assert seen[2][0] == {"name": "Spark", "level": 19, "quality": 23}


def test_the_reference_takes_the_import_path_first(monkeypatch):
    import importlib.util

    from builder import ROOT
    from builder.search import inner, skeletons

    spec = importlib.util.spec_from_file_location("gate4", ROOT / "benchmarks" / "gate4.py")
    gate4 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate4)

    seeded = types.SimpleNamespace(name="seed")
    enumerated = types.SimpleNamespace(name="enumerate")
    monkeypatch.setattr("builder.search.context.context_for",
                        lambda payload: types.SimpleNamespace(request=types.SimpleNamespace(main_skill="Crossbow Shot")))
    monkeypatch.setattr(skeletons, "enumerate_skeletons", lambda ctx, names: ([enumerated], []))
    monkeypatch.setattr(gate4, "Context", lambda payload: None)
    monkeypatch.setattr(inner, "code_skeleton", lambda engine, ctx, xml: (seeded, []))
    assert gate4.reference_skeleton(None, {}, "<xml/>") is seeded
    monkeypatch.setattr(inner, "code_skeleton", lambda engine, ctx, xml: (None, ["ruled out"]))
    assert gate4.reference_skeleton(None, {}, "<xml/>") is enumerated
    # (SEARCH60: NINJA1's cea20271f4 ended in a bare IndexError) no skeleton either way: an error that says why
    monkeypatch.setattr(skeletons, "enumerate_skeletons", lambda ctx, names: ([], ["Volcano is granted (x)"]))
    with pytest.raises(ValueError, match="ruled out.*Volcano is granted"):
        gate4.reference_skeleton(None, {}, "<xml/>")


def test_seed_task_and_the_reference_share_the_import_path(monkeypatch):
    calls = []

    class Engine:
        def call(self, name, **kw):
            calls.append(name)
            if name == "facts":
                return {}
            if name == "pointBudget":
                return {"used": 101, "passives": 100}
            if name == "equipped":
                return {"slots": {}}
            return {}

    # (SEEDFIX2, TRAIN185C's train-only failure) since SEEDFIX1 GAP 1 (8fe1c4eb9) the code's items get the ledger's item
    # corrections right after the load (pasted_items.correct_loaded reads ctx.unique_gaps and the engine's "equipped"):
    # the fake context and engine carry both, and the call order pins it
    ctx = types.SimpleNamespace(request=types.SimpleNamespace(extra_passive_points=0, extra_weapon_set_points=0),
                                unique_gaps={})
    sk = types.SimpleNamespace(import_points=0)
    monkeypatch.setattr(inner_mod(), "seed_skeletons", lambda c, facts: ([sk], []))  # (SEARCHD6: code_skeletons, every seeded start)
    monkeypatch.setattr(inner_mod(), "replace", lambda s, import_points: types.SimpleNamespace(import_points=import_points))
    skeleton, notes = inner_mod().code_skeleton(Engine(), ctx, "<xml/>")
    assert skeleton.import_points == 1 and "1 passive point" in notes[0]
    expected = ["setExtraPoints", "loadXml", "facts", "pointBudget"]
    if inner_mod().pasted_items.ON:  # (POE2_PASTED_ITEM_CORRECTIONS=0 switches the corrections off)
        expected.insert(2, "equipped")
    assert calls == expected


def inner_mod():
    from builder.search import inner

    return inner
