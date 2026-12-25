"""(MISSING10, A67-610) One owned entry frees ONE copy (THE USER, 10 Dec): each further copy costs its market price, whatever the
budget. Pure tests; prices are written by hand."""

from __future__ import annotations

import types
from collections import Counter
from types import SimpleNamespace

import pytest
from items30_help import game_data
from test_missing9 import ctx_of

from builder.search import missing9
from builder.search.context import ItemOption
from builder.search.gear import OWNED, owned_option
from builder.search.gems import Gems
from builder.search.state import Build

SQUIRE = "Summon Squire"
SQUIRES = {"index": 2, "enabled": True, "main": False, "gems": [{"name": SQUIRE, "support": False}, {"name": "Boneshatter", "support": False}]}


@pytest.fixture(scope="module")
def lineage() -> str:
    return next(g["name"] for g in game_data().gems if g.get("lineage") and g["support"] and (g.get("levelRequirement") or 0) <= 92)


@pytest.fixture(scope="module")
def mace() -> str:
    return next(u["name"] for u in game_data().uniques if u.get("type") == "One Hand Mace")


def held(name: str, copies: int) -> list[dict]:
    return [{"index": n, "enabled": True, "main": n == 1, "gems": [{"name": "Boneshatter", "support": False},
                                                                   {"name": name, "support": True}]} for n in range(1, copies + 1)]


def build_of(ctx, weapon=None, groups=()) -> SimpleNamespace:
    """A build with the real money rules (Build.spent, owned_extra, squire_weapon_price) and nothing else."""
    state = {"groups": list(groups)}
    build = SimpleNamespace(ctx=ctx, equipped={"Weapon 1": weapon} if weapon else {}, squire_gear={}, character_runes={}, state=state,
                            groups=lambda: state["groups"], score=1.0, snapshot=lambda: list(state["groups"]))
    build.restore = lambda snap: state.update(groups=snap)
    build.remove_group = lambda index: state.update(groups=[g for g in state["groups"] if g["index"] != index])
    for name in ("spent", "owned_extra", "squire_weapon_price"):
        setattr(build, name, types.MethodType(getattr(Build, name), build))
    return build


def gems_of(ctx, build) -> SimpleNamespace:
    gems = SimpleNamespace(ctx=ctx, build=build, required_supports=set(), copies_allowed=lambda name: 3)
    gems.budget_left = types.MethodType(Gems.budget_left, gems)
    gems.gem_cost = types.MethodType(Gems.gem_cost, gems)
    gems.commit = lambda index, names, group=None: build.state.update(groups=[
        {**g, "gems": [x for x in g["gems"] if x["name"] in names]} if g["index"] == index else g for g in build.state["groups"]])
    return gems


def worn(ctx, name: str) -> ItemOption:
    return owned_option(ctx.unique_option(name))


@pytest.mark.parametrize("ticked", [False, True])
def test_each_further_copy_of_a_dear_support_is_charged(lineage, ticked):
    """Audit's case: at 339 with a budget of 100, required (counted as owned by O10) or ticked as owned by the user."""
    request = {"require": {"supports": [lineage]}, **({"owned_gems": [lineage]} if ticked else {})}
    ctx = ctx_of(100, {"gems": {lineage: 339.0}}, **request)
    assert ctx.gem_price(lineage) == (0.0, "owned") and ctx.gem_price(lineage, owned=False) == (339.0, "exchange")
    assert [build_of(ctx, groups=held(lineage, n)).spent() for n in (1, 2, 3)] == [0, 339, 678]


def test_two_owned_entries_free_two_copies(lineage):
    ctx = ctx_of(100, {"gems": {lineage: 339.0}}, require={"supports": [lineage]}, owned_gems=[lineage, lineage])
    assert [build_of(ctx, groups=held(lineage, n)).spent() for n in (1, 2, 3)] == [0, 0, 339]


def test_an_unowned_support_above_the_budget_is_still_not_offered(lineage):
    assert ctx_of(100, {"gems": {lineage: 339.0}}).gem_price(lineage) is None


@pytest.mark.parametrize("ticked", [False, True])
def test_the_squires_copy_of_an_owned_weapon_is_charged(mace, ticked):
    """Audit's case: required at 300 with a budget of 100 and a Squire, who holds a copy; the same one ticked as owned."""
    ctx = ctx_of(100, {"uniques": {mace: 300.0}}, require={"uniques": [mace]}, **({"owned_uniques": [mace]} if ticked else {}))
    option = worn(ctx, mace)
    assert (option.price, option.confidence, option.market) == (0.0, OWNED, 300.0) and owned_option(option).market == 300.0
    assert build_of(ctx, option).spent() == 0 and build_of(ctx, option, [SQUIRES]).spent() == 300


def test_a_weapon_within_the_budget_costs_twice_as_before(mace):
    ctx = ctx_of(100, {"uniques": {mace: 60.0}}, require={"uniques": [mace]})
    assert ctx.beyond_budget == [] and build_of(ctx, ctx.unique_option(mace), [SQUIRES]).spent() == 120


def test_a_second_owned_weapon_is_the_squires(mace):
    ctx = ctx_of(100, {"uniques": {mace: 300.0}}, require={"uniques": [mace]}, owned_uniques=[mace, mace])
    assert build_of(ctx, worn(ctx, mace), [SQUIRES]).spent() == 0


