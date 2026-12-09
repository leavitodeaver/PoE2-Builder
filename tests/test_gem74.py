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


# (GEM74, A61-5 / R97-4) Ice Crystal explosions on the boss a use
def test_glacial_bolt_crystals_by_breaker_and_wall_length():
    whole, how = models.crystal_explosions_a_use("Glacial Bolt", 0.0, 1.0, True)
    assert whole == pytest.approx(16.0) and "R97-4" in how  # (two walls of ~8: a Warcry takes all)
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 1.0, False)[0] == pytest.approx(1.0)  # (a single hit)
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 4.0, False)[0] == pytest.approx(8.0)  # (Gelid Palm ~4 x 2)
    assert models.crystal_explosions_a_use("Glacial Bolt", 100.0, 1.0, True)[0] == pytest.approx(32.0)  # (Wall Fortress)
    assert models.crystal_explosions_a_use("Frost Wall", 65.0, 1.0, True)[0] == pytest.approx(7.0 * 1.65)  # (Ahn's Citadel)
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 2.0, False, stay=0.5)[0] == pytest.approx(1.0)


def test_one_crystal_makers_keep_pobs_one_times_the_reach():
    assert models.crystal_explosions_a_use("Frozen Locus", 0.0, 7.0, True, stay=0.8)[0] == pytest.approx(0.8)


def test_crystal_explosion_model_scales_only_a_wall_maker_scored_on_its_explosion():
    wall = models.Skill("Frost Wall", group=1, spell=True)
    mods, notes = models.crystal_explosion_model(wall, "Frost Wall", 7.0, "test")
    assert notes[0]["value"] == "x7.00" and all(m.get("hit_cut") == pytest.approx(7.0) for m in mods)
    assert models.crystal_explosion_model(wall, "Lightning-Infused", 7.0, "t")[1]  # (its other explosion set too)
    bolt = models.Skill("Glacial Bolt", group=1, attack=True)
    assert models.crystal_explosion_model(bolt, "Projectile", 16.0, "t") == ([], [])  # (the bolt set: no change)
    zenith = models.Skill("Midnight Zenith", group=1)
    assert models.crystal_explosion_model(zenith, "Crystal", 5.0, "t") == ([], [])  # (MECHB55's model)
    assert models.crystal_explosion_model(wall, "Frost Wall", 7.0, "t",
                                          forbidden={models.CRYSTAL_EXPLOSION_ENTRY}) == ([], [])


def test_cov76_the_wall_length_at_the_gem_level_sets_the_crystals():
    """(COV76, models.CRYSTAL_WALL_BASE_STAT's note) the gem's own wall_maximum_length / 0.8 m, the table's count without it."""
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 1.0, True)[0] == pytest.approx(7.0)  # (the table)
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 1.0, True, length=5.6)[0] == pytest.approx(7.0)  # (gem 20)
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 1.0, True, length=2.8)[0] == pytest.approx(3.5)  # (gem 1)
    got, how = models.crystal_explosions_a_use("Frost Wall", 100.0, 1.0, True, length=7.0)  # (gem 25, Fortress +100%)
    assert got == pytest.approx(17.5) and "7 m wall" in how
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 1.0, True, length=6.3)[0] == pytest.approx(2 * 6.3 / 0.8)
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 1.0, True, length=0.0)[0] == pytest.approx(7.0)  # (unread)
    # only the crystals in reach count: a longer wall changes nothing inside a short reach
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 1.0, True, reach=2.3, length=7.0)[0] == pytest.approx(5.0)
