"""SEARCH68 (TRAIN_BINDINGS 8 Dec 23:06, from NEWS1 bcaf5537): skeletons.usable_with checked weapon types for Attacks
only, so a required non-Attack with a weapon restriction (1.0's Contingency Plan, a Buff, Dagger only; 0.5's Charged
Staff, Staff only) never made weapon set 2 hold its weapon. PoB disables any skill whose MAIN hand isn't among its weapon
types (CalcActiveSkill.lua ~527-546), so a non-Attack now needs one in the main hand; Attacks keep their either-hand
reading. Pure (the game-data dump, no PoB)."""
import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons, swap_skills, usable_with

CONTINGENCY = {"name": "Contingency Plan", "skillTypes": ["Buff", "Spell", "Cooldown"], "weaponTypes": ["Dagger"]}
DAGGER_ATTACK = {"name": "a dagger attack", "skillTypes": ["Attack"], "weaponTypes": ["Dagger"]}


@pytest.fixture(scope="module", autouse=True)
def data() -> GameData:
    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")


def test_a_non_attack_needs_its_weapon_type_in_the_main_hand():
    assert usable_with(CONTINGENCY, "Dagger")
    assert not usable_with(CONTINGENCY, "Trap") and not usable_with(CONTINGENCY, None)
    assert not usable_with(CONTINGENCY, "One Hand Sword", ("Dagger",))  # (PoB: the main hand decides)
    assert not usable_with(DAGGER_ATTACK, "One Hand Sword", ("Dagger",))  # (attacks too: PoB's main-hand rule)
    assert usable_with(DAGGER_ATTACK, "Dagger", ("One Hand Sword",))
    assert usable_with({"skillTypes": ["Spell"]}, "Wand") and usable_with({"skillTypes": ["Buff"], "weaponTypes": []}, None)
    unarmed = {"skillTypes": ["Buff", "Warcry"], "weaponTypes": ["None", "Talisman"]}
    assert usable_with(unarmed, None) and not usable_with(unarmed, "Wand")


def test_a_required_staff_only_buff_beside_a_wand_gets_a_staff_in_weapon_set_two():
    ctx = Context(make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], weapon_type="Wand",
                                            require={"skills": ["Charged Staff"]})))
    assert "Attack" not in ctx.gems["Charged Staff"]["skillTypes"] and ctx.gems["Charged Staff"]["weaponTypes"] == ["Staff"]
    skeletons, problems = enumerate_skeletons(ctx, ["Spark"])
    assert skeletons, problems
    assert all(s.swap and s.swap_weapon == "Staff" for s in skeletons), [(s.swap, s.swap_weapon) for s in skeletons]
    assert swap_skills(ctx, skeletons[0]) == ["Charged Staff"]


def test_a_required_persistent_skill_set_one_cant_use_never_goes_to_weapon_set_two():
    """Persistent skills are off on set 2 while set 1 is held (R88-3), so a required Herald of Ash (martial weapons only)
    beside Spark keeps only the skeletons whose set 1 holds a weapon it can use (a Staff), none swapped for it."""
    ctx = Context(make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"],
                                            require={"skills": ["Herald of Ash"]})))
    gem = ctx.gems["Herald of Ash"]
    assert "Persistent" in gem["skillTypes"] and "Wand" not in gem["weaponTypes"] and "Staff" in gem["weaponTypes"]
    skeletons, problems = enumerate_skeletons(ctx, ["Spark"])
    assert skeletons, problems
    assert all(usable_with(gem, s.weapon) and not s.swap for s in skeletons), [(s.weapon, s.swap) for s in skeletons]
    assert all(swap_skills(ctx, s) == [] for s in skeletons)


def test_when_no_set_one_can_hold_a_required_persistent_skill_the_problem_is_named():
    ctx = Context(make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], weapon_type="Wand",
                                            require={"skills": ["Herald of Ash"]})))
    skeletons, problems = enumerate_skeletons(ctx, ["Spark"])
    assert not any(s.swap for s in skeletons)
    assert any("Herald of Ash (persistent) can't be used from weapon set 2" in p for p in problems), problems

