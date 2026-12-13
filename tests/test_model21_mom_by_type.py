"""R10 MODEL21 (AUDIT89 A67-186, an UNDERCOUNT of the drain): PoB's per-type Mind over Matter ({Type}MindOverMatter,
CalcDefence 2992: "N% of <Type> Damage is taken from Mana before Life") reaches the drain, life_flows and the flasks'
weighted share, each type at min(shared + its own, 100)%. Pure."""
from __future__ import annotations

import pytest

from builder.search import objective, recovery


def _stats(shared: float = 0.0, **extra) -> dict:
    stats = {"ManaPerSecondCost": 1000.0, "ManaRegenRecovery": 1500.0, "sharedMindOverMatter": shared,
             "enemySkillTime": 1.0, "PhysicalTakenHit": 400.0, "LightningTakenHit": 600.0, "Life": 1000.0,
             "Mana": 2000.0}
    stats.update(extra)
    return stats


def _by_type(stats):
    return objective.boss_taken(stats)[0]


def test_a_per_type_line_alone_drains_its_type():
    stats = _stats(LightningMindOverMatter=30.0)
    taken = _by_type(stats)
    drain, how = recovery.mom_mana_drain(stats)
    assert drain == pytest.approx(0.3 * taken["Lightning"]) and drain > 0  # (was 0: the shared figure alone)
    assert "Lightning 30%" in how
    back, hit_life, *_ = recovery.life_flows(stats)
    assert hit_life + drain == pytest.approx(sum(taken.values()))


def test_shared_and_typed_add_and_cap_at_100():
    stats = _stats(40.0, PhysicalMindOverMatter=60.0, LightningMindOverMatter=10.0)
    taken = _by_type(stats)
    shares = recovery.mom_shares(stats)
    assert shares["Physical"] == pytest.approx(1.0) and shares["Lightning"] == pytest.approx(0.5)
    assert shares[None] == pytest.approx(0.4)
    drain = recovery.mom_mana_drain(stats)[0]
    assert drain == pytest.approx(taken["Physical"] + 0.5 * taken["Lightning"])
    assert recovery.mom_shares(_stats(90.0, PhysicalMindOverMatter=60.0))["Physical"] == pytest.approx(1.0)


def test_shared_only_is_unchanged():
    stats = _stats(40.0)
    to_life, spill = recovery.past_energy_shield(stats)
    assert recovery.mom_mana_drain(stats)[0] == pytest.approx(0.4 * (to_life + spill))
    assert recovery.mom_mana_drain(_stats(0.0)) == (0.0, "")


def test_by_type_flows_sum_to_past_energy_shield_with_es():
    stats = _stats(0.0, EnergyShield=500.0, LightningEnergyShieldBypass=50.0, EnergyShieldRegenRecovery=10.0)
    flows = recovery.past_energy_shield_by_type(stats)
    assert sum(flows.values()) == pytest.approx(sum(recovery.past_energy_shield(stats)))
