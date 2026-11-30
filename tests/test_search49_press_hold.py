"""SEARCH49 (MECHB78's read of NINJA1 65c05d3477: side presses summing to 300% of the fight): models.press_model holds
the presses to the fight when their time passes it (each x 1 / busy, their ailments' stacks with them, the main skill
none). Under the fight nothing changes. Pure."""
import pytest

from builder.search import models


def _side(index, name, potential=None):
    row = {"index": index, "name": name, "speed": 1.0, "cooldown": 1.0, "castTime": 0.8, "time": 1.0, "repeats": 1}
    if potential is not None:
        row["stackPotential"] = {"Ignite": potential}
    return row


def test_presses_past_the_fight_are_held_to_it():
    main = {"index": 1, "name": "Tempest Bell", "speed": 0.74}
    scales, notes = models.press_model([main, _side(2, "A", 0.5), _side(3, "B")], 1, {2, 3})
    fit = 1 / 1.6  # (two presses of 0.8 s, once a second each: 160% of the fight)
    assert scales["A"] == pytest.approx(fit) and scales["B"] == pytest.approx(fit)
    assert scales[models.press_key("Best Ignite DPS", "A")] == pytest.approx(fit)  # (0.5 x 0.625 of its stacks / 0.5)
    assert scales["Tempest Bell"] == pytest.approx(0.0)
    assert any(n["label"].startswith("Side presses held to the fight") for n in notes)


def test_presses_inside_the_fight_are_unchanged():
    main = {"index": 1, "name": "Tempest Bell", "speed": 0.74}
    scales, notes = models.press_model([main, _side(2, "A")], 1, {2})
    assert scales["A"] == pytest.approx(1.0) and scales["Tempest Bell"] == pytest.approx(0.2)
    assert not any(n["label"].startswith("Side presses held to the fight") for n in notes)
