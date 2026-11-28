"""MECHB74: the default boss's gate without a pause (AUDIT42 A42-1), the King's maze refill labelled (A42-2)."""
from dataclasses import replace

import pytest

from builder.search import bosses, models


def test_the_default_boss_keeps_its_gate_and_bars_but_gives_no_pause_at_it():
    """A42-1 (THE USER's 12 Nov rule: the default boss takes each stat at its worst for the player): the worst case keeps
    the Arbiter of Ash's 55% gate, its burst-past-the-gate loss and its 1.45 bars, but its transition is 0 s, so nothing
    refills at it; the Arbiter of Ash himself keeps his ~9 s."""
    worst, ash = bosses.gates(bosses.WORST), bosses.gates("Arbiter of Ash")
    assert worst[0].seconds == 0.0 and ash[0].seconds == 9.0
    assert worst[0].share == ash[0].share and worst[0].bar == pytest.approx(1 / 1.45)
    assert bosses.gate_overshoot(worst[0], 5.0) == pytest.approx(bosses.OVERSHOOT_BAR / 1.45)
    assert bosses.transitions(bosses.WORST)[0][0] == 0.0 and "A42-1" in bosses.transitions(bosses.WORST)[0][1]
    # the phases' pace: no refill at a 0 s gate, so the same as the no-refill row
    phases = [(0.52, worst[0].seconds), (0.69, None)]
    assert models.phase_pace(370.5, 2092.1, 1175.0, 1.659, phases, 370.5)[0] == pytest.approx(
        models.phase_pace(370.5, 2092.1, 1175.0, 1.659, [(0.52, None), (0.69, None)], 370.5)[0])
    assert models.phase_pace(370.5, 2092.1, 1175.0, 1.659, [(0.52, 9.0), (0.69, None)], 370.5)[0] > \
        models.phase_pace(370.5, 2092.1, 1175.0, 1.659, phases, 370.5)[0]


def test_the_kings_maze_refill_is_labelled_an_upper_side():
    """A42-2 (patch 0.5.3: the King's followers in the maze "aim to kill you as you try to escape"): the 38 s maze keeps
    its regeneration refill, labelled LOW-MEDIUM and an upper side, the no-refill reading its row."""
    king = bosses.gates("The King in the Mists")[0]
    assert king.seconds == 38.0
    assert "0.5.3" in king.confidence and "upper side" in king.confidence and "no-refill" in king.confidence
