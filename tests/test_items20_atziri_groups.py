"""ITEMS20: Atziri's Splendour picks one Soul Core slot line (group 1) and one defence line (group 2); the search saw only
PoB's pair (Helmet + Armour/Evasion/Energy Shield). pool_uniques._trial_groups scores every pair. Pure: no PoB (a fake
gear reading the lines PoB applies, rares.active_lines)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import pool_uniques
from builder.search.context import ItemOption
from builder.search.pool_uniques import ATZIRI, group_choices, trial, with_groups
from builder.search.rares import active_lines


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_POOL_UNIQUES", raising=False)


def atziri_raw() -> str:
    from builder.data import GameData
    from builder.search import items10

    u = next(u for u in GameData().uniques if u["name"] == ATZIRI)
    return (items10.unique_10(u) or u)["raw"]


def test_the_two_groups_and_their_selections(rules10):
    selected, groups, names = group_choices(atziri_raw())
    assert selected == {1: 1, 2: 5}
    assert sorted(groups[1]) == [1, 2, 3, 4] and sorted(groups[2]) == [5, 6, 7, 8, 9, 10, 11]
    lines = active_lines(with_groups(atziri_raw(), {1: 3, 2: 8}))
    assert "This item gains bonuses from Socketed Soul Cores as though it was also Boots" in lines
    assert any(l.endswith("% increased Energy Shield") for l in lines)
    assert not any("as though it was also a Helmet" in l or "Armour, Evasion and Energy Shield" in l for l in lines)
    assert group_choices("Some Unique\nVariant: A\nVariant: B\n{variant:1}x\n{variant:2}y") is None


class FakeGear:
    """Scores the active lines: Boots slot 2, Gloves 1, Energy Shield line 3, others 0."""

    def __init__(self, options):
        self.ctx = SimpleNamespace(data=SimpleNamespace(uniques=[]))
        self.build = SimpleNamespace(score=50.0)
        self._options, self.lam = options, 0.0
        self.calls = 0

    def options(self, slot):
        return self._options

    def left_for(self, slot):
        return 1000.0

    def adjusted(self, score, option):
        return score

    def deltas(self, slot, raws):
        self.calls += 1
        worth = {"also Boots": 2.0, "also Gloves": 1.0, "% increased Energy Shield": 3.0}
        return [(50.0 + sum(v for l in active_lines(r) for k, v in worth.items() if l.endswith(k)), {}) for r in raws]


def test_the_trial_takes_the_best_pair_in_one_batch(rules10):
    plain = ItemOption(ATZIRI, "Sacrificial Regalia", "Body Armour", None, atziri_raw(), True, 50.0, "high", 65)
    held = ItemOption("Some Armour", "Sacrificial Regalia", "Body Armour", None, "Some Armour\nSacrificial Regalia",
                      True, 1.0, "high", 65)
    gear = FakeGear([held, plain])
    out = trial(gear, "Body Armour", held, deadline=float("inf"))
    assert out.name == ATZIRI and out.variants == ("Boots", "Energy Shield") and gear.calls == 1
    assert "Selected Variant Group: 1=3" in out.raw.splitlines() and "Selected Variant Group: 2=8" in out.raw.splitlines()
    assert out.version.startswith(pool_uniques.ONE_OF_LABEL) and out.confidence == "estimate (LOW)"


def test_off_under_0_5(rules10, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    plain = ItemOption(ATZIRI, "Sacrificial Regalia", "Body Armour", None, atziri_raw(), True, 50.0, "high", 65)
    held = ItemOption("Some Armour", "Sacrificial Regalia", "Body Armour", None, "x", True, 1.0, "high", 65)
    assert trial(FakeGear([held, plain]), "Body Armour", held, deadline=float("inf")) is held
