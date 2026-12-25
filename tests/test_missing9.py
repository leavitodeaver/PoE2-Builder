"""(MISSING9) Pure tests of builder/search/missing9.py. Prices are written by hand."""

from __future__ import annotations

import json
import types
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from items30_help import game_data

from builder.request.schema import BuildRequest
from builder.search import afford, missing9
from builder.search import context as context_module
from builder.search.gear import OWNED, Gear
from builder.search.gems import Gems

BOW, GLOVES = "The Flame of Hope", "Facebreaker"
APP_JS = Path(__file__).resolve().parents[1] / "builder" / "web" / "static" / "app.js"

# --- O10: a required item dearer than the whole budget counts as already owned (THE USER, 24 Dec 2026) ---


@lru_cache(maxsize=None)
def _ctx(key: str) -> context_module.Context:
    request, prices = json.loads(key)
    payload = context_module.make_payload(BuildRequest.model_validate(request))
    payload["unique_prices"] = {name: [price, 100] for name, price in prices.get("uniques", {}).items()}
    payload["gem_prices"], payload["augment_prices"] = prices.get("gems", {}), prices.get("augments", {})
    data = game_data()
    with mock.patch.object(context_module, "preview_data", lambda _: data):
        return context_module.Context(payload)


def ctx_of(divines: float | None = 5, prices: dict | None = None, **request) -> context_module.Context:
    budget = {} if divines is None else {"divines": divines}
    return _ctx(json.dumps([{"name": "t", "level": 92, "budget": budget, **request}, prices or {}], sort_keys=True))


@pytest.fixture(scope="module")
def lineage() -> str:
    return next(g["name"] for g in game_data().gems if g.get("lineage") and g["support"] and (g.get("levelRequirement") or 0) <= 92)


@pytest.fixture(scope="module")
def rune() -> str:
    return game_data().runes[0]["name"]


def dear(price: float = 9.16, **more) -> dict:
    return {"uniques": {BOW: price, **more}}


def test_one_item_over_the_budget_is_owned_and_the_rest_gets_the_full_budget():
    ctx = ctx_of(5, dear(), require={"uniques": [BOW]})
    assert [(r["name"], r["price"], r["copies"]) for r in ctx.beyond_budget] == [(BOW, 9.16, 1)]
    assert ctx.owned_counts["uniques"][BOW] == 1 and ctx.unique_option(BOW).price == 9.16
    worn = missing9_worn(ctx)
    assert worn.build.equipped["Weapon 1"].price == 0 and worn.build.equipped["Weapon 1"].confidence == OWNED
    assert Gems.budget_left(worn.gems) == 5 and worn.left_for("Boots") == 5


def missing9_worn(ctx) -> SimpleNamespace:
    """What Gear.setup equips for the request's required uniques, with Gear's and Gems' real money rules."""
    build = SimpleNamespace(equipped={}, squire_gear={}, stats={}, locked_slots=set())
    build.spent = lambda: sum(o.price or 0.0 for o in build.equipped.values())
    gear = SimpleNamespace(ctx=ctx, build=build, slots={}, left_caps=None, _squire_slot=None, floors_first_cap=lambda slot, left: left,
                           setup_owned=lambda: [], setup_unique_picks=lambda: [], put=build.equipped.__setitem__)
    free = iter(["Weapon 1", "Gloves", "Boots"])
    gear.slot_for = lambda option: next(free)
    assert Gear.setup(gear) == []
    gear.gems, gear.left_for = SimpleNamespace(ctx=ctx, build=build), types.MethodType(Gear.left_for, gear)
    return gear


def test_several_over_the_budget_and_one_that_fits_still_counts():
    prices = dear(**{GLOVES: 40.0, "Bluetongue": 3.0})
    ctx = ctx_of(5, prices, require={"uniques": [BOW, GLOVES, "Bluetongue"]})
    assert {r["name"] for r in ctx.beyond_budget} == {BOW, GLOVES} and missing9.on_top(ctx.beyond_budget) == pytest.approx(49.16)
    worn = missing9_worn(ctx)
    assert worn.build.spent() == 3 and Gems.budget_left(worn.gems) == 2
    note, = afford.required_notes(ctx)
    assert "they count as already yours" in note and "49.16 divines on top" in note and "Bluetongue" not in note


def test_one_that_fits_the_budget_changes_nothing():
    ctx = ctx_of(10, dear(), require={"uniques": [BOW]})
    assert ctx.beyond_budget == [] and ctx.request.owned_uniques == [] and missing9_worn(ctx).build.spent() == 9.16
    assert ctx_of(9.16, dear(), require={"uniques": [BOW]}).beyond_budget == []  # (exactly the budget fits)
    assert ctx_of(None, dear(), require={"uniques": [BOW]}).beyond_budget == []


def test_two_that_only_together_cost_more_still_count():
    ctx = ctx_of(10, dear(6.0, **{GLOVES: 7.0}), require={"uniques": [BOW, GLOVES]})
    assert ctx.beyond_budget == [] and missing9_worn(ctx).build.spent() == 13
    note, = afford.required_notes(ctx)
    assert "together" in note and BOW in note and GLOVES in note


