"""(MISSING13, U282) A support that costs money earns it as an item does, and the curse step buys only what the budget has room for.
R2 found a build with 0.8 divines left whose curse step took a support of 5.35: no gear step could buy anything after that until the
finish. THE USER's rule (9 Dec): "Over budget: trade down, never give up". Pure: fake builds."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import gems as gems_mod
from builder.search import tier_ladder
from builder.search.gems import Gems
from test_search70_support_strict import Build, fake, plain  # noqa: F401  (plain: its switches, for every test here)

DEAR, FREE, WEAK = "Dear Lineage", "Free Support", "Weak Support"
PRICE = 5.35
WEIGHT = tier_ladder.start_weight(20.0)  # (what a divine has to earn at the start of a 20-divine search: 0.0075, so 0.04 for the dear one)


def made(monkeypatch, held, real, weight=WEIGHT, left=0.8):
    """A Spark group holding `held`, every what-if equal to the real gain."""
    build = Build(supports=held, real=real)
    g = fake(monkeypatch, build)
    build.gem_deltas = lambda cases: [
        (build.base + sum(real.get(n, 0.0) for i, n in enumerate(build.gems) if i and i != c["slot"] - 1) + real.get(c.get("gem"), 0.0), {})
        for c in cases]
    cost = {DEAR: PRICE}
    monkeypatch.setattr(g, "candidates", lambda index, groups: [n for n in real], raising=False)
    monkeypatch.setattr(g, "gem_cost", lambda name: cost.get(name, 0.0), raising=False)
    monkeypatch.setattr(g, "affordable", lambda name, freed, left_: cost.get(name, 0.0) <= left_ + freed, raising=False)
    monkeypatch.setattr(g, "budget_left", lambda: left, raising=False)
    g.money_weight, g.usage = lambda: weight, None
    return build, g


def test_a_dear_support_gives_way_to_a_free_one_when_its_money_is_worth_more(monkeypatch):
    real = {DEAR: 0.05, FREE: 0.04}  # (0.05 less the 0.04 its money has to earn: the free one is the better buy)
    build, g = made(monkeypatch, (DEAR,), real)
    build.gems = ["Spark", DEAR]
    monkeypatch.setattr(gems_mod, "SUPPORT_SLOTS", 1)
    assert g.supports_round(full_sweep=True) is True
    assert build.gems == ["Spark", FREE]
    assert g.supports_round(full_sweep=True) is False and build.gems == ["Spark", FREE]  # (and it isn't bought back)


@pytest.mark.parametrize("why", ["it earns its price", "no budget", "switched off"])
def test_a_dear_support_stays(monkeypatch, why):
    real = {DEAR: 0.30 if why == "it earns its price" else 0.05, FREE: 0.04}
    build, g = made(monkeypatch, (DEAR,), real, weight=0.0 if why == "no budget" else WEIGHT)
    monkeypatch.setattr(gems_mod, "SUPPORT_SLOTS", 1)
    monkeypatch.setattr(gems_mod, "SUPPORT_MONEY", why != "switched off")
    assert g.supports_round(full_sweep=True) is False
    assert build.gems == ["Spark", DEAR]


@pytest.mark.parametrize("left, bought", [(6.0, True), (0.8, False)])
def test_a_dear_support_is_bought_when_it_pays_and_the_budget_has_room(monkeypatch, left, bought):
    build, g = made(monkeypatch, (FREE,), {DEAR: 0.30, FREE: 0.04}, left=left)
    monkeypatch.setattr(gems_mod, "SUPPORT_SLOTS", 2)
    assert g.supports_round(full_sweep=True) is bought
    assert build.gems == ["Spark", FREE, *([DEAR] if bought else [])]


def test_a_dear_support_that_adds_almost_nothing_is_given_back(monkeypatch):
    """Nothing legal takes its place: the socket stays open for a support that costs nothing, and the money is the gear's."""
    build, g = made(monkeypatch, (DEAR, FREE), {DEAR: 0.01, FREE: 0.04})
    monkeypatch.setattr(gems_mod, "SUPPORT_SLOTS", 2)
    g.shortlist = [FREE]
    assert g.supports_round() is True
    assert build.gems == ["Spark", FREE]
    build, g = made(monkeypatch, (DEAR, FREE), {DEAR: 0.01, FREE: 0.04}, weight=0.0)  # (no budget: any gain is a gain)
    g.shortlist = [FREE]
    assert g.supports_round() is False and build.gems == ["Spark", DEAR, FREE]


def test_the_curse_step_buys_only_what_the_budget_has_room_for(monkeypatch):
    """(R2's test, de4c9b17f; the curse's own price counts too)"""
    price = {"dear": 5.35, "cheap": 0.3, "middling": 0.6, "free": 0.0}
    own = Gems.__new__(Gems)
    own.ctx = SimpleNamespace(budget=20.0, gem_price=lambda name: (price[name], "a price"))
    own.build = SimpleNamespace(spent=lambda: 19.2)
    seeds = ["cheap", "dear", "free", "middling"]
    monkeypatch.setattr(gems_mod, "CURSE_SEEDS_PRICED", False)
    assert own.priced_seeds(seeds) == (seeds, seeds[:gems_mod.SUPPORT_SLOTS])  # (as it was)
    monkeypatch.setattr(gems_mod, "CURSE_SEEDS_PRICED", True)
    assert own.priced_seeds(seeds) == (["cheap", "free", "middling"], ["cheap", "free"])  # (0.8 divines: one of the two at a time)
    assert own.priced_seeds(seeds, 0.4) == (["cheap", "free"], ["cheap", "free"])
    own.build = SimpleNamespace(spent=lambda: 10.0)
    assert own.priced_seeds(seeds)[0] == seeds  # (room: every one is tried, as before)
