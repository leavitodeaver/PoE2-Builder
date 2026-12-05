"""MECHD18: coverage templates of MECH-D's slices (pure: no PoB engine)."""
from builder.ledger import coverage
from builder.search import models


def test_tornado_main_slows_the_boss_for_pobs_slowed_condition():
    """tornado_slow_%_at_max_range 30: an enemy MovementSpeed INC -15 (a Unique's 50% less) with the Tornado the main."""
    for name in (models.TORNADO, models.CHAYULAS_WILL):
        mods, notes = models.tornado_slow_mods(name, 30)
        assert mods == [models.raw_mod("MovementSpeed", "INC", -15, tag="TornadoSlow", enemy=True)]
        assert notes[0]["entry"] == models.TORNADO_SLOW_ENTRY and "Slowed" in notes[0]["basis"]


def test_tornado_side_skill_is_a_labelled_zero():
    mods, notes = models.tornado_slow_mods("Spark", 30, side=True)
    assert mods == [] and notes[0]["value"] == "not counted"
    assert models.tornado_slow_mods("Spark", 30) == ([], [])
    assert models.tornado_slow_mods(models.TORNADO, 0) == ([], [])


def test_mechd18_ledger_marks_its_stats():
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, models.TORNADO_SLOW_STAT, "Tornado") == ("model", models.TORNADO_SLOW_ENTRY)
    assert coverage.stat_covered(covered, "skill_moving_start_slowdown", "Snipe")[0] is not None
