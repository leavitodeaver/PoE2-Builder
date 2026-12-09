"""ITEMS1 (1.0.0 line 1434, the manager 22:05): two-handed martial bases (Quarterstaves, Two-hand Maces, Crossbows) deal
1.3 / 1.4 of their 0.5 base damage under 1.0; one-handed and other bases unchanged; 0.5 unchanged; the other reading a row."""
from types import SimpleNamespace

import pytest

from builder.search import items10

STAFF = {"name": "Wrapped Quarterstaff", "type": "Staff", "subType": "Warstaff",
         "weapon": {"AttackRateBase": 1.4, "CritChanceBase": 10, "PhysicalMax": 12, "PhysicalMin": 7, "Range": 14}}
MACE = {"name": "Felled Greatclub", "type": "Two Hand Mace", "weapon": {"PhysicalMin": 13, "PhysicalMax": 18}}
BOW = {"name": "Crude Bow", "type": "Bow", "weapon": {"PhysicalMin": 5, "PhysicalMax": 9}}
CASTER = {"name": "Ashen Staff", "type": "Staff", "subType": None, "weapon": {"FireMin": 5, "FireMax": 9}}


def test_10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    staff = items10.base_10(STAFF)["weapon"]
    assert staff["PhysicalMin"] == pytest.approx(7 * 13 / 14) and staff["PhysicalMax"] == pytest.approx(12 * 13 / 14)
    assert staff["AttackRateBase"] == 1.4 and staff["Range"] == 14 and staff["CritChanceBase"] == 10
    assert items10.base_10(MACE)["weapon"]["PhysicalMax"] == pytest.approx(18 * 13 / 14)
    assert items10.base_10(BOW)["weapon"] == BOW["weapon"] and items10.base_10(CASTER)["weapon"] == CASTER["weapon"]
    assert any("TWO_HAND_DAMAGE_10" in x for x in items10.DROP_AT_EXPORT_10)


def test_05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.base_10(STAFF)["weapon"] == STAFF["weapon"]


def test_other_reading_row():
    two = items10._two_hand_rows({"Weapon 1": SimpleNamespace(type="Crossbow", sub_type=None)})
    one = items10._two_hand_rows({"Weapon 1": SimpleNamespace(type="Spear", sub_type=None)})
    assert two[0]["value"].startswith("+7.7%") and "x 1.3/1.4" in two[0]["basis"] and two[0]["confidence"] == "LOW"
    assert one and "unchanged" in one[0]["basis"]
    assert items10._two_hand_rows({"Weapon 1": SimpleNamespace(type="Bow", sub_type=None)}) == []
    assert items10._two_hand_rows({"Weapon 1": SimpleNamespace(type="Staff", sub_type=None)}) == []


def test_bows_take_neither_two_hand_cut(monkeypatch):
    """(RESEARCH101 R101-64) Bows: no 1434 base-damage cut, no 1435 added-damage cut (they roll the one-hand rows)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert items10.base_10(BOW)["weapon"] == BOW["weapon"]
    assert not items10.two_hand_martial_10("Bow", None)
    one_hand_row = {"id": "LocalAddedPhysicalDamage9", "1": "Adds (1-2) to (3-4) Physical Damage",
                    "weightKey": ["bow", "one_hand_weapon"], "weightVal": [1, 1]}
    assert not items10.two_hand_added(one_hand_row["id"])
    assert items10._two_hand_rows({"Weapon 1": SimpleNamespace(type="Bow", sub_type=None)}) == []
