"""GEMR23: Shard of Winter / Arohongui's Bloodmoon (models.EMBER_SKILLS, EMBER_GROWS): one shard at a time
(blazing_cluster_maximum_number_of_projectiles_allowed 1), launched after its 1.3 s hover; recasts during the hover only add
Stages (area, no damage in the 1.0 data). PoB scores one impact a cast. Pure: no PoB engine."""
from __future__ import annotations

import pytest

from builder.search import models
from builder.search.models import Skill


@pytest.mark.parametrize("name", ["Shard of Winter", "Arohongui's Bloodmoon"])
def test_one_impact_a_cast_and_its_hover(name):
    shard = Skill(name, 1, spell=True, level_stats={models.EMBER_CAP_STAT: 1})
    mods, notes = models.ember_fusillade_model(shard, {"Speed": 2.5, "Duration": 1.3, "ProjectileCount": 1})
    factor = 1 / (0.4 + 1.3) / 2.5  # one impact each cast (0.4 s) + hover (1.3 s), against 2.5 a second
    assert notes[0]["value"] == f"x{factor:.3f}" and notes[0]["confidence"] == "MEDIUM"
    assert "no damage" in notes[0]["basis"] and "Row: PoB's one impact a cast" in notes[0]["basis"]
    assert "grows its area" in notes[0]["play"] and "an impact a cast + its hover" in notes[0]["label"]
    assert mods


def test_extra_projectiles_add_stages_not_shards():
    shard = Skill("Shard of Winter", 1, spell=True, level_stats={models.EMBER_CAP_STAT: 1})
    one = models.ember_fusillade_model(shard, {"Speed": 2.5, "Duration": 1.3, "ProjectileCount": 1})[1][0]["value"]
    three = models.ember_fusillade_model(shard, {"Speed": 2.5, "Duration": 1.3, "ProjectileCount": 3})[1][0]["value"]
    assert one == three


def test_ember_fusillade_keeps_its_own_text():
    ember = Skill("Ember Fusillade", 1, spell=True, level_stats={models.EMBER_CAP_STAT: 10, models.EMBER_MORE_STAT: 5})
    note = models.ember_fusillade_model(ember, {"Speed": 2.5, "Duration": 1.3, "ProjectileCount": 1})[1][0]
    assert "Embers" in note["basis"] and "recasting resets the wait" in note["play"]
