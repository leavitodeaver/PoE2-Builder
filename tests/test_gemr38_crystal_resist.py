"""GEMR38 (FIXUP6 L272 (a) / FIXUP5 L268, an UNDERCOUNT): an Ice Crystal explosion's Impale stores its Cold part BEFORE
the boss's Cold resistance, from the bridge's opt-in setRates resistMult (fixup-2 c409d4f24). Pure."""
import inspect

import pytest

from builder.search import assumptions, models


def test_the_resist_factor_lifts_the_cold_part():
    row = {"ColdHitAverage": 300.0, "ColdCritAverage": 300.0, "CritChance": 0.0, "PhysicalHitAverage": 50.0,
           "PhysicalCritAverage": 50.0, "AverageDamage": 350.0}
    assert models.crystal_impale_hit(row, True)[0] == pytest.approx(350.0)  # (no factor: after resistance, as before)
    hit, how = models.crystal_impale_hit({**row, "resistMult": {"Cold": 0.6}}, True)
    assert hit == pytest.approx(300.0 / 0.6 + 50.0) and "resistance factor 0.600" in how
    assert models.crystal_impale_hit({**row, "resistMult": {"Cold": 0.6}}, False)[0] == pytest.approx(50.0)


def test_the_reader_asks_for_the_cold_factor():
    src = inspect.getsource(assumptions)
    assert '"resistMult": {"types": ["Cold"]}' in src
