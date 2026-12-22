"""(MECHR60 row 2) Every Reviving minion waits on ONE timer: 7.5 s at the first death, each later death adds 7.5 / n, never
above 7.5 s (GGG 0.2.0e; 1.0 KeywordPopups Reviving). models.shared_wait gives the mean seconds a dead minion waits, and the
readers of the deaths (the rate, the share alive, the waves) all use it."""
from __future__ import annotations

import math
import random

import pytest

from builder.search import conditions, models


def played(count: int, each: float, timer: float, seconds: float = 40000.0) -> tuple[float, float]:
    """(deaths a second, share alive) of a random fight by the rule itself: each living minion dies `each` times a second."""
    dice = random.Random(5)
    now = dead = left = died = lost = total = 0.0
    while now < seconds:
        alive = count - dead
        step = dice.expovariate(alive * each) if alive else math.inf
        if dead and step >= left:  # the timer ends first: everyone is back
            lost, now, dead, left, died = lost + dead * left, now + left, 0.0, 0.0, 0.0
            continue
        lost, now = lost + dead * step, now + step
        dead, died, total = dead + 1, died + 1, total + 1
        left = min(timer, max(left - step, 0.0) + timer / died)
    return total / now, 1 - lost / (count * now)


@pytest.mark.parametrize("count, every", [(3, 5.0), (10, 10.0), (20, 50.0), (30, 20.0)])
def test_the_wait_gives_the_rules_own_deaths_and_share_alive(count, every):
    rate, alive = played(count, 1 / every, 7.5)
    wait = models.shared_wait(count, count / every, 7.5)
    assert 1 / (1 + wait / every) == pytest.approx(alive, abs=0.01)
    assert count * (count / every) / (count + wait * count / every) == pytest.approx(rate, rel=0.02)
    assert alive < 1 / (1 + 7.5 / every)  # (a timer each: the reading before, an overcount)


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
    # 6 minions, a kill every 4 s: the timer runs out before the last dies (8 s rule: 7.5, 7.25, 5.75, 3.6 s left)
    wait = models.shared_wait(6, 0.25, 7.5)
    rate = 6 * 0.25 / (6 + wait * 0.25)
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
