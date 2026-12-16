"""(FIXUP3; PARSE6's Hand of Weeping Black question) a build whose OWN damage outruns its recovery from every source is
short of a floor (objective.self_drain), whatever the boss does. Pure: no PoB."""

from __future__ import annotations

from builder.search import objective
from builder.search.objective import SELF_DRAIN_LABEL, self_drain

BASE = {"Life": 1024.0, "EnergyShield": 0.0, "enemySkillTime": 0.7, "LifeUnreserved": 1024.0}


def test_no_own_loss_no_shortfall():
    assert self_drain({**BASE, "LifeRegenRecovery": 10.0}) == (0.0, {})


def test_weeping_black_degen_beyond_recovery_is_short():
    stats = {**BASE, "TotalBuildDegen": 303.0, "PhysicalBuildDegen": 303.0, "LifeRegenRecovery": 20.0}
    short, reading = self_drain(stats)
    assert abs(short - (303.0 - 20.0) / 303.0) < 1e-6
    assert reading["life_back"] == 20.0 and reading["net"] < 0


def test_every_recovery_source_counts():
    stats = {**BASE, "TotalBuildDegen": 100.0, "PhysicalBuildDegen": 100.0, "LifeRegenRecovery": 40.0,
             "LifeLeechRate": 40.0, "LifeOnHitRate": 30.0}
    assert self_drain(stats)[0] == 0.0  # (110 back a second against 100 lost)


def test_life_costs_take_from_the_recovery():
    stats = {**BASE, "TotalBuildDegen": 50.0, "PhysicalBuildDegen": 50.0, "LifeRegenRecovery": 60.0,
             "LifePerSecondCost": 30.0}
    assert abs(self_drain(stats)[0] - 20.0 / 50.0) < 1e-6


def test_the_boss_hits_are_not_weighed():
    stats = {**BASE, "TotalBuildDegen": 10.0, "PhysicalBuildDegen": 10.0, "LifeRegenRecovery": 20.0,
             "PhysicalTakenHit": 5000.0}
    assert self_drain(stats)[0] == 0.0


def test_switch_off(monkeypatch):
    monkeypatch.setattr(objective, "SELF_DRAIN", False)
    assert self_drain({**BASE, "TotalBuildDegen": 303.0, "PhysicalBuildDegen": 303.0}) == (0.0, {})


def test_the_deficit_is_a_priced_floor():
    obj = objective.Objective.__new__(objective.Objective)
    obj.penalties, obj.points_slack, obj.groups_enforced, obj.slots_hard, obj.involvement = [], 0.0, True, True, None
    obj.style = objective.DefenceStyle.ANY
    stats = {**BASE, "TotalBuildDegen": 303.0, "PhysicalBuildDegen": 303.0, "LifeRegenRecovery": 20.0}
    found = [d for d in obj._deficits(stats) if d[0] == SELF_DRAIN_LABEL]
    assert found and found[0][2] is False and found[0][1] > 0.9


def test_negative_regeneration_is_own_loss():
    """(real PoB POE2T30319) 'Lose 303 Life per second' reaches PoB as LifeRegenRecovery -303, no TotalBuildDegen."""
    short, reading = self_drain({**BASE, "LifeRegenRecovery": -303.0, "LifeLeechRate": 3.0})
    assert abs(short - 300.0 / 303.0) < 1e-6 and reading["own"] == 303.0
    assert self_drain({**BASE, "LifeRegenRecovery": -30.0, "LifeLeechRate": 40.0})[0] == 0.0
