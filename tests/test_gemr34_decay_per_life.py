"""GEMR34 (MECHR39's note FOR gem-10, an UNDERCOUNT): Rathpith Globe's 1.0 outcome "3% increased Decay inflicted per 100
maximum Life" (decay_inflicted_+%_per_100_max_life; PoB 1.0 doesn't read it, ITEMS28 POE2T33051) joins
preview.soul.decay_inflicted, the one reader of 'increased Decay inflicted': N x floor(Life / 100). Pure: a stand-in."""
from __future__ import annotations

import pytest

from builder.preview import soul


class Build:
    def __init__(self, lines, life=1250.0):
        self.lines, self.life = lines, life

    def call(self, what, **kw):
        if what == "sourceLines":
            return {"lines": [{"text": t} for t in self.lines]}
        if what == "stats":
            return {"Life": self.life}
        raise AssertionError(what)


def test_per_life_line_adds_n_per_full_hundred_life():
    total, how = soul.decay_inflicted(Build(["3% increased Decay inflicted per 100 maximum Life"], life=1250.0))
    assert total == pytest.approx(36.0)  # (12 full hundreds x 3%)
    assert "maximum-Life" in how


def test_it_sums_with_the_plain_line_and_reads_nothing_else():
    total, _ = soul.decay_inflicted(Build(["17% increased Decay inflicted",
                                           "3% increased Decay inflicted per 100 maximum Life",
                                           "7% increased Damage over Time per 100 maximum Life"], life=399.0))
    assert total == pytest.approx(17.0 + 9.0)


def test_no_per_life_line_asks_no_stats():
    total, how = soul.decay_inflicted(Build(["17% increased Decay inflicted"]))
    assert total == pytest.approx(17.0) and "maximum-Life" not in how
