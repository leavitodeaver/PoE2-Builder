"""(FIXUP4 row 2; AUDIT99 A67-382, widened) a steady regeneration loss stops Recharge.

KeywordPopups 253 / LifeRecharge: "Further loss of Energy Shield [Life] resets this delay, interrupting Recharge". A net
negative <pool>RegenRecovery ("Lose N per second") is a continual loss, so Recharge never starts (objective
.regen_steady_loss, also through boss_recovery's without_negative_regen copy), and Mysticism 1.0's cast cost is never
refilled (recovery.mysticism_cycle headline 0, the slowed-Recharge reading kept in its row). Pure: no PoB."""

from __future__ import annotations

from builder.search import objective, recovery

ES = {"EnergyShield": 1000.0, "EnergyShieldRecharge": 300.0, "EnergyShieldRechargeDelay": 2.0}


def test_a_negative_es_regen_stops_energy_shield_recharge():
    assert objective.es_recharge({**ES, "EnergyShieldRegenRecovery": 5.0}, 0.0)[0] == 300.0
    assert objective.es_recharge({**ES, "EnergyShieldRegenRecovery": -50.0}, 0.0) == (0.0, 0.0)
    # (boss_recovery reads a copy with the negative regen zeroed: the loss rides along)
    calm = objective.without_negative_regen({**ES, "EnergyShieldRegenRecovery": -50.0})
    assert calm["EnergyShieldRegenRecovery"] == 0.0 and objective.es_recharge(calm, 0.0) == (0.0, 0.0)


def test_a_negative_life_regen_stops_life_recharge():
    life = {"LifeRecharge": 100.0, "LifeRechargeDelay": 2.0}
    assert objective.life_recharge({**life, "LifeRegenRecovery": 1.0}, 0.0)[0] == 100.0
    assert objective.life_recharge({**life, "LifeRegenRecovery": -303.0}, 0.0) == (0.0, 0.0)


def test_the_switch_keeps_the_old_reading(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_REGEN_STOPS_RECHARGE", "0")
    assert objective.es_recharge({**ES, "EnergyShieldRegenRecovery": -50.0}, 0.0)[0] == 300.0


def test_mysticism_never_refills_under_a_steady_es_loss():
    factor, how = recovery.mysticism_cycle({**ES, "EnergyShieldRegenRecovery": -50.0}, 20.0, 2.0)
    assert factor == 0.0 and "KeywordPopups 253" in how and "If the drain only slowed Recharge" in how
    # (no drain: FIXUP3's refill cycle, unchanged: delay 2 + 20 / 300)
    factor, _ = recovery.mysticism_cycle({**ES, "EnergyShieldRegenRecovery": 0.0}, 20.0, 2.0)
    assert abs(factor - 1 / (1 + 2.0 * (2.0 + 20 / 300))) < 1e-9
