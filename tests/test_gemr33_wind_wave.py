"""GEMR33 (ROLES7 / MECHR41, the manager 18 Dec 13:50 item 1; an UNDERCOUNT): Slicing Winds' Wind Wave hit from the
bridge's useRates row of the granted skill, whose fields (POE2T33136) are MainHand.AverageHit / speed / TotalDPS."""
import pytest

from builder.search import r10_gemr1 as g


def test_the_granted_rows_fields():
    row = {"MainHand.AverageHit": 22.29105, "hitChanceUse": 76, "speed": 0.972758194, "TotalDPS": 16.479689170676}
    assert g.wind_wave_hit(row) == pytest.approx(22.29105 * 0.76)  # (= PoB's AverageDamage 16.94)
    assert g.wind_wave_hit({"speed": 0.972758194, "TotalDPS": 16.479689170676}) == pytest.approx(16.94, rel=1e-3)
    # (the old fallback cut TotalDPS / Speed by hit chance again: not any more)
    assert g.wind_wave_hit({"Speed": 1.0, "TotalDPS": 10.0, "HitChance": 50}) == pytest.approx(10.0)
    assert g.wind_wave_hit({"AverageHit": 30.0, "HitChance": 50}) == pytest.approx(15.0)
    assert g.wind_wave_hit({}) == 0.0 and g.wind_wave_hit(None) == 0.0