def test_an_unpriced_one_says_so_and_counts_nothing(lineage, rune):
    ctx = ctx_of(5, None, require={"uniques": [BOW], "supports": [lineage], "augments": [rune], "skills": ["Lightning Arrow"]})
    assert ctx.beyond_budget == [] and ctx.owned_counts["uniques"][BOW] == 0
    notes = afford.required_notes(ctx)
    assert len(notes) == 3 and all("no known price" in n for n in notes)  # (an ordinary skill gem isn't sold: no note)
    assert {name for name in (BOW, lineage, rune) if any(name in n for n in notes)} == {BOW, lineage, rune}


def test_one_the_user_marked_as_owned_is_not_named_again():
    ctx = ctx_of(5, dear(), require={"uniques": [BOW]}, owned_uniques=[BOW])
    assert ctx.beyond_budget == [] and afford.required_notes(ctx) == []


def test_a_lineage_support_was_free_and_unsaid_and_is_now_owned(lineage):
    ctx = ctx_of(5, {"gems": {lineage: 339.0}}, require={"supports": [lineage]})
    assert [r["name"] for r in ctx.beyond_budget] == [lineage] and ctx.gem_price(lineage) == (0.0, "owned")
    assert ctx.gem_price(lineage, owned=False) == (339.0, "exchange")  # (A67-610: a second copy costs its price)
    note, = afford.required_notes(ctx)
    assert lineage in note and "339 divines on top" in note
    free = ctx_of(5, {"gems": {lineage: 339.0}})
    assert free.beyond_budget == [] and free.gem_price(lineage) is None  # (not required: not offered, as before)


def test_an_augment(rune):
    ctx = ctx_of(5, {"augments": {rune: 50.0}}, require={"augments": [rune]})
    assert [(r["kind"], r["name"]) for r in ctx.beyond_budget] == [("augments", rune)]
    assert ctx.augment_prices[rune] == 0.0 and ctx.augment_market[rune] == 50.0 and ctx.owned_counts["augments"][rune] == 1


def test_a_slot_pick_is_owned_in_its_slot():
    picks = [{"slot": "Gloves", "unique": GLOVES}]
    ctx = ctx_of(5, {"uniques": {GLOVES: 40.0}}, slot_picks=picks)
    assert [r["name"] for r in ctx.beyond_budget] == [GLOVES] and ctx.compiled.picks["owned"]["Gloves"]
    assert not ctx_of(50, {"uniques": {GLOVES: 40.0}}, slot_picks=picks).compiled.picks["owned"].get("Gloves")


def test_a_required_skill_only_a_dear_unique_gives():
    plain = ctx_of(None)
    skill, unique = next((s, found[0][1]) for s, found in sorted(plain.granted_by.items()) if s not in plain.gems and s in plain.all_gems
                         and len(found) == 1 and found[0][0] == "unique" and plain.skill_sources(s))
    ctx = ctx_of(5, {"uniques": {unique: 9.16}}, require={"skills": [skill]})
    row, = ctx.beyond_budget
    assert row["name"] == unique and f"the only way to get {skill}" in row["why"]
    assert afford.too_dear(ctx, unique) is None and ctx.skill_sources(skill)[0][1] == unique
    assert ctx_of(10, {"uniques": {unique: 9.16}}, require={"skills": [skill]}).beyond_budget == []


def test_the_form_says_the_same_as_the_search():
    request = BuildRequest.model_validate({"name": "t", "level": 92, "budget": {"divines": 5}, "require": {"uniques": [BOW]}})
    payload = {**context_module.market_prices(), "unique_prices": {BOW: [9.16, 100]}}
    note = missing9.form_note(request, game_data(), payload)
    assert [note] == afford.required_notes(ctx_of(5, dear(), require={"uniques": [BOW]}))
    assert "costs more than your whole budget of 5" in note and "9.16 divines on top" in note
    assert missing9.form_note(request, game_data(), {**payload, "unique_prices": {BOW: [4.0, 100]}}) is None


def test_the_result_lists_only_what_the_build_holds(lineage):
    rows = [{"kind": "uniques", "name": BOW, "price": 9.0, "copies": 1, "why": ""},
            {"kind": "gems", "name": lineage, "price": 339.0, "copies": 2, "why": ""},
            {"kind": "uniques", "name": GLOVES, "price": 40.0, "copies": 1, "why": ""}]
    final = {"gear": {"Weapon 1": {"name": BOW}, "Belt": {"name": "Doom Clasp", "beyond": 70.0}},
             "groups": [{"gems": [{"name": lineage}]}]}
    found = missing9.in_build(rows, final)
    assert [(r["name"], r["copies"]) for r in found] == [(BOW, 1), (lineage, 1), ("Doom Clasp", 1)]
    assert missing9.on_top(found) == 9 + 339 + 70 and "418 divine" in missing9.budget_words(found)


