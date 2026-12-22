"""(MECHR61 row 4, A67-527) The build's own minion kills come at an even pace (a skill's uses), not random in time: with many
minions killed fast the random reading ran a little high, with few killed slowly far too low, and the readers that worked the
dead's wait back from the deaths alone read the minions alive too much. models._steady_point against a played fight."""
from __future__ import annotations

import math
import random

import pytest

from builder.search import conditions, models

T = 7.5


def played(count: int, boss: float, paces: list[float], seconds: float = 12000.0) -> tuple[float, float, float]:
    """(deaths a second, share alive, share of the own kills that find a minion): each source of `paces` kills at its own pace,
    each gap within 10% of it; the boss's hits fall on each living minion, `boss` a second while all live."""
    dice, now, dead, end, deaths, lost, tries, found = random.Random(3), 0.0, [], math.inf, 0, 0.0, 0, 0
    due = [dice.random() / p for p in paces]
    while now < seconds:
        alive = count - len(dead)
        hit = now + dice.expovariate(alive * boss / count) if boss > 0 and alive else math.inf
        first = min(range(len(due)), key=due.__getitem__)
        now = min(hit, due[first], end)
        if now == end:
            lost, dead, end = lost + sum(end - w for w in dead), [], math.inf
            continue
        if now == due[first]:
            tries, found, due[first] = tries + 1, found + (alive > 0), now + dice.uniform(0.9, 1.1) / paces[first]
        if alive > 0:
            left = end - now if dead else 0.0
            dead.append(now)
            deaths, end = deaths + 1, now + min(T, left + T / len(dead))
    return deaths / now, 1 - lost / (count * now), found / tries


@pytest.mark.parametrize("count, pace", [(1, 0.125), (1, 0.2), (1, 1.0), (2, 0.14), (2, 0.25), (3, 0.2), (6, 0.5), (10, 0.25),
                                         (10, 1.0), (10, 2.0), (20, 2.0)])
def test_one_even_source_reads_as_the_fight_plays(count, pace):
    rate, alive, there = played(count, 0.0, [pace])
    deaths, wait, found = models.shared_field(count, 0.0, pace, T, steady=pace)
    assert deaths == pytest.approx(rate, rel=0.02) and found == pytest.approx(there, abs=0.02)
    assert 1 - deaths * wait / count == pytest.approx(alive, abs=0.012)


@pytest.mark.parametrize("count, boss, paces", [(6, 0.2, [0.5]), (10, 2.0, [1.0]), (10, 0.0, [1.0, 0.3]), (3, 0.3, [0.3]),
                                                (10, 0.0, [0.5, 0.5])])
def test_a_mix_reads_between_and_nearer_than_all_random(count, boss, paces):
    rate, alive, _ = played(count, boss, paces)
    deaths, wait, _ = models.shared_field(count, boss, sum(paces), T, steady=max(paces))
    old_deaths, old_wait, _ = models.shared_field(count, boss, sum(paces), T)
    assert deaths == pytest.approx(rate, rel=0.04)
    now, before = 1 - deaths * wait / count - alive, 1 - old_deaths * old_wait / count - alive
    assert abs(now) < 0.03 and abs(now) < abs(before)


def test_the_auditors_sizes():
    """10 minions, one a second: 0.61, not 0.63; 2 minions, one every 7.7 s: every one dies on time (x0.74 before)."""
    assert models.shared_field(10, 0.0, 1.0, T, steady=1.0)[0] == pytest.approx(0.605, abs=0.005)
    assert models.shared_field(10, 0.0, 1.0, T)[0] == pytest.approx(0.63, abs=0.005)
    assert models.shared_field(2, 0.0, 1 / 7.7, T, steady=1 / 7.7)[0] == pytest.approx(1 / 7.7)


def test_no_jump_where_the_pace_crosses_the_timer():
    rates = [models.shared_field(1, 0.0, 1 / (T * (0.7 + i / 200)), T, steady=1.0)[0] for i in range(120)]
    assert max(abs(a - b) for a, b in zip(rates, rates[1:])) < 0.004  # (0.133 to 0.067 deaths a second over 20% of pace)


