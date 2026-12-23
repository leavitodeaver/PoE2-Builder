"""SEARCHB50 row 11 (FRESH1's D60): a Config input at 0 that the exported code leaves out is the same input, not a lost one
(PoB saves an input only where it differs from its default). Rage at 0 made a build "not met"."""

from __future__ import annotations

import pytest

from builder.search.inner import lost_inputs


@pytest.mark.parametrize("value", [0, 0.0, "", False])
def test_an_input_at_nothing_that_the_code_leaves_out_is_not_lost(value):
    assert lost_inputs({"multiplierRage": value}, {}, {}) == []


def test_an_input_with_a_value_is_lost_when_the_code_leaves_it_out():
    assert lost_inputs({"multiplierRage": 30, "conditionFullLife": True}, {}, {}) == ["conditionFullLife", "multiplierRage"]


def test_a_zero_where_pobs_default_is_not_zero_is_lost():
    assert lost_inputs({"enemyFireResist": 0}, {}, {"enemyFireResist": 50}) == ["enemyFireResist"]


def test_an_input_at_pobs_own_default_is_not_lost():
    assert lost_inputs({"enemyFireResist": 50}, {}, {"enemyFireResist": 50}) == []


def test_an_input_the_code_holds_at_another_value_is_lost():
    assert lost_inputs({"multiplierRage": 0}, {"multiplierRage": 10}, {}) == ["multiplierRage"]
    assert lost_inputs({"multiplierRage": 0}, {"multiplierRage": 0}, {}) == []
