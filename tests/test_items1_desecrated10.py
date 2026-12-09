"""ITEMS1 for REL1 (the manager 8 Dec 20:09): 1.0's TrapTool weapon type takes a weapon Desecration bone; 0.5 no type."""
from builder.search import desecrated


def test_traptool_is_a_weapon_in_10_only(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert desecrated.family("TrapTool") == "weapon" and desecrated.family("Spear") == "weapon"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert desecrated.family("TrapTool") is None and desecrated.family("Spear") == "weapon"
