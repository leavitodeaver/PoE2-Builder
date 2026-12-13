"""R10 MODEL14 (the manager's 11 Dec 11:12 ruling): ONE figure for the Mana Mind over Matter takes from the boss's hits,
recovery.mom_mana_drain (the hits PAST Energy Shield), read by the survival side (objective.boss_recovery's Mana part)
as well as the Mana cost cap. Pure."""
from __future__ import annotations

import pytest

from builder.search import objective, recovery


def _stats(mom: float, es: float = 0.0, **extra) -> dict:
    stats = {"ManaRegenRecovery": 5000.0, "sharedMindOverMatter": mom, "enemySkillTime": 1.0,
             "PhysicalTakenHit": 400.0, "Life": 1000.0, "Mana": 2000.0, "EnergyShield": es,
             "EnergyShieldRegenRecovery": 0.0}
    stats.update(extra)
    return stats


def test_without_energy_shield_the_mana_part_is_unchanged():
    stats = _stats(100)
    taken = sum(objective.boss_taken(stats)[0].values())
    assert objective.boss_recovery(stats, rows=False)["parts"]["Mana"] == pytest.approx(taken)


def test_energy_shield_that_holds_leaves_mana_nothing_to_recover():
    # Energy Shield takes every hit and its regeneration refills all of it: nothing passes it, MoM takes no Mana
    stats = _stats(100, es=5000.0, EnergyShieldRegenRecovery=10000.0)
    assert recovery.mom_mana_drain(stats)[0] == pytest.approx(0.0)
    assert objective.boss_recovery(stats, rows=False)["parts"]["Mana"] == pytest.approx(0.0)


def test_the_mana_part_is_the_shared_drain_plus_moms_share_of_the_degen():
    stats = _stats(40, es=5000.0, EnergyShieldRegenRecovery=100.0, PhysicalEnergyShieldBypass=25.0,
                   TotalBuildDegen=50.0)
    # (R10 MODEL16, A67-163) the shared drain now holds the degen too (one figure for the cap and survival): the part IS
    # the drain, the hits' drain + MoM x the degen (no Energy Shield bypass on it, its regeneration spent on the hits)
    drain = recovery.mom_mana_drain(stats)[0]
    hits_only = 0.4 * sum(recovery.past_energy_shield(stats))
    assert drain == pytest.approx(hits_only + 0.4 * 50.0)
    part = objective.boss_recovery(stats, rows=False)["parts"]["Mana"]
    assert part == pytest.approx(drain)
    taken = sum(objective.boss_taken(stats)[0].values())
    assert part < 0.4 * (taken + 50.0)  # (the old reading: MoM x all landed hits)


def test_no_mind_over_matter_no_mana_part():
    assert objective.boss_recovery(_stats(0), rows=False)["parts"]["Mana"] == 0.0
