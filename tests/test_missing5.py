"""MISSING5: AUDIT112's findings on the missing lanes, A67-596 to A67-602. Pure: the models' own arithmetic, no PoB."""

from __future__ import annotations

import pytest

from builder.search import missing2, objective, recovery


# --- A67-596: Self Sacrifice's Energy Shield, never more than the build can hold ---------------------------------------
def stats_with(uses=1 / 8, shield=40.0, hit=1500.0, every=2.0, life=5000.0, regen=200.0, **more):
    lost, gained = missing2.sacrifice_flows(uses, life, 20.0, 395.0)
    return {"Life": life, "EnergyShield": shield, "Mana": 500.0, "LifeRegenRecovery": regen, "LifeSacrificed": -lost,
            objective.ES_OFFERED: gained, "_boss": "pinnacle", "enemySkillTime": every,
            **{f"{t}TakenHit": hit for t in objective.RECOVERY_DAMAGE_TYPES}, **more}


def test_a_small_energy_shield_takes_in_only_what_the_hits_take_off_it():
    small = objective.boss_recovery(stats_with())
    assert small["parts"]["EnergyShield"] == pytest.approx(small["hits"] * 40.0)  # (was 493.75: the whole amount)
    large = objective.boss_recovery(stats_with(shield=6000.0))
    assert large["parts"]["EnergyShield"] == pytest.approx(493.75)
    # at one use every 4 s the hits (750 a second) take off less than the 988 handed out
    assert objective.boss_recovery(stats_with(uses=1 / 4, shield=6000.0))["parts"]["EnergyShield"] == pytest.approx(
        large["hits"] * 1500.0)


@pytest.mark.parametrize("more", [{"shield": 0.0}, {"hit": 0.0}])
def test_without_energy_shield_or_without_hits_it_gives_nothing(more):
    stats = stats_with(**more)
    assert "EnergyShield" not in {k for k, v in objective.boss_recovery(stats)["parts"].items() if v}
    assert objective.es_offered_counted(stats) == 0.0


def test_the_builds_other_energy_shield_recovery_fills_the_pool_first():
    alone = objective.es_offered_counted(stats_with(shield=600.0))
    beside = stats_with(shield=600.0, EnergyShieldRegenRecovery=100.0)
    assert objective.es_offered_counted(beside) == pytest.approx(alone - 100.0)
    assert objective.boss_recovery(beside)["parts"]["EnergyShield"] == pytest.approx(alone)  # (both together: the same room)


def test_what_bypasses_energy_shield_leaves_it_no_room():
    through = {f"{t}EnergyShieldBypass": 100.0 for t in objective.RECOVERY_DAMAGE_TYPES}
    assert objective.es_offered_counted(stats_with(shield=6000.0, **through)) == 0.0


def test_life_sacrificed_past_the_life_recovered_is_a_loss():
    even = objective.boss_recovery(stats_with(uses=0.0, regen=0.0))["incoming"]
    paid = objective.boss_recovery(stats_with(uses=1 / 8))  # (-125 against 200 regenerated: the pool still gains 75)
    assert paid["parts"]["Life"] == pytest.approx(75.0) and paid["incoming"] == pytest.approx(even)
    short = objective.boss_recovery(stats_with(uses=1 / 4))  # (-250 against 200: 50 a second were charged nowhere)
    assert short["parts"]["Life"] == 0.0 and short["incoming"] == pytest.approx(even + 50.0)
    costs = objective.boss_recovery(stats_with(uses=0.0, regen=0.0, LifePerSecondCost=300.0, Speed=2.0))
    assert costs["incoming"] == pytest.approx(even)  # (a skill's own cost is the sustain share's, as before)


def test_the_damage_past_energy_shield_reads_the_counted_part_only():
    small, large = stats_with(), stats_with(shield=6000.0)
    bare = {k: v for k, v in small.items() if k != objective.ES_OFFERED}
    spill = recovery.past_energy_shield(small)[1]
    assert spill == pytest.approx(recovery.past_energy_shield(bare)[1] - objective.es_offered_counted(small))
    assert recovery.past_energy_shield(large)[1] == pytest.approx(
        recovery.past_energy_shield({**large, objective.ES_OFFERED: 0.0})[1] - 493.75)
