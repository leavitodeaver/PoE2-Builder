"""MISSING8: the rows its lane took from MISSING_LIST.md (U100, U101 and on). Pure: the models' own arithmetic, no PoB."""
from __future__ import annotations

import pytest

from builder.search import objective, recovery


# --- U100: Energy Shield recovery, never more than what leaves the pool ------------------------------------------------
def shielded(shield=40.0, hit=1500.0, every=2.0, **more):
    return {"Life": 5000.0, "EnergyShield": shield, "Mana": 500.0, "LifeRegenRecovery": 200.0, "_boss": "pinnacle",
            "enemySkillTime": every, **{f"{t}TakenHit": hit for t in objective.RECOVERY_DAMAGE_TYPES}, **more}


@pytest.mark.parametrize("field", ["EnergyShieldRegenRecovery", "EnergyShieldLeechRate", "EnergyShieldOnEventRecovery"])
def test_a_small_energy_shield_takes_in_what_the_hits_took_off_it(field):
    read = objective.boss_recovery(shielded(**{field: 2500.0}))
    assert read["parts"]["EnergyShield"] == pytest.approx(read["hits"] * 40.0)  # (was 2,500 a second)
    large = objective.boss_recovery(shielded(shield=6000.0, **{field: 500.0}))
    assert large["parts"]["EnergyShield"] == pytest.approx(500.0)  # (a pool larger than the hits: as before)


def test_recharge_shares_the_same_room():
    stats = shielded(EnergyShieldRegenRecovery=5.0, EnergyShieldRecharge=1e6, EnergyShieldRechargeDelay=0.01)
    parts = objective.boss_recovery(stats)["parts"]
    hits = objective.boss_recovery(stats)["hits"]
    assert parts["EnergyShield"] + parts["Energy Shield recharge"] == pytest.approx(hits * 40.0)


def test_a_full_energy_shield_lets_the_rest_of_the_hit_through():
    spill = recovery.past_energy_shield(shielded(EnergyShieldRegenRecovery=2500.0))[1]
    taken, hits, _ = objective.boss_taken(shielded())
    assert spill == pytest.approx(sum(taken.values()) - hits * 40.0)  # (was 0: all of each hit read as refilled)


def test_a_small_pool_is_full_again_sooner():
    share = recovery.full_es_share(shielded(EnergyShieldRegenRecovery=200.0))[0]
    hits = objective.boss_recovery(shielded())["hits"]
    assert share == pytest.approx(1 - hits * 40.0 / 200.0)  # (was 0: a hit's whole 1,500 waited to be refilled)


def test_without_the_pool_in_the_stats_nothing_is_cut():
    stats = {k: v for k, v in shielded(EnergyShieldRegenRecovery=300.0).items() if k != "EnergyShield"}
    assert objective.boss_recovery(stats)["parts"]["EnergyShield"] == pytest.approx(300.0)


def test_a_steady_energy_shield_loss_is_still_refilled():
    lost = {"EnergyShieldRegenRecovery": -50.0, "EnergyShieldLeechRate": 100.0}
    assert objective.self_drain(shielded(shield=1000.0, **lost))[0] == 0.0
    assert objective.self_drain(shielded(shield=1000.0, EnergyShieldRegenRecovery=-50.0, LifeRegenRecovery=0.0))[0] == 1.0


# --- U101: Life sacrificed without a Life cost ------------------------------------------------------------------------
def test_life_sacrificed_past_what_comes_back_is_the_builds_own_loss():
    assert objective.self_drain(shielded())[0] == 0.0
    assert objective.self_drain(shielded(LifeSacrificed=-150.0))[0] == 0.0  # (200 a second comes back)
    drain, reading = objective.self_drain(shielded(LifeSacrificed=-2500.0))
    assert drain == pytest.approx(2300.0 / 2500.0) and reading["on_life"] == pytest.approx(2500.0)
