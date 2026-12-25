"""(ITEMS30, FRESH1 D98) With a budget a rare may take tiers 3 and 4, and a divine is worth something from the first item on. No
engine: the pools, the choices and the mixes on made-up scores."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import tier_ladder
from builder.search.gear import Gear
from builder.search.rares import AffixPools, rare_price
from items30_help import context

BOW = "Warmonger Bow"


def pools(divines, **request):
    return AffixPools(context(divines, **request))


def depth(found):
    return max(len(tier_ladder.rungs(a)) for a in found.pool(BOW))


def test_a_budget_offers_four_tiers_and_no_budget_two():
    assert depth(pools(5)) == depth(pools(1600)) == 4
    assert depth(pools(None)) == 2
    assert depth(AffixPools(context(None, budget={"ssf": True}))) == 2
    for top in pools(5).pool(BOW):
        row = tier_ladder.rungs(top)
        assert [a.tier for a in row] == list(range(top.tier, top.tier + len(row))) and row[-1].tier <= max(4, top.tier + 1)
        assert len({(a.group, a.type) for a in row}) == 1


def test_the_first_two_tiers_are_the_ones_no_budget_gets():
    """Only the roll differs: a bought rare rolls 70% into its range."""
    ids = {d: {tuple(a.id for a in tier_ladder.rungs(x)[:2]) for x in pools(d).pool(BOW)} for d in (5, None)}
    assert ids[5] == ids[None]


def row(*tiers):
    """One modifier's tiers, best first."""
    lower = None
    for tier in reversed(tiers):
        lower = SimpleNamespace(tier=tier, top=tier == 1, lower=lower, adds=(), excluded_by=frozenset(), type="Prefix")
    return tier_ladder.rungs(lower)


def test_a_lower_tier_is_tried_where_the_price_stops_the_line():
    one, two, three, four = tiers = row(1, 2, 3, 4)
    assert tier_ladder.fitting(tiers[:2], lambda a: a.tier >= 1) == [one, two]
    assert tier_ladder.fitting(tiers[:2], lambda a: a.tier >= 2) == [two]
    assert tier_ladder.fitting(tiers[:2], lambda a: a.tier >= 3) == [three]
    assert tier_ladder.fitting(tiers[:2], lambda a: a.tier >= 4) == [four]
    assert tier_ladder.fitting(tiers[:2], lambda a: False) == tier_ladder.fitting([], lambda a: True) == []
    assert tier_ladder.deeper(tiers[:2], lambda a: True) == [three, four]
    assert tier_ladder.lowest(tiers[:2], lambda a: True) == [four]


def test_a_divine_is_never_worth_nothing_with_a_budget():
    assert tier_ladder.start_weight(math.inf) == 0.0 and tier_ladder.next_weight(0.0, 100.0, math.inf) == 0.0
    assert tier_ladder.start_weight(0.0) > 0.0
    for divines in (1.0, 5.0, 50.0, 1600.0):
        weight = start = tier_ladder.start_weight(divines)
        assert weight > 0.0
        for _ in range(20):
            weight = tier_ladder.next_weight(weight, 0.0, divines)
        assert 0.0 < weight < start
        assert tier_ladder.next_weight(start, divines + 1.0, divines) > start
    assert tier_ladder.start_weight(50.0) * 50.0 == pytest.approx(tier_ladder.start_weight(5.0) * 5.0)


def test_a_divine_has_to_earn_more_while_floors_are_missing():
    """At 5 divines a bare build's missing floors cost its score 53, so a weight for damage alone bought one body armour for
    4.15 and left four slots empty (POE2T37666)."""
    assert tier_ladder.scale(0.0) == tier_ladder.scale(0.4) == 1.0 and tier_ladder.scale(53.0) == 53.0
    costs = {"floors_cost": 53.0}
    build = SimpleNamespace(stats={"Life": 1}, objective=SimpleNamespace(floors_cost=lambda stats: costs["floors_cost"]),
                            spent=lambda: 5.0)
    gear = Gear.__new__(Gear)
    gear.build, gear.ctx = build, context(5)
    gear.money = tier_ladder.start_weight(5.0)
    tier_ladder.weigh(gear)
    assert gear.lam == pytest.approx(0.03 * 53.0)
    costs["floors_cost"] = 0.0
    gear.update_lambda()  # the whole budget spent: twice the weight, and the floors met since
    assert gear.lam == gear.money == pytest.approx(0.06)
    gear.ctx, gear.money, gear.lam = context(None), 0.0, 0.0
    costs["floors_cost"] = 53.0
    tier_ladder.weigh(gear), gear.update_lambda()
    assert gear.lam == 0.0  # no budget: no weight, whatever is missing


