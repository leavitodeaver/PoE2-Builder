"""(ITEMS30, FRESH1 D45) A unique a build is set up around counts at its real price, and one the budget can't pay for isn't picked.

FRESH1 asked for a level 30 bow build for 5 divines and got The Flame of Hope, a 9.16 divine bow, with "5.00 divine" of 5 in the
Budget row: a price over the budget was thrown away, and none counts as 0. Prices are written into the payload here."""

from __future__ import annotations

import dataclasses
from functools import lru_cache
from types import SimpleNamespace

import pytest
from items30_help import context

from builder.report import budget_verdict
from builder.search import afford
from builder.search.context import Context
from builder.search.gear import Gear
from builder.search.gems import Gems
from builder.search.skeletons import dear_candidates, enumerate_skeletons, granted_candidates

BOW, SKILL = "The Flame of Hope", "Flame of Hope"


@lru_cache(maxsize=None)
def granted() -> dict[str, str]:
    """{unique: a skill the open screen may try that this unique alone gives}, from the data."""
    ctx = context(None)
    found = {}
    for skill in granted_candidates(ctx):
        sources = {(kind, source) for kind, source, _ in ctx.granted_by[skill]}
        if len(sources) == 1 and next(iter(sources))[0] == "unique":
            found.setdefault(next(iter(sources))[1], skill)
    return found


@pytest.fixture(scope="module")
def pair() -> tuple[str, str]:
    """A unique and the skill only it gives."""
    return next((unique, skill) for unique, skill in sorted(granted().items()))


def sources_of(ctx: Context, skill: str) -> set[str]:
    return {s.granted_by for s in enumerate_skeletons(ctx, [skill])[0]}


def test_a_unique_over_the_budget_keeps_its_price(pair):
    unique, _ = pair
    option = context(5, {unique: 9.16}).unique_option(unique)
    assert option.price == 9.16 and option.confidence == "high"


def test_the_price_read_alone_is_the_items(pair):
    ctx = context(5, {pair[0]: 9.16})
    names = sorted(granted())
    assert [ctx.unique_cost(n) for n in names] == [(ctx.unique_option(n).price,) for n in names]
    assert ctx.unique_cost("No Such Unique") is None


def test_a_unique_with_no_price_says_so(pair):
    option = context(5).unique_option(pair[0])
    assert option.price is None and option.confidence == afford.NO_PRICE


def test_the_gear_lists_still_offer_only_what_fits(pair):
    unique, _ = pair
    ctx = context(5, {unique: 9.16})
    assert ctx.unique_price(unique) is None and ctx.market_price(unique) == (9.16, "high")
    assert context(10, {unique: 9.16}).unique_price(unique) == (9.16, "high")


@pytest.mark.parametrize("prices", [{"it": 9.16}, {}], ids=["too dear", "no price"])
def test_the_search_sets_nothing_up_round_it_by_itself(pair, prices):
    unique, skill = pair
    ctx = context(5, {unique: p for p in prices.values()})
    assert skill not in granted_candidates(ctx) and skill in dear_candidates(ctx)
    assert unique in dear_candidates(ctx)[skill]
    skeletons, problems = enumerate_skeletons(ctx, [skill])
    assert not skeletons and any(unique in p for p in problems)
    note = afford.screen_note({skill: dear_candidates(ctx)[skill]})
    assert skill in note and unique in note and "1 skill." in note


def test_one_that_fits_is_set_up_as_before(pair):
    unique, skill = pair
    ctx = context(10, {unique: 9.16})
    assert skill in granted_candidates(ctx) and skill not in dear_candidates(ctx)
    assert sources_of(ctx, skill) == {f"unique:{unique}"}


def test_no_budget_leaves_nothing_out(pair):
    """THE USER, 22 Nov: no number is "the best possible build without looking at costs"."""
    ctx = context(None)
    assert dear_candidates(ctx) == {} and len(granted()) > 20 and pair[1] in granted_candidates(ctx)
    assert afford.required_notes(context(None, {pair[0]: 9000.0}, require={"uniques": [pair[0]]})) == []


