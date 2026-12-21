"""REFBUILD1 (the manager 19 Dec 20:39): a SIDE Parried consumer's own Explosion (Gladiator's Prowess, Bloodied Blade,
Engage) at the Parried it takes (mechr1.side_parried_takes / side_explosion_note)."""
from __future__ import annotations

import pytest

from builder.search import mechr1, models


def test_the_takes_are_side_parried_consumes_split_in_the_same_order():
    side = [("Gladiator's Prowess (group 10)", "prowess text", 0.10), ("Engage (group 5)", "engage text", 0.50)]
    takes = mechr1.side_parried_takes(0.157, 0.0, [h for _, _, h in side])
    gains, _ = mechr1.side_parried_consumes(0.157, 0.0, side)
    assert takes == pytest.approx([0.10, 0.057])
    assert [gains["prowess text"][0], gains["engage text"][0]] == pytest.approx(takes)


def test_the_main_skill_eats_first_and_nothing_is_left_below_zero():
    assert mechr1.side_parried_takes(0.2, 0.15, [0.1, 0.1]) == pytest.approx([0.05, 0.0])
    assert mechr1.side_parried_takes(0.1, 0.5, [0.1]) == [0.0]


def test_each_take_makes_one_explosion_at_its_sets_hit():
    added, note = mechr1.side_explosion_note([("Gladiator's Prowess (group 10)", 0.157, 9000.0)])
    assert added == pytest.approx(0.157 * 9000.0)
    assert note["entry"] == mechr1.SIDE_EXPLOSION_ENTRY and "Frenzy" in note["basis"]
    assert mechr1.side_explosion_note([("x", 0.0, 9000.0)]) == (0.0, None)


def test_every_side_consumer_with_an_explosion_set_is_a_parried_set_skill():
    for name in ("Gladiator's Prowess", "Bloodied Blade", "Engage"):
        assert models.PARRIED_SETS[name][1] == "Explosion"
        assert name in mechr1.PARRIED_SIDE_CONSUMERS
