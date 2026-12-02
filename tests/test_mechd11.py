"""MECHD11 (the manager's ruling (a), 1 Dec 2026; RESEARCH77 R76-9 (2), MEDIUM-LOW): the build's Stun Duration lines
lengthen the boss's Heavy Stun as they do its Light Stuns (bosses.heavy_stun_seconds), in models.heavy_stun_rate's cycle
and the Heavy Stunned share."""
from __future__ import annotations

import pytest

from builder.search import bosses, models

W = bosses.WORST
STUNNER = {"_boss": W, "Speed": 2.0, "HitChance": 100, "CritChance": 0, "HeavyStunBuildupAvg": 15,
           "_main_types": {"Attack"}}
LINES = ["30% increased Stun Duration", "50% chance to double Stun Duration"]


def test_heavy_stun_seconds_take_the_bosss_own_length_times_the_stun_duration_lines():
    base = bosses.of({"_boss": W}).heavy_stun_s
    assert bosses.heavy_stun_seconds({"_boss": W})[0] == base
    d, how = bosses.heavy_stun_seconds({"_boss": W, "_texts": LINES})
    assert d == pytest.approx(base * 1.3 * 1.5)
    assert "if they lengthen Light Stuns only" in how
    olroth = {"_boss": "Olroth, Origin of the Fall", "_texts": ["20% reduced Stun Duration"]}
    assert bosses.heavy_stun_seconds(olroth)[0] == pytest.approx(6.066 * 0.8)  # (Olroth_.ot's own 6.07 s)
    # (the Light Stun reads the same scale)
    assert bosses.light_stun_seconds({"_texts": LINES})[0] == pytest.approx(bosses.LIGHT_STUN_S * 1.3 * 1.5)


def test_a_longer_heavy_stun_lengthens_the_cycle_and_raises_the_stunned_share():
    plain_rate = models.heavy_stun_rate(STUNNER)[0]
    plain = models.heavy_stunned_share(STUNNER)[0]
    longer = {**STUNNER, "_texts": LINES}
    rate = models.heavy_stun_rate(longer)[0]
    share, how = models.heavy_stunned_share(longer)
    assert 0 < rate < plain_rate  # (the bar doesn't fill during the longer stun: fewer stuns a second)
    assert plain < share < 1
    d = bosses.heavy_stun_seconds(longer)[0]
    assert share == pytest.approx(d * rate)
    assert "Stun Duration lines" in how
    # (the Primed share keeps to the same cycle: never more than all of it)
    assert models.stunned_or_primed_share(longer)[0] <= 1.0
    assert models.stunned_or_primed_share(longer)[0] >= share


def test_held_boss_hands_a_bare_boss_reader_the_builds_hold():
    from types import SimpleNamespace as NS
    build = NS(ctx=NS(request=NS(boss="Zarokh, the Temporal")), boss_held=(0.25, "held"))
    stats = bosses.held_boss(build)
    assert stats == {"_boss": "Zarokh, the Temporal", bosses.HELD_INPUT: (0.25, "held")}
    assert bosses.held_share(stats)[0] == pytest.approx(0.25)
    plain = bosses.relocations({"_boss": W}, gain=False)[0]
    held = bosses.relocations(bosses.held_boss(NS(ctx=None, boss_held=(0.25, "held"))), gain=False)[0]
    assert held == pytest.approx(plain * 0.75)
    assert bosses.held_boss(NS(ctx=None)) == {"_boss": bosses.DEFAULT}


def test_low_life_pool_share_takes_the_shield_first_and_leaves_the_culled_part_out():
    # (AUDIT48 A48-12) 35% of LIFE, the shield first, the Culled last part never dealt
    life = bosses.life_share_of_pool(W)
    assert bosses.low_life_pool_share(W)[0] == pytest.approx(0.35 * life)
    culled = bosses.low_life_pool_share(W, 0.05)[0]
    assert culled == pytest.approx(0.30 * life / (1 - 0.05 * life))
    assert culled < 0.35 * life < 0.35
    assert bosses.low_life_pool_share("Arbiter of Ash")[0] == pytest.approx(0.35)  # (no Energy Shield)


def test_the_kings_maze_cultists_are_a_once_a_fight_kill_source_kept_out_of_the_rate():
    rows = bosses.event_kills("The King in the Mists")
    assert len(rows) == 1 and rows[0][0] == 10 and rows[0][1] == (4, 15) and "maze" in rows[0][3]
    assert bosses.event_kills("Arbiter of Ash") == [] and bosses.event_kills(W) == []
    assert "maze" not in bosses.kills_per_second("The King in the Mists")[1]
