"""MECHR18 (17 Dec 2026): 1.0 Dominion's "66% less effect of Archon Buffs on you" multiplies the Archon's effect (its own
input ArchonEffectLess, models.archon_effect_factor) instead of joining the "increased" sum (an OVERCOUNT beside increases)."""
from __future__ import annotations

import pytest

from builder import ledger
from builder.search import models


def _inputs(*texts):
    return models.read_inputs([{"text": t, "source": f"passive:{i}"} for i, t in enumerate(texts)])


def test_dominion_line_feeds_its_own_input():
    assert ledger.translate("66% less effect of Archon Buffs on you", tree=True)[1] == ["mult:ArchonEffectLess 66"]


def test_less_multiplies_with_increases():
    inputs = _inputs("66% less effect of Archon Buffs on you", "15% increased effect of Archon Buffs on you")
    assert models.archon_effect_pct(inputs) == pytest.approx(100 * (1.15 * 0.34 - 1))
    assert models.archon_effect_factor({"ArchonEffect": 15, models.ARCHON_EFFECT_LESS: 66}) == pytest.approx(0.391)


def test_no_less_keeps_the_sum():
    assert models.archon_effect_pct(_inputs("15% increased effect of Archon Buffs on you")) == pytest.approx(15)
    assert models.archon_effect_factor({"ArchonEffect": -20}) == pytest.approx(0.8)


def test_archon_effects_reads_the_less():
    x = {k: 0.0 for k in models.ARCHON_INPUTS}
    x["ArchonEffect"] = 15.0
    plain = models.archon_effects(x, 5.0, True)
    less = models.archon_effects({**x, models.ARCHON_EFFECT_LESS: 66.0}, 5.0, True)
    assert less["effect"] == pytest.approx(1.15 * 0.34)
    assert less["more"] == pytest.approx(plain["more"] * 0.34)
