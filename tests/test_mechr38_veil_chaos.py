"""MECHR38 (MECHR37's RE-CHECK, an OVER on Physical builds): Veil Beyond Death's Echo, all Chaos, is scaled by Chaos +
generic increases, not Physical ones (RESEARCH127 E7, KeywordPopups Conversion): PoB's Physical-scaled amount x
(1 + Damage + Chaos inc) / (1 + Damage + Physical inc), the sums from bridge.mainDamageInc."""
from __future__ import annotations

import pytest

from builder.search import mechr1

VEIL = "Your Shades are Spectral"
HIT = {"rate": 0.25, "shade_each": 1.5, "more": 0.5, "how": "probe"}
STATS = {"PhysicalHitAverage": 80.0, "FireHitAverage": 20.0, "_uses": 1.0, "_chaos_resist": 25.0, "_armour": 400.0}


def _x(mods):
    added = [m for m in mods if m.get("kind") == "Derived"]
    return added[0]["args"]["factor"] if added else 0.0


def test_physical_increases_no_longer_lift_the_chaos_echo():
    # Chaos 0.75 vs Physical 0.75 through (test_mechr33_shades): x1 before; with +150% Physical (Damage + Physical) and
    # +50% Chaos (Damage + Chaos) the Echo's Chaos is 1.5 / 2.5 = 0.6 of PoB's Physical-scaled amount
    inc = {"found": True, "physical": 150.0, "chaos": 50.0}
    mods, (note,) = mechr1.spectral_shade_mods([VEIL], HIT, {**STATS, "_damage_inc": inc}, "Dagger Strike")
    assert note["chaos_scale"] == pytest.approx(0.6)
    assert _x(mods) == pytest.approx(0.375 * 0.8 * (0.6 - 1) / 1.5)
    assert "Chaos + generic increases (+50%)" in note["basis"] and "x0.600" in note["basis"]
    # a Chaos-heavy build gains
    mods, (note,) = mechr1.spectral_shade_mods([VEIL], HIT, {**STATS, "_damage_inc": {"found": True, "physical": 20.0,
                                                                                        "chaos": 80.0}}, "Dagger Strike")
    assert note["chaos_scale"] == pytest.approx(1.5) and _x(mods) > 0


def test_no_sums_read_keeps_the_physical_scaled_amount_and_says_so():
    _, (note,) = mechr1.spectral_shade_mods([VEIL], HIT, {**STATS, "_damage_inc": {"found": False}}, "Dagger Strike")
    assert note["chaos_scale"] == 1.0 and "no increased sums read" in note["basis"]
