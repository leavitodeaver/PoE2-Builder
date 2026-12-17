"""ITEMS1 (1.0.0 line 1434): two-handed martial bases deal ~1.3x a one-handed one under 1.0. (RECHECK1B, AUDIT81 A80-24)
The flat x 1.3/1.4 is retired: each base's 1.0 damage is the export's (items10.weapon_bases_10; test_recheck1b_weapons10);
a base the export lacks keeps its numbers; 0.5 unchanged."""

from builder.search import items10

STAFF = {"name": "Wrapped Quarterstaff", "type": "Staff", "subType": "Warstaff",
         "weapon": {"AttackRateBase": 1.4, "CritChanceBase": 10, "PhysicalMax": 12, "PhysicalMin": 7, "Range": 14}}
NOT_EXPORTED = {"name": "No Such Maul", "type": "Two Hand Mace", "weapon": {"PhysicalMin": 13, "PhysicalMax": 18}}
BOW = {"name": "Crude Bow", "type": "Bow", "weapon": {"PhysicalMin": 5, "PhysicalMax": 9}}


def test_10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    # (FIXUP9: STALE: PoB's 1.0 overlay is now the data in use (data10.active()), and base_10 then returns the overlay's base as it is (items10.py 1366-1376: its weapon rows already ARE the export's, e.g. overlay game-27464856 Data/Bases); this checks the table path, over PoB's 0.5 data: pob10=False)
    assert items10.base_10(STAFF, pob10=False)["weapon"] == {"AttackRateBase": 1.4, "CritChanceBase": 10, "PhysicalMax": 12,
                                                "PhysicalMin": 7, "Range": 14}  # (the 1.0 export's own row)
    assert items10.base_10(NOT_EXPORTED, pob10=False)["weapon"] == NOT_EXPORTED["weapon"]  # (no factor)
    assert items10.base_10(BOW, pob10=False)["weapon"] == {"PhysicalMin": 6, "PhysicalMax": 9, "CritChanceBase": 5,
                                              "AttackRateBase": 1.2, "Range": 120}
    assert not hasattr(items10, "TWO_HAND_DAMAGE_10") and not any("TWO_HAND_DAMAGE_10" in x for x in items10.DROP_AT_EXPORT_10)


def test_05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.base_10(STAFF)["weapon"] == STAFF["weapon"]


def test_no_other_reading_row():
    assert not hasattr(items10, "_two_hand_rows")


def test_bows_take_no_two_hand_added_cut(monkeypatch):
    """(RESEARCH101 R101-64) Bows: no 1435 added-damage cut (they roll the one-hand rows)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert not items10.two_hand_martial_10("Bow", None)
    assert items10.two_hand_martial_10("Staff", "Warstaff") and items10.two_hand_martial_10("Crossbow", None)
    one_hand_row = {"id": "LocalAddedPhysicalDamage9", "1": "Adds (1-2) to (3-4) Physical Damage",
                    "weightKey": ["bow", "one_hand_weapon"], "weightVal": [1, 1]}
    assert not items10.two_hand_added(one_hand_row["id"])
