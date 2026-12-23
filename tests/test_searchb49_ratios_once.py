"""SEARCHB49 (POE2T37372, THE USER's own request from their code): a line's first settle read each part-time effect, and the weighing right after it
read them all again on the same build, 381 processor s a time in a probe meant to last 24. No PoB."""
from __future__ import annotations

import pytest

from builder.search import inner
from builder.search.inner import Search
from tests.test_search54_uptime_rest import FLASKS, stand_in


def weighed(monkeypatch, on=True):
    monkeypatch.setattr(inner, "RATIOS_ONCE", on)
    search, objective = stand_in(monkeypatch, moves=[])
    read = []
    real = inner._without
    monkeypatch.setattr(inner, "_without", lambda s, var, *a: read.append(var) or real(s, var, *a))
    search.build.commits, search.build.restores, search.shape = 5, 0, "a"
    search.settle_shape = lambda: search.shape
    return search, objective, read


@pytest.mark.parametrize("on, reads", [(True, 2), (False, 4)])
def test_a_weighing_takes_the_settles_readings_of_the_same_build(monkeypatch, on, reads):
    search, objective, read = weighed(monkeypatch, on)
    Search.follow_uptimes(search)
    assert sorted(read) == sorted(FLASKS)
    Search.weigh_uptimes(search)
    assert len(read) == reads and search.uptime_cache["flaskSlot:Flask 1:A"][0] == pytest.approx(0.8)
    factor, rows = objective.uptime_factor, [(r["var"], r["ratio"]) for r in search.uptime_rows]
    Search.weigh_uptimes(search)
    assert len(read) == (2 if on else 6) and objective.uptime_factor == pytest.approx(factor)
    fresh, own, _ = weighed(monkeypatch, on)  # (the same numbers as a weighing that read them itself)
    Search.weigh_uptimes(fresh)
    assert factor == pytest.approx(own.uptime_factor) and rows == [(r["var"], pytest.approx(r["ratio"])) for r in fresh.uptime_rows]


@pytest.mark.parametrize("change", ["commit", "restore", "choice", "dps"])
def test_any_change_to_the_build_reads_them_again(monkeypatch, change):
    search, objective, read = weighed(monkeypatch)
    Search.follow_uptimes(search)
    if change == "commit":
        search.build.commits += 1
    elif change == "restore":
        search.build.restores += 1
    elif change == "choice":
        search.shape = "b"
    else:
        search.build.stats = {"D": search.build.stats["D"] * 1.01}
    Search.weigh_uptimes(search)
    assert len(read) == 4


def test_a_settle_that_read_only_some_of_them_is_no_reading_of_the_build(monkeypatch):
    search, objective, read = weighed(monkeypatch)
    search.uptime_cache = {"flaskSlot:Flask 1:A": (0.5, {})}  # (an older build's)
    Search.follow_uptimes(search)
    assert read == ["flaskSlot:Flask 2:B"]
    Search.weigh_uptimes(search)
    assert len(read) == 3 and search.uptime_cache["flaskSlot:Flask 1:A"][0] == pytest.approx(0.8)
