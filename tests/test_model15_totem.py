"""MODEL15 (BUILDTEST9 F2, bt30): 1.0's totem costs on PoB's 0.5 data: the placement table and the cost a use of a skill
a totem uses (models.TOTEM_USE_COST_1_0), applied only on 0.5 data (the 1.0 overlay reads them itself)."""
import pytest

from builder.search import models


def test_totem_use_costs_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert models.totem_use_cost_1_0("Shockwave Slam")[0] == pytest.approx(0.3)  # (bt30: 77.4 -> 23.2 Mana a slam)
    assert models.totem_use_cost_1_0("Vile Effusion")[0] == pytest.approx(0.3)
    assert models.totem_use_cost_1_0("Ballista Bolt")[0] == 0.0
    assert models.totem_use_cost_1_0("Artillery")[0] == 0.0
    assert models.totem_use_cost_1_0("Fireball", {"Fireball", "Spell Totem"}) == (1.0, "")
    k, how = models.totem_use_cost_1_0("Explosive Grenade", {"Explosive Grenade", "Mortar Cannon"})
    assert k == pytest.approx(0.5) and "921" in how
    for name, k in (("Dark Effigy", 0.3), ("Mortar Cannon", 0.5), ("Spell Totem", 0.0), ("Artillery Ballista", 1.0)):
        assert models.totem_place_cost_1_0(name)[0] == pytest.approx(k), name


def test_no_totem_cost_correction_under_0_5_rules_or_on_1_0_data(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert models.totem_use_cost_1_0("Shockwave Slam") == (1.0, "")
    assert models.totem_place_cost_1_0("Shockwave Totem") == (1.0, "")
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(models, "POB_DATA_05", False)  # (the 1.0 overlay: PoB reads 1.0's costs itself)
    assert models.totem_use_cost_1_0("Shockwave Slam") == (1.0, "")
    assert models.totem_place_cost_1_0("Shockwave Totem") == (1.0, "")
