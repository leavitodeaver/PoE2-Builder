"""REWORK1 (12 Dec 2026): the 1.0 gem reworks PoB's 1.0 data counts nothing for, or wrongly (models.py's REWORK1
section). Pure: no PoB."""
import math

import pytest

from builder.search import assumptions, models
from builder.search.models import Skill


class FakeBuild:
    """build.call("activeSkills", supportStats=...) with fixed rows."""

    def __init__(self, rows):
        self.rows = rows

    def call(self, what, **kw):
        assert what == "activeSkills"
        return {"skills": self.rows}


# --- Chain I-III: "less Hit damage after Chaining" --------------------------------------------------------------------

def test_chain_after_factor_reads_the_1_0_stat_or_0_5s():
    assert models.chain_after_factor({models.CHAIN_AFTER_STAT_10: -30}, True)[0] == pytest.approx(0.7)
    assert models.chain_after_factor({models.CHAIN_HIT_STAT_05: -50}, True)[0] == pytest.approx(0.5)
    assert models.chain_after_factor({models.CHAIN_AFTER_STAT_10: -40}, False) == (1.0, "")  # 0.5 rules: PoB has it
    assert models.chain_after_factor({}, True) == (1.0, "")


def test_chain_after_10_follows_the_rules_and_the_skill(monkeypatch):
    rows = [{"name": "Rolling Magma", "supportStats": {models.CHAIN_AFTER_STAT_10: -30}},
            {"name": "Spark", "supportStats": {}}]
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert assumptions.chain_after_10(FakeBuild(rows), "Rolling Magma")[0] == pytest.approx(0.7)
    assert assumptions.chain_after_10(FakeBuild(rows), "Spark") == (1.0, "")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert assumptions.chain_after_10(FakeBuild(rows), "Rolling Magma") == (1.0, "")


def test_rolling_magma_chained_bounces_keep_chains_penalty_not_the_first_impact():
    magma = Skill("Rolling Magma", attack=True)
    # test_covp2's case: impacts k = 0 and 1 reach (x(1 + 1.1) before); k = 1 is chained: 1 + 1.1 x 0.7
    plain = models.rolling_magma_model(magma, 3, 10.0, 1.4, 1.5)[0][0]["value"]
    mods, notes = models.rolling_magma_model(magma, 3, 10.0, 1.4, 1.5, after_chain=0.7, after_how="Chain I")
    assert math.isclose(plain, 110.0, abs_tol=1e-3)
    assert math.isclose(mods[0]["value"], 100 * (1 + 1.1 * 0.7 - 1), abs_tol=1e-3)
    assert "each chained impact x0.70 (Chain I)" in notes[0]["basis"]
    # one impact reaching: nothing chained, nothing changes
    assert models.rolling_magma_model(magma, 3, 0.0, 0.2, 0.5, after_chain=0.7)[0] == []


def test_shockchain_rod_waves_keep_chains_penalty():
    sc = Skill(name="Shockchain Arrow")
    plain = models.added_total(models.shockchain_rod_model(sc, 1.0, 3, 5000.0, 2000.0, "t")[0])
    mods, notes = models.shockchain_rod_model(sc, 1.0, 3, 5000.0, 2000.0, "t", after_chain=0.5, after_how="Chain II")
    assert models.added_total(mods) == pytest.approx(plain * 0.5)
    assert "x0.50, Chain II" in notes[0]["basis"]
