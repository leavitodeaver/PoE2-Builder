"""R10 MECHBB4 (MECH-B2): the MECHB2 queue's 1.0 rows and RESEARCH101's R101-66..69 readings, each with its 0.5 path."""
from __future__ import annotations

import pytest

from builder.search import models


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


# ---- R101-66: Shattering Roar deals no damage without a Frozen target (HIGH) ----
def test_r101_66_roar_hits_only_through_a_freeze(rules10):
    roar = {"AverageDamage": 1000.0, "Cooldown": 8.0}
    assert models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.0, "", 20)[0] == 0.0
    dps, _, notes = models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.25, "", 20)
    assert dps == pytest.approx(1000 * 815 / 470 * 0.25 / 3.0)  # only the Frozen share of the presses
    basis = notes[0]["basis"]
    assert "R101-66" in basis and "UNVERIFIED reading of 'Consuming" not in basis


# ---- R101-69: Earthshatter's pillars 6 / 7 / 8 / 9 at levels 7-11 / 12-15 / 16-19 / 20 (MEDIUM-LOW) ----
@pytest.mark.parametrize("level, pillars", [(7, 6), (11, 6), (12, 7), (15, 7), (16, 8), (19, 8), (20, 9), (21, 9), (3, 6)])
def test_r101_69_earthshatter_pillars_by_level(rules10, level, pillars):
    assert models.earthshatter_1_0(6, 6.0, level)[0] == pillars


def test_r101_69_earthshatter_0_5_keeps_six(rules05):
    assert models.earthshatter_1_0(6, 6.0, 20)[:2] == (6, 6.0)


# ---- R101-68 / 1.0.0 line 917: Gas Grenade's 1.8 m cloud growing +30% a second to +80..100% (LOW) ----
def test_r101_68_gas_grenade_cloud_radius(rules10):
    radius, how = models.gas_grenade_cloud_radius_1_0(2.0, 20, 6.0)  # PoB's 0.5 2 m at 20, no area modifiers
    assert radius == pytest.approx(3.1)  # 1.8 x mean(1 + min(0.3 t, 1)) over 6 s = 1.8 x 1.7222
    assert "917" in how and "RE-CHECK at 1.0" in how and "3.24" not in how
    # the build's area modifiers ride along (PoB's radius / 0.5's base); level 1: 1.4 m base, cap +80%
    assert models.gas_grenade_cloud_radius_1_0(2.8, 1, 6.0)[0] == pytest.approx(2 * 1.8 * models.mean_growth(0.3, 0.8, 6))
    # a short-lived cloud doesn't reach its cap: mean 1 + 0.3 x 2 / 2
    assert models.gas_grenade_cloud_radius_1_0(2.0, 20, 2.0)[0] == pytest.approx(1.8 * 1.3)


def test_r101_68_gas_grenade_0_5_unchanged(rules05):
    assert models.gas_grenade_cloud_radius_1_0(2.0, 20, 6.0) == (2.0, "")


def test_mean_growth_edges():
    assert models.mean_growth(0.3, 1.0, 0.0) == 1.0
    assert models.mean_growth(0.2, 0.8, 4.0) == pytest.approx(1.4)  # reaches its cap exactly at 4 s
    assert models.mean_growth(0.2, 0.8, 8.0) == pytest.approx(1 + 0.8 - 0.8 * 4 / 16)


# ---- 1.0.0 lines 871 / 872: Molten Fissure Aftershocks (0.5 s gap, 70% less, a Fissure + its branches one Fissure) ----
def test_871_872_molten_aftershock_rules(rules10):
    for name in ("Volcanic Fissure", "Molten Crash", "Fury of the Mountain", "Forge Hammer", "Starborn Onslaught"):
        gap, less, branches, how = models.molten_aftershock_1_0(name)
        assert (gap, less, branches) == (0.5, 0.3, False) and "871" in how and "RE-CHECK at 1.0" in how
    assert models.molten_aftershock_1_0("Sunder")[:3] == (0.2, 1.0, True)


def test_871_872_molten_aftershock_rules_0_5(rules05):
    assert models.molten_aftershock_1_0("Volcanic Fissure") == (0.2, 1.0, True, "")


def test_872_a_makers_slam_aftershocks_deal_70_less(rules10):
    from dataclasses import replace
    slam = {"Attack", "Slam", "Melee", "Area"}
    hymn = ["Slam Skills you use yourself cause an additional Aftershock"]
    fissure = models.Skill("Volcanic Fissure", group=1, attack=True)
    mods, notes = models.aftershock_model(hymn, {}, fissure, slam, [], {"Two Hand Mace"})
    # the ledger's x2 (Hymn) -> 1 + 0.3: the DPS correction 1.3 / 2; the hits a use stay 2 for the hit readers
    assert mods == [models.with_per_use(models.raw_mod("DPS", "MORE", 100 * (1.3 / 2 - 1), "Volcanic Fissure"), 2.0)]
    assert "872" in notes[0]["basis"]
    # a non-maker slam: as before
    sunder = replace(fissure, name="Sunder")
    assert models.aftershock_model(hymn, {}, sunder, slam, [], {"Two Hand Mace"})[0] == [
        models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, "Sunder"), 2.0)]


def test_872_makers_slam_aftershocks_0_5_unchanged(rules05):
    slam = {"Attack", "Slam", "Melee", "Area"}
    hymn = ["Slam Skills you use yourself cause an additional Aftershock"]
    fissure = models.Skill("Volcanic Fissure", group=1, attack=True)
    assert models.aftershock_model(hymn, {}, fissure, slam, [], {"Two Hand Mace"})[0] == [
        models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, "Volcanic Fissure"), 2.0)]
