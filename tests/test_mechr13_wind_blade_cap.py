"""(MECHR13, RESEARCH120 B21, HIGH) Every Wind Blade source on the main skill shares the one 10-per-target cap."""
import pytest

from builder import rules10
from builder.search import mechr1

ROW = {"TotalDPS": 1000.0, "AverageHit": 1000.0, "CritChance": 0.0, "PhysicalHitAverage": 1000.0,
       "PhysicalCritAverage": 2000.0}  # (1 hit a second)
UNIQUE = "Hits which inflict Wind Blades on Unique targets inflict +12 Wind Blades"


def test_slow_hits_cap_the_summed_blades_at_ten():
    each = mechr1.WIND_BLADE_STORED * 1000.0
    slow = 0.25  # (a hit every 4 s: each hit's blades go off alone)
    assert mechr1.wind_blade_dps(slow, 13.0, 1000.0) == pytest.approx(slow * 10 * each)
    assert mechr1.wind_blade_dps(slow, 3.0, 1000.0) == pytest.approx(slow * 3 * each)


def test_fast_hits_cycle_on_the_one_pool():
    # support 1 + Slicing Winds 1 at 1 hit/s: 2 blades/s fill 10 in 5 s, + 2 s delay
    each = mechr1.WIND_BLADE_STORED * 1000.0
    assert mechr1.wind_blade_dps(1.0, 2.0, 1000.0) == pytest.approx(10 * each / 7.0)
    # the same 2 a hit from the support alone gives the same DPS: one pool, not one per source
    assert mechr1.wind_blade_dps(1.0, 1.0 + 1.0, 1000.0) == mechr1.wind_blade_dps(1.0, 2.0, 1000.0)


def test_model_sums_support_unique_and_slicing_under_one_cap(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    slow = {**ROW, "TotalDPS": 250.0}  # (0.25 hits a second)
    mods, notes = mechr1.wind_blade_model("Sword Slash", True, 1.0 + 1.0, [UNIQUE], slow, slicing_up=1.0)
    capped = mechr1.wind_blade_dps(0.25, 10.0, 1000.0)
    assert mods[0]["value"] == pytest.approx(100 * capped / 250.0)
