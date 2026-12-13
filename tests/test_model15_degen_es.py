"""MODEL15 (the manager's ruling 4, 11 Dec 13:21): boss_recovery's non-hit loss (own degen, the boss's Ignites) goes
through Energy Shield first, as PoB does (CalcDefence 3938-3950), via recovery.past_energy_shield's `nonhit`. Pure."""
from __future__ import annotations

import pytest

from builder.search import objective, recovery


def _stats(**extra) -> dict:
    stats = {"ManaRegenRecovery": 5000.0, "sharedMindOverMatter": 100.0, "enemySkillTime": 1.0, "PhysicalTakenHit": 0.0,
             "Life": 1000.0, "Mana": 2000.0, "EnergyShield": 5000.0, "EnergyShieldRegenRecovery": 0.0}
    stats.update(extra)
    return stats


def test_a_degen_energy_shield_refills_puts_nothing_on_mana():
    held = _stats(PhysicalBuildDegen=50.0, TotalBuildDegen=50.0, EnergyShieldRegenRecovery=100.0)
    assert objective.nonhit_split(held, 50.0) == pytest.approx((50.0, 0.0))
    assert objective.boss_recovery(held, rows=False)["parts"]["Mana"] == pytest.approx(0.0)  # (was MoM x 50)


def test_a_degen_past_energy_shields_recovery_spills_to_mana():
    spill = _stats(PhysicalBuildDegen=50.0, TotalBuildDegen=50.0, EnergyShieldRegenRecovery=20.0)
    assert objective.boss_recovery(spill, rows=False)["parts"]["Mana"] == pytest.approx(30.0)


def test_the_boss_ignites_follow_the_fire_bypass_and_no_energy_shield_is_all_life():
    burn = _stats(BossIgnitePerSecond=40.0, FireEnergyShieldBypass=25.0)
    assert objective.nonhit_split(burn, 0.0) == pytest.approx((30.0, 10.0))
    assert objective.nonhit_split({**burn, "EnergyShield": 0.0}, 5.0) == pytest.approx((0.0, 45.0))
    # (the hits alone: the default is unchanged)
    assert recovery.past_energy_shield(burn) == recovery.past_energy_shield(burn, (0.0, 0.0))
