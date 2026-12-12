"""SEARCHB29 (the manager 12 Dec 06:08, job 1): a NAMED main the Mana cost cap holds at x0 gets a slope toward being
paid (objective.COST_CAP_GAP's note): the cap publishes its gap, the objective prices it as a soft floor. Pure."""
import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, objective
from builder.search.assumptions import Assumptions
from builder.search.inner import Search


def test_the_gap_is_the_binding_pools_unpaid_share():
    pools = {"Mana": (-40.0, "", 60.0), "Life": (5.0, "", 10.0), "EnergyShield": (3.0, "", 0.0)}
    assert assumptions.payable_gap(pools) == pytest.approx(100.0 / 60.0)
    assert assumptions.payable_gap({"Mana": (80.0, "", 60.0)}) == 0.0  # (paid: no gap)
    assert assumptions.payable_gap({}) == 0.0


def _objective():
    return SimpleNamespace(penalties=[], points_slack=0, groups_enforced=False, style=objective.DefenceStyle.ANY,
                           involvement=None, floor_deltas=None, multipliers={})


def test_the_objective_prices_the_gap_as_a_soft_floor_with_a_slope():
    obj = _objective()
    near = objective.Objective._deficits(obj, {objective.COST_CAP_GAP: 1.2})
    far = objective.Objective._deficits(obj, {objective.COST_CAP_GAP: 40.0})
    row = next(d for d in near if d[0] == objective.PAYABLE_LABEL)
    assert row[2] is None and row[1] == pytest.approx(math.log1p(1.2))  # (soft: never a shortfall)
    assert objective.Objective._weight(obj, near) < objective.Objective._weight(obj, far)  # (the slope)
    assert objective.deficit_shortfall(near) == objective.deficit_shortfall(
        objective.Objective._deficits(obj, {}))
    assert not any(d[0] == objective.PAYABLE_LABEL for d in objective.Objective._deficits(obj, {}))


def _cap(stats, named):
    build = SimpleNamespace(stats=stats, call=lambda method, **kw: {"lines": []},
                            ctx=SimpleNamespace(request=SimpleNamespace(main_skill=named, boss=None)))
    main = models.Skill("Comet", group=1, spell=True, triggered=False)
    Assumptions.mana_cap(SimpleNamespace(build=build), main, {})
    return build


# Mind over Matter's drain past the Mana regeneration: the cap holds the main at x0
HELD = {"ManaPerSecondCost": 100.0, "ManaRegenRecovery": 50.0, "sharedMindOverMatter": 100.0,
        "enemySkillTime": 1.0, "PhysicalTakenHit": 2500.0, "Life": 1000.0, "Mana": 0.0}


def test_a_named_main_held_at_x0_publishes_its_gap():
    build = _cap(HELD, "Comet")
    assert build.cost_cap_paid == pytest.approx(0.0, abs=1e-9)
    assert build.cost_cap_gap > 1.0


def test_no_gap_for_an_unnamed_main_or_a_paid_one():
    assert _cap(HELD, None).cost_cap_gap == 0.0
    assert _cap(HELD, "Arc").cost_cap_gap == 0.0
    paid = {**HELD, "sharedMindOverMatter": 0.0, "ManaRegenRecovery": 500.0}
    assert _cap(paid, "Comet").cost_cap_gap == 0.0


def test_the_switch_turns_it_off(monkeypatch):
    monkeypatch.setattr(assumptions, "PAYABLE_STEER", False)
    assert _cap(HELD, "Comet").cost_cap_gap == 0.0


def test_the_gap_is_carried_with_the_state_and_published():
    assert "cost_cap_gap" in Search.BUILD_FIELDS
    from builder.search import state

    assert state.COST_CAP_GAP == objective.COST_CAP_GAP