def test_no_known_price_counts_nothing(mace):
    ctx = ctx_of(100, None, require={"uniques": [mace]}, owned_uniques=[mace])
    option = owned_option(ItemOption(mace, "Base", "One Hand Mace", None, "", True, 0.0, OWNED, 1))
    assert option.market is None and build_of(ctx, option, [SQUIRES]).spent() == 0


def test_a_copy_the_money_doesnt_cover_is_not_offered(lineage):
    ctx = ctx_of(100, {"gems": {lineage: 339.0}}, require={"supports": [lineage]}, owned_gems=[lineage])
    groups = [*held(lineage, 1), {"index": 5, "enabled": True, "main": False, "gems": [{"name": "Boneshatter", "support": False}]}]
    gems = gems_of(ctx, build_of(ctx, groups=groups))
    assert Gems.used_supports(gems, groups, 5) == {lineage}  # (the owned copy sits in group 1: a second one costs 339)
    assert Gems.used_supports(gems, groups, 1) == set()  # (group 1 may keep its own)
    rich = ctx_of(400, {"gems": {lineage: 339.0}}, require={"supports": [lineage]}, owned_gems=[lineage])
    assert Gems.used_supports(gems_of(rich, build_of(rich, groups=groups)), groups, 5) == set()


def test_the_guard_gives_back_a_further_copy_and_keeps_the_owned_one(lineage):
    ctx = ctx_of(100, {"gems": {lineage: 339.0}}, require={"supports": [lineage]}, owned_gems=[lineage])
    build = build_of(ctx, groups=held(lineage, 2))
    note, = Gems.budget_guard(gems_of(ctx, build))
    assert build.spent() == 0 and "339.00 divine" in note
    assert Counter(g["name"] for group in build.groups() for g in group["gems"])[lineage] == 1


def test_the_guard_gives_back_a_squire_whose_weapon_isnt_paid_for(mace):
    ctx = ctx_of(100, {"uniques": {mace: 300.0}}, require={"uniques": [mace]})
    build = build_of(ctx, worn(ctx, mace), [SQUIRES])
    note, = Gems.budget_guard(gems_of(ctx, build))
    assert build.spent() == 0 and build.groups() == [] and note.startswith(f"{SQUIRE} taken out") and "300.00 divine" in note


def test_a_required_squire_stays_and_the_warning_says_what_he_costs(mace):
    ctx = ctx_of(100, {"uniques": {mace: 300.0}}, require={"uniques": [mace], "skills": [SQUIRE]})
    build = build_of(ctx, worn(ctx, mace), [SQUIRES])
    note, = Gems.budget_guard(gems_of(ctx, build))
    assert build.groups() == [SQUIRES] and note.startswith("WARNING") and "200.00 divine over" in note
    assert "300.00 for your Squire's own copy of your weapon" in note


def test_what_a_copy_of_your_weapon_costs(mace):
    """(What squire_gear.arm asks before he is given a cheaper weapon of his own: test_squire2_gear. Before SQUIRE2 the Squire
    wasn't taken up past the budget, by Gems.affordable, which no Squire goes through: he comes with a passive, not as a gem.)"""
    ctx = ctx_of(100, {"uniques": {mace: 300.0}}, require={"uniques": [mace]}, owned_uniques=[mace])
    assert missing9.squire_copy(build_of(ctx, worn(ctx, mace))) == 300 and ctx.gem_price(SQUIRE) is None
    two = ctx_of(100, {"uniques": {mace: 300.0}}, require={"uniques": [mace]}, owned_uniques=[mace, mace])
    assert missing9.squire_copy(build_of(two, worn(two, mace))) == 0


def test_further_copies_of_a_dear_augment_are_charged():
    """(Already right before A67-610: the market price has no budget cap there.)"""
    rune = game_data().runes[0]["name"]
    ctx = ctx_of(5, {"augments": {rune: 50.0}}, require={"augments": [rune]})
    build = build_of(ctx)
    build.character_runes = {"R1": (rune, 0.0), "R2": (rune, 0.0)}
    assert build.spent() == 50


@pytest.mark.parametrize("ticked, price, market", [(True, 40.0, 40.0), (False, 300.0, 300.0), (True, 0.0, None)])
def test_a_pasted_weapon_keeps_the_price_of_one_more(mace, ticked, price, market):
    """Yours as pasted, or not yours but dearer than the whole budget (O10): the Squire's copy is bought either way."""
    from builder.search.gear import Gear

    read = SimpleNamespace(name=mace, base="Base", type="One Hand Mace", sub_type=None, text="", unique=True, level=1, rarity="UNIQUE",
                           slot="Weapon 1", picked=True)
    ctx = SimpleNamespace(budget=100.0, compiled=SimpleNamespace(owned=[read], picks={"owned": {"Weapon 1": ticked}}),
                          request=SimpleNamespace(owned_uniques=[], slot_picks=[]))
    build = SimpleNamespace(ctx=ctx, equipped={}, squire_gear={}, locked_slots=set())
    gear = SimpleNamespace(ctx=ctx, build=build, slots={"Weapon 1": SimpleNamespace(types=("One Hand Mace",), sub_type=None)},
                           put=build.equipped.__setitem__, paste_price=lambda read: (price, "market"))
    assert Gear.setup_owned(gear) == []
    option = build.equipped["Weapon 1"]
    assert (option.price, option.market) == (0.0, market) and Build.squire_weapon_price(build, [SQUIRES]) == (market or 0.0)
