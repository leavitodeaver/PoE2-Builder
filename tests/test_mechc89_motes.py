"""MECHC89 (RESEARCH88 R88-6; SEARCH60's find): Virtuous Barrier's Motes fill over the fight from an empty bar
(assumptions.VIRTUOUS_LEVEL_MS' note), not PoB's always-capped count nor the steady state alone."""
import pytest

from builder.search import assumptions as a
from builder.search import models


def test_with_no_hits_an_empty_bar_fills_at_the_gain_rate():
    # (a Mote a second, cap 10, a 20 s fight: steady gains would read 7.5 (0 -> 10 in 10 s, then 10 s full); random
    # gains (a Poisson count, capped) a little less: 7.26)
    assert 7.0 < a.mote_fight_average(1.0, 0.0, 10, 20.0) < 7.5
    assert a.mote_fight_average(1.0, 0.0, 10, 20.0, start=10) == pytest.approx(10.0)  # (entered full)


def test_a_raised_cap_adds_little_in_a_short_fight():
    # (SEARCH60's path: an unpressed Dex skill raises the cap 3 -> 5; at a Mote every 4.6 s per type a 10 s fight
    # never reaches 3, so the raise adds ~nothing; the steady state would read 5 vs 3)
    low = a.mote_fight_average(1 / 4.6, 0.1, 3, 10.0)
    high = a.mote_fight_average(1 / 4.6, 0.1, 5, 10.0)
    assert high - low < 0.1
    assert a.mote_steady_state(1 / 4.6, 0.1, 5) - a.mote_steady_state(1 / 4.6, 0.1, 3) > 1.0


def test_a_long_fight_tends_to_the_steady_state():
    steady = a.mote_steady_state(0.5, 0.3, 9)
    assert a.mote_fight_average(0.5, 0.3, 9, 5000.0) == pytest.approx(steady, rel=0.02)


def test_the_gain_interval_follows_the_character_level():
    level = models.apparition_level(90)
    assert level == 20
    assert (a.VIRTUOUS_LEVEL_MS[0] - a.VIRTUOUS_LEVEL_MS[1] * (level - 1)) == 1525.0


def test_only_the_untyped_skill_level_line_raises_it_to_at_most_40():
    # (MECHC90: RESEARCH88 R88-9: "+N to Level of all Skills" reaches it; attribute-limited and typed lines don't; its
    # table runs to 40 at 1,025 ms (GrantedEffectStatSetsPerLevel set 65))
    line = a.VIRTUOUS_LEVEL_LINE
    assert line.match("+3 to Level of all Skills").group(1) == "3"
    assert not line.match("+2 to Level of all Skills with a Strength requirement")
    assert not line.match("+1 to Level of all Spell Skills")
    assert (a.VIRTUOUS_LEVEL_MS[0] - a.VIRTUOUS_LEVEL_MS[1] * (min(40, 20 + 25) - 1)) == 1025.0
