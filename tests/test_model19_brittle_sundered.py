"""R10 MODEL19 (A80-34, AUDIT83; a small UNDERCOUNT): Brittle Armour's implicit carries Fully Broken AND Sundered Armour
onto Cold damage (fully_broken_armour_and_sundered_armour_you_inflict_also_applies_to_cold_damage): Sundered's extra 25%
x the Sundered share of the Fully Broken time now reaches the Cold part too. Pure."""
from __future__ import annotations

import inspect

import pytest

from builder.search import assumptions, mecha2


@pytest.mark.parametrize("sundered", [0.0, 0.5, 1.0])
def test_sundered_reaches_cold(sundered, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = mecha2.brittle_cold_mods(0.8, "x", sundered=sundered)
    assert mecha2.SUNDERED_TAKEN_10 == pytest.approx(25.0)
    assert mods[0]["value"] == pytest.approx((25.0 + 25.0 * sundered) * 0.8)
    assert ("Sundered" in notes[0]["basis"]) == (sundered > 0)


def test_models_pass_hands_the_sunder_share():
    assert "sundered=sunder_share)" in inspect.getsource(assumptions.Assumptions.models)
