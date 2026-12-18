"""RECHECK1B (AUDIT81 A80-24): under 1.0 every weapon base takes its own 1.0 weapon row (builder/data/weapon_bases_10.json,
PoB's exporter on the 1.0 files, checked against the 1.0 WeaponTypes), not 0.5's damage x a flat 1.3 / 1.4; 0.5 unchanged."""
import pytest

from builder.search import items10

# (data/snapshot-27312575 tables/WeaponTypes.json: DamageMin / DamageMax, Speed 1000 / APS)
GIANT_MAUL_05 = {"name": "Giant Maul", "type": "Two Hand Mace",
                 "weapon": {"AttackRateBase": 1.1, "CritChanceBase": 5, "PhysicalMin": 96.571428571429,
                            "PhysicalMax": 144.85714285714, "Range": 15}}  # (the stale d10 dump: 104-156 x 13/14)
MOON_DAGGER_05 = {"name": "Moon Dagger", "type": "Dagger",
                  "weapon": {"AttackRateBase": 1.55, "ColdMax": 26, "ColdMin": 11, "CritChanceBase": 15, "Range": 10}}


def test_each_base_takes_the_1_0_export_row(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows = items10.weapon_bases_10()
    assert len(rows) == 371
    assert rows["Giant Maul"] == {"PhysicalMin": 104, "PhysicalMax": 156, "CritChanceBase": 5, "AttackRateBase": 1,
                                  "Range": 15}  # (the old x 13/14 read 14% low)
    assert (rows["Engraved Crossbow"]["PhysicalMin"], rows["Engraved Crossbow"]["PhysicalMax"]) == (30, 90)  # (20% high)
    assert (rows["Gemini Crossbow"]["PhysicalMin"], rows["Gemini Crossbow"]["PhysicalMax"]) == (29, 118)
    assert (rows["Elegant Crossbow"]["PhysicalMin"], rows["Elegant Crossbow"]["PhysicalMax"]) == (24, 111)
    # (its two LightningMax keys summed: 85% of 30-271 converted = 230, plus the hidden 0-67 added)
    assert rows["Runeforged Sturdy Crossbow"]["LightningMax"] == 297
    # (FIXUP9: STALE: PoB's 1.0 overlay is now the data in use (data10.active()), and base_10 then returns the overlay's base as it is (items10.py 1366-1376: its weapon rows already ARE the export's, e.g. overlay game-27464856 Data/Bases); this checks the table path, over PoB's 0.5 data: pob10=False)
    maul = items10.base_10(GIANT_MAUL_05, pob10=False)["weapon"]
    assert (maul["PhysicalMin"], maul["PhysicalMax"], maul["AttackRateBase"]) == (104, 156, 1)  # (no factor on top)
    assert items10.base_10(GIANT_MAUL_05, pob10=True)["weapon"] == GIANT_MAUL_05["weapon"]


def test_a_damage_type_1_0_dropped_is_cleared(monkeypatch):
    """Moon Dagger: 0.5's DaggerImplicitColdDamage1 (100% of base damage is Cold) is DaggerImplicitLunarisBoosted1 in 1.0
    (checked: BaseItemTypes FourDagger5 Implicit_Mods in data/snapshot-26744644 and -27312575; the 1.0 export's base)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    dagger = items10.base_10(MOON_DAGGER_05, pob10=False)["weapon"]  # (FIXUP9: STALE: as above, the table path)
    assert dagger == {"PhysicalMin": 9, "PhysicalMax": 20, "ColdMin": 0, "ColdMax": 0, "CritChanceBase": 15,
                      "AttackRateBase": 1.8, "Range": 14}
    assert MOON_DAGGER_05["weapon"]["ColdMin"] == 11  # (not changed in place)


def test_the_notes_overrides_agree_with_the_export(monkeypatch):
    """Every BASE_OVERRIDES_10 field of a base the export has equals the export's (RECHECK1's d0cff328c fixed the two
    that didn't); the four the export lacks keep the notes' fields."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    rows, over = items10.weapon_bases_10(), items10.base_overrides_10()
    for name, (_, fields) in items10.BASE_OVERRIDES_10.items():
        for key, value in fields.items():
            assert over[name][key] == pytest.approx(value), (name, key)
            if name in rows:
                assert rows[name][key] == pytest.approx(value), (name, key)
    assert sum(1 for name in items10.BASE_OVERRIDES_10 if name not in rows) == 4


def test_05_unchanged(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.base_overrides_10() == {}
    assert items10.base_10(MOON_DAGGER_05) == MOON_DAGGER_05
    assert items10.base_10(GIANT_MAUL_05) == GIANT_MAUL_05
