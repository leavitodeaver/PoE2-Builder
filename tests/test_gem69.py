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


def test_rapid_assaults_extra_spearheads_fill_the_limit_sooner_and_detonate_more_a_use():
    # 1.2 spearheads a use (20% quality): lying min(5, 1 x 1.2 x 30) = 5; 0.1 detonations/s x 5 / 1 use = 0.5 a use
    assert models.detonated_share("Rapid Assault", 1.0, 0.1, per_use=1.2) == pytest.approx(0.5)
    # 0.1 uses/s: lying min(5, 0.1 x 1.2 x 30 = 3.6); 0.05/s x 3.6 / 0.1 = 1.8, capped at the 1.2 a use leaves
    assert models.detonated_share("Rapid Assault", 0.1, 0.05, per_use=1.2) == pytest.approx(1.2)
    assert models.detonated_share("Rapid Assault", 0.1, 0.05) == 1.0  # (unchanged without the quality)
    assert models.spearheads_a_use({models.RAPID_ASSAULT_SPEAR_STAT: 20}) == pytest.approx(1.2)
    assert models.spearheads_a_use({}) == 1.0


def test_rapid_assaults_detonation_share_past_one_spear_a_use_raises_the_explosion_part():
    from builder.search.models import Skill

    main = Skill("Rapid Assault", 1, attack=True, stat_set="Final Strike")
    sets = [{"label": "Normal Strikes", "TotalDPS": 100.0}, {"label": "Final Strike", "TotalDPS": 200.0},
            {"label": "Explosion", "TotalDPS": 1000.0}]
    one, _ = models.detonated_set_model(main, "Final Strike", sets, 0.1, 0.05, "test")
    more, notes = models.detonated_set_model(main, "Final Strike", sets, 0.1, 0.05, "test", per_use=1.2)
    assert one and more
    f1 = [m for m in one if m["name"] == "DPS"][0]["value"]
    f2 = [m for m in more if m["name"] == "DPS"][0]["value"]
    assert f2 > f1
    assert "more spearheads a use" in notes[0]["basis"]
