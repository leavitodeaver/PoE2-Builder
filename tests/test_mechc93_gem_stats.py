"""MECHC93: gem stats of the coverage slice "unclassified" closed by a ledger entry (ledger/entries/gems-mechc93.yaml).
Pure: the audit's stat lookup and the models' constants, no PoB."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from builder.ledger import coverage

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "vendor/PathOfBuilding-PoE2/src/Data/Skills"

# (stat, skill as the audit names it, the entry that closes it)
BATCH1 = [
    ("curse_repulsion_applies_X_fragility", "Repulsion", "model-read-mechc93-repulsion-fragility"),
    ("base_skill_exerted_itself", "Righteous Descent", "model-read-mechc93-descent-empowered"),
    ("mantra_of_illusions_cloned_skill_mana_cost_%", "Hollow Form", "model-read-mechc93-hollow-form-cost"),
    ("forge_hammer_maximum_hammers", "Forge Hammer", "model-read-mechc93-forge-hammer-count"),
    ("runic_tempering_max_runes", "Runic Tempering", "model-read-mechc93-runic-tempering-plates"),
    ("runic_tempering_hit_per_rune", "Runic Tempering", "model-read-mechc93-runic-tempering-plates"),
    ("spear_wall_cm_per_spear", "Spearfield", "model-read-mechc93-spearfield-spears"),
    ("spear_wall_maximum_active_spears", "Spearfield", "model-read-mechc93-spearfield-spears"),
    ("active_skill_can_overload", "Neural Overload", "model-read-mechc93-neural-overload"),
    ("curses_reflected_to_self", "Atziri's Allure", "model-read-mechc93-atziris-allure-reflect"),
    ("skill_leylines_respawn_time_ms", "Leylines", "model-read-mechc93-leylines-respawn"),
    ("voltaic_barrier_active_actions_limit", "Voltaic Barrier", "model-read-mechc93-voltaic-one-wall"),
    ("temporal_rift_snapshot_interval", "Temporal Rift", "model-read-mechc93-temporal-rift-snapshots"),
    ("temporal_rift_maximum_snapshots", "Temporal Rift", "model-read-mechc93-temporal-rift-snapshots"),
    ("toxic_domain_mana_cost_+%", "Toxic Domain", "model-read-mechc93-toxic-domain-cost"),
    ("spark_pathing_width_bounds", "Spark", "model-read-mechc93-spark-lane"),
    ("gain_dangerous_resolve_stack_per_X_ms_channeling", "Deadly Resolve", "model-read-mechc93-deadly-resolve-stages"),
    ("minion_on_death_heal_nearby_minions_for_%_of_life_and_remove_ailments", "Deathmarch",
     "model-read-mechc93-deathmarch-heal"),
    ("base_circle_of_power_mana_%_spend_per_upgrade", "Rite of Restoration", "model-mechc76-rite-of-restoration"),
]


@pytest.mark.parametrize("stat, skill, entry", BATCH1)
def test_batch1_stats_are_credited_to_their_model_for_their_skill_only(stat, skill, entry):
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, stat, skill) == ("model", entry)
    if stat == "spark_pathing_width_bounds":  # (Empowered Sparks' copy: COV76 d3531a40c's empowered_sparks reader; TRAIN172)
        assert coverage.stat_covered(covered, stat, "Empowered Sparks") == ("model", "model-read-cov76-empowered-spark-lane")


def _pob_value(stat: str) -> set[float]:
    pattern = re.compile(r'\{ "' + re.escape(stat) + r'", (-?[\d.]+) \}')
    return {float(v) for f in SKILLS.glob("*.lua") for v in pattern.findall(f.read_text(encoding="utf8", errors="ignore"))}


def test_the_models_constants_are_the_skills_stat_values():
    from builder.search import assumptions, conditions, models

    assert _pob_value("curse_repulsion_applies_X_fragility") == {conditions.REPULSION_FRAGILITY}
    assert _pob_value("mantra_of_illusions_cloned_skill_mana_cost_%") == {models.HOLLOW_COST_PCT}
    assert _pob_value("runic_tempering_max_runes") == {models.RUNIC_PLATES}
    assert _pob_value("runic_tempering_hit_per_rune") == {models.RUNIC_HITS_PER_PLATE}
    per_metre, _, cap, *_ = models.HAZARD_LAYOUTS["Spearfield"]
    assert _pob_value("spear_wall_cm_per_spear") == {100 / per_metre}
    assert _pob_value("spear_wall_maximum_active_spears") == {cap}
    assert _pob_value("skill_leylines_respawn_time_ms") == {conditions.LEYLINE_RESPAWN * 1000}
    assert _pob_value("temporal_rift_snapshot_interval") == {250}
    assert _pob_value("temporal_rift_maximum_snapshots") == {16}
    assert 16 * 0.25 == assumptions.PHASED_DELAY
    assert _pob_value("toxic_domain_mana_cost_+%") == {assumptions.TOXIC_COST_PCT}
    assert _pob_value("gain_dangerous_resolve_stack_per_X_ms_channeling") == {models.DEADLY_RESOLVE_STAGE_EVERY * 1000}
    assert {35.0} <= _pob_value("base_circle_of_power_mana_%_spend_per_upgrade")
    assert models.RITE_MANA_SHARE == 0.35
    assert _pob_value("forge_hammer_maximum_hammers") == {1}
    assert _pob_value("voltaic_barrier_active_actions_limit") == {1}


# Batch 2: aim / pathing / marker / interface / PvP / visual flags marked as moving no number, and two model links
BATCH2 = [
    ("projectiles_normal_distribution_height_mean", "Galvanic Shards", "gem-stat-mechc93-projectile-launch-height"),
    ("projectiles_normal_distribution_height_standard_deviation", "Permafrost Bolts",
     "gem-stat-mechc93-projectile-launch-height"),
    ("pvp_skill_dot_attack_time_override_ms", "Contagion", "gem-stat-mechc93-pvp-time-overrides"),
    ("skill_override_pvp_scaling_time_ms", "Herald of Blood", "gem-stat-mechc93-pvp-time-overrides"),
    ("active_skill_ignore_setting_aim_stance", "Barrage", "gem-stat-mechc93-aim-and-targeting"),
    ("dynamic_target_updating_prioritises_movement_vector", "Black Powder Blitz", "gem-stat-mechc93-aim-and-targeting"),
    ("ice_fragment_auto_aim_roll_fudge", "Ice Fragments", "gem-stat-mechc93-aim-and-targeting"),
    ("active_skill_enable_movement_cancelling", "Spiral Volley", "gem-stat-mechc93-aim-and-targeting"),
    ("skill_does_not_pathfind", "Align Fate", "gem-stat-mechc93-no-pathfind"),
    ("command_skill_no_command_marker", "Command", "gem-stat-mechc93-command-markers"),
    ("command_minion_does_not_interrupt", "Command", "model-read-mechc93-djinn-one-command"),
    ("crossbow_ammo_skill_does_not_transition", "Compose Requiem", "gem-stat-mechc93-crossbow-ammo-ui"),
    ("fixed_projectile_height", "Elemental Expression", "gem-stat-mechc93-visual-projectiles"),
    ("terrain_arrow_attachment_chance_reduction_+%", "Fork", "gem-stat-mechc93-visual-projectiles"),
    ("skill_can_see_monster_categories", "Tame Beast", "gem-stat-mechc93-see-monster-categories"),
    ("random_projectile_direction", "Frost Darts", "model-read-mechc93-frost-darts-chunks"),
]


@pytest.mark.parametrize("stat, skill, entry", BATCH2)
def test_batch2_stats_are_closed_for_their_skills(stat, skill, entry):
    covered = coverage.stat_entries()
    status = "model" if entry.startswith("model-") else "ledger"
    assert coverage.stat_covered(covered, stat, skill) == (status, entry)


def test_a_no_effect_entry_adds_no_modifier():
    from builder.ledger import entries

    marks = [e for e in entries() if e.id.startswith("gem-stat-mechc93-")]
    assert marks and all(e.kind == "gem_stat" and e.raw["replace"] == [] for e in marks)
    for e in marks:  # (each entry's pattern matches exactly its own stats)
        assert all(e.pattern.search(s) for s in e.raw["stats"])


BATCH3 = [
    ("skill_disabled_unless_cloned", "Ballista Bolt", "model-read-mechc93-clone-only-skills"),
    ("skill_disabled_unless_cloned", "SupportMirageArcherPlayer", "model-read-mechc93-clone-only-skills"),
    ("skill_disabled_unless_cloned", "Artillery", "model-gem5-artillery-totem"),  # (GEM5's, unchanged)
    ("ignore_skill_weapon_restrictions", "Deadly Resolve", "gem-stat-mechc93-no-weapon-or-form-check"),
    ("shapeshift_ignore_form_check", "SupportFeralInvocationPlayer", "gem-stat-mechc93-no-weapon-or-form-check"),
    ("skill_can_flicker", "Killing Palm", "gem-stat-mechc93-extra-targets-lone-boss"),
    ("blood_tendrils_beam_count", "Exsanguinate", "gem-stat-mechc93-extra-targets-lone-boss"),
    ("transfer_hexes_to_X_nearby_enemies_on_kill", "Hex Bloom", "model-missing6-curses-on-packs"),  # (MISSING6, U134)
    ("wall_maximum_length", "Shield Wall", "model-read-mechc93-shield-wall-length"),
    ("wall_maximum_length_+%", "Ahn's Citadel", "model-read-mechc93-shield-wall-length"),
    ("wall_maximum_length", "Flame Wall", "gem-stat-mechc93-flame-wall-length"),
]


@pytest.mark.parametrize("stat, skill, entry", BATCH3)
def test_batch3_stats_are_closed_for_their_skills(stat, skill, entry):
    covered = coverage.stat_entries()
    status = "model" if entry.startswith("model-") else "ledger"
    assert coverage.stat_covered(covered, stat, skill) == (status, entry)


@pytest.mark.parametrize("stat, skill, entry", [
    ("wall_maximum_length", "Frost Wall", "model-read-cov76-crystal-wall-length"),
    ("wall_maximum_length", "Glacial Bolt", "model-read-cov76-crystal-wall-length"),
    ("wall_maximum_length_+%", "Fortress I", "model-read-cov76-fortress-wall-length")])
def test_wall_lengths_that_may_set_a_crystal_count_stay_open(stat, skill, entry):
    # (TRAIN172: no longer open: COV76 e8d42ecc9's Ice Crystal model reads the wall's own length at its gem level)
    assert coverage.stat_covered(coverage.stat_entries(), stat, skill) == ("model", entry)


def test_opening_moves_daze_stays_open_while_its_model_counts_it_as_0():
    """(POE2T11677) conditions' Daze model lists Opening Move but counts it 0 ("only the fight's opening hit, not counted
    (an UNDERCOUNT, 8 s of the fight)"): not a reader, so the row stays open (routed to MECH-A).
    (TRAIN 170: MECH-A's MECH142 reads it since, model-mech142-opening-move-daze; test_mech142 asserts the model)"""
    assert coverage.stat_covered(coverage.stat_entries(), "daze_on_hit_vs_enemies_at_full_life", "Opening Move") == (
        "model", "model-mech142-opening-move-daze")


BATCH4 = [
    ("throw_flask_effects_type", "Acidic Concoction", "gem-stat-mechc93-no-number-flags-b4"),
    ("unleash_blizzard_minimum_bolt_frequency_ms", "Hailstorm", "gem-stat-mechc93-no-number-flags-b4"),
    ("wing_blast_cone_pullback_%", "Wing Blast", "gem-stat-mechc93-no-number-flags-b4"),
    ("tornado_pull_strength_%", "Tornado", "gem-stat-mechc93-no-number-flags-b4"),
    ("monster_no_life_es_scaling_from_rarity", "Companion: {0}", "gem-stat-mechc93-no-number-flags-b4"),
    ("support_called_shots_enable_directional_buff", "Alignment II", "model-read-mechc93-b4-links"),
    ("chance_to_cast_on_bear_warcry_%", "SupportFerociousRoarPlayer", "model-read-mechc93-b4-links"),
    ("ring_of_bone_spike_break_chance_%", "Bone Cage", "model-read-mechc93-b4-links"),
]


@pytest.mark.parametrize("stat, skill, entry", BATCH4)
def test_batch4_stats_are_closed_for_their_skills(stat, skill, entry):
    covered = coverage.stat_entries()
    status = "model" if entry.startswith("model-") else "ledger"
    assert coverage.stat_covered(covered, stat, skill) == (status, entry)


def test_batch4_constants():
    from builder.search import assumptions, models

    assert _pob_value("called_shot_aiming_delay_ms") >= {models.ALIGNMENT_DELAY * 1000}
    assert assumptions.STOICISM_CAP == 20.0
    assert _pob_value("unleash_blizzard_maximum_bolt_frequency_ms") == {300}
    assert _pob_value("zombie_base_decay_rate_permyriad") == {0}
    assert _pob_value("ring_of_bone_spike_break_chance_%") == {100}


def _main(name, stat_set, group=1):
    from builder.search.models import Skill
    return Skill(name=name, group=group, attack=True, stat_set=stat_set)


def test_perfection_stacks_scale_with_perfect_releases_and_tasalio_holds_five(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHCB1: pins the 0.5 Perfection 4 x 5% / Rhythm 5 x 10% (1.0: tests/test_r10_mechc2.py))
    from builder.search import models

    mods, notes = models.perfection_model(_main("Gathering Storm", "Perfect Dash"), ["Perfection"], 0.25)
    # (MECHD26, RESEARCH102 R102-5: a new stack refreshes all, so 2.5 releases a 10 s hold 4 stacks; per stack 12.5 the row)
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("Damage", "MORE", 20.0)]  # 4 x 5%
    assert "row, each stack its own 10 s: 2.50 stacks, 12.5% more" in notes[0]["basis"]
    slow = models.perfection_model(_main("Gathering Storm", "Perfect Dash"), ["Perfection"], 0.05)[0]
    assert slow[0]["value"] == 2.5  # (under one release a 10 s: the stacks lapse, 0.5 x 5%)
    assert "skill" not in mods[0] or not mods[0].get("skill")  # all your damage
    mods, _ = models.perfection_model(_main("Snipe", "Arrow"), ["Perfection", "Tasalio's Rhythm"], 1.0)
    assert sorted((m["value"], bool(m.get("skill"))) for m in mods) == [(20.0, False), (50.0, True)]
    assert coverage.stat_covered(coverage.stat_entries(), "gain_X_tasalios_perfection_on_perfect_timing",
                                 "Tasalio's Rhythm") == ("model", models.PERFECTION_ENTRY)


