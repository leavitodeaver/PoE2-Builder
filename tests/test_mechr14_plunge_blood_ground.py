"""MECHR14 row 1: Blade Plunge's Blood Ground from Blood Stance (mechr1.plunge_blood_ground), published for the
strongest-ground readers (RESEARCH120 B33: Blood Ground doesn't stack)."""

import pytest

from builder.preview import plunge
from builder.search import mechr1

SETS = [{"label": "Blade Plunge", "TotalDPS": 900.0}, {"label": "Explosion", "TotalDPS": 500.0},
        {"label": "Blood Ground", "TotalDot": 200.0}, {"label": "Sand Disks", "TotalDPS": 50.0}]


def test_no_set_no_reading():
    assert mechr1.plunge_blood_ground([{"label": "Blade Plunge"}], 1.5, 0.5) == (0.0, None, [])


def test_no_blood_stance_zero():
    added, pair, notes = mechr1.plunge_blood_ground(SETS, 1.5, 0.0)
    assert added == 0.0 and pair == (200.0, 0.0, 0.0) and notes == []


def test_uptime_from_blood_share_and_channel():
    n, _ = plunge.best_channel(1.5, 10)
    assert n > 1
    added, pair, notes = mechr1.plunge_blood_ground(SETS, 1.5, 0.4)
    up = 0.4 * (n - 1) / n
    assert pair == pytest.approx((200.0, up, 0.0))
    assert added == pytest.approx(200.0 * up)
    assert notes and notes[0]["entry"] == mechr1.PLUNGE_BLOOD_ENTRY and notes[0]["confidence"] == "LOW"


def test_scored_set_counted_by_pob_is_taken_back():
    # PoB scores the Blood Ground set at full uptime when it's the main's set: only the uptime's share stays
    n, _ = plunge.best_channel(1.5, 10)
    up = 0.4 * (n - 1) / n
    added, pair, _ = mechr1.plunge_blood_ground(SETS, 1.5, 0.4, scored="Blood Ground")
    assert pair == pytest.approx((200.0, up, 200.0))
    assert added == pytest.approx(200.0 * up - 200.0)
    added0, pair0, notes0 = mechr1.plunge_blood_ground(SETS, 1.5, 0.0, scored="Blood Ground")
    assert added0 == pytest.approx(-200.0) and pair0[1] == 0.0 and notes0  # (no Blood Stance: PoB's figure taken out)


def test_share_clamped():
    _, pair, _ = mechr1.plunge_blood_ground(SETS, 1.5, 3.0)
    n, _ = plunge.best_channel(1.5, 10)
    assert pair[1] == pytest.approx((n - 1) / n)
