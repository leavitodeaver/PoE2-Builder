"""MECHR27 row 4: Refutation's / Greentusk's Parried applications a second reach a SIDE Parried consumer
(ParryPlan.applied, models.parried_applied); `parries` stays the Parry events only."""
import pytest

from builder.search import mechr1, models


def test_refutation_applications_feed_side_consumers_not_parries():
    refutation = models.Skill("Refutation", spell=True, cast_time=0.65, cooldown=9.0)
    stats = {"enemySkillTime": 0.7, "Ward": 100, models.PARRY_PLAY: True}
    plan = models.parry_plan([refutation], stats, True)
    assert plan.parries == 0.0  # (Refutation isn't a Parry, R30-8)
    every = models.bosses.benefit_skill_time(stats)
    period = 9.0 + models.REFUTATION_BUFF
    want = ((models.REFUTATION_BUFF - every / 2) / every + 1) / period
    assert plan.applied == pytest.approx(want) and models.parried_applied(plan) == pytest.approx(want)
    got, _ = mechr1.side_parried_consumes(models.parried_applied(plan), 0.0, [("Engage (group 3)", "E", 5.0)])
    assert got["E"][0] == pytest.approx(want)


def test_parried_applied_falls_back_to_parries():
    assert models.parried_applied(models.ParryPlan(0.3, 0.1, "x", parries=0.2)) == pytest.approx(0.2)
    assert models.parried_applied(models.ParryPlan(0.3, 0.1, "x", parries=0.2, applied=0.5)) == pytest.approx(0.5)
    assert models.parried_applied(models.ParryPlan(0.0, 0.0, "")) == 0.0


def test_greentusk_option_gives_its_applications():
    key, use, main_key = mechr1.GREENTUSK_ENGAGE_KEY, mechr1.GREENTUSK_ENGAGE_USE, mechr1.GREENTUSK_ENGAGE_MAIN
    # an Engage main, 0.4 s a use, Parried 3 s: applied once each 4 uses
    assert mechr1.greentusk_engage_option({key: 3.0, use: 0.4, main_key: 1.0}, 2.5, True, 0.0, 0.5)[4] == pytest.approx(1 / 1.6)
    # pressed beside a non-consuming main: once each 3.3 s period
    assert mechr1.greentusk_engage_option({key: 3.0, use: 0.6, main_key: 0.0}, 2.0, False, 0.0, 0.5)[4] == pytest.approx(1 / 3.3)
    # pressed beside a consuming main: once each 2.1 s
    assert mechr1.greentusk_engage_option({key: 3.0, use: 0.6, main_key: 0.0}, 2.0, True, 0.0, 0.5)[4] == pytest.approx(1 / 2.1)
