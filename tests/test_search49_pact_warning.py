"""SEARCH49 (b15's POE2T0574: Pyromantic Pact; delivered infeasible on PoB's own "You do not have enough Mana to use"):
inner.replaced_cost_warnings moves PoB's cost warning for a pool the build pays no Skill cost from out of the warnings the
'PoB warnings' check reads. Pure."""
from builder.search.inner import replaced_cost_warnings

PACT = {"Mana": "Pyromantic Pact: skill costs fill Infernal Flame instead of spending Mana"}
MANA = "You do not have enough Mana to use: The Stars Answer, Comet, Comet, Comet"
GROUPS = "You have too many gem groups"


def test_a_replaced_pools_cost_warning_leaves_the_checked_warnings():
    out = replaced_cost_warnings({"warnings": [MANA, GROUPS], "stats": {}}, PACT)
    assert out["warnings"] == [GROUPS]
    assert out["replaced_warnings"] == [f"{MANA} ({PACT['Mana']})"]


def test_without_a_replaced_pool_nothing_moves():
    facts = {"warnings": [MANA], "stats": {}}
    assert replaced_cost_warnings(facts, None) is facts
    assert replaced_cost_warnings(facts, {"Life": "x"})["warnings"] == [MANA]
