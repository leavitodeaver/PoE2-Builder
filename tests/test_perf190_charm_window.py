"""PERF190 for TRAIN188 (AUDIT106's FIX REQUEST 20 Dec 05:36): perf-186's charm advice window (PERF189) merged with
ROLES8's two rounds. The advice, the charge sources and the weakness charms share one window that ends where the steps
after them still fit, each its share by its own seconds; the ROLES8 rounds' tries stop at their window like the
advice's. Stand-ins: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import charm_feed, inner
from builder.search.state import OutOfTime


class _Hard:
    def __init__(self, end):
        self.end = end

    def before(self, owe):
        return float("inf") if self.end is None else self.end - owe


def test_the_three_rounds_share_the_window_by_their_own_seconds(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: 1000.0)
    hard = _Hard(1000.0 + 100.0 + 30.0)  # (100 s left before the 30 s the steps after it owe)
    advice = inner.charm_window(hard, 30.0, "advice")
    assert advice == pytest.approx(1000.0 + 100.0 * 180 / 600)  # (180 of the 600 s the three ask)
    assert inner.charm_window(hard, 30.0, "sources") == pytest.approx(1000.0 + 100.0 * 180 / 420)
    assert inner.charm_window(hard, 30.0, "weakness") == pytest.approx(1000.0 + 100.0)  # (the last: all that's left)
    monkeypatch.setattr(clock, "now", lambda: 1129.0)  # (past hard.before(owe): no window, never a negative one)
    assert inner.charm_window(hard, 30.0, "sources") == 1129.0


def test_with_time_to_spare_or_no_hard_end_each_round_keeps_its_own_seconds(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: 0.0)
    for name, own in (("advice", charm_feed.CHARM_ADVICE_SECONDS), ("sources", charm_feed.CHARGE_SOURCE_SECONDS),
                      ("weakness", charm_feed.WEAKNESS_SECONDS)):
        assert inner.charm_window(_Hard(None), 30.0, name) == own  # (as t187: now + its own seconds)
        assert inner.charm_window(_Hard(1e6), 30.0, name) == own  # (a far hard end: its own seconds, not more)


def test_a_try_cut_by_its_window_says_so_and_keeps_the_outer_stop():
    build = SimpleNamespace(stop_at=None, stopped=True)
    seen = {}

    def put():
        seen["stop"] = build.stop_at
        raise OutOfTime()

    assert charm_feed.stopped_try(build, 50.0, put) is False
    assert seen["stop"] == 50.0 + charm_feed.CHARM_ADVICE_GRACE and build.stop_at is None and build.stopped is False
    build.stop_at = 20.0  # (an earlier outer stop wins, and comes back after)
    assert charm_feed.stopped_try(build, 50.0, lambda: seen.__setitem__("stop", build.stop_at)) is True
    assert seen["stop"] == 20.0 and build.stop_at == 20.0


def test_the_roles8_rounds_run_their_tries_under_the_window():
    import inspect

    for fn in (charm_feed.charge_source_round, charm_feed.weakness_round):
        src = inspect.getsource(fn)
        assert "stopped_try(build, deadline, put)" in src and "time ran out during this" in src
    step = inspect.getsource(inner.charm_advice_step)
    assert step.index('charm_window(hard, owe, "advice")') < step.index('charm_window(hard, owe, "sources")') \
        < step.index('charm_window(hard, owe, "weakness")')
    assert "charm charges " in step and "its window ended at" in step  # (ROLES7's row, PERF189's cut note)
