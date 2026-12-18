"""MECHR33: Veil Beyond Death ("Your Shades are Spectral": the Shades' Echoes' Physical part as Chaos) and Whispers from the
Dark ("Enemies within 2 metres of your Shades are Haunted": 10% more ailment damage over time) on stealth's Shades.
Pure tests (mechr1.spectral_shade_mods / shade_haunted_mods, stealth.shade_presence)."""
from __future__ import annotations

import math

import pytest

from builder.preview import stealth
from builder.search import mechr1

VEIL, WHISPERS = "Your Shades are Spectral", "Enemies within 2 metres of your Shades are Haunted"
HIT = {"rate": 0.25, "shade_each": 1.5, "more": 0.5, "how": "probe", "shade_up": (0.6, "probe Shades")}
# (the boss: 25% Chaos resistance, Armour 400 against one Echo's 80 x 1.5 = 120 Physical: 1 - 400 / 1600 = 0.75 through)
STATS = {"PhysicalHitAverage": 80.0, "FireHitAverage": 20.0, "_uses": 1.0, "_chaos_resist": 25.0, "_armour": 400.0}


def test_spectral_echoes_meet_chaos_mitigation():
    mods, (note,) = mechr1.spectral_shade_mods([VEIL], HIT, STATS, "Dagger Strike")
    # 25% of uses Ambush, the Shades' Echoes 1.5 of a use each: 0.375; 80% Physical; Chaos 0.75 vs Physical 0.75: x1
    # (MECHR37: no added hit source; the Echoes' Physical, 0.375 / 1.5 = 25% of a use's, out of Bleed and Impale)
    assert note["value"] == "x1.000 on hits" and "no increased sums read" in note["basis"]  # (MECHR38: was RE-CHECK)
    assert [(m["name"], m["type"], m.get("keywordFlags")) for m in mods] == [
        ("AilmentMagnitude", "MORE", ["Bleed"]), ("ImpaleEffect", "MORE", None)]
    assert all(m["value"] == pytest.approx(-25.0) and m["skill"] == "Dagger Strike" for m in mods)
    mods, (note,) = mechr1.spectral_shade_mods([VEIL], HIT, {**STATS, "_armour": 1200.0}, "Dagger Strike")
    # one plain use landed 80 / 1.5; its raw hit from PoB's Armour formula inverted; one Echo 1.5 of it
    landed = 80 / 1.5
    raw = (10 * landed + math.sqrt(100 * landed ** 2 + 40 * landed * 1200)) / 20
    assert raw * 1200 / (1200 + 10 * raw) == pytest.approx(raw - landed)  # (the inversion is PoB's formula)
    through = 1 - 1200 / (1200 + 10 * raw * 1.5)
    x = 0.375 * 0.8 * (0.75 / through - 1) / 1.5
    # (MECHR37: an added source following the main skill's TotalDPS, so PoB's ailment stacking and Impale rate don't
    # take it; was PoB's final DPS multiplier, which lifted them: RESEARCH127 E7a)
    added = [m for m in mods if m.get("kind") == "Derived"]
    assert len(added) == 1 and added[0]["args"] == {"field": "TotalDPS", "factor": pytest.approx(x)}
    assert not any(m.get("name") == "DPS" for m in mods) and len(mods) == 3
    assert note["value"] == f"x{1 + x:.3f} on hits"


def test_spectral_can_cost_damage_and_needs_echoes():
    _, (note,) = mechr1.spectral_shade_mods([VEIL], HIT, {**STATS, "_chaos_resist": 62.5}, "Dagger Strike")
    assert note["value"] == "x0.900 on hits" and "cost damage" in note["play"]  # (0.375 vs 0.75: x0.5)
    mods, (note,) = mechr1.spectral_shade_mods([VEIL], {**HIT, "shade_each": 0.0}, STATS, "Dagger Strike")
    assert mods == [] and note["value"] == "x1.000"
    taken = {**STATS, "_armour": 0.0, "_phys_taken": 1.25}  # (the boss takes 25% more Physical: Chaos x0.6 of it)
    assert mechr1.spectral_shade_mods([VEIL], HIT, taken, "Dagger Strike")[1][0]["value"] == "x0.920 on hits"
    assert mechr1.spectral_shade_mods([WHISPERS], HIT, STATS, "Dagger Strike") == ([], [])


def test_haunted_at_the_shade_share_within_the_radius():
    mods, (note,) = mechr1.shade_haunted_mods([WHISPERS], HIT, 2.0)
    assert [m["keywordFlags"] for m in mods] == [["Bleed"], ["Poison"], ["Ignite"]]
    assert all(m["name"] == "AilmentMagnitude" and m["type"] == "MORE" and m["value"] == pytest.approx(6.0) for m in mods)
    assert mechr1.shade_haunted_mods([WHISPERS], HIT, None)[0][0]["value"] == pytest.approx(6.0)  # (unset: melee 2 m)
    mods, (note,) = mechr1.shade_haunted_mods([WHISPERS], HIT, 5.0)  # (a ranged stand: the Shades are 5 m off)
    assert mods == [] and "beyond 2 m" in note["basis"]
    mods, (note,) = mechr1.shade_haunted_mods(["Targets within 2 metres of your Shades are Haunted"], None, 2.0)
    assert mods == [] and note["value"] == "x1.000"


def test_shade_presence():
    assert stealth.shade_presence(0.0, 2.0, 6.0)[0] == 0.0
    assert stealth.shade_presence(0.25, 2.0, 6.0)[0] == 1.0  # (a Shade every 4.5 s living 6 s)
    assert stealth.shade_presence(0.1, 2.0, 6.0)[0] == pytest.approx(6.0 / 10.5)
    assert stealth.shade_presence(0.1, 2.0, 6.0, survive=2, shades=1)[0] == pytest.approx(6.0 / 10.5 / 2)