def test_one_the_user_requires_stays_and_is_counted(pair):
    unique, skill = pair
    ctx = context(5, {unique: 9.16}, require={"uniques": [unique]})
    assert sources_of(ctx, skill) == {f"unique:{unique}"} and ctx.unique_option(unique).price == 9.16
    note, = afford.required_notes(ctx)
    assert unique in note and "9.16" in note and "whole budget of 5" in note  # (MISSING9 O10: counted as already owned)


def test_a_required_skill_nothing_else_gives_keeps_its_unique(pair):
    unique, skill = pair
    ctx = context(5, {unique: 9.16}, require={"skills": [skill]})
    assert sources_of(ctx, skill) == {f"unique:{unique}"}


def test_one_the_user_owns_is_free(pair):
    unique, skill = pair
    ctx = context(5, {unique: 9.16}, owned_uniques=[unique], require={"uniques": [unique]})
    assert afford.too_dear(ctx, unique) is None and sources_of(ctx, skill) == {f"unique:{unique}"}
    assert afford.required_notes(ctx) == []


def test_the_source_the_budget_can_pay_for_comes_first():
    """A skill several uniques give: the first one listed is over the budget, a later one isn't."""
    ctx = context(None)
    skill, uniques = next((s, names) for s in sorted(ctx.granted_by)
                          if s not in ctx.gems and s in ctx.all_gems
                          and len(names := [n for k, n, _ in ctx.skill_sources(s) if k == "unique"]) > 1
                          and len(names) == len(ctx.skill_sources(s)))
    dear, cheap = uniques[0], uniques[-1]
    ctx = context(5, {dear: 50.0, cheap: 1.0})
    assert ctx.skill_sources(skill)[0][1] == cheap


def verdict(confidence: str, price: float | None, ok: bool = True, **gear) -> dict:
    result = {"gear": {"Weapon 1": {"name": BOW, "price": price, "confidence": confidence, **gear}},
              "checks": [{"label": "Budget", "ok": ok, "note": "poe.ninja prices"}]}
    budget_verdict.settle(result)
    budget_verdict.settle(result)  # (idempotent)
    return result["checks"][0]


def test_the_budget_row_says_a_price_is_missing():
    check = verdict(afford.NO_PRICE, None)
    assert check["ok"] is None and check["warning"] and check["unpriced"] == [BOW]
    assert check["note"].count("no price known for") == 1 and BOW in check["note"]
    assert verdict("unpriced (from your PoB code)", None)["unpriced"] == [BOW]


def test_the_budget_row_is_unchanged_with_a_price():
    assert verdict("high", 3.0) == {"label": "Budget", "ok": True, "note": "poe.ninja prices"}
    assert verdict("ssf", None)["ok"] is True  # (self-found: nothing has a price)
    assert verdict(afford.NO_PRICE, None, ok=False)["ok"] is False  # (over the budget stays over)
    assert "unpriced" not in verdict(afford.NO_PRICE, None, owned=True)


# (A67-590) What still fits once a required item costs more than the whole budget


def wearing(ctx: Context, squire: bool = False) -> SimpleNamespace:
    """Gear and Gems of a build that wears the required bow and nothing else, with their real money rules."""
    bow = ctx.unique_option(BOW)
    build = SimpleNamespace(spent=lambda: bow.price, equipped={"Weapon 1": bow}, squire_gear={}, stats={}, locked_slots={"Weapon 1"})
    gear = SimpleNamespace(ctx=ctx, build=build, pick_groups=(), left_caps=None, _squire_slot="Gloves" if squire else None,
                           gear_slot=lambda slot: True, floors_first_cap=lambda slot, left: left,
                           options=lambda slot: ctx.item_options[slot],
                           held_row=lambda slot: None)  # (U270: no slot here is held for a rare's own skill)
    gear.left_for = lambda slot: Gear.left_for(gear, slot)
    return SimpleNamespace(bow=bow, gear=gear, gems=SimpleNamespace(ctx=ctx, build=build))


