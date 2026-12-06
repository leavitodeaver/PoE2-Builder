"""MECHC97's coverage models (pure: no PoB engine)."""
from __future__ import annotations

import math

import pytest

from builder.search import conditions


# --- On-Kill Effects that occur twice (conditions.KILL_TWICE_KEY's note) ---

def _stats(enemies=0.2, total=0.2, twice=None):
    stats = {"_kills": (enemies, total, "the preset's adds")}
    if twice is not None:
        stats[conditions.KILL_TWICE_KEY] = twice
    return stats


def test_kill_events_unchanged_without_twice():
    rate, how = conditions.kill_events("on kill", _stats())
    assert rate == pytest.approx(0.2)
    assert "twice" not in how


def test_kill_events_counts_twice_on_enemy_kills():
    rate, how = conditions.kill_events("gain a frenzy charge on kill", _stats(twice=(1.0, "Killjoy")))
    assert rate == pytest.approx(0.4)
    assert "occurring twice" in how
    rate, _ = conditions.kill_events("on kill", _stats(twice=(0.25, "Tear")))
    assert rate == pytest.approx(0.25)


def test_kill_events_own_minion_kills_not_doubled():
    # 0.1 enemy kills + 0.3 own minions Killed: only the enemies' on-kill effects occur twice
    rate, _ = conditions.kill_events("on kill", _stats(enemies=0.1, total=0.4, twice=(1.0, "Killjoy")))
    assert rate == pytest.approx(0.5)


def test_kill_events_twice_off_for_uptime_callers():
    rate, _ = conditions.kill_events("on kill", _stats(twice=(1.0, "Killjoy")), twice=False)
    assert rate == pytest.approx(0.2)


def test_twice_chance():
    assert conditions.twice_chance(1.0, 1.0) == pytest.approx(1.0)  # a sure effect twice at once: no more uptime
    assert conditions.twice_chance(0.5, 1.0) == pytest.approx(0.75)
    assert conditions.twice_chance(0.5, 0.0) == pytest.approx(0.5)
    assert conditions.twice_chance(0.5, 0.5) == pytest.approx(0.625)


def test_tear_twice_needs_bleed():
    assert conditions.tear_twice(50, 0)[0] == 0.0
    assert conditions.tear_twice(0, 100)[0] == 0.0
    assert conditions.tear_twice(50, 40)[0] == pytest.approx(0.2)


def test_kill_twice_reads_and_clamps():
    assert conditions.kill_twice({})[0] == 0.0
    assert conditions.kill_twice({conditions.KILL_TWICE_KEY: (3.0, "x")})[0] == 1.0


def test_onslaught_on_kill_uptime_reads_two_rolls():
    text = "20% chance to gain Onslaught on Kill for 4 seconds"
    base = _stats(enemies=0.5, total=0.5)
    base.update({"Speed": 1.0, "HitChance": 100})
    one = conditions._onslaught_source(text, [text], base)
    two = conditions._onslaught_source(text, [text], {**base, conditions.KILL_TWICE_KEY: (1.0, "Killjoy")})
    assert one is not None and two is not None
    assert one[0] == pytest.approx(1 - math.exp(-0.5 * 4 * 0.2))
    assert two[0] == pytest.approx(1 - math.exp(-0.5 * 4 * 0.36))
    sure = "Gain Onslaught on Kill for 4 seconds"
    assert conditions._onslaught_source(sure, [sure], {**base, conditions.KILL_TWICE_KEY: (1.0, "K")})[0] == \
        pytest.approx(conditions._onslaught_source(sure, [sure], base)[0])


def test_rage_on_kill_counts_twice():
    text = "Gain 5 Rage on Kill"
    base = _stats(enemies=0.5, total=0.5)
    one = conditions._rage_gain(text, base, True)
    two = conditions._rage_gain(text, {**base, conditions.KILL_TWICE_KEY: (1.0, "Killjoy")}, True)
    assert one is not None and two is not None
    assert two[0] == pytest.approx(2 * one[0])
