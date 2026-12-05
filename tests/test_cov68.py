"""COV68 (5 Dec 2026; the coverage ranking's gem-stat "damage" slice): engine-free checks of the audit's readings."""

import pytest

from builder.ledger import coverage, entries


def test_a_condition_pob_sets_through_condlist_is_not_box_only():
    """PoB's CalcPerform / CalcDefence name modDB.conditions `condList` (CalcPerform 270 / 589) and set Surrounded
    (527) and Channelling (394) themselves, so stats PoB counts under them aren't box-only (Defy I / II, Crackling
    Barrier)."""
    computed = coverage.box_only_vars()
    if not computed:
        pytest.skip("no PoB source")
    assert ("Condition", "Surrounded") not in computed and ("Condition", "Channelling") not in computed
    boxed = coverage.gem_stat_box_conditions()
    assert "attack_damage_is_lucky_if_surrounded" not in boxed
    assert "return_%_of_maximum_mana_as_lightning_damage_to_attacker_while_channelling" not in boxed
    assert ("Condition", "Moved2m") in computed  # a box-only variable stays one


def test_cov68_entries_cover_their_stats_for_their_skills_only():
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "permafrost_shard_damage_+%_final_after_1_second", "Ice Shards")[0] == "model"
    assert coverage.stat_covered(covered, "mantra_of_destruction_purple_flame_all_damage_%_gained_as_chaos",
                                 "Mantra of Destruction") == ("model", "model-read-cov68-purple-flames")
    assert coverage.stat_covered(covered, "contagion_spread_magnitude_+%_final", "Contagion")[0] == "model"
    assert coverage.stat_covered(covered, "ice_volcano_fires_projectiles_every_x_ms", "Some Other Skill") is None
    zero = coverage.gem_stat_pattern_entry("shield_charge_acceleration_duration_ms", "Stampede")
    assert zero is not None and zero.id == "gem-stat-cov68-zero-value" and not zero.replace
    assert coverage.gem_stat_pattern_entry("shield_charge_acceleration_duration_ms", "Leap Slam") is None
    ids = {e.id for e in entries()}
    assert {"model-read-cov68-death-spreads", "model-read-cov68-snap-extra-remnant"} <= ids


def test_pob_legacy_gems_the_game_removed_are_gone_but_unverified_ones_are_not():
    """Overextend / Shock Conduction II / Infernal Legion III: 0.5.0 "Can no longer be obtained" (patch notes and poe2db);
    the drop-disabled four (poe2wiki, PoB's PRs, forum threads). Undermine has one source only: its rows stay open."""
    gone = coverage.gone_gems()
    for name in ("Overextend", "Shock Conduction II", "Infernal Legion III", "Murderous Intent", "Lasting Ground"):
        assert name in gone, name
    assert "Undermine" not in gone
    assert "Reverberate" in gone  # context.GONE_GEMS' own rows stay



def test_batch_2_entries():
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "blood_boil_application_interval_ms", "Blood Boil")[0] == "model"
    for stat in ("ancestral_cry_empowered_attacks_strike_X_additional_enemies",
                 "skill_empower_limitation_specifier_for_stat_description"):
        assert coverage.gem_stat_pattern_entry(stat, "Ancestral Cry").id == "gem-stat-cov68-other-enemies-only"
    for skill, kind in (("Killing Palm", "power"), ("Cull the Weak", "frenzy")):
        for rarity in ("rare", "unique"):
            entry = coverage.gem_stat_pattern_entry(f"skill_grant_X_{kind}_charges_against_{rarity}_monsters", skill)
            assert entry.id == "gem-stat-cov68-rare-unique-kill-grants" and not entry.replace
    # the Normal / Magic grant: COV71 links it to the charge readers' kills (test_cov71)
    assert coverage.gem_stat_pattern_entry("skill_grant_X_frenzy_charges_against_normal_and_magic_monsters",
                                           "Cull the Weak") is None


def test_batch_3_entries():
    covered = coverage.stat_entries()
    for stat, skill in (("active_skill_consumes_a_cold_infusion", "Frost Darts"),
                        ("ball_lightning_infused_burning_ground_interval_ms", "Ball Lightning"),
                        ("igneous_shield_gain_endurance_charge_on_block", "Magma Barrier"),
                        ("cannot_damage_bell", "Tempest Bell")):
        assert coverage.stat_covered(covered, stat, skill)[0] == "model", stat
    assert coverage.stat_covered(covered, "cannot_damage_bell", "Hollow Focus") is None
    entry = coverage.gem_stat_pattern_entry("full_armour_break_consume_uses_projectile_orientation", "High Velocity Rounds")
    assert entry.id == "gem-stat-cov68-hvr-consume-orientation" and not entry.replace
