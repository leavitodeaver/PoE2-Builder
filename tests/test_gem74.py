"""GEM74: Advancing Storm / Morgana's Tempest carry a Storm from the user to its target (RESEARCH97 R96-5): its hits on a
still boss start after the travel, which PoB ignores (models.storm_travel_model)."""
import pytest

from builder.search import models


def storm(name: str = "Firestorm") -> models.Skill:
    return models.Skill(name, group=1, spell=True)


def test_research_worked_example_firestorm_from_five_metres():
    # R96-5's worked example: Firestorm 3.0 m, 6 s, boss 0.5 m, cast from 5 m: 1.5 m / 2.5 m/s = 0.6 s = 10% lost
    mods, notes = models.storm_travel_model(storm(), 25, 0, 6.0, 3.0, 0.5, 5.0, "test")
    assert notes and notes[0]["value"] == "x0.900"
    assert all(m.get("hit_cut") == pytest.approx(0.9) for m in mods)


def test_morganas_tempest_is_faster():
    # Morgana's: 2.6 m area after -25%, 4.0 m/s: 1.9 / 4.0 = 0.475 s of 6 s (R96-5: ~8%)
    _, notes = models.storm_travel_model(storm(), 25, 60, 6.0, 2.6, 0.5, 5.0, "test")
    assert notes[0]["value"] == "x0.921"


def test_nothing_lost_at_melee_or_without_the_support():
    assert models.storm_travel_model(storm(), 25, 0, 6.0, 3.0, 0.5, 2.0, "test") == ([], [])
    assert models.storm_travel_model(storm(), 0, 0, 6.0, 3.0, 0.5, 5.0, "test") == ([], [])
    assert models.storm_travel_model(storm(), 25, 0, 0.0, 3.0, 0.5, 5.0, "test") == ([], [])
    assert models.storm_travel_model(storm(), 25, 0, 6.0, 3.0, 0.5, 5.0, "test",
                                     forbidden={models.STORM_TRAVEL_ENTRY}) == ([], [])


def test_a_storm_shorter_than_its_travel_lands_nothing():
    _, notes = models.storm_travel_model(storm(), 25, 0, 1.0, 1.0, 0.3, 12.0, "test")
    assert notes[0]["value"] == "x0.000"


def test_rows_name_melee_and_pob():
    _, notes = models.storm_travel_model(storm("Thunderstorm"), 25, 0, 12.0, 2.3, 0.5, 5.0, "test")
    assert "melee range (2 m) x1.000" in notes[0]["basis"] and "(PoB) x1.000" in notes[0]["basis"]
    assert notes[0]["value"] == "x0.927"  # R96-5: Thunderstorm 0.88 s of 12 s = 7%


def test_molten_branches_ask_the_shared_reach_for_the_seen_side_angles():
    # (GEM74, AUDIT62 A62-10) Assumptions.molten_aftershock passes seen=True to MECH-B's fissure_branch_reach, the
    # reading MECHB115 (a1029da0) made its headline: the molten branches and the fissure branches agree
    import inspect

    from builder.search.assumptions import Assumptions

    source = inspect.getsource(Assumptions.molten_aftershock)
    call = source[source.index("branch_reach(models.FISSURE_SETS"):]
    assert "seen=True" in call[:call.index("for maker in branches")]
