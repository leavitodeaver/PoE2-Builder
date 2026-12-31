"""RAMP4 family 13: 'You Froze / Chilled / Ignited / Shocked an Enemy Recently' over the real fight (family 4's window,
the boss's applications since the fight's start; a Freeze after a whole bar). Pure: no PoB."""
import pytest

from builder.search import conditions, fight_ramp, models


def test_the_applied_recently_boxes_join_family_4():
    for var in conditions.APPLIED_RECENTLY:
        assert fight_ramp.HIT_WINDOW_BOXES[var] == fight_ramp.RECENTLY


def test_ignited_recently_ramps_from_the_first_hit():
    reader = conditions._applied_recently("conditionIgnitedEnemyRecently")
    stats = {"Speed": 1.0, "HitChance": 100, "IgniteChancePerHit": 5}
    mean, steady = fight_ramp.window_fight_share(reader, [], stats, fight_ramp.RECENTLY, 2.0)
    assert steady == pytest.approx(1 - 0.55 ** 4)  # (FIX1, U324: 5% a hit + the 40% that stands on him, 8 s x 5%)
    assert mean < steady - 0.1  # (a 2 s fight: at most 2 hits in the window)
    long, _ = fight_ramp.window_fight_share(reader, [], stats, fight_ramp.RECENTLY, 400.0)
    assert long == pytest.approx(steady, abs=0.01)


def test_froze_recently_waits_for_the_first_bar(monkeypatch):
    monkeypatch.setattr(fight_ramp, "first_fill", lambda stats, ailment: 3.0)
    monkeypatch.setattr(models, "immobilise_period", lambda stats, ailment: 10.0)
    mean, how = fight_ramp.froze_recently_mean({}, 4.0, 5.0)
    assert mean == pytest.approx(2.0 / 5.0) and "3.00 s in" in how  # (covered 3-5 s of a 5 s fight)
    monkeypatch.setattr(fight_ramp, "first_fill", lambda stats, ailment: float("inf"))
    assert fight_ramp.froze_recently_mean({}, 4.0, 5.0) is None
