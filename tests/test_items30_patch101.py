"""(ITEMS30, patch 1.0.1) The three uniques that can drop now, and the uniques' 1.0 lines under Way of the Stonefist. No engine."""

from __future__ import annotations

import pytest

from builder.data import tool_uniques
from builder.search import stonefist


@pytest.mark.parametrize("name, base, kind, level, line", [
    ("Goldshaper", "Construct Hammer", "One Hand Mace", 36, "Attacks Gain (10-20)% of Damage as Extra Fire Damage"),
    ("Gatecrasher", "Sturdy Crossbow", "Crossbow", 10, "Grants Skill: Level (1-20) Kinetic Overload"),
    ("Zalatl's Ire", "Condemned Talisman", "Talisman", 61, "Grants Skill: Level (1-20) Stormhunt"),
])
def test_the_uniques_patch_1_0_1_lets_drop_are_offered(name, base, kind, level, line):
    (row,) = [u for u in tool_uniques() if u["name"] == name]
    lines = row["raw"].split("\n")
    assert (row["base"], row["type"], row["only_1_0"]) == (base, kind, True)
    assert lines[:3] == [name, base, f"LevelReq: {level}"] and line in lines
    assert name != "Gatecrasher" or "Loads (1-3) additional bolts" in lines  # (UniqueAdditionalAmmo1; live copies have 2 and 3)
    assert "[1]" not in row["raw"]  # (poe2db also shows display-only stats: none of them is a line of the item)


def test_caged_mammoth_under_the_stonefist_has_its_1_0_1_lines(monkeypatch):
    """Patch 1.0.1 line 219. With the Rage it gains come both of its costs: half the Rage effect, all Rage lost at the maximum."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    (row,) = [u for u in tool_uniques() if u["name"] == "Caged Mammoth"]
    text, kept = stonefist.transform("Rarity: Unique\n" + row["raw"], {})
    lines = text.split("\n")
    assert lines[1:3] == ["Caged Mammoth", "Fists of Stone"] and not kept
    assert "(80-110)% increased Armour" not in lines
    assert any(line.endswith("Gain (3-5) Rage on Melee Hit") for line in lines)
    assert "50% less Rage effect" in lines and "Lose all Rage on reaching Maximum Rage" in text


def test_a_unique_1_0_gave_another_modifier_takes_its_1_0_list(monkeypatch):
    """Empire's Grasp (1.0.0 notes lines 408-411; game row HandWrapsUniqueSunderOnKnockback1): no more Lucky damage while Surrounded."""
    grasp = stonefist.unique_texts()["Empire's Grasp"]
    monkeypatch.delenv("POE2_RULES", raising=False)
    now = stonefist.unique_explicit(grasp)
    assert "Break 40% of Armour on Heavy Stunning an Enemy" in now and not any("Lucky" in line for line in now)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "Attack Damage with Hits is Lucky while you are Surrounded" in stonefist.unique_explicit(grasp)


def test_the_lists_added_from_1_0_pages_are_not_changed_again(monkeypatch):
    """unique_lines_10 turns 0.5 lines into 1.0's: a list that is 1.0's already passes through it unchanged."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    for name in ("Caged Mammoth", "Dreamer's Benediction", "Pledge of Absolution", "The Celestial Brace"):
        unique = stonefist.unique_texts()[name]
        assert stonefist.unique_explicit(unique) == unique["explicit"], name
