"""MECHB91: an Infused Ball Lightning's slow (RESEARCH82 R82-11): linear on the base speed, a compounding row. Pure."""
import math

import pytest

from builder.search import models


def test_linear_slow_stops_at_4_s_after_8_m_at_base_speed_and_sooner_when_slowed():
    s = models.BALL_LIGHTNING_INFUSED_SLOW
    assert models.ball_position(10.0, 4.0, s) == pytest.approx(8.0)
    # a ball at half speed loses the same 1 m/s a second: as a share of its own speed, twice as much; stops at 2 s, 2 m
    slow = s * models.BALL_LIGHTNING_SPEED / 2.0
    assert models.ball_position(10.0, 2.0, slow) == pytest.approx(2.0)


def test_compounding_never_quite_stops():
    s = models.BALL_LIGHTNING_INFUSED_SLOW
    far = 4.0 / -math.log(0.75)
    assert models.ball_position(1.0, 4.0, s, True) == pytest.approx(4.0 * 0.25 / -math.log(0.75))
    assert models.ball_position(100.0, 4.0, s, True) == pytest.approx(far, rel=1e-6)
    assert models._ball_time_at(far + 0.1, 4.0, s, True) == math.inf
    t = models._ball_time_at(5.0, 4.0, s, True)
    assert models.ball_position(t, 4.0, s, True) == pytest.approx(5.0)


def test_the_note_shows_the_compounding_row():
    main = models.Skill(models.BALL_LIGHTNING, 1, spell=True)
    stats = {"Speed": 1.0, "AreaOfEffectRadius": 18, "ProjectileSpeedMod": 1.0}
    _, notes = models.ball_lightning_model(main, stats, 0.5, "the boss's 0.5 m", 5.0, (0.5, "half"))
    assert "compounding (25% of its current speed a second) x" in notes[0]["basis"]
