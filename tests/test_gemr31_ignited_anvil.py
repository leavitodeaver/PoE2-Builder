"""GEMR31 (RESEARCH125 B7(a), MECHR26 row 216): the Ignited Anvil's 50% of Physical as extra Fire on its shockwaves,
from the main skill's own Ignite chance against the Anvil's ailment threshold (game data, by gem level)."""
from __future__ import annotations

import math

import pytest

from builder.search import r10_gemr1 as g


def test_threshold_table():
    assert g.anvil_threshold(1) == 18 and g.anvil_threshold(10) == 550 and g.anvil_threshold(20) == 6357
    assert g.anvil_threshold(0) == 18 and g.anvil_threshold(99) == 148290


def test_chance_scales_by_threshold_and_caps():
    assert g.anvil_ignite_chance(10.0, 60000, 6357) == pytest.approx(min(1.0, 0.1 * 60000 / 6357))
    assert g.anvil_ignite_chance(1.0, 6357, 63570) == pytest.approx(0.001)
    assert g.anvil_ignite_chance(0.0, 60000, 6357) == 0.0


def test_ignited_share_skips_the_first_wave():
    assert g.anvil_ignited_share(1.0, 2.0, 4.0, 1.0) == 0.0
    assert g.anvil_ignited_share(1.0, 2.0, 4.0, 6.0) == pytest.approx((1 - math.exp(-8)) * 5 / 6)


def test_model_adds_the_ignited_extra_only_with_an_ignite():
    hitters = [("Boneshatter", 2.0, False)]
    base, _, notes0 = g.molten_forge_model(0.15, 3.0, 6.0, hitters, 100.0, True, 0.0, False, main_name="Boneshatter")
    ignite = (1.0, 2.0, 4.0, 0.8, 0.1, "test")
    more, _, notes = g.molten_forge_model(0.15, 3.0, 6.0, hitters, 100.0, True, 0.0, False, main_name="Boneshatter",
                                          ignite=ignite)
    waves, _ = g.anvil_shockwaves(2.0, 3.0, 6.0)
    want = 0.15 * waves * 100.0 * 0.5 * 0.8 * g.anvil_ignited_share(1.0, 2.0, 4.0, waves)
    assert more - base == pytest.approx(want) and "Ignited Anvil" in notes[0]["basis"]
    assert "no Fire Hit" in notes0[0]["basis"]
