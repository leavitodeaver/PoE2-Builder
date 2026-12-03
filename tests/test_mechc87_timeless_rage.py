"""MECHC87: a Timeless jewel's outcome line with a Rage reader that weighs "at maximum Rage" lines (SYNERGY2's crash:
rage_held unpacked two values from _rage_held's four since 8fbb3562)."""
from __future__ import annotations

import pytest

from builder.search import conditions as c

COST = "Pounce" + c.RAGE_COST_KEY
RAGE3 = "Supported Skills have signficantly higher Attack speed while you or supported minion are not at maximum Rage."
OUTCOME = "Timeless outcome 2.353%: Vorana's Fury [1 Rage on Melee Hit]"
BASE = {"MaximumRage": 95, "RageRegenRecovery": 3.8, "_rage_spend": {COST: 1.5}, "_rage_cost_each": {COST: 3.0},
        "_main_types": {"Melee", "Attack"}, "_main_skill": "X", "Speed": 2.0, "HitChance": 100}


def test_a_timeless_outcome_with_a_weighed_rage_reading_does_not_crash_and_stays_weighed():
    plain = c.rage_held([RAGE3], dict(BASE))
    assert len(plain) == 4  # (the reading the crash came from: the "at maximum Rage" line weighed, MECHC63)
    got = c.rage_held([RAGE3, OUTCOME], dict(BASE))
    assert "Timeless jewel" in got[1] and "weighed over the outcomes" in got[1]
    # the Condition's own unpacking (Conditions.resolve: value, basis, *share)
    value, basis, *share = c.CONDITIONS_BY_VAR["multiplierRage"].value_fn([RAGE3, OUTCOME], dict(BASE)) \
        if hasattr(c, "CONDITIONS_BY_VAR") else got
    assert value == 95
    if share:  # weighed: the top for its share, the box below for the rest, the mix's mean kept
        top, off = value, share[1]
        assert 0 < share[0] < 1 and off < 95
        mean = float(basis.split("(mean ")[1].split(")")[0])
        assert share[0] * top + (1 - share[0]) * off == pytest.approx(mean, abs=1.0)  # (the box below is whole Rage)


def test_the_outcome_mix_weighs_each_reading_at_its_chance():
    # without the outcome: 95 for 60% of the time, 90 below; with it (10%): 95 all the time
    got = c.rage_outcome_weighed([(0.9, (95.0, "a", 0.6, 90.0)), (0.1, (95.0, "b"))], 94.0, "n")
    assert got[0] == 95 and got[2] == pytest.approx(0.9 * 0.6 + 0.1) and got[3] == 90
    # both readings at the top all the time: plain
    assert c.rage_outcome_weighed([(0.5, (95.0, "a")), (0.5, (95.0, "b"))], 95.0, "n")[:1] == (95.0,)
    assert len(c.rage_outcome_weighed([(0.5, (95.0, "a")), (0.5, (95.0, "b"))], 95.0, "n")) == 2
    # rarely at the top (under SWITCH_ON): the level below alone
    low = c.rage_outcome_weighed([(0.97, (40.0, "a")), (0.03, (95.0, "b", 0.5, 60.0))], 41.0, "n")
    assert len(low) == 2 and low[0] < 95 and "alone" in low[1]


def test_a_timeless_outcome_without_at_maximum_lines_keeps_the_plain_average():
    stats = {"MaximumRage": 30, "_main_types": {"Melee", "Attack"}, "_main_skill": "X", "Speed": 2.0, "HitChance": 100}
    got = c.rage_held([OUTCOME], dict(stats))
    assert len(got) == 2 and 0 < got[0] < 30
