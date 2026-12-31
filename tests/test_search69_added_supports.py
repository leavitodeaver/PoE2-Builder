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


def test_a_minions_rage_support_gets_one_real_trial_a_group():
    """(MON1, U327) A minion's Rage is our model's alone: the best tier the build may use is tried for real on a minion's gem,
    in its best slot; your own melee skill's Rage goes another way (conditions)."""
    rage = {name: {"support": True, "grantedEffectId": effect} for name, effect in
            (("Rage I", "SupportRagePlayer"), ("Rage II", "SupportRagePlayerTwo"), ("Rage III", "SupportRagePlayerThree"))}
    gems = {**GEMS, **rage, "Summon Spectre": {"skillTypes": ["CreatesMinion", "Minion", "Persistent"]}}
    build = SimpleNamespace(ctx=SimpleNamespace(gems=gems))
    groups = {1: group(1, "Boneshatter"), 2: group(2, "Summon Spectre")}

    def picked(*moves):
        cases = [{"group": g, "slot": slot, "gem": name} for g, slot, name, _ in moves]
        return sorted(Build._hooked_picks(build, cases, groups, {i: m[2] for i, m in enumerate(moves)}, [(m[3], {}) for m in moves]))

    assert picked((2, 2, "Rage III", 1.0), (2, 3, "Rage III", 1.2), (2, 2, "Rage I", 1.5), (2, 2, "Rage II", 1.5),
                  (1, 2, "Rage III", 9.0)) == [1]
    assert picked((2, 2, "Rage I", 1.5), (2, 2, "Rage II", 1.0)) == [1]  # (the build can't use Rage III)
    assert picked((2, 2, "Rage III", 1.0), (2, 2, "Static Shocks", 1.0)) == [0, 1]  # (another model's support keeps its own trial)
