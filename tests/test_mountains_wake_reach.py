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
    assert "conditions_mod.wake_metres(build)" in src and "p7_rolling, p7_place, *p7_own)" in src


STAND = "20% increased Armour while stationary"


def _moves(monkeypatch, name="Shred", types=(), lines=(), pace=None, place=(2.0, 2.3), stationary=True, fight=0.2, gems=()):
    """(your rolls' share of the fight, the skill you walk with, the build) with the fight's own rolls `fight` a second."""
    from builder.search import assumptions
    from tests.test_map4_roll_rate import fake_build

    texts = [*KAOM, *lines]
    build = fake_build({"_boss": bosses.DEFAULT}, gems=gems, lines=texts, pace=pace)
    inner = build.call
    build.call = lambda what, **kw: {"input": {"conditionStationary": stationary}} if what == "getConfig" else inner(what, **kw)
    monkeypatch.setattr(assumptions, "fight_rolls", lambda b: (fight, 5.0, "the fight's"))
    monkeypatch.setattr(assumptions, "map_walk", lambda b: (1.0, 0.5, "half the clear is spent walking"))
    return (*assumptions.mountain_moves(build, texts, SimpleNamespace(name=name), set(types), False, place), build)


def test_the_rolls_the_fight_makes_you_take_spend_the_pressure(monkeypatch):
    own, walks, _ = _moves(monkeypatch)
    assert own == pytest.approx(0.2 * 0.75) and walks == ""
    rate, how, row = parse7_lines.mountain_rate(KAOM, False, 0.0, own, walks)
    assert rate == pytest.approx(5 * 0.15) and "your dodge rolls" in how and row == pytest.approx(20 / 9)
    assert parse7_lines.mountain_rate(KAOM, False, 0.3, own)[0] == pytest.approx(1.5)  # (rolls the models charge: not twice)
    assert parse7_lines.mountain_rate(KAOM, True, 0.0, own, "Spark")[0] == 0.0  # (walking all fight still banks nothing)


def test_a_skill_used_while_moving_walks_round_the_boss_for_free(monkeypatch):
    from builder.search import assumptions

    walker = {"UsableWhileMoving"}
    own, walks, build = _moves(monkeypatch, "Lightning Bolt", walker)
    rate, how, row = parse7_lines.mountain_rate(KAOM, False, 0.0, own, walks)
    assert walks == "Lightning Bolt" and rate == pytest.approx(row) == pytest.approx(20 / 9)
    assert "walking round the boss while you use Lightning Bolt" in how
    assert assumptions.mountain_pace(build) == 0.0  # (nothing left to choose)
    # a line that keeps you standing, or a channel: not free, so the search weighs it
    for types, lines in ((walker, [STAND]), (walker | {"Channel"}, [])):
        own, walks, build = _moves(monkeypatch, "Lightning Bolt", types, lines)
        assert walks == "" and assumptions.mountain_pace(build) == pytest.approx(0.75 * 9 / 4)
    assert _moves(monkeypatch, "Lightning Bolt", walker, [STAND], stationary=False)[1] == "Lightning Bolt"


def test_moving_on_purpose_is_offered_and_costs_nothing_until_it_is_chosen(monkeypatch):
    from builder.search import assumptions

    main = SimpleNamespace(name="Shred")
    best = 0.75 * 9 / 4
    _, _, build = _moves(monkeypatch)
    assert assumptions.roll_paces(build) == [round(assumptions.mountain_pace(build), 3)] == [pytest.approx(best, abs=1e-3)]
    assert assumptions.roll_pace_charge(build, main, KAOM) == ([], []) and getattr(build, assumptions.ROLL_PACE_OFFERED)
    own, _, build = _moves(monkeypatch, pace=round(best, 3))
    assert own == pytest.approx(4 / 9, abs=1e-3)
    mods, _ = assumptions.roll_pace_charge(build, main, KAOM)
    # (past the fight's own rolls; the walk between packs isn't taken off: slams there hit no one)
    assert -mods[0]["scale"] / 100 == pytest.approx(4 / 9 - 0.15, abs=1e-3)
    # out of reach, or rolls enough already: not offered
    assert assumptions.mountain_pace(_moves(monkeypatch, place=(5.0, 2.3))[2]) == 0.0
    assert assumptions.mountain_pace(_moves(monkeypatch, fight=0.7)[2]) == 0.0
    # beside another line that rolls feed, it is one more pace, and the default stays
    _, _, build = _moves(monkeypatch, gems=("Cast on Dodge",))
    assert round(assumptions.mountain_pace(build), 3) in assumptions.roll_paces(build) and 1.0 in assumptions.roll_paces(build)
    assert assumptions.roll_pace_charge(build, main, KAOM)[0]
    monkeypatch.setattr(assumptions, "MOUNTAIN_MOVES", False)
    assert _moves(monkeypatch, "Lightning Bolt", {"UsableWhileMoving"})[:2] == (0.0, "")


def test_the_search_moves_only_where_the_slams_are_worth_more(monkeypatch):
    from builder.search import assumptions, inner

    def run(still, moving):
        objective = SimpleNamespace(dps=lambda stats: build.score)
        build = SimpleNamespace(objective=objective, score=0.0, stats={}, call=lambda *a, **k: {"lines": []}, groups=lambda: [])
        setattr(build, assumptions.ROLL_PACE_OFFERED, True)
        setattr(build, assumptions.MOUNTAIN_PACE, 1.6875)
        search = inner.Search.__new__(inner.Search)
        search.build, search.play_notes = build, {}

        def settle():
            build.score = still if getattr(objective, assumptions.ROLL_PACE, None) is None else moving
            return True
        monkeypatch.setattr(search, "settle", settle, raising=False)
        search.choose_roll_pace()
        return getattr(objective, assumptions.ROLL_PACE), search.play_notes[assumptions.ROLL_PACE]

    pace, note = run(100.0, 140.0)
    assert pace == pytest.approx(1.6875, abs=1e-3) and note["label"].startswith("Move on purpose") and note["value"] == "140 DPS"
    pace, note = run(100.0, 80.0)
    assert pace is None and note["label"].startswith("Don't move on purpose") and note["value"] == "100 DPS"
    assert "Without it: 100 DPS; with it: 80 DPS" in note["basis"] and "every 2 s" not in note["basis"]
