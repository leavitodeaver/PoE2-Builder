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


def test_full_life_always_hit_more_is_the_share_times_the_misses():
    # on Full Life 10% of the fight, 80% hit chance otherwise: x(1 + 0.1 x (1/0.8 - 1)) = x1.025
    assert models.full_life_always_hit_more(0.10, 80.0) == pytest.approx(2.5)
    assert models.full_life_always_hit_more(0.10, 100.0) == 0.0  # (already always hits)
    assert models.full_life_always_hit_more(0.0, 50.0) == 0.0  # (never on Full Life)
    assert models.full_life_always_hit_more(1.5, 50.0) == pytest.approx(100.0)  # (share capped at 1)
