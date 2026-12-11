"""(SEARCHB24) POE2_SEARCH_CLOSE_GAP: a build a little short of its request floors gets each rare rebuilt with the missing
stat forced in; the try meeting every floor with the best score is kept. Pure: no PoB."""
from __future__ import annotations

import types

from builder.search import gear as gear_module
from builder.search.gear import Gear


def affix(*lines):
    return types.SimpleNamespace(lines=lines)


def test_off_by_default_and_no_step_added(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_CLOSE_GAP, raising=False)
    monkeypatch.delenv(gear_module.SWITCH_EXTRA_GEAR_PASS, raising=False)
    steps = [("gear", None, ())]
    assert gear_module.close_gap_on() is False
    assert gear_module.with_extra_gear_pass(steps, object(), 1.0, True) is steps


def test_on_the_step_ends_the_pass(monkeypatch):
    monkeypatch.setenv(gear_module.SWITCH_CLOSE_GAP, "1")
    monkeypatch.delenv(gear_module.SWITCH_EXTRA_GEAR_PASS, raising=False)
    fake = types.SimpleNamespace(close_gap=lambda d: True)
    steps = gear_module.with_extra_gear_pass([("gear", None, ())], fake, 5.0, False)
    assert [s[0] for s in steps] == ["gear", "close gap"] and steps[1][1](*steps[1][2]) is True


def test_gap_rules_map_floors_to_the_lines_that_carry_them():
    rules = gear_module.gap_rules([("Cold resistance", 0.01, False), ("Survive", 0.1, None)])
    assert len(rules) == 1
    assert rules[0](affix("+(41-45)% to Cold Resistance"))
    assert rules[0](affix("+12% to all Elemental Resistances"))
    assert rules[0](affix("+(13-17)% to Cold and Chaos Resistances"))
    assert not rules[0](affix("+40% to Fire Resistance"))
    assert not rules[0](affix("Damage Penetrates 10% Cold Resistance"))
    assert gear_module.gap_rules([("Int requirement", 0.01, True)]) is None  # (a game limit: not this step's)
    assert gear_module.gap_rules([("Some new floor", 0.01, False)]) is None  # (no line known: stands aside)


class FakeBuild:
    def __init__(self):
        self.equipped = {"Helmet": opt("old helmet"), "Boots": opt("old boots"), "Ring 1": opt("unique", unique=True)}
        self.locked_slots, self.stats = set(), {"x": 1}
        self.objective = types.SimpleNamespace(deficits=lambda stats: [("Cold resistance", 0.013, False)])
        self.results = {}  # item name -> (score, True if it carries the missing stat)
        self.base_short = 0.013

    @property
    def score(self):
        return sum(self.results.get(o.name, (0.0, 0.0))[0] for o in self.equipped.values() if o)

    @property
    def short(self):
        fixed = any(self.results.get(o.name, (0.0, False))[1] for o in self.equipped.values() if o)
        return 0.0 if fixed else self.base_short


def opt(name, unique=False):
    return types.SimpleNamespace(name=name, rare=not unique, unique=unique)


def fake_gear(monkeypatch, rebuilt):
    monkeypatch.setenv(gear_module.SWITCH_CLOSE_GAP, "1")
    gear = Gear.__new__(Gear)
    gear.build = FakeBuild()
    gear.slots = {s: None for s in ("Helmet", "Boots", "Ring 1", "Flask 1")}
    monkeypatch.setattr(gear_module, "shortfall_of", lambda build: build.short)
    gear.asked = []

    def build_rare(slot, deadline, required=None):
        gear.asked.append(slot)
        return rebuilt.get(slot)
    gear.build_rare, gear.allowed, gear.settle = build_rare, lambda slot, o: True, lambda: None

    def put(slot, option):
        gear.build.equipped[slot] = option
    gear.put = put
    return gear


def test_keeps_the_try_that_meets_every_floor_with_the_best_score(monkeypatch):
    helmet, boots = opt("res helmet"), opt("res boots")
    gear = fake_gear(monkeypatch, {"Helmet": helmet, "Boots": boots})
    gear.build.results = {"old helmet": (5.0, False), "old boots": (5.0, False), "res helmet": (4.0, True),
                          "res boots": (4.5, True), "unique": (1.0, False)}
    assert gear.close_gap(1e18) is True
    assert gear.asked == ["Helmet", "Boots"]  # (rares only: not the unique ring, not a flask)
    assert gear.build.equipped["Boots"] is boots and gear.build.equipped["Helmet"].name == "old helmet"


def test_puts_everything_back_when_no_try_meets_the_floors(monkeypatch):
    gear = fake_gear(monkeypatch, {"Helmet": opt("weak helmet")})
    gear.build.results = {"old helmet": (5.0, False), "old boots": (5.0, False), "weak helmet": (6.0, False)}
    assert gear.close_gap(1e18) is False
    assert gear.build.equipped["Helmet"].name == "old helmet"


def test_stands_aside_when_far_short_or_floors_met(monkeypatch):
    gear = fake_gear(monkeypatch, {"Helmet": opt("res helmet")})
    gear.build.base_short = 0.5  # (far short: not "a little")
    assert gear.close_gap(1e18) is False and gear.asked == []
    gear.build.base_short = 0.0  # (floors met)
    assert gear.close_gap(1e18) is False and gear.asked == []
