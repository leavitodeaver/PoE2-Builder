"""SEARCHB51 (AUDIT96's A67-586 and A67-587): the main skill never goes out without a support because the clock ran out while its first set was
settling, and a finish never goes out with a tree it freed and had no time to fill. Pure: stand-ins for the build, the supports and the
tree under the finish's own Search.step and kept_stop, on a clock the stand-ins move."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import inner, last_look
from builder.search.state import OutOfTime
from tests.test_searchb49_first_fill import Build as SupportBuild
from tests.test_searchb49_first_fill import stand_in


@pytest.fixture
def at(monkeypatch):
    now = {"now": 1000.0}
    monkeypatch.setattr(clock, "now", lambda: now["now"])
    monkeypatch.delenv("POE2_SEARCH_COARSE_FILL", raising=False)
    monkeypatch.setattr(inner, "KEPT_SETTLE", False)
    return now


class Stopped:
    """Build.tick's stop: once, at the first reading after stop_at."""

    stop_at, stopped, evals, phase = None, False, 0, ""
    objective = SimpleNamespace(deficits=lambda stats: [], full=False)
    stats: dict = {}

    def tick(self):
        if self.stop_at is not None and clock.now() > self.stop_at:
            self.stop_at, self.stopped = None, True
            raise OutOfTime()


def a_search(build, **parts):
    search = SimpleNamespace(build=build, timing={}, overrun={}, deadline=None, task_steps=0, **parts)
    search.step = lambda phase, fn, *args: inner.Search.step(search, phase, fn, *args)
    return search


# A skill without a support (A67-586) ---------------------------------------------------------------------------------------------------


class Skill(Stopped, SupportBuild):
    """The main group: a batch of what-ifs takes 1 s, a set put in and settled `settle` s, and the stop is read at its end."""

    def __init__(self, at, settle, **kwargs):
        self.at, self.settle_seconds = at, settle
        super().__init__(**kwargs)

    def gem_deltas(self, cases, skip_ehp=True):
        self.at["now"] += 1.0
        self.tick()
        return super().gem_deltas(cases, skip_ehp)

    def snapshot(self):
        return {**super().snapshot(), "score": self.score}

    def restore(self, snap):
        self.put(snap["names"])


def a_skill(at, settle, clash=(), names=("Ice Shot",), options=("A II", "B", "C", "D")):
    build = Skill(at, settle, names=names, clash=clash)
    gems = stand_in(build, options=options)
    put = gems.commit

    def commit(index, names, group=None, resolve=True):
        put(index, names, group, resolve)
        at["now"] += build.settle_seconds
        build.tick()

    gems.commit = commit
    gems.socket_use = lambda group, meta: ([g["name"] for g in group["gems"]], 1, 6 - len(group["gems"]))
    return a_search(build, gems=gems), build


def held(build):
    return [g["name"] for g in build.group["gems"][1:]]


@pytest.mark.parametrize("settle", [9.0, 30.0, 90.0])
def test_a_bare_skill_keeps_its_first_set_though_the_window_ends_while_it_settles(at, settle):
    """(POE2T37644, "One target, coarse forms": the window's stop threw the set away, and the skill went out with five open sockets)"""
    search, build = a_skill(at, settle)
    trace = []
    assert inner.bare_supports_round(search, trace) is True
    assert held(build) == ["A II", "B", "C", "D"] and trace[0][0].startswith("bare supports (Ice Shot, 1 socket(s) still open")
    assert build.stop_at is None


def test_a_stop_that_is_already_armed_doesnt_end_it_either(at):
    """(as the finish's own hard end is; it is armed again for what comes after)"""
    search, build = a_skill(at, 30.0)
    build.stop_at = at["now"] + 5
    assert inner.bare_supports_round(search, []) is True
    assert held(build) == ["A II", "B", "C", "D"] and build.stop_at == 1005.0


def test_the_last_look_tries_all_three_sizes_for_a_bare_skill(at):
    """Together they hurt, and so do the best two (the clash): the best one stays, however late it is."""
    search, build = a_skill(at, 30.0, clash=(("A II", "B"),))
    assert inner.bare_supports_round(search, [], last=True) is True
    assert build.commits == [["A II", "B", "C", "D"], ["A II", "B"], ["A II"]] and held(build) == ["A II"]


def test_nothing_that_helps_leaves_it_bare(at):
    search, build = a_skill(at, 5.0, options=("Dead", "Harm"))
    assert inner.bare_supports_round(search, [], last=True) is False and held(build) == [] and not build.commits


@pytest.mark.parametrize("last, swept, filled", [(False, False, True), (True, False, False), (False, True, False)])
def test_a_skill_that_holds_a_support_has_its_window_as_before(at, last, swept, filled):
    search, build = a_skill(at, 1.0, names=("Ice Shot", "E"))
    assert inner.bare_supports_round(search, [], last=last, swept=swept) is filled
    assert (held(build) == ["E", "A II", "B", "C", "D"]) is filled


def test_the_last_look_itself_fills_a_bare_skill(at, monkeypatch):
    monkeypatch.setattr(last_look, "main_supports", lambda search, end: False)
    search, build = a_skill(at, 30.0)
    trace = []
    inner.last_look_step(search, "supports", SimpleNamespace(before=lambda owe: at["now"] - 100), 0, trace)
    assert held(build) == ["A II", "B", "C", "D"] and trace[0][0].startswith("bare supports")
