"""(PARSE10) models.impale_frozen: "Impale Frozen Enemies N times" split by the build's own Freeze (the Impales put on
while the boss is Frozen, at most the 1.0 limit of 20 a Freeze, Extracted by the hits after it)."""
import pytest

from builder.search import models

ROW = {"AverageHit": 100.0, "TotalDPS": 200.0, "CritChance": 0.0, "LedgerImpaleChance": 0, "LedgerImpaleChanceCrit": 0,
       "LedgerImpaleExtract": 1.0, "LedgerImpaleExtractEach": 1.0, "LedgerImpaleEffect": 1.0,
       "PhysicalHitAverage": 100.0, "LedgerImpaleFrozenTimes": 5}


@pytest.fixture(autouse=True)
def rules_10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def test_repeated_freezes_store_at_most_20_each():
    # 2 hits/s; Frozen 20% in 4 s Freezes: 0.05 Freezes/s x min(20, 5 x 2 x 4 = 40) = 1.0 stored/s; Extracted by
    # 80% x 2 = 1.6/s: 1.0/s x 30% x 100 = 30 DPS
    dps, how = models.impale_frozen(ROW, 0.2, None, 4.0)
    assert dps == pytest.approx(30.0) and "at most 20" in how


def test_the_opening_blow_block_stores_20_once_per_entry():
    # one 50 s block (5% of 1000 s): min(20, 5 x 2 x 50) = 20 over the fight: 0.02/s x 30 = 0.6 DPS
    dps, _ = models.impale_frozen(ROW, 0.05, (0.05, "", 4.0, 1000.0, 1), 4.0)
    assert dps == pytest.approx(0.6)
    # two Full-Life entries: two blocks of 25 s, 20 each
    dps, _ = models.impale_frozen(ROW, 0.05, (0.05, "", 4.0, 1000.0, 2), 4.0)
    assert dps == pytest.approx(1.2)


def test_extraction_bounds_it_and_zeros_are_said():
    # Frozen 90% in 4 s Freezes: stored 0.225 x 20 = 4.5/s, Extracted by 10% x 2 = 0.2/s: 6 DPS
    assert models.impale_frozen(ROW, 0.9, None, 4.0)[0] == pytest.approx(6.0)
    dps, how = models.impale_frozen(ROW, 0.0, None, 4.0)
    assert dps == 0 and "never Frozen" in how
    dps, how = models.impale_frozen({**ROW, "LedgerImpaleExtract": 0.0}, 0.2, None, 4.0)
    assert dps == 0 and "can't Extract" in how
    assert models.impale_frozen({**ROW, "LedgerImpaleFrozenTimes": None}, 0.2, None, 4.0) == (0.0, "")