def test_an_imperfect_release_builds_no_stacks_and_the_switch_turns_it_off():
    from builder.search import models

    mods, notes = models.perfection_model(_main("Gathering Storm", "Normal Dash"), ["Tasalio's Rhythm"], 1.0)
    assert mods == [] and notes and notes[0]["value"] == "0 stacks"
    assert models.perfection_model(_main("Perfect Strike", "Perfect Strike"), ["Perfection"], 1.0,
                                   {models.PERFECTION_ENTRY}) == ([], [])
    assert models.perfection_model(_main("Perfect Strike", "Perfect Strike"), ["Fork"], 1.0) == ([], [])


def test_animus_exchange_turns_recovered_life_into_ward():
    from builder.search import models

    level = {models.ANIMUS_LIFE_STAT: 800, models.ANIMUS_WARD_STAT: 70}
    ward, how = models.animus_exchange_ward(level, 4.0, 2000.0, 1000.0)
    assert abs(ward - 0.7 * 800 / 4) < 1e-9 and "Ward/s" in how  # 140 Ward/s
    ward, how = models.animus_exchange_ward(level, 4.0, 500.0, 1000.0)  # Life below the cap: it takes what there is
    assert abs(ward - 0.7 * 500 / 4) < 1e-9
    ward, how = models.animus_exchange_ward(level, 4.0, 2000.0, 50.0)  # held to the Life recovered
    assert abs(ward - 0.7 * 50) < 1e-9 and "held to" in how
    assert models.animus_exchange_ward(level, 4.0, 2000.0, 1000.0, {models.ANIMUS_ENTRY}) == (0.0, "")
    assert models.animus_exchange_ward({}, 4.0, 2000.0, 1000.0) == (0.0, "")
    assert _pob_value(models.ANIMUS_WARD_STAT) == {models.ANIMUS_WARD_PCT}


