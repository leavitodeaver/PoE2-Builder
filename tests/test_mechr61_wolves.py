"""MECHR61 row 1: Pounce's wolves count at how many are alive, not at their limit all fight (models.WOLF_FIELD's note)."""
import math
import random

import pytest

from builder.search import models
from builder.search.models import Skill, wolves_alive

STATS = {"Speed": 1.0, "HitChance": 100}
MAIN = Skill("Ice Nova", group=1, spell=True, cast_time=0.8)
POUNCE = Skill("Pounce", group=2, attack=True, cast_time=1.0, cooldown=5.0)
PREDATOR = Skill("Predator's Mark", group=2, triggered=True)
WOLF = Skill("Summon Wolf", group=2, triggered=True, minion={"limit": 0}, level_stats={"number_of_wolves_allowed": 6})
SLASH = Skill("Cross Slash", group=3, attack=True, melee=True, cooldown=2.0)


def field(**kw):
    return {models.WOLF_FIELD: {"start": 1.0, "deaths": 0.2, "deaths_how": "the boss's hits", "seconds": 40.0, "slashes": 0.0,
                                "slashes_how": "no Cross Slash beside the main skill", **kw}}


def taken(mods):
    return sum(m["scale"] for m in mods if m["line"] == "Enemies you Mark take 1% increased Damage")


def played(limit, start, deaths, every, seconds, runs=4000):
    """The mean wolves alive in a fight played out death by death."""
    rng, total = random.Random(5), 0.0
    for _ in range(runs):
        ends = [rng.expovariate(deaths) for _ in range(start)]
        total += sum(min(e, seconds) for e in ends)
        now = every
        while now < seconds:
            ends = [e for e in ends if e > now]
            for _ in range(min(2, limit - len(ends))):
                ends.append(now + rng.expovariate(deaths))
                total += min(ends[-1], seconds) - now
            now += every
    return total / runs / seconds


def test_carried_in_wolves_die_one_by_one():
    assert wolves_alive(6, 6, 0.2, 0.0, 40.0) == pytest.approx(6 * (1 - math.exp(-8)) / 8)
    assert wolves_alive(6, 6, 0.0, 0.0, 40.0) == 6 and wolves_alive(6, 0, 0.2, 0.0, 40.0) == 0


@pytest.mark.parametrize("limit, start, deaths, every, seconds", [(6, 6, 0.2, 8.0, 40.0), (6, 0, 0.05, 8.0, 60.0), (4, 4, 1.0, 5.0, 30.0)])
def test_the_mean_matches_a_fight_played_out(limit, start, deaths, every, seconds):
    assert wolves_alive(limit, start, deaths, every, seconds) == pytest.approx(played(limit, start, deaths, every, seconds), rel=0.03)


def test_a_long_fight_settles():
    whole = wolves_alive(6, 6, 0.2, 8.0, 100_000.0)
    assert whole == pytest.approx(wolves_alive(6, 0, 0.2, 8.0, 100_000.0), rel=1e-3)


def test_wolves_nobody_brings_back_fade():
    mods, notes = models.mark_model([MAIN, POUNCE, PREDATOR, WOLF], {**STATS, **field()}, MAIN, [], 2.0)
    alive = wolves_alive(6, 6, 0.2, 0.0, 40.0)
    assert notes[0]["full_dps"]["Summon Wolf"] == pytest.approx(alive) and alive < 1
    assert taken(mods) == pytest.approx(3 * (alive + 1), abs=1e-3)  # (you and the wolves alive)
    assert "none back" in notes[0]["basis"] and "the old reading: 6" in notes[0]["basis"]


def test_a_cross_slash_not_pressed_summons_none():
    skills = [MAIN, POUNCE, PREDATOR, WOLF, SLASH]
    idle = models.mark_model(skills, {**STATS, **field(slashes_how="Cross Slash is in the build but not pressed")}, MAIN, [], 2.0)[1][0]
    assert idle["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 0.0, 40.0))


def test_a_pressed_cross_slash_summons_two_a_pounce_and_eats_the_mark():
    skills = [MAIN, POUNCE, PREDATOR, WOLF, SLASH]
    mods, notes = models.mark_model(skills, {**STATS, **field(slashes=0.25, slashes_how="pressed")}, MAIN, [], 2.0)
    alive = wolves_alive(6, 6, 0.2, 8.0, 40.0)  # (one Activation a Pounce, every 8 s, not one a Cross Slash)
    assert notes[0]["full_dps"]["Summon Wolf"] == pytest.approx(alive)
    assert taken(mods) == pytest.approx(3 * (alive + 1) * 4 / 8, abs=1e-3)  # (consumed 4 s after each Pounce)
    slow = models.mark_model(skills, {**STATS, **field(slashes=0.05, slashes_how="pressed")}, MAIN, [], 2.0)[1][0]
    assert slow["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 20.0, 40.0))


def test_beside_another_mark_and_with_a_mark_in_pounce():
    sniper = Skill("Sniper's Mark", group=4, cast_time=0.5)
    note = models.mark_model([MAIN, sniper, POUNCE, PREDATOR, WOLF], {**STATS, "CritChance": 20, **field()}, MAIN, [], 2.0)[1][0]
    assert note["label"].startswith("Sniper's Mark") and note["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 0.0, 40.0))
    socketed = Skill("Sniper's Mark", group=2, cast_time=0.5, triggered=True)
    note = models.mark_model([MAIN, POUNCE, socketed, PREDATOR, WOLF], {**STATS, "CritChance": 20, **field()}, MAIN, [], 2.0)[1][0]
    assert note["full_dps"]["Summon Wolf"] == 0


def test_no_pounce_no_wolves_and_none_carried_in():
    note = models.mark_model([MAIN, PREDATOR, WOLF], {**STATS, **field()}, MAIN, [], 2.0)[1][0]
    assert note["full_dps"] == {"Summon Wolf": 0}
    note = models.mark_model([MAIN, POUNCE, PREDATOR, WOLF], {**STATS, **field(start=0.0)}, MAIN, [], 2.0)[1][0]
    assert note["full_dps"]["Summon Wolf"] == 0


def test_the_old_reading_stays_behind_its_switch(monkeypatch):
    monkeypatch.setattr(models, "WOLVES_ALIVE", False)
    note = models.mark_model([MAIN, POUNCE, PREDATOR, WOLF], {**STATS, **field()}, MAIN, [], 2.0)[1][0]
    assert note["full_dps"]["Summon Wolf"] == 6
