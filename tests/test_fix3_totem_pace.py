"""U434: the time you lose to rolls, stuns and presses is not a Totem's. Pure."""
import pytest

from builder.search import assumptions, models
from builder.search.models import Skill

MINE = Skill("Boneshatter", 1, attack=True)
PLACER, USED = Skill("Shockwave Totem", 2, totem_limit=1.0), Skill("Spark", 3, by_totem=True)


@pytest.mark.parametrize("found, cannons, own", [
    ([MINE], False, False), ([MINE, PLACER], False, True), ([MINE, USED], False, True),
    ([MINE, PLACER, USED], True, False)])  # (Cannons, Ready!: they wait for your shots)
def test_a_totem_acts_while_you_do_not(found, cannons, own):
    assert models.totems_own_pace(found, cannons) is own


def test_the_switch(monkeypatch):
    monkeypatch.setattr(models, "TOTEM_OWN_PACE", False)
    assert models.totems_own_pace([PLACER], False) is False


def test_the_line_leaves_out_a_totems_skills_and_stays_as_it_was_without_one():
    plain = models.your_time(0.15, "LightStunned")
    assert plain == models.raw_mod("Speed", "MORE", -15.0, tag="LightStunned")
    assert models.your_time(0.15, "LightStunned", True) == {
        **plain, "notSkillTypes": ["SummonsTotem", "SummonsAttackTotem", "UsedByTotem"]}


def test_each_pass_looks_at_the_totems():
    asked = assumptions.Assumptions(None)
    assert asked._totem_pace is False
    asked.cannons_ready([], [MINE, PLACER])
    assert asked._totem_pace is True
    asked.cannons_ready([], [MINE])
    assert asked._totem_pace is False


def test_every_line_of_lost_time_goes_through_it():
    # a plain "Speed" MORE without a skill would reach a Totem again: the wait for Rage alone is one, its own rule
    text = open(assumptions.__file__, encoding="utf-8").read()
    lines = [x for x in text.splitlines() if 'raw_mod("Speed", "MORE"' in x]
    assert all("RAGE_WAIT_TAG" in x or "TARGET_WALK_TAG" in x for x in lines), lines
