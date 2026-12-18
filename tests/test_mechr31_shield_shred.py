"""MECHR31: Shield Skill damage (Colossal Shield, Mighty Tower) and Shredding Force."""
import pytest

from builder.search import mechr1


def test_shield_lines_on_each_shield_skill_with_the_block_steps():
    texts = ["50% increased Damage with Shield Skills",
             "3% increased Damage with Shield Skills per 2% Chance to Block Attack Damage"]
    mods, notes = mechr1.shield_skill_mods(texts, ["Shield Charge", "Shield Wall"], 31.0)
    # 50 + 3 x floor(31 / 2) = 50 + 45 = 95
    assert [m["value"] for m in mods] == [95, 95]
    assert sorted(m.get("skill") or m.get("skillName") or str(m) for m in mods)
    assert "+95%" in notes[0]["value"]


def test_shield_lines_without_a_shield_skill_are_zero():
    mods, notes = mechr1.shield_skill_mods(["50% increased Damage with Shield Skills"], [], 30.0)
    assert mods == [] and notes[0]["value"] == 0
    assert mechr1.shield_skill_mods(["50% increased Damage"], ["Shield Charge"], 30.0) == ([], [])


def test_shredding_force_at_the_pinned_share():
    line = "10% increased Critical Damage Bonus for each Enemy you've Pinned in the past 8 seconds, up to 50%"
    mods, notes = mechr1.shredding_force_mods([line], 0.0625)  # a Pin every 16 s: 50% of the fight
    assert mods[0]["name"] == "CritMultiplier" and mods[0]["value"] == pytest.approx(5.0)
    mods, _ = mechr1.shredding_force_mods([line], 1.0)
    assert mods[0]["value"] == pytest.approx(10.0)
    mods, notes = mechr1.shredding_force_mods([line], 0.0)
    assert mods == [] and notes[0]["value"] == "+0.0%"
