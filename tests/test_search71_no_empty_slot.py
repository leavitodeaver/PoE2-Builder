"""(SEARCH71; COV80 bt6 (y)) A delivered build never has an empty gear slot: Gear.bare_fill."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gear as gear_mod
from builder.search.gear import Gear


class FakeObjective:
    def __init__(self, build):
        self.build = build

    def deficits(self, stats):
        return [("Str requirement", 0.5, True)] if stats.get("short_str") else []

    def dps(self, stats):
        return stats.get("dps", 100.0)


def make(options, budget=10.0, spent=10.0, restriction=None):
    build = SimpleNamespace(equipped={"Helmet": "worn"}, locked_slots=set(), score=1.0, stats={"dps": 100.0},
                            spent=lambda: spent)
    build.objective = FakeObjective(build)
    puts = []

    def put(slot, option):
        puts.append((slot, option and option.name))
        if option is None:
            build.equipped.pop(slot, None)
            build.stats = {"dps": 100.0}
        else:
            build.equipped[slot] = option
            build.stats = dict(option.stats)

    g = SimpleNamespace(build=build, slots=["Helmet", "Ring 1", "Flask 1"], ctx=SimpleNamespace(budget=budget),
                        restriction=lambda slot: restriction, candidates=lambda slot: list(options),
                        allowed=lambda slot, o: True, left_for=lambda slot: 0.0,
                        deltas=lambda slot, raws: [(o.score, o.stats) for o in options],
                        adjusted=lambda score, o: score, put=put, settle=lambda: None)
    return g, puts


def opt(name, score, price=0.0, **stats):
    return SimpleNamespace(name=name, score=score, price=price, raw=name, stats={"dps": 100.0, **stats})


def test_an_empty_slot_gets_the_best_bare_item_even_if_it_raises_nothing():
    g, puts = make([opt("Iron Ring", 0.99), opt("Ruby Ring", 0.995)])
    rows = Gear.bare_fill(g)
    assert [r["name"] for r in rows] == ["Ruby Ring"] and rows[0]["bare"]
    assert g.build.equipped["Ring 1"].name == "Ruby Ring" and "Flask 1" not in g.build.equipped
    assert g.empty_left == {}


def test_an_item_adding_a_game_limit_shortfall_is_never_put():
    g, _ = make([opt("Heavy Ring", 1.2, short_str=True), opt("Iron Ring", 0.99)])
    Gear.bare_fill(g)
    assert g.build.equipped["Ring 1"].name == "Iron Ring"
    g, _ = make([opt("Heavy Ring", 1.2, short_str=True)])
    Gear.bare_fill(g)
    assert "Ring 1" not in g.build.equipped and "attribute" in g.empty_left["Ring 1"]


def test_no_option_or_a_kept_empty_slot_is_said_or_skipped():
    g, _ = make([])
    Gear.bare_fill(g)
    assert "budget" in g.empty_left["Ring 1"]
    g, puts = make([opt("Iron Ring", 0.99)], restriction="empty")
    Gear.bare_fill(g)
    assert puts == [] and g.empty_left == {}


def test_the_switch(monkeypatch):
    assert gear_mod.NO_EMPTY_SLOT is True
