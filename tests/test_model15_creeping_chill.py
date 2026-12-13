"""MODEL15 (GAP3, line 1221): Creeping Chill's 1.0 ground damage over time, PoB's one-instance TotalDot x the share of the
fight the boss stands in a Creeping Chill ground (models.creeping_chill_dot_model)."""
from __future__ import annotations

import pytest

from builder.search import models


def test_pobs_all_fight_dot_goes_to_the_grounds_share():
    dps, notes = models.creeping_chill_dot_model([("group 2", 400.0), ("group 3", 250.0)], 0.35, "2 grounds")
    assert dps == pytest.approx(140.0)  # (the strongest group's, grounds don't stack)
    assert notes[0]["full_dps"] == {models.CREEPING_CHILL_SKILL: 0.0} and "35%" in notes[0]["basis"]


def test_no_damage_on_this_pob_data_is_0_and_said():
    dps, notes = models.creeping_chill_dot_model([("group 2", 0.0)], 0.5, "x")
    assert dps == 0.0 and "UNDERCOUNT" in notes[0]["basis"]
    assert models.creeping_chill_dot_model([], 0.5, "x") == (0.0, [])


def test_the_share_is_clamped():
    assert models.creeping_chill_dot_model([("g", 100.0)], 1.7, "x")[0] == pytest.approx(100.0)
