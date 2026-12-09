"""MECHD29 (9 Dec): RESEARCH102's answers R102-18..23 applied."""
import pytest

from builder.search import models
from builder.search.models import Skill


def test_electrocuting_arrows_rod_adds_its_1_0_default_extra_lightning_for_the_time_it_is_attached(monkeypatch):
    """R102-18 (MEDIUM): a Rod attaches to an Electrocuted boss and stays to its next Electrocution (the model's reading,
    now tagged); 1.0.0 line 888: hits on a Rod target gain 20% of Damage as extra Lightning by default, counted for the
    Rod's share of the fight under the 1.0 rules, absent under 0.5's."""
    ea = Skill("Electrocuting Arrow", attack=True, cast_time=0.8)
    other = Skill("Lightning Arrow", attack=True)
    stats = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 50}
    share, _ = models.rod_share(ea, stats, other)
    assert 0 < share < 1
    monkeypatch.setenv("POE2_RULES", "1.0")
    mods, notes = models.rod_model([ea, other], stats, other)
    gain = [m for m in mods if m["name"] == "DamageGainAsLightning"]
    assert len(gain) == 1 and gain[0]["type"] == "BASE" and gain[0]["value"] == pytest.approx(20 * share, abs=1e-3)
    assert "R102-18" in notes[0]["basis"] and "line 888" in notes[0]["basis"]
    none = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 0}  # never Electrocuted: the Rod stays, all 20%
    mods, _ = models.rod_model([ea], none, ea)
    assert [(m["name"], m["value"]) for m in mods] == [("DamageGainAsLightning", 20)]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not [m for m in models.rod_model([ea, other], stats, other)[0] if m["name"] == "DamageGainAsLightning"]
