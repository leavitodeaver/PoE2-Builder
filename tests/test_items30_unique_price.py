"""(ITEMS30, FRESH1 D45) A unique a build is set up around counts at its real price, and one the budget can't pay for isn't picked.

FRESH1 asked for a level 30 bow build for 5 divines and got The Flame of Hope, a 9.16 divine bow, with "5.00 divine" of 5 in the
Budget row: a price over the budget was thrown away, and none counts as 0. Prices are written into the payload here."""

from __future__ import annotations

from functools import lru_cache

import pytest
from items30_help import context

from builder.report import budget_verdict
from builder.search import afford
from builder.search.context import Context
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
    assert unique in note and "9.16" in note and "budget of 5 divines" in note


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