def test_devour_regenerates_its_value_per_target():
    from builder.search import recovery

    rate, how = recovery.devour_life(337, 0.5, "the main skill")
    assert rate == 168.5 and "targets/s" in how
    assert recovery.devour_life(337, 0.0, "no targets") == (0.0, "")
    assert recovery.devour_life(0, 1.0, "") == (0.0, "")
    assert recovery.DEVOUR_LIFE_STAT == "wyvern_devour_life_restoration"  # (a level stat: 337 at level 20)


def test_runic_extraction_makes_verisium_infusions_from_kills_only():
    from builder.search import assumptions as A

    present = {"Skyfall": {"name": "Skyfall", "supportStats": {A.EXTRACTION_STAT: 35}}}
    rate, how = A.extraction_remnants(present, 0.04, "the King's totems")
    assert abs(rate - 0.014) < 1e-12 and "LOW" in how
    assert A.extraction_remnants(present, 0.0, "a lone boss") == (0.0, "")
    supply, used = A.infusion_supply({}, [], set(), extraction=(rate, how))
    assert abs(supply["Any"] - 0.014) < 1e-12 and any("Runic Extraction" in u for u in used)
    supply, _ = A.infusion_supply({}, [], set())
    assert supply["Any"] == 0.0
    assert _pob_value(A.EXTRACTION_STAT) == {35.0}


@pytest.mark.parametrize("stat, skill, entry", [
    ("shattering_spite_area_+%_per_lance_with_at_least_5_lances", "Shattering Spite", "model-read-mechc93-b4-links"),
    ("skill_leylines_density_per_myriad", "Leylines", "gem-stat-mechc93-leylines-density")])
def test_the_real_stat_ids_are_closed(stat, skill, entry):
    status = "model" if entry.startswith("model-") else "ledger"
    assert coverage.stat_covered(coverage.stat_entries(), stat, skill) == (status, entry)


def test_placement_spread_left_open():
    """(MECHC98, AUDIT60 A60-13) Kelari's beetles' placement spread could move a beetle off a small boss. (TRAIN172: COV76
    d3531a40c closes it: the 0.7 m scatter sits inside Sandblast's 1.5 m area, aimed at the boss; its checked note)"""
    assert coverage.stat_covered(coverage.stat_entries(), "command_location_placement_variance", "Command") == (
        "ledger", "gem-stat-cov76-command-placement-scatter")
