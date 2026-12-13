"""R10 MODEL21 (the manager 12 Dec 10:22 (1)): Bone Offering's explosion is cast by the SPIKE (MonsterVarieties
BoneOfferingSpike holds GSBoneOfferingExplosionMinion), so its level is the spike's minion level (PoB's minionLevelTable
= 2 x Bone Offering's gem level), and your minion modifiers on it are a row. Pure."""
from __future__ import annotations

import pytest

from builder.search import models


def test_the_spike_level_is_twice_the_gem_level():
    assert models.spike_minion_level(11) == 22.0
    assert models.spike_minion_level(20) == 40.0
    assert models.spike_minion_level(40) == 80.0
    assert models.spike_minion_level(41) == 1.0  # (past PoB's table: 1, as PoB)
    assert models.spike_minion_level(None) is None


def test_the_spike_level_gives_poe2dbs_0_3_numbers():
    # (poe2db, 0.3.0: "256-917 to 385-1375 Physical Damage at gem levels 11-20": 256-385 at 11, 917-1375 at 20)
    assert models.bone_explosion_hit(models.spike_minion_level(11)) == pytest.approx((256 + 385) / 2)
    assert models.bone_explosion_hit(models.spike_minion_level(20)) == pytest.approx((917 + 1375) / 2)


def test_your_minion_modifiers_are_a_row_not_the_headline():
    row = {"name": "Skeletal Warrior", "count": 2, "rate": 0.1, "level": 40, "melee": True, "range": 0.9}
    base, mods, notes = models.bone_offering_explosion_model([row], 1000.0, 0.0)
    more, mods2, notes2 = models.bone_offering_explosion_model([{**row, "more": 2.5}], 1000.0, 0.0)
    assert more == pytest.approx(base)  # (the headline stays the base hit)
    assert mods2 == mods
    hit = models.bone_explosion_hit(40) * 2.5
    want = 2 * 0.1 * hit * (1 - 1000 / (1000 + 10 * hit))
    assert f"+{want:,.1f} DPS" in notes2[0]["rows"][0]
    assert "rows" not in notes[0]
    assert "spike's minion level 40" in notes2[0]["basis"]