@pytest.mark.parametrize("budget", [5, 10], ids=["over the budget", "within it"])
def test_what_costs_nothing_always_fits(budget):
    ctx = context(budget, {BOW: 9.16}, require={"uniques": [BOW]})
    on = wearing(ctx)
    left = Gems.budget_left(on.gems)
    assert left == pytest.approx(max(0.0, budget - 9.16)) and on.gear.left_for("Boots") == left
    priced = {name: ctx.gem_price(name) for name in ctx.gems}
    free = [name for name, price in priced.items() if price is not None and not price[0]]
    assert len(free) > 500 and all(Gems.affordable(on.gems, name, 0.0, left) for name in free)
    white = [o for o in ctx.item_options["Boots"] if not o.price]
    offered = Gear.candidates(on.gear, "Boots")
    assert len(white) > 50 and all(o in offered for o in white)
    assert all((o.price or 0.0) <= left + 1e-9 for o in offered)


def test_what_costs_money_does_not_fit_over_the_budget():
    on = wearing(context(5, {BOW: 9.16}, require={"uniques": [BOW]}))
    gems = SimpleNamespace(ctx=SimpleNamespace(gem_price=lambda name: {"paid": (0.5, "high"), "free": (0.0, "high")}.get(name)))
    left = Gems.budget_left(on.gems)
    assert not Gems.affordable(gems, "paid", 0.0, left) and Gems.affordable(gems, "free", 0.0, left)
    assert Gems.affordable(gems, "paid", 0.5, left)  # in place of one that cost the same: nothing more is spent
    assert not Gems.affordable(gems, "unpriced", 0.0, left)
    assert Gems.affordable(gems, "free", 0.0, -1e-12)  # (a sum of prices that should be 0)
    assert wearing(context(5, {BOW: 9.16}, require={"uniques": [BOW]}), squire=True).gear.left_for("Gloves") == 0.0


def test_the_dear_item_itself_takes_free_runes():
    on = wearing(context(5, {BOW: 9.16}, require={"uniques": [BOW]}))
    tried = []

    class Tried(Exception):
        pass

    def item_deltas(cases):
        tried.extend(cases)
        raise Tried

    on.gear.build.item_deltas = item_deltas
    on.gear.kept_runes = frozenset()
    on.gear.runes = SimpleNamespace(candidates=lambda *_: ["Free Rune", "Paid Rune"], price=lambda name, slot: {"Paid Rune": 0.5}.get(name, 0.0))
    with pytest.raises(Tried):
        Gear.socketed(on.gear, "Weapon 1", dataclasses.replace(on.bow, sockets=2), float("inf"))
    assert len(tried) == 1 and "Free Rune" in tried[0]["raw"]


# (A67-592) A weapon pair whose passive the request bans, held by a unique with the passive's line


def test_a_dear_unique_does_not_hold_the_pair_a_banned_passive_would():
    prices = {"The Bringer of Rain": 60.0, "Treefingers": 40.0}
    pair = dict(weapon_type="Two Hand Mace", offhand="shield", forbid={"passives": ["Giant's Blood"]})

    def routes(budget, **request):
        skeletons, problems = enumerate_skeletons(context(budget, prices, **pair, **request), ["Boneshatter"])
        return {s.requires_unique for s in skeletons}, " ".join(problems)

    assert routes(100) == (set(prices), "") and routes(None) == (set(prices), "")
    assert routes(50) == ({"Treefingers"}, "")
    found, why = routes(5)
    assert not found and "needs Giant's Blood, which the request bans" in why
    assert "The Bringer of Rain costs about 60 divines, more than the budget of 5" in why and "Treefingers costs about 40" in why
    # one the user requires stays, whatever it costs
    assert routes(5, require={"uniques": ["Treefingers"]})[0] == {"Treefingers"}
