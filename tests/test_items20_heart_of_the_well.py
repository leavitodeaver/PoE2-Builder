"""ITEMS20: Heart of the Well's four lines (two "Prefix ..." and two "Suffix ..." variants, as PoB's own text selects)
are chosen per build: pool_uniques.sided_best, used by jewels.Jewels.version. Before, the search saw PoB's four lines
only. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import pool_uniques
from builder.search.context import ItemOption
from builder.search.pool_uniques import HEART, sided_best
from builder.search.radius import variants_of


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_POOL_UNIQUES", raising=False)


def heart_raw() -> str:
    from builder.data import GameData
    from builder.search import items10

    u = next(u for u in GameData().uniques if u["name"] == HEART)
    return (items10.unique_10(u) or u)["raw"]


def worth(raws):
    """Attack Speed and Cooldown lines pay; everything else 0."""
    return [sum(3.0 if "Attack Speed" in r else 2.0 if "Cooldown Recovery" in r else 0.0 for r in [raw]) for raw in raws]


def test_pobs_text_is_two_prefixes_and_two_suffixes(rules10):
    v = variants_of(heart_raw())
    assert len(v.slots) == 4
    assert [v.names[i - 1].split()[0] for i in v.selected] == ["Prefix", "Prefix", "Suffix", "Suffix"]


def test_the_best_two_of_each_side(rules10, monkeypatch):
    raw = heart_raw()
    v = variants_of(raw)
    choice = sided_best(HEART, raw, worth)
    names = [v.names[i - 1] for i in choice]
    assert [n.split()[0] for n in names] == ["Prefix", "Prefix", "Suffix", "Suffix"] and len(set(choice)) == 4
    assert "Prefix Attack Speed Percent If Rare Or Unique Enemy Nearby" in names
    assert "Suffix Increased Attack Speed" in names
    # (ITEMS21, AUDIT99 A67-383) Cooldown Recovery is on both sides but ONE ModFamily: taken once, on the side its
    # best single falls (the prefix: singles are scored prefixes first, ties keep that order)
    assert sum("Cooldown Recovery" in n for n in names) == 1 and "Cooldown Recovery" in " ".join(names[:2])
    assert sided_best("Some Jewel", raw, worth) is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert sided_best(HEART, raw, worth) is None


def test_the_jewel_code_offers_the_chosen_lines(rules10):
    from builder.search.jewels import Jewels

    raw = heart_raw()
    option = ItemOption(HEART, "Diamond", "Jewel", None, raw, True, 2.0, "high", 0)
    jewels = Jewels.__new__(Jewels)
    jewels.versions, jewels.full_rounds = {}, 1
    jewels.ctx = SimpleNamespace(ssf=False, unique_versions=None)
    jewels.traits = lambda options: [{} for _ in options]
    jewels.build = SimpleNamespace(item_deltas=lambda cases: [(s, {}) for s in worth([c["raw"] for c in cases])])
    out = jewels.version("Jewel 1", option, deadline=float("inf"))
    v = variants_of(out.raw)
    assert out.variants == v.label(v.selected) and out.variants != variants_of(raw).label(variants_of(raw).selected)
    assert "Suffix Increased Attack Speed" in out.variants and out.confidence == "low"
    assert "price UNKNOWN" in out.price_note
