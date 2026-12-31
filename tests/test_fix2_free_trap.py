"""FIX2 (U358): the free Shrapnel Trap of a trap weapon is thrown in the time that nothing else takes."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions

ROW = {"name": "Shrapnel Trap", "defaultCopy": True, "speed": 1 / 3, "cooldown": 3.0, "castRate": 1.25, "repeats": 1}


def _build(main: float, presses: float = 0.0):
    return SimpleNamespace(player_time_shares={"main": main, "lines": 0.0, "objective": 0.0, "presses": {"Other": presses}})


def test_a_slow_main_skill_leaves_it_all_its_uses():
    assert assumptions.own_attack_uses(_build(0.13), ROW, 1 / 3) == pytest.approx(1 / 3)


def test_a_busy_one_leaves_it_only_the_rest():
    # (a tenth of the fight free, 0.8 s a throw)
    assert assumptions.own_attack_uses(_build(0.7, presses=0.2), ROW, 1 / 3) == pytest.approx(0.1 * 1.25)
    assert assumptions.own_attack_uses(_build(1.0), ROW, 1 / 3) == 0


def test_a_skill_of_yours_keeps_its_uses():
    """Its time is the press model's business."""
    assert assumptions.own_attack_uses(_build(1.0), {**ROW, "defaultCopy": None}, 1 / 3) == pytest.approx(1 / 3)
