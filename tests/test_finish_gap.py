"""(U306) A finished build a little short of the request trades one line of one rare for the missing stat. No engine: real modifier
pools and prices, a made-up build that adds up its items' lines."""

from __future__ import annotations

import dataclasses
import re
from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import gap, inner
from builder.search import gear as gear_module
from builder.search.context import ItemOption
from builder.search.gear import Gear
from builder.search.rares import AffixPools, rare_price, rare_text
from items30_help import context

RING = "Ruby Ring"
CHAOS = re.compile(r"^\+\(?(\d+)[-\d)]*% to Chaos Resistance$")


def first(pools, wanted):
    return next(a for a in pools.pool(RING) if any(re.search(wanted, line) for line in a.lines))


def rare(pools, slot, affixes, **more):
    base = pools.ctx.bases_by_name[RING]
    return ItemOption(**{**dict(name="Rare Ring", base=RING, type="Ring", sub_type=None,
                                raw=rare_text(slot, base, pools.item_level, affixes), unique=False,
                                price=rare_price(slot, affixes), confidence="estimate", level=60, rare=True,
                                affixes=tuple(line for a in affixes for line in a.lines)), **more})


class Objective:
    def __init__(self, floor):
        self.floor, self.more = floor, []

    def deficits(self, stats):
        short = self.floor - stats["chaos"]
        return ([("Chaos resistance", short / self.floor, False)] if short > 1e-9 else []) + self.more

    def score(self, stats):
        return stats["worth"] - (3.0 if stats["chaos"] < self.floor - 1e-9 else 0.0)


class Build:
    """Every line is worth `worth[line]` (1 where not named); Chaos Resistance is `base` and what the lines add."""

    def __init__(self, equipped, floor, worth):
        self.equipped, self.objective, self.base, self.worth = dict(equipped), Objective(floor), 0.0, worth or {}
        self.locked_slots = set()

    def read(self, equipped):
        lines = [re.sub(r"^\{[^}]*\}", "", line) for o in equipped.values() for line in o.raw.splitlines()]
        chaos = sum(float(m.group(1)) for line in lines if (m := CHAOS.match(line)))
        return {"chaos": self.base + chaos, "worth": sum(self.worth.get(line, 1.0) for line in lines)}

    @property
    def stats(self):
        return self.read(self.equipped)

    @property
    def score(self):
        return self.objective.score(self.stats)

    def snapshot(self):
        return {"equipped": dict(self.equipped), "score": self.score}

    def restore(self, snap):
        self.equipped = dict(snap["equipped"])


class Bench(Gear):
    def __init__(self, build, pools, left):
        self.build, self.pools, self.ctx, self.money_left = build, pools, pools.ctx, left
        self.slots, self.pick_groups, self.rebuilds = dict.fromkeys(build.equipped), {}, 0

    def left_for(self, slot):
        return self.money_left

    def restriction(self, slot):
        return None

    def allowed(self, slot, option, rule=None):
        return True

    def deltas(self, slot, raws):
        out = [self.build.read({**self.build.equipped, slot: SimpleNamespace(raw=raw)}) for raw in raws]
        return [(self.build.objective.score(stats), stats) for stats in out]

    def put(self, slot, option):
        self.build.equipped[slot] = option

    def settle(self):
        return False

    def build_rare(self, slot, deadline, required=None, base_name=None, variant=None):
        self.rebuilds += 1
        return None


@pytest.fixture(scope="module")
def pools():
    return AffixPools(context(150))


@pytest.fixture
def ring(pools):
    """Three prefixes and three suffixes, none of them Chaos Resistance."""
    found = [first(pools, p) for p in (r"to maximum Life$", r"to maximum Mana$", r"to Accuracy Rating$",
                                       r"to Fire Resistance$", r"to Cold Resistance$", r"to Lightning Resistance$")]
    assert [a.type for a in found] == ["Prefix"] * 3 + ["Suffix"] * 3 and all(len(a.lines) == 1 for a in found)
    return found


def bench(pools, affixes, worth=None, left=100.0, short=1.0, **more):
    """A build with that ring, `short` points under the 75% Chaos Resistance asked."""
    build = Build({"Ring 1": rare(pools, "Ring 1", affixes, **more)}, 75.0, worth)
    build.base = 75.0 - short - build.stats["chaos"]
    return Bench(build, pools, left)


def soon():
    return clock.now() + 60


def test_one_point_short_trades_the_line_that_costs_least(pools, ring):
    cheap = ring[4].lines[0]  # (Cold Resistance: worth nothing here)
    gear = bench(pools, ring, worth={cheap: 0.0})
    before = gear.build.equipped["Ring 1"]
    assert gear.build.objective.deficits(gear.build.stats)
    rows = gap.close(gear, soon())
    after = gear.build.equipped["Ring 1"]
    assert not gear.build.objective.deficits(gear.build.stats) and gear.rebuilds == 0
    assert len(rows) == 1 and rows[0]["slot"] == "Ring 1" and rows[0]["out"] == [cheap]
    assert any("Chaos Resistance" in line for line in rows[0]["in"])
    assert len(after.affixes) == len(before.affixes) and cheap not in after.raw
    assert after.raw.splitlines()[:5] == before.raw.splitlines()[:5]  # (the item's own lines stand)
    assert after.price == pytest.approx(rare_price("Ring 1", gap.known(pools, RING, after.affixes)))
    assert gap.told(rows, ["Chaos resistance"], []).startswith("short of Chaos resistance: Ring 1: +")


