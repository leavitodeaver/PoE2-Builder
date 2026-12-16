"""(FIXUP3, the manager 16 Dec 08:46: an OVERCOUNT of the recovery share) a NEGATIVE Life / ES regeneration ("Lose N
Life per second": real PoB POE2T30319, LifeRegenRecovery -303) is the build's own loss in objective.boss_recovery, not a
recovery clamped at 0. Pure: no PoB."""

from __future__ import annotations

from builder.search.objective import boss_recovery, negative_regen, without_negative_regen

BASE = {"Life": 2000.0, "EnergyShield": 0.0, "enemySkillTime": 0.7, "PhysicalTakenHit": 0.0}


def test_negative_regen_reads_as_loss():
    assert negative_regen({"LifeRegenRecovery": -303.0, "EnergyShieldRegenRecovery": 20.0}) == {
        "Life": 303.0, "EnergyShield": 0.0}
    clean = without_negative_regen({"LifeRegenRecovery": -303.0, "ManaRegenRecovery": -5.0})
    assert clean["LifeRegenRecovery"] == 0.0 and clean["ManaRegenRecovery"] == -5.0
    same = {"LifeRegenRecovery": 10.0}
    assert without_negative_regen(same) is same


def test_lose_life_a_second_is_incoming_not_dropped():
    """Before: Life pool max(-303 + 0, 0) = 0 and incoming 0 -> share inf (no loss seen). Now: incoming 303, 0 back."""
    got = boss_recovery({**BASE, "LifeRegenRecovery": -303.0}, rows=False)
    assert got["incoming"] >= 303.0 - 1e-9 and got["parts"].get("Life", 0.0) == 0.0
    assert got["share"] == 0.0


def test_other_recovery_still_counts_against_it():
    got = boss_recovery({**BASE, "LifeRegenRecovery": -100.0, "LifeLeechRate": 150.0}, rows=False)
    assert abs(got["parts"]["Life"] - 150.0) < 1e-9 and abs(got["own_degen"] - 100.0) < 1e-9
    assert abs(got["share"] - 150.0 / got["incoming"]) < 1e-9


def test_positive_regen_unchanged():
    a = boss_recovery({**BASE, "LifeRegenRecovery": 50.0, "TotalBuildDegen": 20.0, "PhysicalBuildDegen": 20.0},
                      rows=False)
    assert abs(a["parts"]["Life"] - 50.0) < 1e-9 and abs(a["own_degen"] - 20.0) < 1e-9


def test_mysticism_refill_takes_a_negative_es_regen_off_recharge(monkeypatch):
    """(FIXUP3, the manager 08:52) recovery.mysticism_cycle rounded a negative ES regeneration up to 0. (FIXUP4, AUDIT99
    A67-382) the drain stops Recharge outright (KeywordPopups 253): headline 0; the slowed-Recharge reading is the
    switch's (POE2_SEARCH_REGEN_STOPS_RECHARGE=0)."""
    from builder.search.recovery import mysticism_cycle

    base = {"EnergyShieldRechargeDelay": 4.0, "EnergyShieldRecharge": 100.0}
    plain = mysticism_cycle({**base, "EnergyShieldRegenRecovery": 0.0}, 50.0, 1.0)[0]
    assert abs(plain - 1 / (1 + 4.5)) < 1e-9
    assert mysticism_cycle({**base, "EnergyShieldRegenRecovery": -50.0}, 50.0, 1.0)[0] == 0.0
    monkeypatch.setenv("POE2_SEARCH_REGEN_STOPS_RECHARGE", "0")
    drained = mysticism_cycle({**base, "EnergyShieldRegenRecovery": -50.0}, 50.0, 1.0)[0]
    assert abs(drained - 1 / (1 + 5.0)) < 1e-9 and drained < plain
    assert mysticism_cycle({**base, "EnergyShieldRegenRecovery": -100.0}, 50.0, 1.0)[0] == 0.0  # (never refills)


def test_mind_over_matter_takes_no_share_of_life_loss():
    """KeywordPopups 311 Life Loss: 'not damage'; 207 Mind over Matter takes Damage only; PoB CalcDefence 3925-4002 puts
    only the BuildDegen through it. A negative Life regeneration adds nothing to the Mana drain."""
    from builder.search.recovery import mom_mana_drain

    mom = {**BASE, "sharedMindOverMatter": 40.0, "Mana": 1000.0}
    assert mom_mana_drain({**mom, "LifeRegenRecovery": -300.0})[0] == mom_mana_drain(mom)[0]
