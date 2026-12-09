"""MECHC103's R10 rows (the pre-1.0 mechanics push): each pins the 1.0 behaviour and, where kept, the 0.5 path."""
import pytest

from builder.search import recovery

DIVINITY_LINES = ["Cannot have Energy Shield", "Convert 100% of maximum Energy Shield to maximum Divinity",
                  "50% increased maximum Divinity", "50% reduced maximum Divinity per Corrupted Item Equipped",
                  "Skills Cost Divinity instead of Mana or Life"]


def test_divinity_regenerates_8_percent_of_base_divinity_in_1_0(monkeypatch):
    """1.0.0 line 437 (an OVERCOUNT): Immaculate Adherence's Divinity regenerates 8% of BASE Divinity a second (the
    converted Energy Shield before increased / reduced), not 25% of maximum; a pool reduced to nothing pays nothing."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    # 1000 ES -> base 1000, maximum 1000 x 1.5 = 1500; 8% of base = 80 a second against 100 cost: 80% paid
    mods, rows, pool = recovery.divinity(DIVINITY_LINES, 1000.0, 0, 100.0, 0.0, "Spark")
    assert pool == pytest.approx(1500.0)
    dps = next(m for m in mods if m["name"] == "DPS")
    assert dps["value"] == pytest.approx(-20.0) and "80% paid" in rows[0]["value"]
    assert "1.0.0 line 437" in rows[0]["basis"] and "120/s" in rows[0]["basis"]  # (the other reading: 8% of 1500)
    # 1 Corrupted item: +50% - 50% = base pool; 2: 1000 x (1 - 0.5) = 500 (still 80 a second of base)
    _, _, pool1 = recovery.divinity(DIVINITY_LINES, 1000.0, 1, 50.0, 0.0, "Spark")
    assert pool1 == pytest.approx(1000.0)
    # 3 Corrupted items: +50% - 150% -> no pool: no cost stored, nothing paid
    none_mods, none_rows, pool3 = recovery.divinity(DIVINITY_LINES, 1000.0, 3, 50.0, 0.0, "Spark")
    assert pool3 == 0.0 and next(m for m in none_mods if m["name"] == "DPS")["value"] == pytest.approx(-100.0)
    assert "stores no cost" in none_rows[0]["basis"]


def test_divinity_0_5_rules_keep_25_percent_of_maximum(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    mods, rows, pool = recovery.divinity(DIVINITY_LINES, 1000.0, 0, 400.0, 0.0, "Spark")  # (1500 x 25% = 375 of 400)
    assert pool == pytest.approx(1500.0)
    assert next(m for m in mods if m["name"] == "DPS")["value"] == pytest.approx(100 * (375 / 400 - 1))
    assert "1.0.0 line 437" not in rows[0]["basis"]
