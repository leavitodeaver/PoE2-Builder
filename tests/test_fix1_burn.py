"""FIX1, U315: a skill that only burns (Radiance, Flamewalker's trail) counts its Ignite as Path of Building works it out."""
import pytest

from builder.search import conditions, models


def test_a_burn_path_of_building_worked_out_is_taken_as_it_is():
    """Your Fire, Area and Ignite Magnitude and the boss's resistance are in it: no second resistance."""
    found = [("Radiance", 1.0, 1400.0, "x", True)]
    added, notes = models.ground_life_ignite_model(found, 50.0, 0.0)
    assert added == pytest.approx(1400.0) and notes[0]["label"] == "Radiance Ignites the boss*"
    assert "with your modifiers" in notes[0]["basis"] and "your Ignite modifiers not applied" not in notes[0]["basis"]
    assert models.ground_life_ignite_model(found, 50.0, 1500.0)[0] == 0.0  # (a stronger Ignite of yours: only one counts)
    assert models.ground_life_ignite_model(found, 50.0, 1000.0)[0] == pytest.approx(400.0)


def test_a_plain_burn_still_meets_the_resistance():
    added, notes = models.ground_life_ignite_model([("the trail while moving", 0.5, 40.0, "x")], 50.0, 0.0)
    assert added == pytest.approx(0.5 * 20.0) and "your Ignite modifiers not applied" in notes[0]["basis"]


def test_the_two_together_count_one_at_a_time():
    found = [("Radiance", 0.5, 100.0, "x", True), ("the trail while moving", 1.0, 100.0, "x")]
    assert models.ground_life_ignite_model(found, 50.0, 0.0)[0] == pytest.approx(0.5 * 100 + 0.5 * 50)


class Stand:
    def __init__(self, groups):
        self.held, self.asked = groups, []

    def groups(self):
        return self.held

    def call(self, name, **args):
        self.asked.append((name, args))
        return {"rates": [{"LedgerBurnDPS": 321.0, "areaRadius": 26}]}


def test_the_row_asked_is_the_skill_the_item_grants():
    group = {"index": 3, "enabled": True, "skills": [{"name": "Radiance"}]}
    reader = conditions.Conditions.__new__(conditions.Conditions)
    reader.build = Stand([{"index": 1, "enabled": True, "skills": [{"name": "Fireball"}]}, group])
    assert reader._own_burn("Radiance")["LedgerBurnDPS"] == 321.0
    assert reader.build.asked == [("useRates", {"indices": [3], "actives": [1]})]
    assert reader._own_burn("Flamewalker") == {}
