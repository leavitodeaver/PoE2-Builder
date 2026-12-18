"""MECHR20: Commandments of Silence's "1% Increased Chaos Damage per Darkness spent in the last 8 seconds up to 30%"
from the build's own Ambushes (stealth.darkness_spent_lines): the Darkness each spends, one every `cycle` s."""
from __future__ import annotations

from builder.preview import stealth

LINE = "1% Increased Chaos Damage per Darkness spent in the last 8 seconds up to 30%"


def _value(darkness: float, cycle: float) -> float:
    mods, notes = stealth.darkness_spent_lines([LINE], darkness, cycle)
    assert len(notes) == 1
    return mods[0]["scale"] if mods else 0.0


def test_no_line_nothing():
    assert stealth.darkness_spent_lines(["other"], 10, 4) == ([], [])


def test_no_darkness_or_no_ambush_is_zero():
    assert _value(0, 4) == 0.0 and _value(10, 0) == 0.0


def test_one_ambush_in_each_window():
    assert abs(_value(10, 8) - 10.0) < 1e-9  # (q = 1: always one Ambush in the last 8 s)
    assert abs(_value(10, 16) - 5.0) < 1e-9  # (q = 0.5: half the time one, half none)


def test_capped_per_count():
    # q = 8 / 3 = 2.67: 2 Ambushes 1/3 of the time (24, under the cap), 3 the rest (36 -> 30)
    assert abs(_value(12, 3) - (24 / 3 + 30 * 2 / 3)) < 1e-9


def test_a_line_without_skill_scope():
    mods, _ = stealth.darkness_spent_lines([LINE], 10, 8)
    assert mods[0]["line"] == "1% increased Chaos Damage" and "skill" not in mods[0]
