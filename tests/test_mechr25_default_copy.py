"""MECHR25 (the manager 17 Dec 10:07, from GEMR25 b52758093): PoB's own Default Attack group sharing a pressed skill's name
gets no name-keyed press (its uses are never paid); the player's own group keeps it."""
from builder.search import conditions, models


def test_two_same_named_rows_one_default_copy():
    choices = {"Dagger Stab": 0.5}
    own = {"index": 3, "name": "Dagger Stab", "speed": 2.0}
    copy = {"index": 7, "name": "Dagger Stab", "speed": 2.0, "defaultCopy": True}
    assert models.press_choice(own, choices) == 0.5
    assert models.press_choice(copy, choices) is None
    assert conditions.skill_use_rate(own, choices)[0] == 0.5
    assert conditions.skill_use_rate(copy, choices)[0] == 0.0


def test_a_default_attack_in_full_dps_keeps_its_press():
    row = {"index": 7, "name": "Dagger Stab", "speed": 2.0}  # (the bridge sets no defaultCopy for a Full DPS group)
    assert conditions.skill_use_rate(row, {"Dagger Stab": 0.5})[0] == 0.5
