"""MECH137: coverage of gem stats (the manager's coverage standing job). Engine-free."""
from builder.ledger import coverage


def test_batch1_stats_are_covered_for_their_skills():
    covered = coverage.stat_entries()
    for stat, skill, entry in (
            ("support_bursting_plague_max_value_%_of_max_life", "Bursting Plague", "model-mech137-bursting-plague-cap"),
            ("caltrops_only_spawn_laterally", "Caltrops", "model-mech137-caltrops-lateral"),
            ("skill_hollow_shell_spent_ward_%_to_grant_as_guard", "Hollow Shell", "model-mech137-hollow-shell-guard")):
        assert coverage.stat_covered(covered, stat, skill) == ("model", entry)
    rune = coverage.gem_stat_pattern_entry("rune_hazard_detonate_time_ms", "Conductive Runes")
    assert rune is not None and rune.id == "gem-mech137-rune-detonate-delay" and not rune.replace
    # its sibling (MECHC93's claim) is not swept in by this entry
    assert coverage.gem_stat_pattern_entry("rune_hazard_arming_time_ms", "Conductive Runes") is not rune


def test_bursting_plague_and_conductive_readers_still_say_what_the_entries_lean_on():
    import inspect
    from builder.search import models
    assert "Bursting Plague" in models.DEATH_SPREAD_SKILLS
    assert "0 on a lone boss" in inspect.getsource(models.death_spread_notes)
    # Conductive Runes' explosion carries no early-hazard stat, so hazard_early_model never cuts it (bridge EARLY_HAZARD)
    assert "Conductive Runes" in models.HAZARD_SKILLS
