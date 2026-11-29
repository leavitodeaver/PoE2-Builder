"""MECH120 (MECH-A), through a real engine: the bridge's DualWieldDoubleHits is true only where PoB's main skill hits with
both weapons (bothWeaponAttack + doubleHitsWhenDualWielding: Boneshatter with two One Hand Maces), false with one mace,
and false for a group B skill (Earthshatter: 'both weapons hit with less attack speed', which PoB doesn't double).
Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

MACE = "\n".join(["Rarity: Normal", "Morning Star"])
FIELDS = ["DualWieldDoubleHits", "Speed", "TotalDPS", "AverageDamage", "HitChance"]


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _read(engine, skill: str, off_hand: bool) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=MACE, fields=[])
    if off_hand:
        engine.call("equip", slot="Weapon 2", raw=MACE, fields=[])
    engine.call("addSkillGroup", text=f"{skill} 20/0 1", main=True)
    return engine.call("stats", fields=FIELDS)


def test_boneshatter_with_two_maces_hits_with_both(engine):
    two = _read(engine, "Boneshatter", True)
    assert two["DualWieldDoubleHits"] is True
    # PoB's second hit is its DPS x2 alone; its Speed stays uses a second (AverageDamage already holds the hit chance)
    per_use = two["AverageDamage"] * two["Speed"]
    assert two["TotalDPS"] == pytest.approx(2 * per_use, rel=1e-6)
    one = _read(engine, "Boneshatter", False)
    assert one["DualWieldDoubleHits"] is False


def test_earthshatter_is_not_doubled(engine):
    assert _read(engine, "Earthshatter", True)["DualWieldDoubleHits"] is False
