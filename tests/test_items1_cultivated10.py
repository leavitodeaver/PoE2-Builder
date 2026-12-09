"""R10 ITEMS1: the Vaal Cultivation Orb's 1.0 pool (1.0.0 lines 375, 403, 476, 485-487)."""
from __future__ import annotations

import pytest

from builder.search import cultivated


def mods(name):
    return {o["mod"] for o in cultivated.uniques()[name]["outcomes"]}


def test_10_pool(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert "UniqueMutatedVaalChanceToBleed" not in mods("Atziri's Acuity")
    assert any(o["lines"] == ["(30-50)% increased Magnitude of Bleeding you inflict"]
               for o in cultivated.outcomes("Atziri's Acuity"))
    assert "UniqueMutatedVaalLightningResistance" not in mods("Doryani's Prototype")
    assert "Lose all Power Charges on reaching maximum Power Charges" not in cultivated.replaceable_lines("Redflare Conduit")
    rathpith = mods("Rathpith Globe")
    assert not {"UniqueMutatedVaalSpellCriticalChancePerMana", "UniqueMutatedVaalSpellDamagePerMana"} & rathpith
    assert len(cultivated.outcomes("Rathpith Globe", offered=False)) == 4  # 4 - 2 + 2
    assert not any("Lose 4%" in line for o in cultivated.outcomes("Rathpith Globe") for line in o["lines"])


def test_05_pool(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "UniqueMutatedVaalChanceToBleed" in mods("Atziri's Acuity")
    assert "Lose all Power Charges on reaching maximum Power Charges" in cultivated.replaceable_lines("Redflare Conduit")


def test_rathpiths_three_lines_are_one_entry_on_pobs_text(monkeypatch):
    from builder.data import GameData

    try:
        raw = next(u["raw"] for u in GameData().uniques if u["name"] == "Rathpith Globe")
    except (FileNotFoundError, StopIteration):
        pytest.skip("no Rathpith Globe in the data")
    monkeypatch.delenv("POE2_RULES", raising=False)
    entries = cultivated.explicit_lines("Rathpith Globe", raw)
    life_cost = [at for at, text in entries if "cost" in text]
    assert life_cost and len(life_cost[0]) == 3 and len(entries) == 3, entries
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert all(len(at) == 1 for at, _ in cultivated.explicit_lines("Rathpith Globe", raw))


def test_the_adorneds_rare_jewel_outcome_rolls_3_to_29_in_10(monkeypatch):
    """(1.0.0 line 504) The Adorned's Cultivation outcome for Corrupted Rare Jewels: 0-75% in 0.5, 3-29% in 1.0."""
    from builder.search import cultivated

    mod = "UniqueMutatedVaalCorruptedRareJewelModEffect"
    monkeypatch.delenv("POE2_RULES", raising=False)
    o10 = next(o for o in cultivated.outcomes("The Adorned", offered=False) if o["mod"] == mod)
    assert o10["lines"][0] == "(3-29)% increased Effect of Jewel Socket Passive Skills"
    assert o10["stats"][0][1:] == [3, 29] and o10["pob_unread_lines"][0].startswith("(3-29)%")
    monkeypatch.setenv("POE2_RULES", "0.5")
    o05 = next(o for o in cultivated.outcomes("The Adorned", offered=False) if o["mod"] == mod)
    assert o05["lines"][0] == "(0-75)% increased Effect of Jewel Socket Passive Skills" and o05["stats"][0][1:] == [0, 75]
