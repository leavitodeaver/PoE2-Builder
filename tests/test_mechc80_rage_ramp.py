"""MECHC80 (RESEARCH74's R74-5; conditions.RAGE_RAMP's note): a steady Rage build climbs to its maximum at the fight's
start (and after long breaks); Sudden Infuriation's fills end a climb early. OFF by default."""
import pytest

from builder.search import conditions as C


def test_deficit_without_fills_is_the_triangle():
    assert C.ramp_deficit(30.0, 3.0, 0.0) == pytest.approx(30 * 30 / (2 * 3))
    # cut by the fight: 5 s of a 10 s climb
    assert C.ramp_deficit(30.0, 3.0, 0.0, 5.0) == pytest.approx(30 * 5 - 3 * 25 / 2)


def test_fills_shrink_the_deficit_and_tend_to_the_triangle():
    plain = C.ramp_deficit(30.0, 3.0, 0.0)
    assert C.ramp_deficit(30.0, 3.0, 0.2) < plain
    assert C.ramp_deficit(30.0, 3.0, 1e-9) == pytest.approx(plain, rel=1e-6)
    assert C.ramp_deficit(30.0, 3.0, 1e6) == pytest.approx(0.0, abs=1e-3)


def stats(fill=0.0, own=0.0):
    return {"MaximumRage": 30.0, "_fight_on": 20.0, "_rage_steady": (3.0, 5.0, 4.0, False),
            C.RAGE_FILL_ON_HIT_KEY: fill, "_rage_own_events": own}


def test_off_by_default_and_off_for_unsteady_builds():
    found = (30.0, "basis")
    assert C._rage_ramp(found, stats()) == found if not C.RAGE_RAMP else True
    assert C._rage_ramp(found, {**stats(), "_rage_steady": None}, on=True) == found
    assert C._rage_ramp((20.0, "b"), stats(), on=True) == (20.0, "b")  # not at the maximum: the box's own reading


def test_on_the_fight_start_climb_lowers_held_and_fills_raise_it_back(monkeypatch):
    monkeypatch.setattr(C, "lapse_events", lambda name: ((), None, ""))
    plain = C._rage_ramp((30.0, "b"), stats(), on=True)
    assert plain[0] == pytest.approx(30 - 150 / 20)
    filled = C._rage_ramp((30.0, "b"), stats(fill=0.2, own=1.5), on=True)
    assert plain[0] < filled[0] < 30
    assert "without them 22.5 held" in filled[1]


def test_a_long_break_adds_a_climb(monkeypatch):
    monkeypatch.setattr(C, "lapse_events", lambda name: (((9.0, "gate"),), None, "gates"))
    found = C._rage_ramp((30.0, "b"), stats(), on=True)
    # the break loses (9 - 4) x 5 = 25 Rage: a second climb of 25 at 3/s
    assert found[0] == pytest.approx(30 - (150 + 25 * 25 / 6) / 20)
