"""R10 MECHBB4 (MECH-B2): the MECHB2 queue's 1.0 rows and RESEARCH101's R101-66..69 readings, each with its 0.5 path."""
from __future__ import annotations

import pytest

from builder.search import models


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


# ---- R101-66: Shattering Roar deals no damage without a Frozen target (HIGH) ----
def test_r101_66_roar_hits_only_through_a_freeze(rules10):
    roar = {"AverageDamage": 1000.0, "Cooldown": 8.0}
    assert models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.0, "", 20)[0] == 0.0
    dps, _, notes = models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.25, "", 20)
    assert dps == pytest.approx(1000 * 815 / 470 * 0.25 / 3.0)  # only the Frozen share of the presses
    basis = notes[0]["basis"]
    assert "R101-66" in basis and "UNVERIFIED reading of 'Consuming" not in basis


# ---- R101-69: Earthshatter's pillars 6 / 7 / 8 / 9 at levels 7-11 / 12-15 / 16-19 / 20 (MEDIUM-LOW) ----
@pytest.mark.parametrize("level, pillars", [(7, 6), (11, 6), (12, 7), (15, 7), (16, 8), (19, 8), (20, 9), (21, 9), (3, 6)])
def test_r101_69_earthshatter_pillars_by_level(rules10, level, pillars):
    assert models.earthshatter_1_0(6, 6.0, level)[0] == pillars


def test_r101_69_earthshatter_0_5_keeps_six(rules05):
    assert models.earthshatter_1_0(6, 6.0, 20)[:2] == (6, 6.0)
