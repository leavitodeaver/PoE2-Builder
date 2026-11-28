"""(SEARCH46; the manager 28 Nov 07:48, NINJA1-5 Q5) gate4 credits a reference's passive points beyond its budget, up to
inner.MAX_EXTRA_POINTS with the request's own extras, before its floors are read and its legal trim runs."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import gate4  # noqa: E402
from builder.request.schema import BuildRequest  # noqa: E402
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
    assert ("setExtraPoints", {"points": 2, "weaponSetPoints": 0}) in calls and calls[-1][0] == "refresh"


def test_more_over_than_the_extras_allow_is_not_credited_and_none_over_is_nothing():
    search, calls = _search(120, 117)
    assert gate4.credit_extra_points(search, BuildRequest()) == 0 and search.skeleton.import_points == 0
    assert not [c for c in calls if c[0] == "setExtraPoints"]
    search, _ = _search(117, 117)
    assert gate4.credit_extra_points(search, BuildRequest(extra_passive_points=0)) == 0
    search, _ = _search(119, 117)
    assert gate4.credit_extra_points(search, BuildRequest(extra_passive_points=0)) == 2
