"""MECHC81 (RESEARCH75's R75-1; conditions.RAGE_RAMP's note): the Rage climb is ON by default, and the fight's start climb
begins at the build's own pre-fight Rage (regeneration through the walk-in, a Raging Cry or Life Flask press as the
boss appears), 0 for most builds."""
import pytest

from builder.search import conditions as C


def stats(**more):
    return {"MaximumRage": 30.0, "_fight_on": 20.0, "_rage_steady": (3.0, 5.0, 4.0, False), **more}


def test_on_by_default():
    assert C.RAGE_RAMP


def test_no_prefight_source_climbs_from_zero(monkeypatch):
    monkeypatch.setattr(C, "lapse_events", lambda name: ((), None, ""))
    found = C._rage_ramp((30.0, "b"), stats(), on=True)
    assert found[0] == pytest.approx(30 - 150 / 20)
    assert "from 0 (no pre-fight Rage source" in found[1]


def test_prefight_rage_shortens_the_start_climb(monkeypatch):
    monkeypatch.setattr(C, "lapse_events", lambda name: ((), None, ""))
    found = C._rage_ramp((30.0, "b"), stats(_rage_prefight=(12.0, "x")), on=True)
    # a climb of 18 at 3/s: 18 x 6 / 2 = 54 Rage-seconds below the maximum
    assert found[0] == pytest.approx(30 - 54 / 20)
    full = C._rage_ramp((30.0, "b"), stats(_rage_prefight=(99.0, "x")), on=True)
    assert full[0] == pytest.approx(30.0)


def test_prefight_sources():
    s = {"MaximumRage": 30.0, "_raging_cry": [("Infernal Cry", 0.1, 8.0, "said")]}
    start, how = C._rage_prefight(["Gain 5 Rage when you use a Life Flask", "Gain 3 Rage on Melee Hit"], s, 0.0)
    assert start == pytest.approx(13.0) and "Raging Cry" in how and "Life Flask" in how
    # regeneration through the walk-in, capped at the maximum
    start, how = C._rage_prefight([], {"MaximumRage": 30.0}, 1.0)
    assert start == pytest.approx(min(30.0, C.RAGE_WALK_IN))
    assert C._rage_prefight([], {"MaximumRage": 30.0}, 5.0)[0] == pytest.approx(30.0)
    # gains on Hit are the climb itself, not a start
    assert C._rage_prefight(["Gain 3 Rage on Melee Hit"], {"MaximumRage": 30.0}, 0.0) == (0.0, "")
