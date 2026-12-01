"""MECH124 (MECH-A), pure: AUDIT48 A48-11, the side minions' hits on the boss's bars and ailments
(conditions.side_minion_rows' note)."""

from __future__ import annotations

import math

import pytest

from builder.search import conditions, models


def _skill(name: str, group: int, **summon) -> models.Skill:
    return models.Skill(name, group, summon={"persistent": True, "limit": 3, "duration": 0, **summon})


WARRIOR_MINION = {"HitChance": 90.0, "CritChance": 5.0, "Speed": 1.5, "HeavyStunBuildupAvg": 2.0,
                  "PhysicalHitAverage": 1000.0, "PhysicalCritAverage": 2000.0}
MAGE_MINION = {"HitChance": 100.0, "Speed": 0.8, "ShockChancePerHit": 25.0, "ShockDuration": 4.0,
               "ShockEffectMod": 1.0, "FreezeBuildupAvg": 3.0, "ColdHitAverage": 500.0}


def test_a_persistent_side_minion_groups_hits_are_its_count_x_pobs_minion_speed():
    rates = [{"index": 2, "active": 1, "name": "Skeletal Warrior", "minion": WARRIOR_MINION}]
    rows, groups, how = conditions.side_minion_rows(rates, {(2, 1): _skill("Skeletal Warrior", 2)}, main_index=1)
    row = rows[(2, "minions")]
    assert row["triggered"] is True and row["speed"] == pytest.approx(3 * 1.5)
    assert row["HeavyStunBuildupAvg"] == 2.0 and row["name"] == "Skeletal Warrior (minions)"
    assert groups == [{"index": (2, "minions"), "gems": [{"name": "Skeletal Warrior (minions)"}]}]
    assert "its minion limit 3" in how


def test_the_main_group_and_groups_without_a_scored_minion_are_left_out():
    rates = [{"index": 1, "active": 1, "minion": WARRIOR_MINION}, {"index": 3, "active": 1}]
    skills = {(1, 1): _skill("Skeletal Warrior", 1), (3, 1): _skill("Skeletal Brute", 3)}
    assert conditions.side_minion_rows(rates, skills, main_index=1)[0] == {}


def test_temporary_minions_stand_by_their_uses_and_none_without_uses():
    skill = models.Skill("Summon Thing", 2, summon={"persistent": False, "limit": 4, "duration": 10.0})
    rates = [{"index": 2, "active": 1, "triggered": True, "speed": 0.2, "minion": WARRIOR_MINION}]
    rows, _, how = conditions.side_minion_rows(rates, {(2, 1): skill}, main_index=1)
    assert rows[(2, "minions")]["speed"] == pytest.approx(min(4, 0.2 * 10) * 1.5)
    rates = [{"index": 2, "active": 1, "speed": 0.0, "minion": WARRIOR_MINION}]
    rows, _, how = conditions.side_minion_rows(rates, {(2, 1): skill}, main_index=1, choices={})
    assert rows == {} and "0 minions" in how


def test_raise_zombie_is_a_labelled_gap_here():
    skill = models.Skill(models.RAISE_ZOMBIE, 2, summon={"persistent": False, "limit": 10, "duration": 20.0})
    rows, _, how = conditions.side_minion_rows([{"index": 2, "active": 1, "minion": WARRIOR_MINION}],
                                               {(2, 1): skill}, main_index=1)
    assert rows == {} and "GAP" in how


def test_side_minions_fill_the_bosss_bars_and_shock_it():
    rates = [{"index": 2, "active": 1, "minion": WARRIOR_MINION}, {"index": 3, "active": 1, "minion": MAGE_MINION}]
    skills = {(2, 1): _skill("Skeletal Warrior", 2), (3, 1): _skill("Skeletal Storm Mage", 3, limit=2)}
    rows, groups, _ = conditions.side_minion_rows(rates, skills, main_index=1)
    names = {g["gems"][0]["name"] for g in groups}
    fill = conditions.buildup_others(rows, groups, names, 1)
    # (Heavy Stun: 4.5 uses/s x 90% hit x 2% a hit, all Physical; Freeze: 1.6 x 100% x 3%)
    assert fill["HeavyStun"] == pytest.approx(4.5 * 0.9 * 0.02)
    assert fill["Freeze"] == pytest.approx(1.6 * 0.03)
    shocks, mags, _ = conditions.shock_others(rows, groups, names, 1)
    assert shocks == [("Skeletal Storm Mage (minions)", pytest.approx(1.6), pytest.approx(0.25), 4.0)]


def test_side_minions_chill_through_their_own_rows_only():
    chill = {"HitChance": 100.0, "Speed": 1.0, "ChillChanceOnHit": 100.0, "ChillEffectMod": 1.0,
             "ChillHitDamage": 1e9, "ChillCritDamage": 1e9, "ColdHitAverage": 1e9}
    rows, groups, _ = conditions.side_minion_rows([{"index": 2, "active": 1, "minion": chill}],
                                                  {(2, 1): _skill("Skeletal Frost Mage", 2, limit=1)}, main_index=1)
    side = conditions.side_hit_rows(rows, groups, {"Skeletal Frost Mage (minions)"}, 1, threshold=1000.0)
    assert side and side[0]["chill"] > 0
    share, how = conditions.side_chill_share({"_side_minion_rows": side})
    assert share > 0.9 and "Skeletal Frost Mage (minions)" in how
    assert conditions.side_chill_share({"_side_rows": []}) == (0.0, "")
