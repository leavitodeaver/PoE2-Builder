"""ITEMS19 (the manager 07:03 pool sweep): The Unborn Lich carries ONE of its six desecrated pairs (live trade, 16 Dec:
10 of 10 fetched), where PoB's text fixes FOUR (an OVERCOUNT). The search offers it with no pair and
pool_uniques.trial chooses the one the build wants. Pure: no PoB (a fake gear)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import pool_uniques
from builder.search.context import ItemOption
from builder.search.pool_uniques import LICH, POOLS_10, plain_raw, pool, trial


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_POOL_UNIQUES", raising=False)


def lich_raw() -> str:
    from builder.data import GameData
    from builder.search import items10

    return items10.unique_10(next(u for u in GameData().uniques if u["name"] == LICH))["raw"]


def test_the_plain_offer_has_no_pair_and_keeps_its_fixed_lines(rules10, monkeypatch):
    raw = lich_raw()
    lines = plain_raw(LICH, raw).splitlines()
    assert not any("{desecrated}" in line for line in lines)
    assert "(60-80)% increased Desecrated Modifier magnitudes" in lines
    assert "Grants Skill: Level (1-20) Feast of Flesh" in lines
    assert sum("{desecrated}" in line for line in raw.splitlines() if "{variant:" in line) >= 8  # (PoB's text: pairs)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert plain_raw(LICH, raw) == raw


def test_the_pool_is_the_six_pairs_one_per_item(rules10):
    mods = pool(LICH, lich_raw())
    assert [name for name, _ in mods] == list(POOLS_10[LICH].only) and POOLS_10[LICH].count == 1
    assert all(len(lines) == 2 for _, lines in mods)


class FakeGear:
    """Scores the staff by its pair: Chaos Damage and Curse 4, Spirit 2, others 0."""

    def __init__(self, options):
        self.ctx = SimpleNamespace(data=SimpleNamespace(uniques=[{"name": LICH, "raw": lich_raw()}]))
        self.build = SimpleNamespace(score=50.0)
        self._options, self.lam = options, 0.0

    def options(self, slot):
        return self._options

    def left_for(self, slot):
        return 1000.0

    def adjusted(self, score, option):
        return score

    def deltas(self, slot, raws):
        worth = {"to Chaos Resistance": 4.0, "to Spirit": 2.0}
        return [(50.0 + sum(v for line in r.splitlines() for k, v in worth.items() if k in line), {}) for r in raws]


def test_the_trial_picks_one_pair(rules10):
    plain = ItemOption(LICH, "Ravenous Staff", "Staff", None, plain_raw(LICH, lich_raw()), True, 3.0, "high", 65)
    held = ItemOption("Some Staff", "Ravenous Staff", "Staff", None, "Some Staff\nRavenous Staff", True, 1.0, "high", 65)
    out = trial(FakeGear([held, plain]), "Weapon 1", held, deadline=float("inf"))
    assert out.name == LICH and out.variants == ("Chaos Damage and Curse",)
    assert sum("{desecrated}" in line for line in out.raw.splitlines()) == 2
    assert out.version.startswith(pool_uniques.LABEL) and out.confidence == "estimate (LOW)"
