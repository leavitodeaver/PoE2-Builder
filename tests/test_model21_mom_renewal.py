"""R10 MODEL21 (the manager 12 Dec 11:14, THE LAUNCH BLOCKER): the casts' Mana under Mind over Matter with the boss's
hits random in time (recovery.mom_cast_mana): never 0 while income is left, half a cost a hit for a large income, at
most the income. Pure."""
from __future__ import annotations

import math

import pytest

from builder.search import recovery


def test_never_zero_while_income_is_left():
    for income, cost, hits in ((41.4, 45.0, 1.70), (50.3, 70.0, 1.84), (26.1, 114.0, 1.96), (5.0, 300.0, 2.0)):
        got = recovery.mom_cast_mana(income, cost, hits, 10 * cost)
        assert 0 < got < income
        assert got == pytest.approx(cost * hits / math.expm1(hits * cost / income))


def test_a_large_income_tends_to_half_a_cost_a_hit():
    got = recovery.mom_cast_mana(10000.0, 20.0, 1.5, 500.0)
    assert got == pytest.approx(10000.0 - 1.5 * 20.0 / 2, rel=1e-3)


def test_small_hits_take_their_expected_part_and_edge_cases():
    assert recovery.mom_cast_mana(100.0, 20.0, 1.0, 5.0) == pytest.approx(100.0 - (5.0 - 25.0 / 40.0))
    assert recovery.mom_cast_mana(0.0, 20.0, 1.0, 50.0) == 0.0
    assert recovery.mom_cast_mana(100.0, 0.0, 1.0, 50.0) == 100.0
    assert recovery.mom_cast_mana(100.0, 20.0, 0.0, 50.0) == 100.0
    assert recovery.mom_cast_mana(0.001, 1000.0, 3.0, 5000.0) == 0.0  # (the exponent past 700: no overflow)


def test_an_ignite_part_of_the_time_leaves_the_casts_the_gaps():
    """(R10 MODEL21; the manager 10:32 (1)) bt2's figures: 41.4 Mana/s, cost 45, 1.70 hits/s, 110/s of the boss's Ignite
    through Mind over Matter on average. Charged in full all fight it leaves nothing; Ignited 40% of the fight (275/s
    while it burns), the casts get the gaps' income."""
    flat = recovery.mom_cost_drain(800.0, 41.4, 45.0, 1.70, 110.0)
    assert flat == (pytest.approx(110.0), True)  # (the steady drain past the income, in full: nothing for the casts)
    taken, bound = recovery.mom_cost_drain(800.0, 41.4, 45.0, 1.70, 110.0, burst=(110.0, 0.4))
    casts = 0.6 * recovery.mom_cast_mana(41.4, 45.0, 1.70, 800.0 / 1.70)
    assert bound and taken == pytest.approx(41.4 - casts) and casts > 0
    # an Ignite all fight (u = 1) or none: the steady reading
    assert recovery.mom_cost_drain(800.0, 41.4, 45.0, 1.70, 110.0, burst=(110.0, 1.0)) == flat
