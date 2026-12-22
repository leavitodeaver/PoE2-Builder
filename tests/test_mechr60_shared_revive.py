"""(MECHR60 row 2) Every Reviving minion waits on ONE timer: 7.5 s at the first death, each later death adds 7.5 / n, never
above 7.5 s (GGG 0.2.0e; 1.0 KeywordPopups Reviving). models.shared_field gives the deaths a second, the mean seconds a dead
minion waits and how often any minion lives, for the boss's kills (each living minion on its own) and the build's own (any
living minion); the readers of the deaths all use it."""
from __future__ import annotations

import math
import random

import pytest

from builder.search import conditions, models


def played(count: int, each: float, timer: float, own: float = 0.0, seconds: float = 40000.0) -> tuple[float, float, float]:
    """(deaths a second, share alive, share of the time any lives) of a random fight by the rule itself: each living minion
    dies `each` times a second, and any one of the living `own` times a second."""
    dice = random.Random(5)
    now = dead = left = died = lost = total = none = 0.0
    while now < seconds:
        alive = count - dead
        step = dice.expovariate(alive * each + own) if alive else math.inf
        if dead and step >= left:  # the timer ends first: everyone is back
            none += 0.0 if alive else left
            lost, now, dead, left, died = lost + dead * left, now + left, 0.0, 0.0, 0.0
            continue
        lost, now = lost + dead * step, now + step
        dead, died, total = dead + 1, died + 1, total + 1
        left = min(timer, max(left - step, 0.0) + timer / died)
    return total / now, 1 - lost / (count * now), 1 - none / now


@pytest.mark.parametrize("count, every", [(3, 5.0), (10, 10.0), (20, 50.0), (30, 20.0)])
def test_the_wait_gives_the_rules_own_deaths_and_share_alive(count, every):
    rate, alive, _ = played(count, 1 / every, 7.5)
    wait = models.shared_wait(count, count / every, 7.5)
    assert 1 / (1 + wait / every) == pytest.approx(alive, abs=0.01)
    assert count * (count / every) / (count + wait * count / every) == pytest.approx(rate, rel=0.02)
    assert alive < 1 / (1 + 7.5 / every)  # (a timer each: the reading before, an overcount)


@pytest.mark.parametrize("count, boss, own", [(6, 0.0, 2.0), (10, 0.0, 0.5), (10, 1.0, 0.5), (3, 0.3, 1.0), (20, 4.0, 1.0)])
def test_the_builds_own_kills_take_any_living_minion(count, boss, own):
    rate, alive, there = played(count, boss / count, 7.5, own)
    deaths, wait, found = models.shared_field(count, boss, own, 7.5)
    assert deaths == pytest.approx(rate, rel=0.02) and found == pytest.approx(there, abs=0.015)
    assert 1 - deaths * wait / count == pytest.approx(alive, abs=0.015)
    # a reader with only the deaths a second gets nearly the same share alive
    assert 1 - deaths * models.shared_wait_at(count, deaths, 7.5) / count == pytest.approx(alive, abs=0.035)


def test_own_kills_leave_fewer_alive_than_a_timer_each(monkeypatch):
    """10 minions, one sacrificed a second: 35% alive (57% before, an overcount), 0.63 deaths a second (0.57 before)."""
    deaths, wait, found = models.shared_field(10, 0.0, 1.0, 7.5)
    assert 1 - deaths * wait / 10 == pytest.approx(0.35, abs=0.01) and deaths == pytest.approx(0.63, abs=0.01)
    assert found == pytest.approx(deaths)  # (every kill that finds one kills it)
    assert models.shared_kills(10, deaths, 7.5) == pytest.approx(1.0, rel=0.01)
    monkeypatch.setattr(models, "SHARED_REVIVE", False)
    assert models.shared_field(10, 0.0, 1.0, 7.5) == pytest.approx((10 / 17.5, 7.5, 10 / 17.5))


def test_an_offering_takes_its_skeletons_one_by_one():
    # one Skeleton every 6 s: back after 7.5 s, so up 6 of 7.5 s; two: the timer ends before the third cast
    assert models.shared_wave(1, 6.0, 7.5)[:2] == (1, pytest.approx(7.5))
    uses, cycle, _ = models.shared_wave(2, 6.0, 7.5)
    assert uses * 6.0 / cycle == pytest.approx(1.0)
    # 12.5 s (Sacrifice's slower revival), four Skeletons: 0, 6, 12, 18 s, the timer 12.5, 12.5, 10.7, 7.8 s: back at 25.8 s
    uses, cycle, wait = models.shared_wave(4, 6.0, 12.5)
    assert uses == 4 and cycle == pytest.approx(18 + 12.5 / 3 + 12.5 / 4 + 0.5) and wait == pytest.approx(cycle - 9)


