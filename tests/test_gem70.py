"""GEM70: pure tests (no PoB engine) for GEM70's models."""

from __future__ import annotations

from builder.search import models


def test_lamb_two_makes_a_full_life_minion_eligible_and_lamb_minions_go_first():
    others = [("Skeletal Brute", 4_000.0), ("Skeletal Warrior", 900.0), ("Skeletal Reaver", 5_000.0)]
    eligible, bigger, how = models.lamb_demise_targets(others, 1_096.0, {"Skeletal Brute": True})
    # the Lamb II Brute is eligible above the threshold and is taken before the Warrior (the 6 m preference)
    assert eligible == [("Skeletal Brute", 4_000.0)] and bigger == [("Skeletal Reaver", 5_000.0)]
    assert "Detonatable above the 1,096 threshold" in how and "without it: Skeletal Brute" not in how
    assert "picks" not in how  # (the Brute is the biggest eligible anyway: no preference row)


def test_without_lamb_the_pick_is_unchanged():
    others = [("Skeletal Warrior", 900.0), ("Skeletal Reaver", 5_000.0)]
    assert models.lamb_demise_targets(others, 1_096.0, {}) == (
        [("Skeletal Warrior", 900.0)], [("Skeletal Reaver", 5_000.0)], "")


def test_lamb_one_only_prefers_an_eligible_supported_minion():
    others = [("Skeletal Warrior", 900.0), ("Skeletal Sniper", 700.0), ("Skeletal Reaver", 5_000.0)]
    eligible, bigger, how = models.lamb_demise_targets(others, 1_096.0, {"Skeletal Sniper": False,
                                                                         "Skeletal Reaver": False})
    assert eligible == [("Skeletal Sniper", 700.0)] and bigger == [("Skeletal Reaver", 5_000.0)]
    assert "without it: Skeletal Warrior (900 Life)" in how


def test_lamb_on_a_minion_the_command_cannot_reach_is_said():
    eligible, bigger, how = models.lamb_demise_targets([("Skeletal Warrior", 900.0)], 1_096.0, {"Mist Raven": True})
    assert eligible == [("Skeletal Warrior", 900.0)] and bigger == []
    assert "none of its minions is a target" in how and "UNVERIFIED" in how


def test_lamb_stats_are_the_gem_stats():
    assert models.LAMB_ALWAYS_STAT == "sacrificial_lamb_minion_always_detonatable"
    assert models.LAMB_RADIUS_STAT == "support_sacrificial_lamb_base_radius"
