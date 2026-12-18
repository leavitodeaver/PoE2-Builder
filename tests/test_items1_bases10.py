"""ITEMS1 (1.0.0 lines 1436-1487; the manager's 19:45 relay from NEWS1): one base-override table for 1.0's weapon base
changes, applied to GameData.bases under 1.0; 0.5 unchanged."""
from builder.search import items10


def test_seaglass_spear_and_others_in_10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    # (RECHECK1B) each now carries its whole 1.0 export row (items10.weapon_bases_10), the notes' fields included
    over = items10.base_overrides_10()
    assert over["Seaglass Spear"] == {"PhysicalMin": 26, "PhysicalMax": 49, "AttackRateBase": 1.55, "CritChanceBase": 7.5,
                                      "Range": 15}
    assert over["Felled Greatclub"]["AttackRateBase"] == 1.2
    assert over["Bleak Crossbow"]["AttackRateBase"] == 1.55 and over["Bleak Crossbow"]["ReloadTimeBase"] == 1.0
    dyad = over["Runemastered Dyad Crossbow"]
    assert (dyad["AttackRateBase"], dyad["ReloadTimeBase"], dyad["CritChanceBase"]) == (1.55, 0.5, 10.0)
    assert over["Runeforged Sturdy Crossbow"]["CritChanceBase"] == 5.0
    base = {"name": "Seaglass Spear", "type": "Spear", "weapon": {"AttackRateBase": 1.6, "CritChanceBase": 7, "PhysicalMin": 29}}
    # (FIXUP9: STALE: PoB's 1.0 overlay is now the data in use (data10.active()), and base_10 then returns the overlay's base as it is (items10.py 1366-1376: its weapon rows already ARE the export's, e.g. overlay game-27464856 Data/Bases); this checks the table path, over PoB's 0.5 data: pob10=False)
    new = items10.base_10(base, pob10=False)
    assert new["weapon"] == {"AttackRateBase": 1.55, "CritChanceBase": 7.5, "PhysicalMin": 26, "PhysicalMax": 49, "Range": 15}
    assert base["weapon"]["AttackRateBase"] == 1.6  # (not changed in place)
    assert items10.base_10({"name": "Rope Belt", "type": "Belt"}) == {"name": "Rope Belt", "type": "Belt"}


def test_05_no_overrides(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.base_overrides_10() == {}
    base = {"name": "Seaglass Spear", "type": "Spear", "weapon": {"AttackRateBase": 1.6, "CritChanceBase": 7}}
    assert items10.base_10(base) == base


def test_every_field_is_a_05_weapon_field_and_four_names_are_new(monkeypatch):
    from builder.data import GameData

    monkeypatch.setenv("POE2_RULES", "0.5")
    data = GameData()
    by = {b["name"]: b for b in data.bases}
    off = []
    for name, (line, values) in items10.BASE_OVERRIDES_10.items():
        assert 1436 <= line <= 1487
        if name in by:
            assert set(values) <= set(by[name]["weapon"]), name
    assert sum(1 for name in items10.BASE_OVERRIDES_10 if name not in by) == 4, off
