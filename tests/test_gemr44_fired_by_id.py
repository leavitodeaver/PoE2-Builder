"""GEMR44 (an OVERCOUNT): the press readers matched PoB's triggered flag by (group, name), so a pressed skill whose own
triggered part shares its name (Molten Forge and its Anvil, the thrown Traps) took none of the player's time."""
from builder.search.assumptions import disabled_presses, fired_skills, is_fired, untriggered_presses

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
    assert is_fired({"index": 6, "name": "Crater", "skillId": "X"}, fired)  # (MECHR62, A67-541: disabled, and no press)
    assert not is_fired({"index": 6, "name": "Crater", "skillId": "Y"}, fired)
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


def walk(skills: list[dict]):
    """untriggered_presses on group 2's `skills` (its first selected) beside main group 1."""
    for s in skills:
        s.setdefault("group", 2)
    calls = []

    def call(method, indices, actives):
        calls.append(actives[0])
        return {"rates": [{"index": 2, "name": skills[a - 1]["name"], "skillId": skills[a - 1]["skillId"]} for a in actives]}

    rates = call("useRates", [2], [1])["rates"]
    got = untriggered_presses(call, rates, [1], [2], {2: {"skills": [{}] * len(skills)}}, 1, fired_skills(skills), disabled_presses(skills))
    assert len(calls) <= len(skills) + 1
    return [r["skillId"] for r in got[0]], got[2], got[3]


def test_a_disabled_skill_is_passed_over_for_the_one_the_player_presses():
    """(MECHR62) AUDIT108 A67-541, an OVERCOUNT: Null Trap's throws were free (its group as PoB lists it, POE2T32176)."""
    trap = {"name": "Null Trap", "skillId": "NullTrapPlayer", "triggered": True}
    grasp = {"name": "Grasp of Darkness", "skillId": "EngulfedInDarknessPlayer", "triggered": True, "disabled": True}
    throw = {"name": "Null Trap", "skillId": "NullTrapThrowPlayer"}
    assert walk([dict(trap), dict(grasp), dict(throw)]) == (["NullTrapThrowPlayer"], {2: 3}, set())
    # not triggered but disabled: passed over too, whether before or after the throw
    aside = {"name": "Aside", "skillId": "AsidePlayer", "disabled": True}
    assert walk([dict(trap), dict(aside), dict(throw)]) == (["NullTrapThrowPlayer"], {2: 3}, set())
    assert walk([dict(trap), dict(throw), dict(aside)]) == (["NullTrapThrowPlayer"], {2: 2}, set())
    # the group's one untriggered skill disabled: rated by it, as before (never made free by dropping the group)
    assert walk([dict(trap), dict(aside), dict(grasp)]) == (["AsidePlayer"], {2: 2}, set())
    # nothing untriggered at all: dropped, as before
    assert walk([dict(trap), dict(grasp)]) == ([], {}, {2})


def test_a_disabled_copy_of_a_pressed_skill_doesnt_hide_it():
    both = [{"group": 2, "name": "Spark", "skillId": "SparkPlayer"}, {"group": 2, "name": "Spark", "skillId": "SparkPlayer", "triggered": True, "disabled": True}]
    assert not fired_skills(both) and not disabled_presses(both)


def test_a_throw_pays_its_mana_at_the_presses_it_is_charged(monkeypatch):
    """(MECHR62, an OVERCOUNT) The trap's own row costs 0, its throw's 53 Mana (POE2T36921): charged once the press model rates the throw."""
    from types import SimpleNamespace

    import pytest

    from builder.search import assumptions

    rows = {1: {"index": 2, "name": "Null Trap", "skillId": "NullTrapPlayer", "manaCost": 0, "speed": 0.2, "cooldown": 5},
            3: {"index": 2, "name": "Null Trap", "skillId": "NullTrapThrowPlayer", "manaCost": 53, "speed": 0.2, "cooldown": 5}}
    group = {"index": 2, "enabled": True, "mainActiveSkill": 1, "gems": [{"name": "Null Trap", "enabled": True}], "skills": [{}] * 3}

    def call(method, indices=(), actives=None, **_):
        return {"groups": [group]} if method == "groups" else {"rates": [rows[(actives or [1])[0]]] if indices else []}

    monkeypatch.setattr(assumptions.conditions_mod, "skill_use_rate", lambda r, c: (0.2, "its 5.00 s cooldown", ""))
    build = SimpleNamespace(call=call, groups=lambda: [group], main_group=lambda: {"index": 1, "gems": []})
    assert assumptions.side_mana_spend(build)[0] == 0.0  # (not pressed: the trap's own row, as before)
    build.press_actives = {1: 1, 2: 3}
    spend, how = assumptions.side_mana_spend(build)
    assert spend == pytest.approx(53 * 0.2) and "Null Trap" in how
    assert assumptions.side_mana_spend(build, skip=("Null Trap",))[0] == 0.0
