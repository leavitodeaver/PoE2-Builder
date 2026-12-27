"""MISSING13, U283: a fight that a dry pool all but stops has no length to divide by. Two divisions in models read the fight's
speed as `main * pace + 1.0 - main`, which lost a pace under 1.1e-16 and gave 0 (a CRASH in search tasks). Pure."""
from __future__ import annotations

import itertools
import math

import pytest

from builder.search import models


def row(income: float, spend: float, start: float, ratio: float, main: float, phases=None):
    return models.mana_cap_row({"Mana": (income, "test", spend)}, "Spark", [], False, starts={"Mana": start},
                               fight=(ratio, "test"), phases=phases, regens={"Mana": income}, main_share=main)


def test_an_income_of_nearly_nothing_is_a_fight_never_finished():
    pace, words = models.phase_pace(1e-14, 1000.0, 0.0, 0.5, [(1.0, None)], main=1.0)  # (a ZeroDivisionError before)
    assert pace == 0.0 and "never finished" in words[0]
    pace, _ = models.phase_pace(0.0, 1000.0, 0.0, 0.5, [(0.6, 4.0), (0.4, None)], main=1.0 - 1.1e-16)  # (E7's: a hair under 1)
    assert pace == 0.0


def test_the_row_of_such_a_build_says_so():
    scale, note = row(1e-14, 1000.0, 1e-9, 0.001, 1.0)  # (the other division, the row's fight length)
    assert scale < 1e-12 and "never finished" in note["basis"]


def test_other_damage_still_ends_the_fight():
    # (MODEL24's rule stays: the main can pay nothing, the other 1% finishes the boss, 100 times as slowly)
    assert models.fight_speed(0.0, 0.99) == pytest.approx(0.01)
    pace, words = models.phase_pace(0.0, 1000.0, 0.0, 0.5, [(1.0, None)], main=0.99)
    assert pace == 0.0 and "200.00 s" in words[0]


def test_ordinary_paces_read_as_before():
    for s, main in itertools.product((0.05, 0.3, 0.77, 1.0), (0.2, 0.9, 1.0)):
        assert models.fight_speed(s, main) == pytest.approx(main * s + 1.0 - main, rel=1e-12)


def test_every_input_gives_a_share_of_the_pace():
    edge = (0.0, 5e-324, 1e-300, 1e-17, 1e-9, 0.37, 1.0, 250.0, 1e6)
    shares = (0.0, 1e-17, 0.5, 1.0 - 1e-9, 1.0 - 1.1e-16, 1.0)
    phases = ([(1.0, None)], [(0.55, 4.0), (0.45, None)], [(0.3, 2.0), (0.0, 1.0), (0.7, None)])
    for income, spend, start, main in itertools.product((-5.0, *edge), edge, edge, shares):
        for ratio in (0.0, 1e-9, 0.02, 3.0):
            whole = models.cost_pace(income, spend, start, ratio, 0.3 * max(income, 0.0), main)
            assert 0.0 <= whole <= 1.0, (income, spend, start, ratio, main)
            for each in phases:
                pace, _ = models.phase_pace(income, spend, start, ratio, each, max(income, 0.0), 0.3 * max(income, 0.0), main)
                assert math.isfinite(pace) and 0.0 <= pace <= 1.0 + 1e-12, (income, spend, start, ratio, main, each)
        if spend > 0:
            scale, _ = row(income, spend, start, 0.02, main, (phases[1], phases[0], "test"))
            assert 0.0 <= scale <= 1.0 and 0.0 <= row(income, spend, start, 0.02, main)[0] <= 1.0