def test_a_full_round_weighs_the_money_at_each_slot_and_a_partial_one_never(monkeypatch):
    """A jewel trial runs a partial round between its own "before" and "after" (jewels.item_socket_trial), which have to
    read one weight."""
    monkeypatch.setattr(clock, "now", lambda: 0.0)
    build = SimpleNamespace(locked_slots=set(), equipped={}, score=1.0, worse=lambda before: False, stats={"Life": 1},
                            objective=SimpleNamespace(floors_cost=lambda stats: 7.0))
    read = []
    gear = SimpleNamespace(
        build=build, slots=["Gloves", "Belt"], resume=None, money=0.5, lam=0.5, sync_flasks=lambda: None,
        charges=SimpleNamespace(charm_limit=0), shortlist={}, rares={}, rare_tried=set(),
        candidates=lambda slot: read.append(gear.lam) or [], build_rare=lambda slot, deadline: None, deltas=lambda slot, raws: [],
        adjusted=lambda score, item: score, fill_granted=None)
    Gear.gear_round(gear, 100.0, False, ["Gloves", "Belt"])
    assert read == [0.5, 0.5]
    Gear.gear_round(gear, 100.0, True, ["Gloves", "Belt"])
    assert read[2:] == [3.5, 3.5] and gear.money == 0.5


class Fake:
    """Gear's part of tier_mix: a score that adds up what each line of the item is worth."""

    def __init__(self, found, worth, lam):
        self.pools, self.worth, self.lam, self.calls = found, worth, lam, 0

    def deltas(self, slot, raws):
        self.calls += 1
        return [(sum(self.worth.get(line, 0.0) for line in raw.splitlines()), {}) for raw in raws]


def mix(weight, left, values, held=0):
    """tier_mix on three lines of a bow at tier 2, `values[i]` the worth of line i at tier 1, 2, 3, 4."""
    found = pools(50)
    rows = [r for r in map(tier_ladder.rungs, found.pool(BOW)) if len(r) == 4 and len(r[0].lines) == 1][:3]
    worth = {line: value for r, vs in zip(rows, values) for a, value in zip(r, vs) for line in a.lines[:1]}
    fake = Fake(found, worth, weight)
    base = found.ctx.bases_by_name[BOW]
    chosen = [r[1] for r in rows]
    lines, score = Gear.tier_mix(fake, "Weapon 1", base, found.item_level, found, chosen, held, sum(v[1] for v in values), left,
                                 clock.now() + 60.0)
    return [a.tier for a in lines], score, rare_price("Weapon 1", lines), rare_price("Weapon 1", chosen), fake.calls


def test_a_line_worth_nothing_goes_to_tier_4_and_a_strong_one_up():
    strong, weak, nothing = (1.0, 0.5, 0.25, 0.1), (0.02, 0.019, 0.018, 0.017), (0.0, 0.0, 0.0, 0.0)
    tiers, score, cost, before, calls = mix(0.03, 50.0, [strong, weak, nothing])
    assert tiers == [1, 4, 4] and cost < before and calls == 2
    assert score == pytest.approx(1.0 + 0.017)


def test_the_mix_stays_inside_the_money():
    strong = (1.0, 0.5, 0.25, 0.1)
    for left in (1.0, 5.0, 12.0, 50.0):
        tiers, _, cost, before, _ = mix(0.0001, left, [strong, strong, strong])
        assert cost <= left + 1e-9 or tiers == [2, 2, 2] and before > left


def test_forced_lines_keep_their_tier():
    nothing = (0.0, 0.0, 0.0, 0.0)
    assert mix(0.01, 50.0, [nothing] * 3, held=1)[0] == [2, 4, 4]
    assert mix(0.01, 50.0, [nothing] * 3, held=3)[0] == [2, 2, 2]


def test_no_more_tier_1_lines_than_rares_people_sell():
    tiers = [row(1, 2, 3, 4) for _ in range(6)]
    gains = [[1.0, 0.0, -1.0, -2.0]] * 6
    best = tier_ladder.best_mix([r[1] for r in tiers], tiers, gains, lambda mix: 1.0, 5.0, 0.0, 4)[0]
    assert sorted(a.tier for a in best) == [1, 1, 1, 1, 2, 2]
