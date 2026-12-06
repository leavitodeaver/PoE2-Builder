"""GEM75: AUDIT63 A63-16 on GEM74's Ice Crystal explosions (models.crystal_explosions_a_use): only the crystals within
an explosion's reach of the boss explode on him (a wall is longer, not denser, with a length support; a Fortress ring
round the target), and the build's breakers break crystals at their own rates (CLAUDE.md's no-flat-rate rule)."""
import math

import pytest

from builder.search import models


def test_a_long_wall_adds_crystals_out_of_reach():
    # A63-16's numbers: Frost Wall's 2.0 m explosion + a 0.3 m boss = 2.3 m reach, 0.8 m apart: 2 x 2 + 1 = 5 of 7
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 1.0, True, reach=2.3)[0] == pytest.approx(5.0)
    # Ahn's Citadel (+65%, a line): ~11.6 crystals, still 5 in reach
    assert models.crystal_explosions_a_use("Frost Wall", 65.0, 1.0, True, reach=2.3)[0] == pytest.approx(5.0)
    # the row with the boss at a wall's end: 2 + 1
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 1.0, True, reach=2.3, end=True)[0] == pytest.approx(3.0)
    # GEM74's reading (the reach not read) stays the upper row
    assert models.crystal_explosions_a_use("Frost Wall", 65.0, 1.0, True)[0] == pytest.approx(7.0 * 1.65)


def test_a_fortress_ring_round_the_boss_is_all_in_reach():
    # Fortress (+100%, a circle): 14 crystals x 0.8 m = 11.2 m round, 1.78 m radius, inside 2.3 m: all 14
    got, how = models.crystal_explosions_a_use("Frost Wall", 100.0, 1.0, True, reach=2.3, circle=True)
    assert got == pytest.approx(14.0) and "ring" in how
    # a ring wider than the reach (Glacial Bolt +100%: 16 x 0.8 / 2 pi = 2.04 m against 1.5 m): the boss at the ring
    assert models.crystal_explosions_a_use("Glacial Bolt", 100.0, 1.0, True, reach=1.5, circle=True)[0] == \
        pytest.approx(2 * 3.0)


def test_a_segment_break_takes_no_more_than_lies_in_reach():
    # Gelid Palm ~4 a wall line, both of Glacial Bolt's walls, reach 1.0 m: 2 x 1 + 1 = 3 a wall in reach
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 4.0, False, reach=1.0)[0] == pytest.approx(6.0)


def test_a_whole_wall_breaker_catches_crystals_at_its_rate():
    # a Warcry every 10 s against 8 s crystals: 1 - e^-0.8 of the 5 in reach; the main's own one is the floor
    got, how = models.crystal_explosions_a_use("Frost Wall", 0.0, 7.0, True, reach=2.3,
                                               breakers=[(7.0, 0.1, True)], uses=1.0, seconds=8.0)
    assert got == pytest.approx(5.0 * (1 - math.exp(-0.8)))
    assert "0.10 uses/s" in how
    # a fast Warcry catches them all
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 7.0, True, reach=2.3, breakers=[(7.0, 5.0, True)],
                                           uses=1.0, seconds=8.0)[0] == pytest.approx(5.0, rel=1e-6)


def test_a_slow_segment_breaker_breaks_its_segments_a_use_only():
    # Gelid Palm once in 5 s, Glacial Bolt twice a second: 0.2 x 8 / 2 = 0.8 a use, under the main's own one
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 4.0, False, reach=2.3, breakers=[(4.0, 0.2, False)],
                                           uses=2.0, seconds=8.0)[0] == pytest.approx(1.0)
    # Gelid Palm as often as the bolt: 8 a use (4 on each wall line), capped by what stands within reach and its life
    got = models.crystal_explosions_a_use("Glacial Bolt", 0.0, 4.0, False, reach=2.3, breakers=[(4.0, 2.0, False)],
                                          uses=2.0, seconds=8.0)[0]
    assert got == pytest.approx(8.0)


def test_no_breaker_keeps_pobs_one_and_the_stay_cut():
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 1.0, False, stay=0.7, reach=2.3, breakers=[],
                                           uses=1.0, seconds=8.0)[0] == pytest.approx(0.7)
    # a breaker with no uses (no source: 0) adds nothing
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 7.0, True, reach=2.3, breakers=[(7.0, 0.0, True)],
                                           uses=1.0, seconds=8.0)[0] == pytest.approx(1.0)


def test_one_crystal_makers_are_unchanged():
    assert models.crystal_explosions_a_use("Frozen Locus", 0.0, 7.0, True, stay=0.8, reach=1.0,
                                           breakers=[(7.0, 1.0, True)], uses=1.0, seconds=8.0)[0] == pytest.approx(0.8)
