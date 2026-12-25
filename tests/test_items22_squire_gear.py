"""ITEMS22 (16 Dec 2026; the manager 23:03, RESEARCH119 V2: Summon Squire's panel has six gear slots): the search buys the
Squire its OWN gloves (Gear.squire_gear_round), scored with the gloves' mods on the Squire's skills (bridge.setSquireGear /
squireGearDeltas), priced, kept apart from your own gear, and put back in the bridge after every loadXml (PoB's XML
doesn't hold them). Pure: stubbed Build / Gear. Real PoB: the probe in the ITEMS22 report."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import gear as gear_mod
from builder.search.context import ItemOption
from builder.search.inner import squire_gear_rows
from builder.search.state import Build


def _group(*names, enabled=True, support=()):
    return {"enabled": enabled, "gems": [{"name": n, "support": n in support, "enabled": True} for n in names]}


def test_squire_in():
    assert gear_mod.squire_in([_group("Summon Squire", "Shield Charge")])
    assert not gear_mod.squire_in([_group("Summon Squire")])  # (no skill for it to use)
    assert not gear_mod.squire_in([_group("Summon Squire", "Brutality", support=("Brutality",))])
    assert not gear_mod.squire_in([_group("Summon Squire", "Shield Charge", enabled=False)])
    assert not gear_mod.squire_in([_group("Shield Charge")])


def _option(name="Rare Gloves", price=2.0, raw="GLOVES A"):
    return ItemOption(name, "Ornate Gauntlets", "Gloves", None, raw, False, price, "estimate", 1, rare=True,
                      affixes=("10% increased Attack Speed",))


class FakeBuild:
    def __init__(self, groups, scores):
        self._groups, self.scores, self.squire_gear, self.sets, self.cases = groups, scores, {}, [], []
        self.spent = lambda: 0.0

    def groups(self):
        return self._groups

    def squire_gear_deltas(self, slot, raws):
        self.cases.append((slot, list(raws)))
        return [(self.scores.get(raw, 0.0), {}) for raw in raws]

    def set_squire_gear(self, slot, option):
        self.sets.append((slot, option))
        self.score = self.scores.get(option.raw, 0.0) if option else 0.0
        if option is None:
            self.squire_gear.pop(slot, None)
        else:
            self.squire_gear[slot] = option


def _gear(build, built):
    g = object.__new__(gear_mod.Gear)
    g.build, g.lam, g.resolve = build, 0.1, None
    g.ctx = SimpleNamespace(budget=math.inf, bases_by_name={}, gems={}, compiled=None, request=None)
    g.options = lambda slot: []
    g.ctx.data, g.ctx.item_options, g.ctx.level = SimpleNamespace(bases=[]), {}, 90
    # (SQUIRE2, U144: every slot of his gets a round now, tests/test_squire2_gear.py; here his gloves)
    g._build_rare = lambda slot, deadline: None if slot != "Gloves" else built(g, slot) if callable(built) else built
    return g


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_SQUIRE_GEAR", raising=False)
    if not rules10.on():
        pytest.skip("1.0 rules only")


def test_round_keeps_gloves_that_beat_none_after_price():
    build = FakeBuild([_group("Summon Squire", "Shield Charge")], {None: 10.0, "GLOVES A": 10.5})
    g = _gear(build, _option())
    assert g.squire_gear_round(math.inf)
    slot, kept = build.sets[-1]
    assert slot == "Gloves" and kept.name == "Squire's Rare Gloves" and kept.price == 2.0
    assert build.cases[-1] == ("Gloves", [None, "GLOVES A"])  # (scored against none: the Squire had no gloves)


def test_round_skips_gloves_not_worth_their_price():
    build = FakeBuild([_group("Summon Squire", "Shield Charge")], {None: 10.0, "GLOVES A": 10.1})
    assert not _gear(build, _option(price=5.0)).squire_gear_round(math.inf)  # (0.1 gain < 0.1 x 5 price)
    assert build.sets == []


def test_round_takes_gloves_off_without_a_squire_and_honours_the_switch(monkeypatch):
    build = FakeBuild([_group("Shield Charge")], {})
    build.squire_gear["Gloves"] = _option()
    assert not _gear(build, None).squire_gear_round(math.inf)
    assert build.sets == [("Gloves", None)] and build.squire_gear == {}
    monkeypatch.setenv("POE2_SEARCH_SQUIRE_GEAR", "0")
    build = FakeBuild([_group("Summon Squire", "Shield Charge")], {None: 0.0, "GLOVES A": 9.0})
    assert not _gear(build, _option()).squire_gear_round(math.inf) and build.sets == []


def test_build_rare_scores_through_the_squire_while_the_round_runs():
    build = FakeBuild([_group("Summon Squire", "Shield Charge")], {None: 1.0, "GLOVES A": 5.0, "X": 7.0})
    build.spent = lambda: 3.0
    seen = {}

    def built(g, slot):  # (what _build_rare sees mid-round: its what-ifs, budget and restrictions are the Squire's)
        seen["deltas"] = g.deltas(slot, ["X"])
        seen["left"] = g.left_for(slot)
        seen["restriction"] = g.restriction(slot)
        return _option()

    g = _gear(build, built)
    g.ctx.budget = 10.0
    g.squire_gear_round(math.inf)
    assert seen == {"deltas": [(7.0, {})], "left": 7.0, "restriction": None}
    assert getattr(g, "_squire_slot", None) is None  # (your own Gloves scored as before after the round)


def test_load_puts_the_squire_gear_back():
    calls = []
    b = object.__new__(Build)
    b._stonefist = None
    b.squire_gear = {"Gloves": _option(raw="GLOVES A")}
    b._has_stonefist = lambda: False
    b._dispatch = lambda method, kwargs: calls.append((method, kwargs)) or {}
    b.call("loadXml", xml="<x/>")
    assert calls == [("loadXml", {"xml": "<x/>"}), ("setSquireGear", {"slot": "Gloves", "raw": "GLOVES A", "fields": []})]


def test_result_row():
    rows = squire_gear_rows(SimpleNamespace(squire_gear={"Gloves": _option()}))
    assert rows[0]["label"] == "Squire's Gloves*" and rows[0]["value"] == "Ornate Gauntlets (2 div)"
    assert "Skills Panel" in rows[0]["basis"] and "10% increased Attack Speed" in rows[0]["basis"]
    assert squire_gear_rows(SimpleNamespace()) == []
