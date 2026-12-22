"""GEMR31 (RESEARCH125 B7(a), MECHR26 row 216): the Ignited Anvil's 50% of Physical as extra Fire on its shockwaves,
from the main skill's own Ignite chance against the Anvil's ailment threshold (game data, by gem level)."""
from __future__ import annotations

import math

import pytest

from builder.search import r10_gemr1 as g


def test_threshold_table():
    assert g.anvil_threshold(1) == 18 and g.anvil_threshold(10) == 550 and g.anvil_threshold(20) == 6357
    assert g.anvil_threshold(0) == 18 and g.anvil_threshold(99) == 148290


def test_no_threshold_ratio_scaling_left():
    # (GEMR32, A67-440) the chance is PoB's own against the Anvil's threshold (useRates ailmentThreshold), not the
    # boss chance x boss / anvil threshold (that scaled a flat chance too)
    assert not hasattr(g, "anvil_ignite_chance")
    src = open(g.__file__, encoding="utf-8").read()
    assert 'ailmentThreshold=anvil_t' in src and '"percent": 100 * ANVIL_IGNITED_GAIN' in src


def test_ignited_share_skips_the_first_wave():
    assert g.anvil_ignited_share(1.0, 2.0, 4.0, 1.0) == 0.0
    assert g.anvil_ignited_share(1.0, 2.0, 4.0, 6.0) == pytest.approx((1 - math.exp(-8)) * 5 / 6)


def test_model_adds_the_ignited_extra_only_with_an_ignite():
    hitters = [g.AnvilHitter("Boneshatter", 2.0, True)]
    base, _, notes0 = g.molten_forge_model(0.15, 3.0, 6.0, hitters, 100.0, True, 0.0, False, main_name="Boneshatter")
    ignite = (1.0, 2.0, 4.0, 40.0, 0.1, "test")  # (GEMR32: +40 a shockwave, the set's own gainAs extra)
    more, _, notes = g.molten_forge_model(0.15, 3.0, 6.0, hitters, 100.0, True, 0.0, False, main_name="Boneshatter",
                                          ignite=ignite)
    waves, _ = g.anvil_shockwaves(2.0, 3.0, 6.0)
    want = 0.15 * waves * 40.0 * g.anvil_ignited_share(1.0, 2.0, 4.0, waves)
    assert more - base == pytest.approx(want) and "Ignited Anvil" in notes[0]["basis"]
    assert "no Fire Hit" in notes0[0]["basis"]


def test_row_at_the_boss_chance_is_lower_and_extra_never_negative():
    hitters = [g.AnvilHitter("Boneshatter", 2.0, True)]
    base, _, _ = g.molten_forge_model(0.15, 3.0, 6.0, hitters, 100.0, True, 0.0, False, main_name="Boneshatter")
    _, _, notes = g.molten_forge_model(0.15, 3.0, 6.0, hitters, 100.0, True, 0.0, False, main_name="Boneshatter",
                                       ignite=(0.9, 2.0, 4.0, 40.0, 0.05, "t"))
    assert "row, at the chance against the boss 5%" in notes[0]["basis"]
    neg, _, _ = g.molten_forge_model(0.15, 3.0, 6.0, hitters, 100.0, True, 0.0, False, main_name="Boneshatter",
                                     ignite=(0.9, 2.0, 4.0, -5.0, 0.05, "t"))
    assert neg == pytest.approx(base)
