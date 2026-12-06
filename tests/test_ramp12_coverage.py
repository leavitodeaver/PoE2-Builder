"""RAMP12 (coverage, GEM66's behaviour slice shared): each stat the RAMP12 entries close is covered for its skills, and
the stats left open on purpose stay open (Doedre's Undoing's curse areas: MECH81's held undercount). Engine-free."""
import pytest

from builder.ledger import coverage

COVERED = [
    ("maximum_dangerous_resolve_stacks", "Deadly Resolve", "model"),
    ("dangerous_resolve_explosion_cooldown_ms", "Deadly Resolve", "model"),
    ("dangerous_resolve_explosion_on_receive_hit_chance_%", "Deadly Resolve", "model"),
    ("base_number_of_sigil_of_power_allowed", "Sigil of Power", "model"),
    ("base_number_of_sigil_of_power_allowed", "Rite of Restoration", "model"),
    ("sacred_ground_life_regeneration_for_allies_per_minute_per_stage", "Rite of Restoration", "model"),
    ("number_of_lightning_rods_allowed", "Shockchain Arrow", "model"),
    ("number_of_tornados_allowed", "Tornado", "model"),
    ("number_of_tornados_allowed", "Elemental Storm", "ledger"),
    ("base_number_of_ice_volcanos_allowed", "Fragments of the Past", "model"),
    ("number_of_poison_cloud_allowed", "Decompose", "model"),
    ("base_number_of_tempest_bells_allowed", "Tempest Bell", "model"),
    ("icestorm_max_number_of_storms", "Icestorm", "model"),
    ("command_skill_consumes_x_stacks_of_tangmazu_raven_to_use", "Command", "model"),
    ("runic_tempering_backlash_cooldown_ms", "Runic Tempering", "model"),
    ("solaris_spear_number_of_pulses", "Spear of Solaris", "model"),
    ("maximum_curse_zones_allowed", "Cursed Ground", "model"),
    ("maximum_grounding_shocks_allowed", "Static Shocks", "ledger"),
]


SHARED = {"model-mechc76-rite-of-restoration", "model-mech112-static-shocks", "model-read-cov66-skittering-stone"}


@pytest.mark.parametrize("stat, skill, status", COVERED)
def test_ramp12_stats_covered(stat, skill, status):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    # (RAMP15 at the TRAIN 168 rebase: five of these stats are now covered by the other lane's entry on main for the same
    # single model: MECHC76's Rite, MECH112's Static Shocks, COV66's Skittering Stone; RAMP12's duplicates removed)
    assert got is not None and (got[1] in SHARED or (got[0] == status and "ramp12" in got[1])), got


def test_doedre_curse_areas_stay_open():
    got = coverage.stat_covered(coverage.stat_entries(), "maximum_curse_zones_allowed", "Doedre's Undoing")
    assert got is None or "ramp12" not in got[1]


BATCH2 = [
    ("wardbound_minion_maximum_number_of_casts", "Wardbound Minions", "model"),
    ("maximum_hatching_elementals_allowed", "Skittering Stone", "model"),
    ("support_hatching_elementals_hatch_after_X_deaths_in_radius", "Skittering Stone I", "model"),
    ("active_skill_ground_effect_area_of_effect_+%_final_per_second", "Decompose", "ledger"),  # (RAMP16: Gas Arrow / Gas Grenade now model-ramp16-cloud-growth)
    ("active_skill_ground_effect_area_of_effect_+%_final_per_second_max", "Decompose", "ledger"),
    ("windstorm_base_maximum_number_of_storms", "Whirlwind Lance", "ledger"),
]


@pytest.mark.parametrize("stat, skill, status", BATCH2)
def test_ramp12_batch2_covered(stat, skill, status):
    got = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    # (RAMP15 at the TRAIN 168 rebase: five of these stats are now covered by the other lane's entry on main for the same
    # single model: MECHC76's Rite, MECH112's Static Shocks, COV66's Skittering Stone; RAMP12's duplicates removed)
    assert got is not None and (got[1] in SHARED or (got[0] == status and "ramp12" in got[1])), got
