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


KNIGHT_ERRANT_10 = ["Grants 1 Valour for every metre travelled", "Valour takes the place of Rage",
                    "Alternating every 5 seconds: 100% increased Armour"]


def test_valour_from_metres_travelled_gives_more_armour_and_evasion_and_blocks_rage(monkeypatch):
    """1.0.0 line 482 (The Knight-errant): Valour 1 per metre, max 40 (poe2db 1.0, provisional), 1% more Armour and
    Evasion each; while you have Valour you gain no Rage (blocks_rage, the hook for MECHCB1's rage_held)."""
    from builder.search import valour

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert valour.valour_per_metre(KNIGHT_ERRANT_10) == 1.0 and valour.blocks_rage(KNIGHT_ERRANT_10)
    assert not valour.blocks_rage(["Gain 5 Rage on Hit"])
    mods, rows = valour.valour_model(KNIGHT_ERRANT_10, 1 / 3.0)  # (a move every 3 s: full)
    got = {(m["name"], m["type"]): m["value"] for m in mods}
    assert got == {("Armour", "MORE"): 40.0, ("Evasion", "MORE"): 40.0}
    assert all(m["tag"] == valour.VALOUR_TAG for m in mods)
    assert "Rage held 0" in rows[0]["value"] and rows[1]["value"] == "0 in the headline"
    assert valour.valour_held(KNIGHT_ERRANT_10 + ["+10 to maximum Valour"], 0.5)[0] == 50.0
    # a move every 50 s: lost 1 at 20 s and 1 at 40 s idle: (30 + 10) / 50 = 0.8 lost on average
    assert valour.valour_held(KNIGHT_ERRANT_10, 1 / 50.0)[0] == pytest.approx(39.2)
    assert valour.valour_held(["Gain 5 Rage on Hit"], 1.0) == (0.0, "")


def test_valour_is_off_under_the_0_5_rules(monkeypatch):
    from builder.search import valour

    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not valour.blocks_rage(KNIGHT_ERRANT_10) and valour.valour_model(KNIGHT_ERRANT_10, 1.0) == ([], [])
