"""COV69 (5 Dec 2026; the coverage ranking's gem-stat "damage" slice): engine-free checks of the audit's readings and of
the new reader (models.flame_breath_empowered_rage)."""

import math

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
    ("support_relentless_rage_gain_X_rage_on_skill_use_if_enough_was_spent", "Relentless Rage",
     "model-read-cov69-relentless-rage-gain"),
    ("chance_to_gain_endurance_charge_on_perfect_timing_hit_%", "Perfected Endurance",
     "model-read-cov69-perfected-endurance"),
    ("tempest_bell_area_of_effect_+%_final_per_1_unit_of_knockback", "Tempest Bell",
     "model-read-cov69-area-on-the-one-target"),
    ("blood_hunt_skill_area_of_effect_+%_final_per_X_blood_loss_consumed_up_to_500%", "Blood Hunt",
     "model-read-cov69-area-on-the-one-target"),
    ("blood_hunt_X_blood_loss_consumed_for_skill_area_of_effect_+%_final", "Blood Hunt",
     "model-read-cov69-area-on-the-one-target"),
    ("midnight_star_gain_ice_seeds_equal_to_enemy_power_on_kill_with_critical_hit", "Midnight Zenith",
     "model-cov69-midnight-zenith-kill-petals"),
    ("herald_of_ash_overkill_threshold_%", "Herald of Ash", "model-cov69-herald-of-ash-overkill"),
    ("herald_of_ash_burning_%_overkill_damage_per_minute", "Herald of Ash", "model-cov69-herald-of-ash-overkill"),
    # (COV68's link, which test_cov60b pinned open before: moved here)
    ("unleash_static_field_time_till_final_strike_ms", "Crash Lightning", "model-read-cov68-crash-lightning-final"),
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
    assert conditions.RELENTLESS_GAIN == 10.0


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


def test_midnight_zenith_takes_petals_from_crit_kills_of_adds_only():
    assert models.midnight_kill_petals(0.0, 0.5)[0] == 0.0  # a lone boss
    petals, how = models.midnight_kill_petals(0.08, 0.5)
    assert petals == pytest.approx(0.04) and "Power" in how
    assert models.midnight_kill_petals(0.08, 1.7)[0] == pytest.approx(0.08)  # the chance is clamped
    level = {}
    args = (0.0, "no crits", 0.0, 0.0, 1.0, "a breaker", 1000.0, level, 10.0, 100.0)
    none = models.midnight_zenith_model(*args)
    assert none[0] == [] and "no crit kill" in none[1][0]["basis"]
    mods, notes = models.midnight_zenith_model(*args, kill_petals=2.0, kill_how="adds")
    assert mods and notes[0]["value"] > 0 and "killed with Critical Hits" in notes[0]["basis"]
    # the boss-crit petals and the kill petals add
    one = models.midnight_zenith_model(0.5, "c", 0.0, 0.0, 1.0, "b", 1000.0, level, 10.0, 100.0)[1][0]["value"]
    both = models.midnight_zenith_model(0.5, "c", 0.0, 0.0, 1.0, "b", 1000.0, level, 10.0, 100.0,
                                        kill_petals=2.0, kill_how="adds")[1][0]["value"]
    assert both > one


def test_herald_of_ash_overkill_share():
    assert models.hoa_overkill(10_000.0, 1_000.0)[:2] == (1.0, 9_000.0)  # one-shot from full
    assert models.hoa_overkill(1_100.0, 1_000.0)[:2] == (0.0, 0.0)  # 100 Overkill < 20% of 1,000
    share, over, _ = models.hoa_overkill(500.0, 1_000.0)  # several hits: the last one's Overkill uniform on (0, 500)
    assert share == pytest.approx(1 - 200 / 500) and over == pytest.approx(350.0)
    assert models.hoa_overkill(0.0, 1_000.0)[0] == 0.0 and models.hoa_overkill(500.0, 0.0)[0] == 0.0


def test_herald_of_ash_ignites_the_boss_only_from_add_kills_and_only_past_the_builds_own_ignite():
    lone = models.herald_of_ash_model(0.0, 10_000.0, 1_000.0, True, 1380.0, 20.0, 0.0, 0.0)
    assert lone[0] == 0.0 and "no killable adds" in lone[1][0]["basis"]
    spell = models.herald_of_ash_model(0.1, 10_000.0, 1_000.0, False, 1380.0, 20.0, 0.0, 0.0)
    assert spell[0] == 0.0 and "isn't an Attack" in spell[1][0]["basis"]
    gain, notes = models.herald_of_ash_model(0.1, 10_000.0, 1_000.0, True, 1380.0, 20.0, 0.0, 0.0)
    ignite = 9_000.0 * 1380 / 60 / 100  # 2,070 a second
    assert gain == pytest.approx(ignite * (1 - math.exp(-0.1 * 3.0)))
    assert notes[0]["entry"] == models.HOA_ENTRY
    # the boss's Fire resistance and a stronger own Ignite cut it
    resisted = models.herald_of_ash_model(0.1, 10_000.0, 1_000.0, True, 1380.0, 20.0, 50.0, 0.0)[0]
    assert resisted == pytest.approx(gain / 2)
    assert models.herald_of_ash_model(0.1, 10_000.0, 1_000.0, True, 1380.0, 20.0, 0.0, 5_000.0)[0] == 0.0
    assert models.herald_of_ash_model(0.1, 10_000.0, 1_000.0, True, 1380.0, 20.0, 0.0, 0.0,
                                      forbidden={models.HOA_ENTRY}) == (0.0, [])
