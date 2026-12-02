"""MECHB95: Grim Pillars' eruptions of one cast each hit the boss (RESEARCH84 R84-4)."""
import pytest

from builder.search import models

GP = models.Skill(models.GRIM_PILLARS, 1)
SETS = [{"label": "Pillars", "AverageDamage": 100.0, "Speed": 1.0}, {"label": "Explosion", "AverageDamage": 200.0,
                                                                     "Speed": 1.0}]
ASH = "Arbiter of Ash"


@pytest.mark.parametrize("radius,apart,table", [
    (0.5, 0.0, 1.35), (1.0, 0.0, 2.05), (1.0, 2.0, 1.99), (1.0, 3.0, 1.34), (1.5, 2.0, 2.43), (1.5, 4.0, 1.11),
    (2.0, 0.0, 4.13), (2.0, 4.0, 1.38)])
def test_the_closed_form_matches_research84s_monte_carlo_table(radius, apart, table):
    # (R84-4's table, scratch/research84/gp_mc.py: 8 spears uniform in a 4 m disc, re-placed if inside the body)
    got = 8 * models.pillar_eruption_share(4.0, 1.2, radius, apart)
    assert got == pytest.approx(table, abs=0.06)


def test_the_eruption_headline_counts_every_spear_that_reaches_with_rows_one_and_all():
    _, notes = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 2.0, 1.0, 1.0, 0.0, "none", 20.0, 10.0)
    value = float(notes[0]["value"][1:])
    assert value == pytest.approx(8 * models.pillar_eruption_share(4.0, 1.2, 1.0, 2.0), abs=1e-3)
    assert value > 1.0  # (more than the old one-a-cast reading at 2 m of a 1 m body)
    basis = notes[0]["basis"]
    assert "one hit a cast when any reaches it" in basis and "all 8 spears" in basis and "R84-4" in basis
    # farther away fewer; a bigger body more; a Spell Totem on the boss as standing at it
    far = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 4.0, 1.0, 1.0, 0.0, "none", 20.0, 10.0)[1]
    big = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 2.0, 2.0, 1.0, 0.0, "none", 20.0, 10.0)[1]
    totem = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 6.0, 1.0, 1.0, 0.0, "none", 20.0, 10.0,
                                      at_boss=True)[1]
    assert float(far[0]["value"][1:]) < value < float(big[0]["value"][1:])
    assert float(totem[0]["value"][1:]) == pytest.approx(8 * models.pillar_eruption_share(4.0, 1.2, 1.0, 0.0), abs=1e-3)
    # a larger area (PoB's AreaOfEffectMod) grows the field and the eruption alike
    wide = models.grim_pillars_model(GP, "Pillars", SETS, 1.0, ASH, 1.0, 2.0, 1.0, 2.25, 0.0, "none", 20.0, 10.0)[1]
    assert float(wide[0]["value"][1:]) != value
