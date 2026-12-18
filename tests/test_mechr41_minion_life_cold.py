"""MECHR41 row 2 (RESEARCH128 F4b; MECHR40's find): Rathpith Globe's "Minions deal 5% of your Life as additional Cold
Damage with Attacks" (UniqueMinionAddedColdDamageMaximumLife1, 5 fixed) as added Cold on the minions' Attacks at 5% of
YOUR maximum Life; PoB's mis-parse (+5 minion Life on Attacks) taken back. Pure tests (mechr1.minion_life_cold_mods)."""
import pytest

from builder.search import mechr1

LINE = "Minions deal 5% of your Life as additional Cold Damage with Attacks"


def test_added_cold_at_five_percent_of_your_life():
    mods, (note,) = mechr1.minion_life_cold_mods(["+80 to maximum Life", LINE], 2400.0)
    back, lo, hi = mods
    assert back["name"] == "Life" and back["value"] == -5 and back["minion"] and back["keywordFlags"] == ["Attack"]
    for m in (lo, hi):
        assert m["minion"] and m["keywordFlags"] == ["Attack"] and m["type"] == "BASE"
        assert m["value"] == pytest.approx(120.0)
    assert {lo["name"], hi["name"]} == {"ColdMin", "ColdMax"}
    assert note["value"] == "+120 Cold a minion Attack" and "taken back" in note["basis"]


def test_no_line_or_no_life():
    assert mechr1.minion_life_cold_mods(["Minions deal 5% increased Damage"], 2400.0) == ([], [])
    mods, _ = mechr1.minion_life_cold_mods([LINE], 0.0)
    assert [m["name"] for m in mods] == ["Life"]  # (only the take-back)
