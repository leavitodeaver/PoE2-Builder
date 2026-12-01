"""BANK3: the labelled gaps read (Walking Calamity's buff at the opening Rage climb, ...)."""

import pytest

from builder.search import bosses, conditions


def test_boosted_climb_matches_the_triangles():
    assert conditions.ramp_deficit_boosted(30, 2, 0.1, 60, 0, 10) == conditions.ramp_deficit(30, 2, 0.1, 60)
    # (no fill: a 30-Rage climb at 2 + 5 a second ends inside the buff: 30^2 / (2 x 7))
    assert conditions.ramp_deficit_boosted(30, 2, 0.0, None, 5, 10) == pytest.approx(30 * 30 / 14)
    # (100 Rage: 10 s at 7/s (650 Rage-seconds), then 30 left at 2/s (225))
    assert conditions.ramp_deficit_boosted(100, 2, 0.0, None, 5, 10) == pytest.approx(875.0)
    assert conditions.ramp_deficit_boosted(100, 2, 0.2, 60, 5, 10) < conditions.ramp_deficit(100, 2, 0.2, 60)


def test_calamity_start_needs_uses_and_glory_that_survives_the_gap():
    assert conditions.calamity_start({"_boss": "The King in the Mists"}) == (0.0, "")  # (no Walking Calamity uses)
    seconds, how = conditions.calamity_start({"_calamity_up": (0.3, ""), "_boss": "The King in the Mists"})
    assert seconds == 10.0 and "first targetable moment" in how  # (the King's 5 + 2 s keeps 50 Glory)
    seconds, how = conditions.calamity_start({"_calamity_up": (0.3, ""), "_boss": bosses.WORST})
    assert seconds == 0.0 and "not read" in how  # (the worst case: the Raven's 49 s empties it)


def test_aberration_walk_row_refills_before_the_gap():
    from builder.search import bank

    start = bank.fight_start(bank.charges("Power", 10.0), 3.0, full=3.0, stats={"_boss": "The Aberration"})
    row = dict(start.rows)
    label = next(k for k in row if k.startswith("refilled on the walk's monsters"))
    assert row[label] == 3.0  # (8.5 s after a refill keeps 10 s charges)
    assert start.value == 0.0  # (the headline: the 5 s load + 8.5 s = 13.5 s outlasts 10 s)
