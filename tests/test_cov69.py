"""COV69 (5 Dec 2026; the coverage ranking's gem-stat "damage" slice): engine-free checks of the audit's readings and of
the new reader (models.flame_breath_empowered_rage)."""

import pytest

from builder.ledger import coverage
from builder.search import models


LINKS = (
    ("curse_repulsion_shockwave_hit_damage_stun_multiplier_+%_final_per_fragility_on_special_object", "Repulsion Wave",
     "model-read-cov69-repulsion-fragility"),
    ("wolf_warcry_apply_effect_on_freeze", "Arctic Howl", "model-read-cov69-arctic-howl-on-freeze"),
    ("briarpatch_stores_permyriad_of_physical_damage_dealt", "Briarpatch", "model-read-cov69-briarpatch-store"),
    ("base_briarpatch_ground_limit", "Briarpatch", "model-read-cov69-briarpatch-store"),
    ("support_creeping_chill_cold_damage_equal_to_%_ice_crystal_maximum_life", "Creeping Chill",
     "model-read-cov69-creeping-chill-magnitude"),
    ("crushing_fear_area_of_effect_+%_final_per_power_of_culled_enemy", "Crushing Fear",
     "model-read-cov69-crushing-fear-area"),
    ("should_have_cast_when_damage_taken_charge_buff", "Valako's Charge", "model-read-cov69-valako-charge-buff"),
    ("feathered_ground_damage_on_full_life_+%", "Primal Bounty", "model-read-cov69-soaring-ground"),
    ("feathered_ground_evasion_rating_+%", "Primal Bounty", "model-read-cov69-soaring-ground"),
    ("wyvern_devour_empowered_flame_breath_rage_consumption_+%", "Flame Breath", "model-cov69-flame-breath-empowered-rage"),
)


@pytest.mark.parametrize("stat, skill, entry", LINKS)
def test_cov69_entries_cover_their_stat_for_their_skill_only(stat, skill, entry):
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, stat, skill) == ("model", entry)
    assert coverage.stat_covered(covered, stat, "Some Other Skill") is None


def test_the_constants_the_links_name_are_the_game_values():
    from builder.search import conditions
    assert conditions.REPULSION_STUN_PER_FRAGILITY == 10.0
    assert models.BRIAR_STORE == 0.01  # 100 permyriad
    assert (models.SOARING_EVASION, models.SOARING_FULL_LIFE) == (30.0, 40.0)
    assert models.FLAME_BREATH_RAGE == -50.0


def test_flame_breath_empowered_breaths_stretch_the_paid_rage():
    # half the Rage paid, every breath Empowered: the ask halves, so all of it is paid
    share, how = models.flame_breath_empowered_rage(0.5, "x", 1.0)
    assert share == pytest.approx(1.0) and "50% less Rage" in how
    # a quarter of breaths Empowered: the ask x0.875
    share, _ = models.flame_breath_empowered_rage(0.5, "x", 0.25)
    assert share == pytest.approx(0.5 / 0.875)
    # no Rage income, no Empowered breath, or already all paid: unchanged
    assert models.flame_breath_empowered_rage(0.0, "none", 1.0) == (0.0, "none")
    assert models.flame_breath_empowered_rage(0.4, "h", 0.0) == (0.4, "h")
    assert models.flame_breath_empowered_rage(1.0, "all", 1.0) == (1.0, "all")
    # the stat's value is read: a 0 (no stat) changes nothing
    assert models.flame_breath_empowered_rage(0.5, "h", 1.0, 0.0) == (0.5, "h")


def test_a_longer_paid_channel_raises_flame_breaths_share():
    fb = models.Skill(models.FLAME_BREATH, 1)
    before = models.flame_breath_model(fb, 2.0, 10.0, 4.0, 0.5, "h")[0][0]["value"]
    paid, how = models.flame_breath_empowered_rage(0.5, "h", 1.0)
    after = models.flame_breath_model(fb, 2.0, 10.0, 4.0, paid, how)[0][0]["value"]
    assert after > before
