"""FIX3, U416 (AUD1, an OVERCOUNT): what goes off around you beside the main skill (Blood Reservoir, Gale Force) or lies in your wake
(Trail of Caltrops) was counted on a boss 5 m away. Now it reads where the build stands, and the search tries standing within reach.
Pure: stand-in builds, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import bosses, conditions, inner, models, r10_mechc2

WIDE = bosses.hit_radius({"_boss": bosses.DEFAULT})[0]


class _Build:
    recovery_sources: dict = {}

    def __init__(self, metres=5.0, nodes=(), gems=(), skills=()):
        self.metres, self.nodes = metres, nodes
        self.rows = [{"index": 1, "enabled": True, "gems": [{"name": g, "enabled": True} for g in gems],
                      "skills": [{"name": s} for s in skills]}]

    def groups(self):
        return self.rows

    def call(self, what, **_):
        return {"facts": {"passives": [{"name": n} for n in self.nodes]}, "stats": {"LifeLeechRate": 200.0},
                "getConfig": {"input": {"enemyDistance": self.metres * 10}}}[what]


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_blood_reservoir_reaches_three_metres_round_you():
    near, far = _Build(2.0, ["Sanguine Tides"]), _Build(5.0, ["Sanguine Tides"])
    dps, notes = r10_mechc2.blood_reservoir_10(near)
    assert dps == pytest.approx(8 * 200.0) and f"within the {3 + WIDE:.1f} m it reaches" in notes[0]["basis"]
    none, notes = r10_mechc2.blood_reservoir_10(far)
    assert none == 0.0 and notes[0]["value"] == 0 and "1,600 a second" in notes[0]["basis"] and "presses" not in notes[0]
    edge = _Build(3.0 + WIDE, ["Sanguine Tides"])
    assert r10_mechc2.blood_reservoir_10(edge)[0] == pytest.approx(8 * 200.0)


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_the_switch_counts_it_at_any_distance(monkeypatch):
    monkeypatch.setattr(conditions, "AROUND_YOU", False)
    build = _Build(5.0, ["Sanguine Tides"], [models.TRAIL_OF_CALTROPS])
    assert r10_mechc2.blood_reservoir_10(build)[0] == pytest.approx(8 * 200.0)
    assert conditions.around_places(build, 5.0) == {}


@pytest.mark.parametrize("metres, wide, want", [
    (2.0, 0.3, 3.0),   # beside him: you roll past him as you choose
    (3.0, 1.0, 1.0),   # (the last one, 1.7 m along the roll, lies 1.3 m from his middle)
    (3.0, 0.3, 0.0),
    (2.4, 1.0, 2.0),
    (5.0, 1.0, 0.0),   # (3.3 m short of him)
])
def test_how_many_caltrops_of_a_roll_touch_the_boss(metres, wide, want):
    assert models.caltrops_touch(metres, 0.5, wide) == want


def test_caltrops_count_by_what_touches_and_none_costs_no_time():
    whole, mods, _ = models.trail_of_caltrops_model(100.0, 1.0, 0.0, every=2.0, main_dps=1.0, main="Ice Shot")
    one, _, notes = models.trail_of_caltrops_model(100.0, 1.0, 0.0, every=2.0, main_dps=1.0, main="Ice Shot", touch=1.0, metres=3.0)
    assert one == pytest.approx(whole / 3) and "1 of each 3 lie under the boss from 3 m away" in notes[-1]["basis"] and mods
    none, mods, notes = models.trail_of_caltrops_model(100.0, 1.0, 0.0, every=2.0, main_dps=1.0, main="Ice Shot", touch=0.0, metres=5.0)
    assert none == 0.0 and mods == [] and "3.3 m from him" in notes[0]["basis"] and f"{whole:,.1f} DPS" in notes[0]["play"]


def test_the_places_worth_a_trial():
    build = _Build(5.0, ["Sanguine Tides"], [models.TRAIL_OF_CALTROPS], [models.GALE_FORCE])
    places = conditions.around_places(build, 5.0)
    assert set(places) == {2.0, conditions.nova_stand(5.0, 3.0 + WIDE), conditions.nova_stand(5.0, max(1.6 + WIDE, 2.0))}
    assert "Caltrops lie under him" in places[2.0]
    assert conditions.around_places(build, 2.0) == {}  # (a close-range build stands within reach already)
    assert conditions.around_places(_Build(5.0), 5.0) == {}


class _Search:
    """choose_distance's stand-in: the score at each distance."""

    def __init__(self, build, scores):
        self.build, self.scores = build, scores
        self.conditions = SimpleNamespace(main_types={"Spell", "Projectile"}, main_skill="Spark", distance=None)
        self.build.main_group = lambda: None
        self.build.ctx = SimpleNamespace(request=None)
        self.tried = []

    def settle(self):
        return False


@pytest.mark.parametrize("near, moved", [(200.0, True), (50.0, False)])
def test_the_search_steps_in_where_it_pays(monkeypatch, near, moved):
    build = _Build(5.0, [], [models.TRAIL_OF_CALTROPS])
    whole = build.call
    build.call = lambda what, **kw: {"lines": []} if what == "sourceLines" else {} if what == "stats" else whole(what, **kw)
    search = _Search(build, {5.0: 100.0, 2.0: near})

    def arm(self, metres, natural):
        self.tried.append(metres)
        return self.scores[metres], (self.scores[metres],)

    monkeypatch.setattr(inner.Search, "distance_arm", arm)
    inner.Search.choose_distance(search)
    assert search.tried == [5.0, 2.0]
    assert (search.conditions.distance is not None) == moved
    if moved:
        assert search.conditions.distance[0] == 2.0 and "Caltrops lie under him" in search.conditions.distance[1]