def test_old_readings_stand(monkeypatch):
    assert models.shared_field(9, 0.5, 0.0, T, steady=0.0) == models.shared_field(9, 0.5, 0.0, T)
    # companions beside other minions: two timers, which one a kill falls on isn't even
    assert models.shared_field(4, 0.0, 1.0, T, 1, 1.0) == models.shared_field(4, 0.0, 1.0, T, 1)
    monkeypatch.setattr(models, "SHARED_REVIVE", False)
    assert models.shared_field(10, 0.0, 1.0, T, steady=1.0) == pytest.approx((10 / 17.5, T, 10 / 17.5))


def army(limit: int = 10):
    """(skills, main, stats): Skeletal Warriors and a bow attack that Sacrifices one a second (Spinehail)."""
    warriors = models.Skill(name="Skeletal Warrior", group=2, summon={"limit": limit, "persistent": True, "undead": True})
    main = models.Skill(name="Lightning Arrow", group=1)
    return [main, warriors], main, {models.BOW_SACRIFICE_STAT: (1.0, "one a second")}


def test_minion_deaths_hands_out_its_wait_and_pace():
    skills, main, stats = army()
    out: dict = {}
    rate, _ = models.minion_deaths(skills, main, stats, out=out)
    deaths, wait, found = models.shared_field(10, 0.0, 1.0, T, steady=1.0)
    assert (rate, out["wait"], out["found"]) == pytest.approx((deaths, wait, found))
    assert (out["own"], out["steady"], out["pace"]) == (1.0, 1.0, 1.0)
    # the boss kills some too: no single pace, and the mix is read
    stats[models.MINION_BOSS_KILLS_STAT] = {("Skeletal Warrior", 2): (0.05, "0.05/s", {})}
    models.minion_deaths(skills, main, stats, out=out)
    assert out["pace"] == 0.0 and out["own"] == 1.0


def test_the_readers_take_that_wait(monkeypatch):
    """The alive share (minion damage), the undead alive and the fallen Skeletons: 30% alive, not 37%."""
    skills, main, stats = army()
    _, alive, _ = played(10, 0.0, [1.0])
    copies = models.minion_alive_copies(skills, main, stats, [skills[1]], 0.0)
    assert copies[("Skeletal Warrior", 2)][0] == pytest.approx(alive, abs=0.012) and alive == pytest.approx(0.30, abs=0.01)
    assert models.minion_alive_share(models.minion_alive_model(skills, main, stats)[0][0]) == pytest.approx(alive, abs=0.012)
    assert models.undead_alive(skills, main, stats)[0] == pytest.approx(10 * alive, abs=0.12)
    assert models.fallen_skeletons(skills, main, stats)[0] == pytest.approx(10 * (1 - alive), abs=0.12)
    rate = models.minion_deaths(skills, main, stats)[0]
    assert 1 - rate * models.shared_wait_at(10, rate, T) / 10 == pytest.approx(0.39, abs=0.01)  # (rebuilt from these deaths alone)
    old = models.shared_field(10, 0.0, 1.0, T)[0]  # (the deaths as random in time: the reading before)
    assert 1 - old * models.shared_wait_at(10, old, T) / 10 == pytest.approx(0.37, abs=0.01)
    # the boss's kills alone: as before
    boss = {models.MINION_BOSS_KILLS_STAT: {("Skeletal Warrior", 2): (0.1, "0.1/s", {})}}
    assert models.minion_alive_copies(skills, None, boss, [skills[1]], 0.0)[("Skeletal Warrior", 2)][0] == pytest.approx(0.50, abs=0.01)
    monkeypatch.setattr(models, "SHARED_REVIVE", False)
    old = models.minion_alive_copies(skills, main, stats, [skills[1]], 0.0)[("Skeletal Warrior", 2)]
    assert (old[0], old[2]) == pytest.approx((1 / 1.75, T))


def test_the_death_waves_use_the_builds_own_pace():
    # 2 minions, one killed every 4 s: deaths at 0 and 4 s of each 12 s, so a 4 s buff is up 8 of them
    rate = models.shared_field(2, 0.0, 0.25, T, steady=0.25)[0]
    assert conditions.minion_wave_uptime(rate, 2, T, 4.0, pace=0.25) == pytest.approx(2 / 3, abs=0.02)
    assert conditions.minion_wave_uptime(rate, 2, T, 4.0) < 0.6  # (the pace worked back from the deaths as if random)
