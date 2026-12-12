"""(MECHD34; the manager 10 Dec 14:29) A Unique boss takes 50% less Exposure effect (KeywordPopups Exposure, MonsterUnique14,
patch 0.3.0): PoB applies it (its Pinnacle preset); the uptime note now names the boss's figure beside the default."""
import pytest

from builder.search import conditions

LINE = "Attacks with this Weapon have 50% chance to inflict Exposure"


@pytest.mark.parametrize("rules, boss, default", [("1.0", "-15%", "-30%"), ("0.5", "-10%", "-20%")])
def test_the_uptime_note_names_the_bosss_halved_exposure(monkeypatch, rules, boss, default):
    monkeypatch.setenv("POE2_RULES", rules)
    basis = conditions._exposure_uptime("Fire")([LINE], {"Speed": 2.0, "HitChance": 100.0, "_main_types": {"Attack"}})[1]
    assert f"Exposure ({boss} Fire Resistance on the boss" in basis and f"the default {default}" in basis, basis
