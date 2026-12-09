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


def test_molten_aftershocks_another_makers_slam_sets_off_the_other_makers_fissures(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHBB5: 0.5 pinned; 1.0 lines 871 / 872 in test_r10_mechbb5)
    # (R93-9) Volcanic Fissure 1 use/s x 1 Fissure (12 s, Limit 8: 8 lying); Molten Crash 0.5/s x 1 (8 s, Limit 8: 4)
    makers = [("Volcanic Fissure", 1.0, 1.0, 12.0, 8.0, 1000.0, 1.0), ("Molten Crash", 0.5, 1.0, 8.0, 8.0, 500.0, 1.0)]
    none, _ = models.molten_aftershock_model(makers, [])  # (no maker counted as a Slam: as before GEM69)
    assert none == []
    mods, notes = models.molten_aftershock_model(makers, [], maker_slams={"Volcanic Fissure", "Molten Crash"})
    # VF's 8 Fissures x Molten Crash's 0.5 slams/s x 1000 + Molten Crash's 4 x VF's 1 slam/s x 500 = 4000 + 2000
    assert models.added_total(mods) == pytest.approx(6000.0)
    assert "on the others' Fissures" in notes[0]["basis"]


def test_molten_aftershock_branches_count_under_a_melee_boss_only(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHBB5: 0.5 pinned; 1.0 lines 871 / 872 in test_r10_mechbb5)
    makers = [("Volcanic Fissure", 0.25, 1.0, 12.0, 8.0, 1000.0, 1.0)]  # (3 Fissures lie at once: 0.25 x 12)
    plain, _ = models.molten_aftershock_model(makers, [("Earthquake", 1.0)])
    branched, notes = models.molten_aftershock_model(makers, [("Earthquake", 1.0)],
                                                     branches={"Volcanic Fissure": (2.0, 0.6)})
    # (GEM71, R94-3's headline) a cast's Fissure + its 2 branches = ONE Limit entry: 3 casts lying (under Limit 8), 9
    # Fissures; mean hit (1 + 2 x 0.6) / 3 x 1000; 1 slam/s. The row (each branch an entry): 9 -> Limit 8 lying.
    assert models.added_total(plain) == pytest.approx(3.0 * 1000.0)
    assert models.added_total(branched) == pytest.approx(9.0 * 1000.0 * 2.2 / 3.0)
    assert "no branch under the boss" in notes[0]["basis"]
    assert f"each branch a Limit entry (R94-3's row, UNVERIFIED; the headline counts a cast's Fissure and its branches "            f"as one) +{8.0 * 1000.0 * 2.2 / 3.0:,.0f}" in notes[0]["basis"]
    far, _ = models.molten_aftershock_model(makers, [("Earthquake", 1.0)], branches={"Volcanic Fissure": (2.0, 0.6)},
                                            ranged=True)
    assert models.added_total(far) == pytest.approx(3.0 * 1000.0)


def test_molten_branches_read_the_skill_and_its_supports():
    assert models.molten_branches({models.BRANCH_STAT: 2}, {}) == (2.0, 1.0)
    assert models.molten_branches({models.BRANCH_STAT: 2}, {models.BRANCH_STAT: 2, models.BRANCH_DAMAGE_STAT: -40}) \
        == (4.0, pytest.approx(0.6))
