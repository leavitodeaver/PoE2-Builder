"""MECHR34 (an OVERCOUNT): "Intimidate enemies in your Presence on kill" (Weapon Mastery: Determination) was read as an
always-on Presence debuff; now its "on kill" event is read (the build's kills), gated by the boss in your Presence."""
import pytest

from builder.search import conditions as c

VAR = "conditionEnemyIntimidated"
LINE = "Intimidate enemies in your Presence on kill"


def _up(text, kills, presence):
    return c._debuff_source(text, VAR, [text], {"_kills": (kills, kills, "adds"), "Speed": 1.0,
                                                "PresenceRadius": presence})[0]


def test_no_kills_no_intimidate_even_in_presence():
    assert _up(LINE, 0.0, 400.0) == 0.0


def test_kills_in_presence_intimidate():
    assert _up(LINE, 0.5, 400.0) == pytest.approx(1.0)
    assert 0.0 < _up(LINE, 0.1, 400.0) < 1.0


def test_kills_outside_presence_nothing():
    assert _up(LINE, 0.5, 0.0) == 0.0


def test_plain_presence_aura_unchanged():
    assert _up("Enemies in your Presence are Intimidated", 0.0, 400.0) == 1.0
    assert _up("Enemies in your Presence are Intimidated", 0.0, 0.0) == 0.0
