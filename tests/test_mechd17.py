"""MECHD17: coverage templates of MECH-D's slices (pure: no PoB engine)."""
import pytest

from builder.ledger import coverage
from builder.search import bosses, models


def test_skyfall_lands_after_its_fall_on_the_boss_still_there():
    """comet_fall_time_ms (SkyfallPlayer 470): x still_there(its radius, 0.47 s), as Comet's 0.55 s."""
    boss = {"_boss": bosses.WORST}
    sky = models.Skill("Skyfall", 1, spell=True)
    mods, notes = models.delayed_landing_model(sky, boss, 3.0)
    still = bosses.still_there(boss, 3.0, 0.47)[0]
    assert 0.9 < still < 1 and mods[0]["value"] == pytest.approx(100 * (still - 1), abs=1e-3)
    assert "Skyfall lands 0.47 s" in notes[0]["basis"]
    comet = models.delayed_landing_model(models.Skill("Comet", 1, spell=True), boss, 3.0)[0][0]["value"]
    assert comet < mods[0]["value"] < 0  # a shorter fall loses less


def test_mechd17_ledger_marks_its_stats():
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "comet_fall_time_ms", "Skyfall") == (
        "model", "model-mechd17-skyfall-delayed-landing")
