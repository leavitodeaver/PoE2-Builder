"""ITEMS26 (GEMR24 / GEMR25, an UNDERCOUNT): 1.0's Flourished / Balanced Longsword and Parrying Dagger grant Parry
through a stat implicit PoB's 1.0 export doesn't write; items10.PARRY_BASES_10 adds "Grants Skill: Parry" (the dagger's
in the off hand only) and shield_skill_level_10 scales PoB's buckler Parry to the weapon's own (PARRY_WEAPON_MULT_10)."""
from __future__ import annotations

import pytest

from builder.search import items10
from builder.search.rares import rare_text

SWORD = {"name": "Flourished Longsword", "type": "Two Hand Sword"}
DAGGER = {"name": "Parrying Dagger", "type": "Dagger"}


def test_the_three_bases_grant_parry_under_1_0_only(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    for base in (SWORD, {"name": "Balanced Longsword", "type": "Two Hand Sword"}, DAGGER):
        got = items10.parry_grant_10(base)["implicit"].split("\n")
        assert got == ["Grants Skill: Parry"], base
        assert items10.parry_grant_10(items10.parry_grant_10(base)) == items10.parry_grant_10(base)  # (once)
    kept = items10.parry_grant_10({**SWORD, "implicit": "Some line"})["implicit"].split("\n")
    assert kept == ["Some line", "Grants Skill: Parry"]
    assert "implicit" not in items10.parry_grant_10({"name": "Shortsword", "type": "One Hand Sword"})
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "implicit" not in items10.parry_grant_10(SWORD)


def test_the_game_data_bases_carry_it(monkeypatch):
    from builder.data import GameData

    monkeypatch.setenv("POE2_RULES", "1.0")
    try:
        bases = {b["name"]: b for b in GameData().bases}
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    for name in items10.PARRY_BASES_10:
        if name in bases:
            assert (bases[name].get("implicit") or "").split("\n").count("Grants Skill: Parry") == 1, name


def test_the_dagger_grants_it_in_the_off_hand_only(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    dagger = items10.parry_grant_10(DAGGER)
    assert "Grants Skill: Parry" in rare_text("Weapon 2", dagger, 80, []).split("\n")
    assert "Grants Skill: Parry" in rare_text("Weapon 2 Swap", dagger, 80, []).split("\n")
    assert "Grants Skill: Parry" not in rare_text("Weapon 1", dagger, 80, []).split("\n")
    sword = items10.parry_grant_10(SWORD)
    assert "Grants Skill: Parry" in rare_text("Weapon 1", sword, 80, []).split("\n")


def test_the_parry_hit_follows_the_weapons_own_table(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    sword = rare_text("Weapon 1", items10.parry_grant_10(SWORD), 80, [])
    dagger = rare_text("Weapon 2", items10.parry_grant_10(DAGGER), 80, [])
    buckler = "Rarity: Rare\nOptimizer Weapon 2\nLeather Buckler\nImplicits: 1\nGrants Skill: Parry"
    assert items10.parry_weapon_mult_10([sword])[0] == "two-hand sword"
    assert items10.parry_weapon_mult_10([dagger])[0] == "dagger"
    assert items10.parry_weapon_mult_10([buckler]) is None  # (PoB's own Parry)
    assert items10.parry_weapon_mult_10([dagger, buckler]) is None
    assert items10.parry_weapon_mult_10(["Rarity: Rare\nx\nFlourished Longsword"]) is None  # (no grant line)
    # level 20 multipliers from the game data: buckler 1.71, two-hand sword 1.45, dagger 0.87
    assert items10.SHIELD_SKILL_MULT_10["Parry"][19] == 1.71
    assert items10.PARRY_WEAPON_MULT_10["two-hand sword"][19] == 1.45 and items10.PARRY_WEAPON_MULT_10["dagger"][19] == 0.87
    monkeypatch.setattr("builder.search.models.pob_data_05", lambda: False)
    mods, rows = items10.shield_skill_level_10([{"name": "Parry", "gemLevel": 1}], [sword])
    assert len(mods) == 1 and len(rows) == 1 and "two-hand sword" in rows[0]["label"]
    assert "-23% more" in rows[0]["value"]  # (0.50 / 0.65 - 1 at level 1)
    mods, rows = items10.shield_skill_level_10([{"name": "Parry", "gemLevel": 1}], [buckler])
    assert not mods  # (a buckler's level-1 Parry is PoB's own: nothing changes)
