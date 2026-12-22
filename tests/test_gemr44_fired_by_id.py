"""GEMR44 (an OVERCOUNT): the press readers matched PoB's triggered flag by (group, name), so a pressed skill whose own
triggered part shares its name (Molten Forge and its Anvil, the thrown Traps) took none of the player's time."""
from builder.search.assumptions import fired_skills, is_fired, untriggered_presses

FORGE = [{"group": 2, "name": "Molten Forge", "skillId": "MoltenForgeFallPlayer"},
         {"group": 2, "name": "Molten Forge", "skillId": "MoltenForgeAnvilPlayer", "triggered": True}]


def test_a_shared_name_is_told_apart_by_the_skills_id():
    fired = fired_skills(FORGE)
    assert fired == {(2, "MoltenForgeAnvilPlayer")}
    assert not is_fired({"index": 2, "name": "Molten Forge", "skillId": "MoltenForgeFallPlayer"}, fired)
    assert is_fired({"index": 2, "name": "Molten Forge", "skillId": "MoltenForgeAnvilPlayer"}, fired)


def test_a_name_no_pressed_skill_shares_still_matches():
    rows = [{"group": 3, "name": "Hollow Resonance", "skillId": "HollowResonancePlayer", "triggered": True},
            {"group": 4, "name": "Spark", "skillId": "SparkPlayer", "itemTriggered": True},
            {"group": 5, "name": "Spark", "skillId": "SparkPlayer"},
            {"group": 6, "name": "Crater", "skillId": "X", "triggered": True, "disabled": True}]
    fired = fired_skills(rows)
    assert (3, "Hollow Resonance") in fired and is_fired({"index": 4, "name": "Spark"}, fired)
    assert not is_fired({"index": 5, "name": "Spark", "skillId": "SparkPlayer"}, fired)
    assert not is_fired({"index": 6, "name": "Crater", "skillId": "X"}, fired)
    assert not is_fired({"index": 4, "name": "Spark"}, fired_skills(rows, items=False))


def test_a_rated_trap_is_swapped_for_its_throw():
    ids = {1: "FireTrapPlayer", 2: "FireTrapThrowPlayer"}
    fired = fired_skills([{"group": 2, "name": "Fire Trap", "skillId": ids[1], "triggered": True},
                          {"group": 2, "name": "Fire Trap", "skillId": ids[2]}])

    def call(method, indices, actives):
        return {"rates": [{"index": i, "name": "Fire Trap", "skillId": ids[a]} for i, a in zip(indices, actives)]}

    rates = call("useRates", [2], [1])["rates"]
    rates, actives, swapped, dropped = untriggered_presses(call, rates, [1], [2], {2: {"skills": [{}, {}]}}, 1, fired)
    assert swapped == {2: 2} and not dropped and rates[0]["skillId"] == "FireTrapThrowPlayer"