def test_the_shopping_list_shows_it_beside_the_total(lineage):
    from builder.report.shopping import shopping_list

    bow = next(u for u in game_data().uniques if u["name"] == BOW)
    result = {"request": {"budget": {"divines": 5}}, "beyond_budget": {"total": 348.16, "items": [
                  {"kind": "uniques", "name": BOW, "price": 9.16, "copies": 1, "why": ""},
                  {"kind": "gems", "name": lineage, "price": 339.0, "copies": 1, "why": ""}]},
              "gear": {"Weapon 1": {"name": BOW, "base": bow["base"], "type": "Bow", "unique": True, "price": 0.0, "confidence": OWNED,
                                    "owned": True, "market_price": 9.16}},
              "groups": [{"gems": [{"name": lineage, "support": True}]}]}
    shop = shopping_list(result, game_data(), {"gems": {lineage: 339.0}}, {})
    assert shop["total"] == 0 and shop["on_top"]["total"] == 348.16
    assert {i["name"]: i["on_top"] for i in shop["items"]} == {BOW: 9.16, lineage: 339.0}
    assert "9.16 divine on top" in shop["items"][0]["note"]
    plain = shopping_list({**result, "beyond_budget": None}, game_data(), {"gems": {lineage: 339.0}}, {})
    assert "on_top" not in plain and plain["total"] == 339.0


def test_the_page_draws_both():
    js = APP_JS.read_text(encoding="utf-8")
    assert 'i.field === "budget.required"' in js and "shopping.on_top.total" in js and "item.on_top != null" in js


# --- U60 Heart of Ice, U61 Reprieve ---

INSIDE = {"_boss_in_presence": True, "_boss_presence_how": "the boss at 2 m"}


def test_heart_of_ice_lowers_the_freeze_threshold_of_enemies_in_your_presence():
    own = {missing9.HEART_OF_ICE_STAT: -20}
    mods, note = missing9.heart_of_ice_freeze(own, INSIDE)
    assert [(m["name"], m["type"], round(m["value"], 6)) for m in mods] == [("EnemyFreezeBuildup", "MORE", 25.0)]
    assert note[0]["value"] == "25% more Freeze Buildup"
    assert len(missing9.heart_of_ice_freeze(own, INSIDE, minions=True)[0]) == 2  # (the enemy's threshold: your minions' hits too)
    mods, note = missing9.heart_of_ice_freeze(own, {"_boss_in_presence": False})
    assert mods == [] and note[0]["value"].startswith("0 (it would be 25%")
    assert missing9.heart_of_ice_freeze(None, INSIDE) == ([], []) and missing9.heart_of_ice_freeze({}, INSIDE) == ([], [])


@pytest.mark.parametrize("rate, every", [(2.0, 10.0), (0.3, 10.0), (0.15, 13.3333), (0.05, 20.0)])
def test_reprieve_waits_for_its_cooldown_and_the_next_use(rate, every):
    mods, note = missing9.reprieve([("Spark", rate, "the main skill")], 2.0)
    assert mods[0]["value"] == pytest.approx(-40.0 / every, rel=1e-4) and mods[0]["enemy"] and mods[0]["name"] == "ActionSpeed"
    assert f"every {every:.1f} s" in note[0]["basis"]


def test_reprieve_is_nothing_without_a_use_or_out_of_reach():
    assert missing9.reprieve([], 2.0) == ([], [])
    mods, note = missing9.reprieve([("Spark", 0.0, "no use rate read")], 2.0)
    assert mods == [] and "never" in note[0]["basis"]
    mods, note = missing9.reprieve([("Spark", 2.0, "the main skill")], 6.0)
    assert mods == [] and "out of its reach" in note[0]["basis"]


def test_reprieves_supported_skills_are_read_at_their_own_uses():
    groups = [{"index": 1, "gems": [{"name": "Spark"}, {"name": "Reprieve", "support": True}]},
              {"index": 2, "gems": [{"name": "Orb of Storms"}, {"name": "Reprieve", "support": True}]},
              {"index": 3, "gems": [{"name": "Comet"}, {"name": "Reprieve", "support": True, "enabled": False}]},
              {"index": 4, "enabled": False, "gems": [{"name": "Frost Bomb"}, {"name": "Reprieve", "support": True}]}]
    asked = []

    def call(name, **args):
        asked.append((name, args.get("indices")))
        return {"rates": []}

    build = SimpleNamespace(groups=lambda: groups, call=call)
    found = missing9.supported_uses(build, missing9.REPRIEVE, SimpleNamespace(name="Spark", group=1), 2.5)
    assert found == [("Spark", 2.5, "the main skill"), ("Orb of Storms", 0.0, "no use rate read")] and asked == [("useRates", [2])]


def test_both_gems_are_in_the_game_data():
    names = {g["name"]: g for g in game_data().gems}
    assert names["Reprieve"]["support"] and missing9.HEART_OF_ICE in names
