"""ITEMS14 (13 Dec 2026; the manager 06:24, scratch/manager/r10/recheck/UNIQUES_STALE.md): uniques whose PoB text lags
1.0, set to their live text (poe.ninja's Conquerors of Wraeclast overviews, 13 Dec, scratch/items14/ninja)."""
from builder.ledger import coverage
from builder.search.unique_lines10 import unique_lines_10

# PoB's text (data/pob-data-1_0/game-27335028/Data/Uniques/helmet.lua and the vendored PoB: the same)
ELEVORE = ("Elevore\nHunter Hood\nVariant: Pre 0.1.1\nVariant: Pre 0.5.0\nVariant: Current\n"
           "(50-80)% increased Evasion Rating\n{variant:1}+(10-20) to Dexterity\n{variant:2,3}+(20-30) to Dexterity\n"
           "{variant:2}+1 Charm Slot\n{variant:3}+(1-2) Charm Slot\n{variant:1,2}Charms gain 0.5 charges per Second\n"
           "{variant:3}Charms gain 1 charge per Second\n")


def test_elevore_loses_its_charm_slots_and_charge_gain_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = unique_lines_10({"name": "Elevore", "raw": ELEVORE})["raw"]
    assert "Charm Slot" not in raw and "charge" not in raw.replace("Charges", "")  # (the OVERCOUNT: both gone)
    for line in ("+(30-50) to maximum Life per Charm", "Use a Random Charm when you Deflect a Hit", "Charms use no Charges"):
        assert line in raw.splitlines()
    assert "(50-80)% increased Evasion Rating" in raw and "{variant:2,3}+(20-30) to Dexterity" in raw


def test_elevore_unchanged_under_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    row = {"name": "Elevore", "raw": ELEVORE}
    assert unique_lines_10(row) is row


def test_elevore_unread_lines_are_gap_rows():
    gaps = coverage.tool_unique_gaps()["Elevore"]
    assert "+(30-50) to maximum Life per Charm" in gaps
    assert "Charms use no Charges" not in gaps  # (PoB parses it: CharmsUseNoCharges; flasks.CHARMS_FREE reads it)
