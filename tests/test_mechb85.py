"""MECHB85: Cast on Block's Energy from a raised shield (models.energy_gain). Pure. (TRAIN 164: the three Plasma Blast tests of this file test c0c6692a, which is held for TRAIN 165; they return with it.)"""
import pytest

from builder.search import models


def test_cast_on_block_counts_every_blockable_hit_while_the_shield_is_raised():
    stats = {"EvadeChance": 20.0, "EffectiveBlockChance": 40.0, "enemySkillTime": 2.0}
    plain, how = models.energy_gain("Cast on Block", stats, "Arc")
    raised, how_raised = models.energy_gain("Cast on Block", {**stats, "_raised_share": 1.0}, "Arc")
    assert raised == pytest.approx(plain / (0.8 * 0.4)) and "raised 100%" in how_raised and "raised" not in how
    half, _ = models.energy_gain("Cast on Block", {**stats, "_raised_share": 0.5}, "Arc")
    assert half == pytest.approx((plain + raised) / 2)
    # no Block chance at all: a raised shield still Blocks every Blockable hit
    none, _ = models.energy_gain("Cast on Block", {**stats, "EffectiveBlockChance": 0.0, "_raised_share": 1.0}, "Arc")
    assert none == pytest.approx(raised)
