"""R10 UNIQ10: three 1.0 mechanics THE USER asked about (11 Dec): Benevolence's Chaos Incarnate keystone, the Commander
Sword's Rally, Pragmatism's Wildwood Empowerment. Pure tests (no PoB); tests/test_uniq10_pob.py has the real-PoB checks
(probes POE2T21150 / 21151)."""

from __future__ import annotations

from builder.ledger import translate
from builder.search import items10


def test_rally_is_pobs_main_hand_weapon_damage_aura_for_allies():
    assert translate("Rallies for (10-12)% of Weapon Damage")[1] == [items10.RALLY_STANDIN_10]
    assert translate("Rallies for 35% of Weapon Damage")[1] == [
        "Allies in your Presence gain added Attack Damage equal to 35% of your Main Hand Weapon's Damage"]


def test_a_commander_sword_rallies_under_1_0_only(monkeypatch):
    from builder.data import GameData

    monkeypatch.setenv("POE2_RULES", "0.5")
    base = next(b for b in GameData().bases if b["name"] == "Commander Sword")
    assert "Rallies" not in (items10.base_10(base).get("implicit") or "")
    monkeypatch.delenv("POE2_RULES", raising=False)
    implicit = items10.base_10(base)["implicit"].splitlines()
    assert implicit == ["Rallies for (10-12)% of Weapon Damage", items10.RALLY_STANDIN_10]
