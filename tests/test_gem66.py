"""GEM66: the coverage slice's models (pure: no PoB engine)."""

from __future__ import annotations

import math

import pytest

from builder.search import models


def test_stored_poison_speeds_the_attached_pustules_fuse():
    """toxic_pustule_duration_expires_1%_faster_per_x_stored_poison_damage_multiplied_by_sixty: the fuse runs at
    1 + P t / (100 X), X = 0.48 x the 1%-more value (its per-level ratio), so it ends at T with T + P T^2 / (200 X) = F."""
    per, fuse = 969.0, 15.0
    t = models.pustule_sooner_fuse(50_000, fuse, per)
    x = models.PUSTULE_EXPIRY_PER_MORE * per
    assert t + 50_000 * t * t / (200 * x) == pytest.approx(fuse)
    assert models.pustule_sooner_fuse(0, fuse, per) == fuse and models.pustule_sooner_fuse(50_000, fuse, 0) == fuse
    # the unit rows: X / 60 bursts far sooner, X x 60 barely sooner
    assert models.pustule_sooner_fuse(50_000, fuse, per, 1 / 60) < t < models.pustule_sooner_fuse(50_000, fuse, per, 60.0) < fuse
    # scored: the explosions a second follow 1 / T and the stored "more" P x T
    rate = {"speed": 1.0, "storedPoisonPerPercent": per, "storedPoisonMaxMore": 300}
    mods, notes = models.pustule_cap([rate], "Poison Spores", 50_000)
    assert mods[0]["value"] == pytest.approx(100 * (1 / t - 1), abs=1e-3)
    assert mods[1]["scale"] == pytest.approx(50_000 * t / per, abs=0.01)
    assert "no speed-up (15.0 s" in notes[-1]["basis"] and "MEDIUM-LOW" in notes[-1]["basis"]
    # Toxic Growth's ground Pustules don't carry the boss's Poison: no speed-up
    ground = models.pustule_cap([{**rate, "pustuleLimit": 5}], "Toxic Growth", 50_000)[1]
    assert not any("speeding" in str(n.get("basis")) for n in ground)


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
