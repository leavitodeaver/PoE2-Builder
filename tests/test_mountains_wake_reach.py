"""(U426) Kaom's Roots: Mountain's Wake lands around you, so it reaches the boss from close by alone. Pure: stand-in builds."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import bosses, conditions, parse7_lines

KAOM = ["Gain 1 Crushing Pressure every 0.25 seconds while stationary, up to a maximum of 15",
        "Consume 1 Crushing Pressure to Trigger Mountain's Wake every 0.2 seconds while moving"]
WIDE = bosses.hit_radius({"_boss": bosses.DEFAULT})[0]


def _wake(place):
    main = SimpleNamespace(name="Lightning Bolt", group=1, skill_id=None)
    wake = SimpleNamespace(name=parse7_lines.MOUNTAIN_NAME, group=4, skill_id=parse7_lines.MOUNTAIN_ID)
    return parse7_lines.item_trigger_lines(KAOM, [main, wake], main, 0.0, False, 0.2, place)


def test_from_five_metres_no_slam_reaches_the_boss(monkeypatch):
    from builder.search import models

    monkeypatch.setattr(models, "granted_copy", lambda s, name, sid: s.name == name)
    near_mods, _, near = _wake((2.0, 2.3))
    assert near == {4} and next(m for m in near_mods if m["key"] == "triggerRate")["value"] == pytest.approx(1.0)
    mods, notes, groups = _wake((5.0, 2.3))
    assert groups == set() and next(m for m in mods if m["key"] == "triggerRate")["value"] == 0.0
    assert "reach the boss from 2.3 m; this build fights from 5 m: 0" in notes[0]["basis"]
    assert "within reach: 1.00 a second" in notes[0]["basis"] and "within 2.3 m" in notes[0]["play"] and len(notes) == 1
    assert _wake(None)[2] == {4} and _wake((2.3, 2.3))[2] == {4}  # (the switch off; the edge itself)


class _Build:
    def __init__(self, radius=None, skills=("Mountain's Wake",)):
        self.radius, self.skills = radius, skills

    def groups(self):
        return [{"index": 4, "enabled": True, "gems": [], "skills": [{"name": s} for s in self.skills]}]

    def call(self, what, **_):
        return {"facts": {"passives": []}, "useRates": {"rates": [{"name": "Mountain's Wake", "areaRadius": self.radius}]}}[what]


def test_the_builds_area_widens_it():
    assert conditions.wake_metres(_Build()) == parse7_lines.MOUNTAIN_METRES == 2.0
    assert conditions.wake_metres(_Build(31.0)) == pytest.approx(3.1)


def test_the_search_tries_standing_within_it(monkeypatch):
    places = conditions.around_places(_Build(31.0), 5.0)
    assert places == {conditions.nova_stand(5.0, 3.1 + WIDE): "within reach of Mountain's Wake"}
    assert conditions.around_places(_Build(31.0, ("Spark",)), 5.0) == {}
    monkeypatch.setattr(conditions, "AROUND_YOU", False)
    assert conditions.around_places(_Build(31.0), 5.0) == {}


def test_the_place_is_handed_in():
    import inspect

    from builder.search import assumptions

    src = inspect.getsource(assumptions.Assumptions.models)
    assert "conditions_mod.wake_metres(build)" in src and "p7_rolling, p7_place)" in src