def test_a_pact_finds_no_minion_while_the_dead_wait():
    # one minion, 8 casts a kill, 0.7 s a cast: 8 casts in 4.9 s, then 7.5 s without it (before: casts on a dead minion)
    share, wait = models.pact_wave(1, 8, 0.7, 7.5)
    assert share == pytest.approx(5.6 / 12.4) and wait == 7.5
    assert models.pact_wave(6, 8, 0.7, 7.5)[0] == pytest.approx(1.0)  # (enough of them: always one there)
    assert models.pact_wave(3, math.inf, 0.7, 7.5) == (1.0, 0.0)  # (never killed)


def test_a_lone_minion_and_seldom_deaths_wait_the_timer_itself():
    assert models.shared_wait(1, 3.0, 7.5) == 7.5
    assert models.shared_wait(10, 0.001, 7.5) == pytest.approx(7.5, rel=0.005)
    assert models.shared_wait(10, 0.0, 7.5) == models.shared_wait(10, math.inf, 7.5) == 7.5
    assert models.shared_wait(10, 1e5, 7.5) == pytest.approx(7.5, rel=0.03)  # (all at once: one timer for all)


def test_the_wait_read_back_from_the_deaths_is_the_same_one():
    for count, tries in ((3, 0.2), (10, 1.0), (24.5, 2.0)):
        wait = models.shared_wait(count, tries, 7.5)
        deaths = count * tries / (count + wait * tries)
        assert models.shared_wait_at(count, deaths, 7.5) == pytest.approx(wait, rel=1e-3)


def test_companions_wait_on_their_own_timer():
    every = models.shared_wait(10, 1.0, 7.5)
    assert models.shared_wait(10, 1.0, 7.5, companions=1) < every
    assert models.shared_wait(2, 1.0, 7.5, companions=1) == pytest.approx(7.5)  # (one on each timer: each alone)


def minions(name: str, limit: int, **summon):
    return models.Skill(name=name, group=None, summon={"limit": limit, "persistent": True, **summon})


def test_the_share_alive_and_the_deaths_agree(monkeypatch):
    warriors = minions("Skeletal Warrior", 10)
    stats = {models.MINION_BOSS_KILLS_STAT: {("Skeletal Warrior", None): (0.1, "0.1/s", {})}}
    rate, how = models.minion_deaths([warriors], None, stats)
    share = models.minion_alive_share(models.minion_alive_model([warriors], None, stats)[0][0])
    assert share == pytest.approx(rate / 1.0, abs=1e-3)  # (each living one dies 0.1 a second)
    assert share == pytest.approx(0.50, abs=0.01) and "one revive timer for all" in how
    monkeypatch.setattr(models, "SHARED_REVIVE", False)
    old = models.minion_alive_share(models.minion_alive_model([warriors], None, stats)[0][0])
    assert old == pytest.approx(1 / 1.75, abs=1e-3)


def test_a_wave_ends_with_the_timer_not_with_the_last_minion(monkeypatch):
    # 6 minions, a kill every 4 s: the timer runs out before the last dies (7.5, 7.25, 5.75, 3.6 s left)
    rate = models.shared_field(6, 0.0, 0.25, 7.5)[0]
    up = conditions.minion_wave_uptime(rate, 6, 7.5, 4.0)
    assert up is not None and 0.0 < up <= 1.0
    monkeypatch.setattr(models, "SHARED_REVIVE", False)
    old_rate = 6 * 0.25 / (6 + 7.5 * 0.25)
    assert up > conditions.minion_wave_uptime(old_rate, 6, 7.5, 4.0)


def test_the_inverse_takes_forced_revives():
    """A Cleric's forced revives raise the deaths a second (a revived minion can die again); the wait read back from those
    deaths is the kills' own, not a longer one."""
    count, tries, forced = 9, 1.2, 0.3
    wait = models.shared_wait(count, tries, 7.5)
    deaths = tries * (count + forced * wait) / (count + wait * tries)
    assert models.shared_wait_at(count, deaths, 7.5, forced=forced) == pytest.approx(wait, rel=1e-3)
    assert models.shared_wait_at(count, deaths, 7.5) != pytest.approx(wait, rel=1e-2)  # (without them: another wait)
