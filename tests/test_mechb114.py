"""MECHB114: engine-free tests (TRAIN 168 rebase: MECHB107's pre-mitigation crit reading on a shield attack's hand)."""
import pytest

from builder.search import models


def test_premit_reads_the_offhand_of_a_shield_attack(monkeypatch):
    # (RAMP12 x MECHB107) a shield attack hits with the OFF hand only: its pre-mitigation crit is OffHand.<Type>StoredCritAvg
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", True)
    stats = {"OffHand.PhysicalStoredHitAvg": 2_500.0, "OffHand.PhysicalStoredCritAvg": 6_000.0,
             "OffHand.PhysicalHitAverage": 2_000.0, "OffHand.PhysicalCritAverage": 5_000.0}
    typed, premit = models.premit_averages(stats)
    assert premit
    assert typed["Physical"] == pytest.approx((2_500.0, 6_000.0))
