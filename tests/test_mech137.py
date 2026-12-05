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


def test_heart_of_ice_aura_magnitude_raises_its_chill():
    """(R92-6) "increased Aura Magnitudes" scale Heart of Ice's Chill (its skill_chill_magnitude_is_aura_magnitude flag)."""
    from builder.search.conditions import heart_of_ice
    read = {"found": True, "level": 27, "min": 2346, "max": 3519, "inc": 390, "more": 1, "chillInc": 0, "chillMore": 1,
            "resist": 15}
    stats = {"EnemyAilmentThreshold": 71303, "PresenceRadius": 40, "_distance_choice": (4.0, "test")}
    assert heart_of_ice(read, [], stats)[0] == 0.0  # under the 30% floor
    share, how = heart_of_ice({**read, "auraInc": 50, "auraMore": 1}, [], stats)
    assert share == 1.0 and "Aura Magnitudes" in how and "R92-6" in how
    # added to the Chill-magnitude increases (one pool), not multiplied
    _, both = heart_of_ice({**read, "inc": 690, "chillInc": 20, "auraInc": 30}, [], stats)
    _, plain = heart_of_ice({**read, "inc": 690, "chillInc": 50}, [], stats)
    assert "x1.50 Chill Magnitude" in both and "x1.50 Chill Magnitude" in plain and "48.7% Chill" in both
    # an old bridge (no aura fields) reads as before
    assert heart_of_ice({**read, "inc": 690}, [], stats)[1] == heart_of_ice({**read, "inc": 690, "auraInc": 0}, [], stats)[1]


def test_bridge_reads_aura_effect_for_heart_of_ice():
    from pathlib import Path
    src = Path(__file__).resolve().parents[1].joinpath("engine", "bridge.lua").read_text(encoding="utf-8")
    body = src[src.index("function bridge.heartOfIce()"):]
    body = body[:body.index("\nend\n")]
    assert 'auraInc = jsonNumber(mods:Sum("INC", cfg, "AuraEffect"))' in body
    assert 'auraMore = jsonNumber(mods:More(cfg, "AuraEffect"))' in body


def test_rip_blood_remnants_raise_life_regeneration_from_bleeding_add_kills():
    import inspect
    import pytest
    from builder.search import assumptions, models
    assert (models.RIP_REGEN, models.RIP_SECONDS, models.RIP_CAP) == (10.0, 5.0, 100.0)  # SupportRipPlayer's stats
    kills = (0.4, 0.4, "adds")
    mods, notes = models.rip_remnant_mods(kills, 50.0, True)
    # 0.4 kills/s x 50% Bleeding = 0.2 Remnants/s, each 10% for 5 s: +10% on average
    assert mods == [models.raw_mod("LifeRegen", "INC", 10.0)] and "Recovery only" in notes[0]["basis"]
    assert models.rip_remnant_mods(kills, 100.0, True)[0][0]["value"] == pytest.approx(20.0)
    assert models.rip_remnant_mods((10.0, 10.0, "x"), 100.0, True)[0][0]["value"] == 100.0  # the cap
    assert models.rip_remnant_mods((0.0, 0.0, "lone boss"), 100.0, True)[0] == []  # no adds: nothing
    side_mods, side_notes = models.rip_remnant_mods(kills, 100.0, False)
    assert side_mods == [] and "side skill" in side_notes[0]["basis"]
    assert models.rip_remnant_mods(None, 100.0, True)[0] == []
    assert "models.rip_remnant_mods(getattr(build, \"kills\", None)" in inspect.getsource(assumptions)