def test_an_open_place_costs_no_line(pools, ring):
    gear = bench(pools, ring[:5])
    rows = gap.close(gear, soon())
    assert rows[0]["out"] == [] and len(gear.build.equipped["Ring 1"].affixes) == 6


def test_a_worse_tier_goes_up(pools, ring):
    """The ring has the line already, at its lowest tier: a better one of it, and no other line lost."""
    low = pools.tiers_of(RING, first(pools, r"to Chaos Resistance$"))[-1]
    keep = [line for a in ring[:5] for line in a.lines]
    gear = bench(pools, [*ring[:5], low], worth=dict.fromkeys(keep, 5.0))
    rows = gap.close(gear, soon())
    assert rows[0]["out"] == list(low.lines) and list(gear.build.equipped["Ring 1"].affixes[:5]) == keep


def test_the_money_and_what_is_the_players_own_bound_it(pools, ring):
    assert gap.trade(bench(pools, ring, left=0.0), soon()) == []
    for more in ({"alloy": "an Alloy"}, {"confidence": "owned"}, {"unique": True}):
        gear = bench(pools, ring, **more)
        assert gap.trades(gear, "Ring 1", gap.wanted(gear)) == []
    gear = bench(pools, ring)
    assert gap.trades(gear, "Ring 1", gap.wanted(gear))
    gear.pick_groups = {"Ring 1": ("IncreasedLife",)}
    assert gap.trades(gear, "Ring 1", gap.wanted(gear)) == []
    gear.pick_groups, gear.build.locked_slots = {}, {"Ring 1"}
    assert gap.trades(gear, "Ring 1", gap.wanted(gear)) == []


def test_it_stands_aside_where_nothing_or_too_much_is_short(pools, ring):
    assert gap.wanted(bench(pools, ring, short=0.0)) is None
    assert gap.wanted(bench(pools, ring, short=20.0)) is None  # (over a fifth of what is asked)
    gear = bench(pools, ring)
    assert gap.wanted(gear) is not None
    gear.build.objective.more = [("Spirit", 0.01, True)]  # (what the game itself demands: another step's)
    assert gap.wanted(gear) is None
    gear.build.objective.more = [("Survives the boss's Fire hit", 0.05, None)]  # (a soft floor neither stops nor starts it)
    assert gap.wanted(gear) is not None


def test_a_line_the_pool_does_not_know_keeps_every_place_closed(pools, ring):
    gear, strange = bench(pools, ring[:5]), "7% more Something"
    item = gear.build.equipped["Ring 1"]
    gear.build.equipped["Ring 1"] = dataclasses.replace(item, raw=item.raw + "\n" + strange, affixes=(*item.affixes, strange))
    options = gap.trades(gear, "Ring 1", gap.wanted(gear))
    assert options and all(strange in o.raw and strange in o.affixes and len(o.affixes) == 6 for o in options)


def test_where_no_trade_does_it_a_whole_rare_is_tried(pools, ring):
    gear = bench(pools, ring, left=0.0)
    assert gap.close(gear, soon()) == [] and gear.rebuilds == 1


def search_of(gear, monkeypatch):
    monkeypatch.setattr(inner, "kept_stop", lambda search, end, phase, fn, *args: (fn(*args), False))
    return SimpleNamespace(gear=gear, build=gear.build, weigh_uptimes=lambda: None)


def test_the_finish_does_it_and_says_so(pools, ring, monkeypatch):
    gear, trace = bench(pools, ring), []
    past = inner.FinalizeClock(0.0)  # (a finish that has no time left)
    assert inner.gap_step(search_of(gear, monkeypatch), past, 0.0, trace) is True
    assert trace[0][0].startswith("close the gap: short of Chaos resistance: Ring 1: ")
    assert inner.gap_step(search_of(gear, monkeypatch), past, 0.0, trace) is False and len(trace) == 1
    monkeypatch.setattr(gap, "ON", False)
    assert inner.gap_step(search_of(bench(pools, ring), monkeypatch), past, 0.0, trace) is False


def test_the_finish_keeps_a_build_no_trade_helps(pools, ring, monkeypatch):
    gear, trace = bench(pools, ring, left=0.0), []
    before = dict(gear.build.equipped)
    assert inner.gap_step(search_of(gear, monkeypatch), inner.FinalizeClock(None), 0.0, trace) is False
    assert gear.build.equipped == before and "no trade of one line met it" in trace[0][0]


def test_the_rebuild_keeps_its_own_switch(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_CLOSE_GAP, raising=False)
    gear = Gear.__new__(Gear)
    gear.build = SimpleNamespace(stats=None)
    assert gear.close_gap(1e18) is False and gear_module.close_gap_on() is False
