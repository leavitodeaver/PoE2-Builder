"""GEM69: pure tests (no PoB engine) for GEM69's models."""

from __future__ import annotations

import pytest

from builder.search import models


def test_frostflame_freeze_more_is_ten_percent_per_percent_of_the_threshold_from_the_strongest_ignite():
    mods, notes = models.frostflame_freeze_more([("Fireball", 20_000.0), ("Flame Wall", 5_000.0)], 1_000_000.0)
    # 20,000 / 1,000,000 = 2% of the threshold a second -> 20% more
    assert mods == [models.raw_mod("EnemyFreezeBuildup", "MORE", 20.0, skill=models.FROSTFLAME)]
    assert notes[0]["value"] == "20.0% more" and notes[0]["entry"] == models.FROSTFLAME_FREEZE_ENTRY
    assert "Fireball" in notes[0]["basis"] and "Flame Wall 5,000/s" in notes[0]["basis"]


def test_frostflame_freeze_more_is_nothing_without_an_ignite():
    for ignites, threshold in (([], 1_000_000.0), ([("Fireball", 0.0)], 1_000_000.0), ([("Fireball", 1.0)], 0.0)):
        mods, notes = models.frostflame_freeze_more(ignites, threshold)
        assert mods == [] and notes[0]["value"] == "0"


def test_frostflame_freeze_stat_is_the_gem_stat():
    assert models.FROSTFLAME_FREEZE_STAT == ("active_skill_hit_damage_freeze_multiplier_+permyriad_final_per_1%_of_"
                                             "target_ailment_threshold_being_dealt_by_ignite_per_second")
    assert models.FROSTFLAME_FREEZE_PER == pytest.approx(1000 / 100)
