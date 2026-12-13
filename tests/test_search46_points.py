"""(SEARCH46; the manager 28 Nov 07:48, NINJA1-5 Q5) gate4 credits a reference's passive points beyond its budget, up to
inner.MAX_EXTRA_POINTS with the request's own extras, before its floors are read and its legal trim runs."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import gate4  # noqa: E402
from builder.request.schema import BuildRequest, weapon_set_points  # noqa: E402
from builder.search.skeletons import Skeleton  # noqa: E402


def _search(used, passives):
    calls = []

    def call(name, **kw):
        calls.append((name, kw))
        return {"used": used, "passives": passives} if name == "pointBudget" else {}
    build = SimpleNamespace(call=call, refresh=lambda: calls.append(("refresh", {})))
    return SimpleNamespace(build=build, skeleton=Skeleton(class_name="Witch", ascendancy="", main_skill="Spark", weapon=None, weapon_sub=None, offhand=None)), calls


def test_a_reference_one_point_over_with_the_martyrs_default_point_is_credited():
    search, calls = _search(118, 117)  # (its budget already holds the request's 1 default point)
    assert gate4.credit_extra_points(search, BuildRequest()) == 1
    assert search.skeleton.import_points == 1
    # (GGG5: the rules' default, Olroth's Boon's point under 1.0, 0 under 0.5)
    want = weapon_set_points(BuildRequest())
    assert ("setExtraPoints", {"points": 2, "weaponSetPoints": want}) in calls and calls[-1][0] == "refresh"


def test_more_over_than_the_extras_allow_is_not_credited_and_none_over_is_nothing():
    search, calls = _search(120, 117)
    assert gate4.credit_extra_points(search, BuildRequest()) == 0 and search.skeleton.import_points == 0
    assert not [c for c in calls if c[0] == "setExtraPoints"]
    search, _ = _search(117, 117)
    assert gate4.credit_extra_points(search, BuildRequest(extra_passive_points=0)) == 0
    search, _ = _search(119, 117)
    assert gate4.credit_extra_points(search, BuildRequest(extra_passive_points=0)) == 2


# --- (SEARCH46, NINJA1-5 Q3) a paste whose saved main group deals nothing is scored on its damage group ---------------

def test_the_damage_group_is_the_one_our_scoring_reads_most_dps_from(monkeypatch):
    state = {"main": 1}
    groups = [{"index": 1, "enabled": True, "gems": [{"name": "Virtuous Barrier", "support": False}]},
              {"index": 2, "enabled": True, "gems": [{"name": "Lightning Spear", "support": False},
                                                      {"name": "Fork", "support": True}]},
              {"index": 3, "enabled": True, "gems": [{"name": "Herald of Ice", "support": False}]},
              {"index": 4, "enabled": False, "gems": [{"name": "Spark", "support": False}]},
              {"index": 5, "enabled": True, "gems": [{"name": "Fork", "support": True}]}]
    dps = {2: 250_000.0, 3: 0.0}

    def call(name, **kw):
        if name == "groups":
            return {"groups": groups, "mainSocketGroup": state["main"]}
        if name == "setGroup":
            state["main"] = kw["index"]
        if name == "facts":
            return {"main": state["main"]}
        return {}
    engine = SimpleNamespace(call=call)
    monkeypatch.setattr(gate4, "reference_request", lambda name, facts, keystones: facts["main"])
    monkeypatch.setattr(gate4, "own_config_dps", lambda engine, request: dps[request])
    best, rows = gate4.damage_main_group(engine, "paste", [])
    assert best == 2 and state["main"] == 2
    assert [(r["skill"], r["dps"]) for r in rows] == [("Lightning Spear", 250_000.0), ("Herald of Ice", 0.0)]
    dps[2] = 0.0
    state["main"] = 1
    assert gate4.damage_main_group(engine, "paste", [])[0] is None and state["main"] == 1  # (none deals damage: as saved)
