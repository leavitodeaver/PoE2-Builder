"""MECHB81 (MECHB80's wider finding): a pressed group whose rated skill is a TRIGGERED ATTACK (useRates flags only Spells)
is rated by its next untriggered skill, by activeSkills' own triggered flag (assumptions.untriggered_presses' `fired`)."""


def test_a_triggered_attack_is_never_the_skill_a_press_is_charged_for():
    from builder.search.assumptions import untriggered_presses

    # group 2: Molten Shower (an item-granted triggered Attack: useRates leaves it unflagged) beside Boneshatter;
    # group 3: Hollow Resonance alone (a triggered Attack, nothing pressed in it)
    names = {(1, 1): "Spark", (2, 1): "Molten Shower", (2, 2): "Boneshatter", (3, 1): "Hollow Resonance"}
    calls = []

    def call(method, indices, actives):
        calls.append(list(actives))
        return {"rates": [{"index": i, "name": names.get((i, a), "?")} for i, a in zip(indices, actives)]}

    by_index = {1: {"skills": [{}]}, 2: {"skills": [{}, {}], "mainActiveSkill": 1}, 3: {"skills": [{}], "mainActiveSkill": 1}}
    indices, actives = [1, 2, 3], [1, 1, 1]
    rates = call("useRates", indices, actives)["rates"]
    fired = {(2, "Molten Shower"), (3, "Hollow Resonance")}
    rates, actives, swapped, dropped = untriggered_presses(call, rates, actives, indices, by_index, 1, fired)
    assert swapped == {2: 2} and dropped == {3}
    assert [r["name"] for r in rates] == ["Spark", "Boneshatter"] and actives == [1, 2, 1]
    # without the set (useRates' own flag only, as before): every row taken as pressed, no call
    calls.clear()
    plain = call("useRates", indices, [1, 1, 1])["rates"]
    calls.clear()
    assert untriggered_presses(call, plain, [1, 1, 1], indices, by_index, 1) == (plain, [1, 1, 1], {}, set()) and not calls

