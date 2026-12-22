"""PERF192 row 2 / 5: finalize holds the build to what the character can use before anything measures it
(POE2_FINALIZE_USABLE_FIRST=1), and settles what it delivers past the hard end too (POE2_SEARCH_DELIVER_AT_REST=always).
Both OFF by default."""
from __future__ import annotations

import inspect

import pytest

from builder.search import inner
from tests.test_searchb45_deliver_at_rest import Hard, Search


def test_both_are_off_by_default(monkeypatch):
    monkeypatch.delenv("POE2_FINALIZE_USABLE_FIRST", raising=False)
    monkeypatch.delenv("POE2_SEARCH_DELIVER_AT_REST", raising=False)
    assert not inner.usable_first_on() and not inner.deliver_late_on()
    s = Search(100.0, 150.0)
    assert inner.deliver_at_rest(s, Hard(-300.0), each=3.0)["to"] == 100.0 and s.n == 0


def test_the_build_is_made_usable_before_the_first_press_round_and_again_at_the_end():
    text = inspect.getsource(inner.finalize_task)
    first = text.index("if usable_first_on() and usable_gems.fit(search):")
    assert text.index("search.load(state)") < first < text.index('search.step("press rates", search.press_round, press_first_end(')
    assert text.index('trace.append(["weighed"') > first
    assert text.rindex("if usable_gems.fit(search):") > text.index("finish_to_rest(search, finished_pass")


def test_past_the_hard_end_the_delivered_state_still_settles(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_DELIVER_AT_REST", "always")
    s = Search(131_570.0, 130_609.0, 130_609.0)
    rest = inner.deliver_at_rest(s, Hard(-700.0), each=3.0, weigh=60.0)
    assert rest["rested"] and not rest["weighed"] and rest["to"] == 130_609.0 and s.n == 2 and not s.weighed
    assert inner.rest_entry(rest, None)["label"] == "Settled to rest at the end"


def test_past_the_hard_end_it_stops_after_two_settles_and_keeps_the_lowest(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_DELIVER_AT_REST", "always")
    s = Search(100.0, 90.0, 95.0, 120.0, 130.0)
    rest = inner.deliver_at_rest(s, Hard(-1.0), each=3.0)
    assert not rest["rested"] and rest["cut"] and rest["readings"] == [100.0, 90.0, 95.0] and rest["to"] == 90.0
    assert inner.rest_row(rest).startswith("not settled to rest: the run's time limit (DPS 100 -> 90 -> 95; 90 delivered")


@pytest.mark.parametrize("value", ["1", "always"])
def test_inside_the_hard_end_nothing_changes(monkeypatch, value):
    monkeypatch.setenv("POE2_SEARCH_DELIVER_AT_REST", value)
    s = Search(100.0, 120.0, 90.0, 120.0, 90.5)
    rest = inner.deliver_at_rest(s, Hard(1e6))
    assert not rest["rested"] and not rest["cut"] and s.restored == [2] and rest["to"] == 90.0


def test_the_promise_keeps_the_pressed_state_until_an_exact_reading_replaces_it(monkeypatch):
    """Row 5: a cut finish hands back the last state whose press rates were chosen. The state before the exact weighing stands
    until that weighing, whose reading then counts even when it is the lower one; below the weighed start, the start."""
    from tests.test_perf191_promise import _promise, _search

    def marks(played, pressed=None):
        search = _search(5.0)
        promise, _ = _promise(monkeypatch, search, end_in=100.0)
        promise.mark("weighed")
        search.build.evaluate(played)
        promise.mark(inner.PROMISE_PLAYED, exact=False)
        if pressed is not None:
            search.build.evaluate(pressed)
            promise.mark(inner.PROMISE_PRESSED)
        return promise.best["label"], promise.best["score"]

    assert marks(6.0) == (inner.PROMISE_PLAYED, 6.0)
    assert marks(4.0) == ("weighed", 5.0)
    assert marks(6.0, 5.9) == (inner.PROMISE_PRESSED, 5.9)  # (never the unweighed reading once there is an exact one)
    assert marks(6.0, 4.9) == ("weighed", 5.0)
    src = inspect.getsource(inner.finalize_task)
    assert (src.index('with promise.stop("granted presses")') < src.index("promise.mark(PROMISE_PLAYED, exact=False)")
            < src.index('promise.go("flask charges")'))


def test_a_second_guide_reading_runs_only_when_it_fits(monkeypatch):
    """(from SEARCHB36's 0676f65e6) the first reading's own seconds are what the second is expected to take."""
    now = [0.0]
    monkeypatch.setattr(inner.clock, "now", lambda: now[0])
    asked = []

    class Clock:
        def past(self, ahead=0.0):
            asked.append(ahead)
            return True

        def cut(self, *args):
            asked.append(args[1])

    from types import SimpleNamespace
    build = SimpleNamespace(score=5.0, stats={}, snapshot=lambda: 5.0, objective=SimpleNamespace(dps=lambda stats: 100.0))
    build.restore = lambda snap: setattr(build, "score", snap)

    def rows(search, fresh_base=None):
        now[0] += 40.0
        build.score = 4.0
        return ["row"], []

    monkeypatch.setattr(inner, "_guide_rows", rows)
    assert inner.guide_on_delivered(SimpleNamespace(build=build), [], Clock()) == (["row"], [])
    assert asked == [40.0, "play guide"] and build.score == 5.0 and now[0] == 40.0
