"""SEARCH69 (MECHBB4's named what-if gap via the manager 9 Dec 05:37): supports triggering a spell our models add outside
PoB (state.MODEL_ADDED_SUPPORTS) get the hooked real trials (Build._hooked_picks) on a group they fit. Pure."""
from types import SimpleNamespace

from builder.search.state import Build

GEMS = {
    "Comet": {"skillTypes": ["Spell", "Damage", "Area"]},
    "Boneshatter": {"skillTypes": ["Attack", "Melee"]},
    "Elemental Discharge": {"support": True, "grantedEffectId": "SupportElementalDischargePlayer"},
    "Static Shocks": {"support": True, "grantedEffectId": "SupportStaticShocksPlayer"},
    "Elemental Focus": {"support": True, "grantedEffectId": "SupportElementalFocusPlayer"},
}


def group(index, active):
    return {"index": index, "gems": [{"name": active, "enabled": True, "support": False}]}


def test_added_damage_supports_are_picked_where_they_fit():
    build = SimpleNamespace(ctx=SimpleNamespace(gems=GEMS))
    groups = {1: group(1, "Comet"), 2: group(2, "Boneshatter")}
    cases = [{"group": 1, "slot": 2, "gem": "Elemental Discharge"},  # 0 (Comet: Spell and Damage)
             {"group": 2, "slot": 2, "gem": "Elemental Discharge"},  # 1 (Boneshatter: not a Spell)
             {"group": 2, "slot": 2, "gem": "Static Shocks"},  # 2 (any active)
             {"group": 1, "slot": 2, "gem": "Elemental Focus"}]  # 3 (PoB sees it: no trial)
    support = {0: "Elemental Discharge", 1: "Elemental Discharge", 2: "Static Shocks", 3: "Elemental Focus"}
    scored = [(1.0, {}), (1.0, {}), (1.0, {}), (9.0, {})]
    assert sorted(Build._hooked_picks(build, cases, groups, support, scored)) == [0, 2]
