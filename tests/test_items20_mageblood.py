"""ITEMS20: Mageblood's four Mage's Legacies are chosen per build (PoB's text fixes Amethyst / Basalt / Bismuth / Diamond),
the same Legacy allowed in more than one selection, as PoB counts duplicates from the selections (Item.lua
GetModLineVariantCount). Pure: no PoB (a fake gear scoring the selections)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import pool_uniques
from builder.search.context import ItemOption
from builder.search.pool_uniques import MAGEBLOOD, select_label, select_text, trial
from builder.search.radius import variants_of


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_POOL_UNIQUES", raising=False)


def mageblood_raw() -> str:
    from builder.data import GameData
    from builder.search import items10

    return items10.unique_10(next(u for u in GameData().uniques if u["name"] == MAGEBLOOD))["raw"]


def test_the_text_selects_four_and_allows_duplicates(rules10):
    raw = mageblood_raw()
    variants, text = select_text(MAGEBLOOD, raw)
    assert len(variants.slots) == 4 and len(variants.usable) == 14
    ruby = variants.names.index("Legacy of Ruby") + 1
    copy = variants_of(text((ruby, ruby, ruby, 1)))
    assert copy.selected == (ruby, ruby, ruby, 1) and "Allow Duplicate Variants: true" in text((1, 1, 1, 1))
    assert select_label(variants, (ruby, 1, ruby, ruby)) == ("Legacy of Amethyst", "Legacy of Ruby x3")
    assert select_text(MAGEBLOOD, raw.replace("Allow Duplicate Variants: true\n", "")) is None


WORTH = {"Legacy of Ruby": 3.0, "Legacy of Jade": 2.8}


class FakeGear:
    """Scores the belt's selections: each Legacy's worth x (1 + 0.4 per duplicate); others 0."""

    def __init__(self, options):
        self.ctx = SimpleNamespace(data=SimpleNamespace(uniques=[]))
        self.build = SimpleNamespace(score=50.0)
        self._options, self.lam = options, 0.0
        self.batches = 0

    def options(self, slot):
        return self._options

    def left_for(self, slot):
        return 1000.0

    def adjusted(self, score, option):
        return score

    def deltas(self, slot, raws):
        self.batches += 1
        out = []
        for r in raws:
            v = variants_of(r)
            names = list(v.label(v.selected)) if v else []
            out.append((50.0 + sum(w * (1 + 0.4 * (names.count(n) - 1)) for n, w in WORTH.items() if n in names), {}))
        return out


def test_the_trial_takes_duplicates_where_they_pay(rules10):
    raw = mageblood_raw()
    plain = ItemOption(MAGEBLOOD, "Utility Belt", "Belt", None, raw, True, 300.0, "high", 65)
    held = ItemOption("Some Belt", "Utility Belt", "Belt", None, "Some Belt\nUtility Belt", True, 1.0, "high", 65)
    gear = FakeGear([held, plain])
    out = trial(gear, "Belt", held, deadline=float("inf"))
    # all-Ruby 6.6, then one Jade 8.2 (Ruby x3 + Jade), then a second Jade 8.12: not taken
    assert out.name == MAGEBLOOD and out.variants == ("Legacy of Jade", "Legacy of Ruby x3")
    assert sorted(variants_of(out.raw).label(variants_of(out.raw).selected)) == \
        ["Legacy of Jade"] + ["Legacy of Ruby"] * 3
    assert out.version.startswith(pool_uniques.LABEL) and out.confidence == "estimate (LOW)"
    assert gear.batches <= 2 + pool_uniques.SELECT_ROUNDS


def test_the_trial_keeps_the_held_item_when_nothing_gains(rules10):
    raw = mageblood_raw()
    plain = ItemOption(MAGEBLOOD, "Utility Belt", "Belt", None, raw, True, 300.0, "high", 65)
    held = ItemOption("Some Belt", "Utility Belt", "Belt", None, "Some Belt\nUtility Belt", True, 1.0, "high", 65)
    gear = FakeGear([held, plain])
    gear.deltas = lambda slot, raws: [(50.0, {}) for _ in raws]
    assert trial(gear, "Belt", held, deadline=float("inf")) is held
