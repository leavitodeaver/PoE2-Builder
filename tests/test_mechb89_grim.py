"""MECHB89: Grim Pillars' spears on the boss (models.grim_pillars_model; GEM58's question). Pure."""
import pytest

from builder.search import models

# Grim Pillars (GEM58's question): eruptions / explosions reaching the boss over PoB's one a cast
GP = models.Skill("Grim Pillars", 1, spell=True)
SETS = [{"label": "Pillars", "AverageDamage": 100.0, "Speed": 1.0}, {"label": "Explosion", "AverageDamage": 200.0,
                                                                      "Speed": 1.0}]
ASH = "Arbiter of Ash"


def test_disc_overlap():
    import math
    assert models.disc_overlap(1, 1, 0) == pytest.approx(math.pi)
    assert models.disc_overlap(1, 1, 2.5) == 0.0
    assert models.disc_overlap(2, 1, 0.5) == pytest.approx(math.pi)
    assert 0 < models.disc_overlap(1, 1, 1) < math.pi


def test_explosions_follow_who_breaks_the_spears():
    # no breaker and no boss breaks: no explosion (the floor)
    assert models.pillar_explosions(8.0, 10.0, 20.0, 0.0, 0.0, 0.0, 0.5)[0] == 0.0
    # the build's breakers: one spear near the boss a use, at most what stands there
    rate, standing, _, _ = models.pillar_explosions(8.0, 10.0, 20.0, 0.0, 0.0, 2.0, 0.5)
    assert rate == pytest.approx(2.0) and standing <= 20.0
    # the boss breaking spears: every covered spear explodes, `boss_near` of them on the boss
    rate, standing, broke, early = models.pillar_explosions(8.0, 10.0, 20.0, 0.5, 0.4, 0.0, 0.5)
    assert rate == pytest.approx(broke * 0.4 * (1 - 0.8 * early)) and broke <= 8.0 + 1e-9 and 0 < early < 1


def test_the_model_reads_the_boss_areas_and_the_totems_place():
    mods, notes = models.grim_pillars_model(GP, "Explosion", SETS, 1.0, ASH, 1.0, 3.0, 0.5, 1.0, 0.0, "none",
                                            20.0, 10.0)
    value = float(notes[0]["value"][1:])
    assert value > 0 and "aimed at you" in notes[0]["basis"] and "80% less" in notes[0]["basis"]
    # a Spell Totem dropped on the boss: its spears stand round the boss, more of them explode on it
    _, at = models.grim_pillars_model(GP, "Explosion", SETS, 1.0, ASH, 1.0, 6.0, 0.5, 1.0, 0.0, "none", 20.0, 10.0,
                                      at_boss=True)
    _, away = models.grim_pillars_model(GP, "Explosion", SETS, 1.0, ASH, 1.0, 6.0, 0.5, 1.0, 0.0, "none", 20.0, 10.0)
    assert float(at[0]["value"][1:]) > float(away[0]["value"][1:]) and "Spell Totem" in at[0]["basis"]
    # the eruption: the spears whose 1.2 m reaches the boss, of 8
    _, erupt = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 1.0, 0.5, 1.0, 0.0, "none", 20.0, 10.0)
    assert 0 < float(erupt[0]["value"][1:]) <= 8
    # not the main, or the entry forbidden: nothing
    assert models.grim_pillars_model(models.Skill("Spark", 1), "Explosion", SETS, 1.0, ASH, 1.0, 3.0, 0.5, 1.0, 0.0,
                                     "", 20.0, 10.0) == ([], [])
    assert models.grim_pillars_model(GP, "Explosion", SETS, 1.0, ASH, 1.0, 3.0, 0.5, 1.0, 0.0, "", 20.0, 10.0,
                                     forbidden={models.GRIM_PILLARS_ENTRY}) == ([], [])


def test_hazard_early_model_leaves_a_modelled_main_grim_pillars_to_its_own_model():
    gp = models.Skill("Grim Pillars", 1, spell=True, early_hazard={"kind": "hazard", "more": -80})
    mods, notes = models.hazard_early_model([gp], {}, hitters=set())
    assert mods and notes  # (a plain hazard reading: set off at once, x0.2)
    assert models.hazard_early_model([gp], {}, hitters=set(), own={"Grim Pillars"}) == ([], [])
