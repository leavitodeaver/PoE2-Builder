"""SEARCH48 (SEARCHD5's b15 hand-back, the manager 29 Nov ~18:30): Pyromantic Pact's "Gain Infernal Flame instead of
spending Mana for Skill costs" (MECHC51's build.cost_pools_replaced) means the Mana pool pays no Skill cost: no hard
"Skill costs: not enough Mana" and no Mana sustain share for it."""
import pytest

from builder.search import recovery
from builder.search.objective import COST_REPLACED, DefenceStyle, Objective, cost_replaced, sustain
from builder.search.state import Build

# (the main skill costs 300 Mana a use against 100 unreserved Mana; regeneration pays 5% of its per-second cost)
SHORT = {"ManaCost": 300.0, "ManaUnreserved": 100.0, "ManaCostWarningList": 1, "ManaPerSecondCost": 100.0,
         "ManaRegenRecovery": 5.0}


def _added(replaced: dict) -> dict:
    build = Build.__new__(Build)
    build.recovery_sources = {f: 0.0 for f in recovery.ALL_FIELDS}
    build.extra_stats, build.boss_stats, build.cost_pools_replaced = {}, {}, replaced
    return build.added_stats()


def _cost_deficits(stats: dict) -> list[str]:
    objective = Objective.__new__(Objective)  # (only what _deficits reads)
    objective.penalties, objective.points_slack, objective.groups_enforced, objective.style = [], 0, False, DefenceStyle.ANY
    return [name for name, _, _ in objective._deficits(stats) if name.startswith("Skill costs")]


def test_the_build_publishes_a_pool_that_pays_no_skill_cost():
    pact = _added({"Mana": "Pyromantic Pact: skill costs fill Infernal Flame instead of spending Mana"})
    assert pact[COST_REPLACED + "Mana"] == 1 and cost_replaced(pact, "Mana") and not cost_replaced(pact, "Life")
    assert COST_REPLACED + "Mana" not in _added({}) and not cost_replaced(_added({}), "Mana")


def test_pact_lifts_the_mana_cost_shortfall_and_its_sustain_share():
    assert _cost_deficits(SHORT) == ["Skill costs: not enough Mana"]  # (as before, without the line)
    assert sustain(SHORT) == (pytest.approx(0.05), "Mana")
    pact = {**SHORT, **_added({"Mana": "Pyromantic Pact"})}
    assert _cost_deficits(pact) == []
    assert sustain(pact) == (1.0, None)


def test_other_pools_still_count_under_pact():
    life = {**SHORT, "LifeCost": 500.0, "LifeUnreserved": 100.0, "LifeCostWarningList": 1, "LifePerSecondCost": 50.0,
            "LifeRegenRecovery": 10.0, **_added({"Mana": "Pyromantic Pact"})}
    assert _cost_deficits(life) == ["Skill costs: not enough Life"]
    assert sustain(life) == (pytest.approx(0.2), "Life")
