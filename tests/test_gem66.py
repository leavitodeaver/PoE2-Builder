"""GEM66: the coverage slice's models (pure: no PoB engine)."""

from __future__ import annotations

import math

import pytest

from builder.search import models


def test_the_merging_spread_share_is_a_normal_cone_on_the_boss():
    assert models.shotgun_spread_share(8.0, 0.4, 2.0) == pytest.approx(
        math.erf(math.degrees(math.asin(0.2)) / (8 * math.sqrt(2))))


def test_a_skills_own_projectile_range_caps_the_distance_trial():
    """projectile_maximum_range_override (Molten Blast 6 m): the "further than 6m" trial at 6.5 m isn't offered to it."""
    from builder.search import conditions

    far = "40% increased Projectile Damage against Enemies further than 6m"
    types = {"Spell", "Projectile"}
    assert conditions.projectile_reach([], types, "Molten Blast")[0] == pytest.approx(6.0)
    assert conditions.projectile_reach([], types, "Spark") == (None, "")
    assert conditions.projectile_reach(["50% reduced Projectile Range"], types, "Fireball")[0] == pytest.approx(6.0)
    if conditions.DISTANCE_LINE.search(far):
        assert 6.5 not in conditions.distance_candidates([far], types, skill="Molten Blast")
        assert 6.5 in conditions.distance_candidates([far], types, skill="Spark")


def test_projectiles_that_cannot_return_get_no_returned_hit():
    """projectiles_cannot_return (Lightning Spear, Glacial Lance): Breachlord's Amalgam's return isn't counted on them."""
    types = {"Attack", "Projectile", "Lightning"}
    gems = [{"name": "Lightning Spear"}, {"name": models.BREACHLORDS_AMALGAM}]
    spear = models.Skill("Lightning Spear", group=1, attack=True)
    mods, notes = models.return_model([], {"PierceCount": 1, "ProjectileCount": 1}, spear, types, gems, {"Spear"})
    assert mods == [] and "can't return" in notes[0]["label"]
    other = models.Skill("Spark", group=1, spell=True)
    mods, _ = models.return_model([], {"PierceCount": 1, "ProjectileCount": 1}, other, {"Spell", "Projectile", "Lightning"},
                                  [{"name": "Spark"}, {"name": models.BREACHLORDS_AMALGAM}], set())
    assert mods


def test_gemr7_shield_throw_returns_at_its_pierce_chance():
    """(R10 GEMR7) Shield Throw's shield returns (1.0 projectiles_return): a second boss hit at the pierce chance only."""
    types = {"Attack", "Projectile", "Physical"}
    shield = models.Skill("Shield Throw", group=1, attack=True)
    mods, notes = models.return_model([], {"PierceCount": 0, "ProjectileCount": 1}, shield, types,
                                      [{"name": "Shield Throw"}], set())
    assert mods == [] or all(abs(models.number(m.get("value"))) < 1e-9 for m in mods)
    mods, notes = models.return_model([], {"PierceCount": 1, "ProjectileCount": 1}, shield, types,
                                      [{"name": "Shield Throw"}], set())
    assert mods and any("Shield Throw" in str(n.get("basis", "")) + str(n.get("label", "")) for n in notes)
