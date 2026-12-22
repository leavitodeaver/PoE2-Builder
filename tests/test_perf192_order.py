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
