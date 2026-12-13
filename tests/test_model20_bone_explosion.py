"""R10 MODEL20 (RECHECK6 (3); the manager 12 Dec 08:52): Bone Offering's shield explosion (models.bone_offering_explosion_
model): GSBoneOfferingExplosionMinion's hit by PoB's effectiveness formula at the exploding minion's level, each shield
lost (minion_boss_kills' absorbed big hits) one explosion, through the boss's Armour, x0 for a ranged minion beyond the
2.4 m blast. Pure."""
from __future__ import annotations

import pytest

from builder.search import models


def test_the_hit_matches_the_game_row_at_level_one():
    assert models.bone_explosion_hit(1) == pytest.approx((17 + 26) / 2)  # (game 27335028: 17-26 at level 1)


def test_the_hit_grows_with_the_minion_level():
    eff = models.SKILL_BASE_EFFECTIVENESS * 5.62 * (1 + 0.25 * 39) * 1.0415 ** 39
    assert models.bone_explosion_hit(40) == pytest.approx((round(eff * 0.8) + round(eff * 1.2)) / 2)
    assert models.bone_explosion_hit(40) > 40 * models.bone_explosion_hit(1)


def test_explosions_add_their_dps_through_armour():
    rows = [{"name": "Skeletal Warrior", "count": 4, "rate": 0.05, "level": 40, "melee": True, "range": 0.9}]
    added, mods, notes = models.bone_offering_explosion_model(rows, 0.0, 0.0)
    assert added == pytest.approx(4 * 0.05 * models.bone_explosion_hit(40))
    assert mods[0]["name"] == "Added" + models.BONE_EXPLOSION_INPUT
    hit = models.bone_explosion_hit(40)
    armoured, _, _ = models.bone_offering_explosion_model(rows, 10000.0, 0.0)
    assert armoured == pytest.approx(added * (1 - 10000 / (10000 + 10 * hit)))
    assert "Impales" in notes[0]["basis"]


def test_a_ranged_minion_beyond_the_blast_adds_nothing_and_none_without_losses():
    far = [{"name": "Skeletal Archer", "count": 3, "rate": 0.05, "level": 40, "melee": False, "range": 6.0}]
    assert models.bone_offering_explosion_model(far, 0.0, 0.0)[0] == 0.0
    assert models.bone_offering_explosion_model([{**far[0], "rate": 0.0}], 0.0, 0.0) == (0.0, [], [])
    assert models.bone_offering_explosion_model(far, 0.0, 0.0, {models.BONE_EXPLOSION_ENTRY}) == (0.0, [], [])


def test_the_shielded_walk_records_its_shields_lost():
    models._SHIELD_EXPLODED[0] = 0.0
    defence = {"Armour": 0}
    from builder.search import bosses

    rate, how = models.minion_boss_kills(defence, 1000.0, 0.0, {"melee": True, "range": 9}, "Skeletal Warrior", bosses.DEFAULT,
                                         shield=(1.0, 0.8, 50.0, 8.0))
    print("PROBE shield", rate, models._SHIELD_EXPLODED[0], how[:300])
    assert models._SHIELD_EXPLODED[0] > 0  # (the default preset's hits over 50 Life: some absorbed)
    assert models._SHIELD_EXPLODED[0] <= 1 / 8.0 + 1e-9  # (one shield a cast, a cast every 8 s at most)
