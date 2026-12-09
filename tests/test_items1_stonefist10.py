"""R10 ITEMS1: Way of the Stonefist's Fists of Stone in 1.0 (1.0.0 lines 797-801). No engine: the texts only."""
from __future__ import annotations

import pytest

from builder.search import stonefist


@pytest.fixture(scope="module")
def data():
    from builder.data import GameData

    try:
        found = GameData()
        found.mods
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    return found


def test_per_level_lines_become_per_two_levels_in_10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert [stonefist.per_level_10(line) for line in stonefist.IMPLICITS] == [
        "+3 to Evasion Rating per 2 player levels", "+1 to maximum Energy Shield per 2 player levels"]
    assert stonefist.per_level_10("+43% to Fire Resistance") == "+43% to Fire Resistance"


def test_05_keeps_per_level_lines_and_the_old_ranges(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert [stonefist.per_level_10(line) for line in stonefist.IMPLICITS] == stonefist.IMPLICITS
    assert stonefist.scale_10("+(2.5-3)% to Critical Hit Chance") == "+(2.5-3)% to Critical Hit Chance"


def test_the_three_shrunk_families_scale_to_the_notes_tops(monkeypatch):
    """1.0.0 lines 798-800: up to +2% (was +3%), 22% (was 32%), 33% (was 55%); lower tiers by the same ratio (LOW)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert stonefist.scale_10("+(2.5-3)% to Critical Hit Chance") == "+(1.7-2)% to Critical Hit Chance"
    assert stonefist.scale_10("(29-32)% increased Area of Effect for Attacks") == \
        "(20-22)% increased Area of Effect for Attacks"
    assert stonefist.scale_10("(51-55)% faster start of Energy Shield Recharge") == \
        "(31-33)% faster start of Energy Shield Recharge"
    assert stonefist.scale_10("(7-10)% increased Area of Effect for Attacks") == \
        "(5-7)% increased Area of Effect for Attacks"
    other = "1% increased Area of Effect for Attacks per 10 Intelligence"
    assert stonefist.scale_10(other) == other


def test_a_rare_transformed_in_10_and_05(data, monkeypatch):
    raw = "\n".join(["Rarity: Rare", "G", "Gauze Wraps", "Item Level: 82", "Implicits: 0", "+33 to Strength",
                     "+20 to maximum Energy Shield"])
    monkeypatch.delenv("POE2_RULES", raising=False)
    text10, _ = stonefist.transform(raw, data.mods)
    monkeypatch.setenv("POE2_RULES", "0.5")
    text05, _ = stonefist.transform(raw, data.mods)
    assert "per player level" not in text10 and "+1 to maximum Energy Shield per 2 player levels" in text10
    assert "Has +1 to maximum Energy Shield per player level" in text05
    aoe10 = next(line for line in text10.split("\n") if "Area of Effect for Attacks" in line)
    aoe05 = next(line for line in text05.split("\n") if "Area of Effect for Attacks" in line)
    assert int(aoe10.split("%")[0]) < int(aoe05.split("%")[0])


def test_a_uniques_transformed_lines_scale_too_and_are_labelled_provisional(data, monkeypatch):
    """(AUDIT67 A67-5) a unique's poe2db text (0.5) gets the same scaling; the result's label names the lines."""
    name = "Empire's Grasp"
    unique = stonefist.unique_texts().get(name)
    if unique is None:
        pytest.skip("no stonefist_uniques.json")
    raw = "\n".join(["Rarity: Unique", name, "Leather Bracers", "Item Level: 82", "Implicits: 0", "+10 to Strength"])
    monkeypatch.delenv("POE2_RULES", raising=False)
    text10, _ = stonefist.transform(raw, data.mods)
    assert "(12-16)% increased Area of Effect for Attacks" in text10
    label = stonefist.provisional_10(text10)
    assert label and "(12-16)% increased Area of Effect for Attacks" in label and "PROVISIONAL" in label
    assert "798-801" in label
    monkeypatch.setenv("POE2_RULES", "0.5")
    text05, _ = stonefist.transform(raw, data.mods)
    assert "(18-24)% increased Area of Effect for Attacks" in text05
    assert stonefist.provisional_10(text05) is None
