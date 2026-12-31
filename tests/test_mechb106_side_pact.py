"""MECHB106 (MECHB103's lead, RESEARCH89 R89-11; an UNDERCOUNT): a Minion Pact socketed with a SIDE skill you press Kills
your Reviving minions at that skill's own uses (models.SIDE_PACT, SIDE_PACT_STAT; assumptions.side_pacts). Engine-free."""
import pytest

from builder.search import models
from builder.search.models import Skill

PACT = models.MINION_PACT_STAT


def _skills(side_pact=100.0, triggered=False):
    minion = Skill("Raise Zombie", group=3, summon={"persistent": True, "limit": 4})
    main = Skill("Lightning Arrow", group=1)
    side = Skill("Orb of Storms", group=2, support_stats={PACT: side_pact}, triggered=triggered)
    return [main, side, minion], main


def _stats(uses=0.5, pact=100.0, life=100.0):
    return {"Life": 1000.0, "Speed": 2.0, "_minion_lives": {"Raise Zombie": life}, "_minion_regens": {},
            models.SIDE_PACT_STAT: [("Orb of Storms", 2, uses, pact, "pressed x0.250 of its 2.00/s")]}


def test_a_side_minion_pact_kills_at_its_own_uses(monkeypatch):
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)
    skills, main = _skills()
    rate, how = models.minion_deaths(skills, main, _stats(uses=0.5))
    # 1,000 Life removed a use, a 100-Life Zombie: one Kill a use, 0.5 a second, before the revival cap
    assert 0 < rate <= 0.5 and "Minion Pact with Orb of Storms" in how and "R89-11" in how


def test_the_switch_off_is_the_old_reading(monkeypatch):
    skills, main = _skills()
    monkeypatch.setattr(models, "SIDE_PACT", False)
    rate, how = models.minion_deaths(skills, main, _stats(uses=0.5))
    assert rate == 0 and "Minion Pact with" not in how


def test_no_presses_no_kills_and_the_stat_absent_is_as_before():
    skills, main = _skills()
    assert models.minion_deaths(skills, main, _stats(uses=0.0))[0] == 0
    plain = {k: v for k, v in _stats().items() if k != models.SIDE_PACT_STAT}
    assert models.minion_deaths(skills, main, plain)[0] == 0


def test_its_own_regeneration_between_its_own_uses(monkeypatch):
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)
    skills, main = _skills()
    stats = _stats(uses=0.5, life=1500.0)  # 1,000 removed a use: two uses a Kill with no regeneration
    slow = models.minion_deaths(skills, main, stats)[0]
    regen = {**stats, "_minion_regens": {"Raise Zombie": 400.0}}  # 800 back between two uses 2 s apart: net 200
    assert models.minion_deaths(skills, main, regen)[0] < slow


def test_a_side_skill_of_the_mains_name_is_left_to_the_main():
    skills, main = _skills()
    stats = {**_stats(), models.SIDE_PACT_STAT: [("Lightning Arrow", 2, 0.5, 100.0, "x")]}
    assert models.minion_deaths(skills, main, stats)[0] == 0
