"""MECHR51 row 2 (MAINRULE5's Q1): Mana Tempest is pressed once a storm, not on its cooldown (models.STORM_PRESS)."""
from builder.search import models


def _tempest():
    return models.Skill("Mana Tempest", 2, True, False, False, False, False, 0.6, 1.0, 1.0,
                        {"mana_tempest_mana_cost_%_to_add_to_cost_per_second": 30})


def test_a_storm_that_runs_out_is_pressed_once_per_storm_and_refill():
    stats = {"Mana": 1000, "ManaRegenRecovery": 40, "ManaPerSecondCost": 30}
    uses, how = models.mana_tempest_presses(_tempest(), stats, 120.0)
    drain = 0.01 * 1000 + 0.3 * 30
    on, off = 1000 / (30 + drain - 40), 1000 / (40 - 30)
    assert abs(uses - 1 / (on + off)) < 1e-9
    assert uses < 0.05 and "once a storm" in how


def test_a_sustained_storm_is_pressed_once_a_fight():
    stats = {"Mana": 1000, "ManaRegenRecovery": 200, "ManaPerSecondCost": 30}
    uses, how = models.mana_tempest_presses(_tempest(), stats, 90.0)
    assert abs(uses - 1 / 90.0) < 1e-12 and "once a fight" in how
    assert models.mana_tempest_presses(_tempest(), stats, None) == (None, "")


def test_no_storm_kept_means_no_press():
    assert models.mana_tempest_presses(_tempest(), {"Mana": 0}, 90.0)[0] == 0.0
    stats = {"Mana": 1000, "ManaRegenRecovery": 20, "ManaPerSecondCost": 30}
    assert models.mana_tempest_presses(_tempest(), stats, 90.0)[0] == 0.0


def test_the_cap_holds_the_press_model_rate():
    row = {"index": 2, "name": "Mana Tempest", "speed": 0.9, "cooldown": 1.95, "repeats": 1, "castRate": 1.6}
    cap = models.PressCap(0.02, "its storm", 0.0, "MEDIUM")
    assert abs(models.press_group_rate(row, None, cap)[0] - 0.02) < 1e-12
    assert models.press_group_rate(row)[0] > 0.5
