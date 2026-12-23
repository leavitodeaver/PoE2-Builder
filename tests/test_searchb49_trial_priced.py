"""SEARCHB49 row 2 (THE USER's Ice Shot request, POE2T37298 / 37376): a real trial of an item what-if is priced before it starts and cut at its step's
end. One amulet trial took 47 s in a 4 s slot, so the gear step never reached the rings, belt, bow and quiver. Pure: the stand-in engine of
test_search65_item_trial_settle on a set clock; every settle takes `cost` seconds and asks the clock as Build.tick does."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import coarse_fill, state
from builder.search.gear import Gear
from tests.test_search65_item_trial_settle import _build

CASES = [{"slot": "Flask 1", "raw": "Opportunity"}, {"slot": "Flask 1", "raw": "Blood of the Warrior"}]


def timed(monkeypatch, cost, log=(), end=4.0, stop_at=None):
    b, engine = _build(monkeypatch)
    now = [0.0]
    monkeypatch.setattr(clock, "now", lambda: now[0])
    b.settle_log, b.trials_unpaid, b.trials_cut = list(log), 0, 0
    b.item_trial_deadline, b.stop_at, b.stopped, b.promise_end, b.report = end, stop_at, False, None, None
    b.settles = 0

    def settle():
        began, b.settles, engine.m = now[0], b.settles + 1, -0.3
        for _ in range(10):  # (a settle's evaluations: each asks the clock)
            now[0] += cost / 10
            if b.stop_at is not None and now[0] > b.stop_at:
                b.stop_at, b.stopped = None, True
                raise state.OutOfTime()
        engine.m = 0.0
        state.note_settle(b, now[0] - began)

    b.gem_settle = settle
    return b, engine, now


def trials(b):
    return b._rescore_model_items([dict(c) for c in CASES], [(0.5, {}), (0.4, {})])


def test_a_trial_that_cannot_end_in_the_steps_time_does_not_start(monkeypatch):
    b, engine, now = timed(monkeypatch, 47.0, log=[20.0, 0.2, 0.2, 0.2])
    assert [s for s, _ in trials(b)] == [0.5, 0.4]  # (the what-ifs stand)
    assert now[0] == 0.0 and b.settles == 0 and b.trials_unpaid == 2


def test_as_many_trials_as_fit_with_the_put_back_counted(monkeypatch):
    b, engine, now = timed(monkeypatch, 1.5, log=[1.5])
    assert trials(b)[0][0] == pytest.approx(1.01) and b.settles == 2 and b.trials_unpaid == 1  # (one, and the settle back: 3.0 of 4 s)
    assert engine.item == "Ultimate Life Flask" and b.score == 1.0
    b, engine, now = timed(monkeypatch, 0.1, log=[0.1])
    assert [s for s, _ in trials(b)] == pytest.approx([1.01, 0.99]) and b.trials_unpaid == 0


def test_a_trial_of_unknown_price_is_cut_and_the_build_put_straight_back(monkeypatch):
    b, engine, now = timed(monkeypatch, 47.0)
    settled = b.score
    assert [s for s, _ in trials(b)] == [0.5, 0.4]
    assert now[0] < 4.0 + state.TRIAL_GRACE + 4.8 and b.settles == 1 and b.trials_cut == 1  # (not 94 s: no settle back)
    assert engine.item == "Ultimate Life Flask" and engine.m == 0.0 and b.score == settled
    assert b.stop_at is None and b.stopped is False  # (the step goes on)
    assert state.settle_price(b) > 4.0 and trials(b) and b.settles == 1  # (the next what-if knows the price)


def test_a_cut_in_the_settle_back_keeps_the_trials_made(monkeypatch):
    b, engine, now = timed(monkeypatch, 4.0)
    got = trials(b)
    assert got[0][0] == pytest.approx(1.01) and engine.item == "Ultimate Life Flask" and b.score == 1.0 and b.trials_cut == 1


def test_the_tasks_own_stop_still_ends_the_step(monkeypatch):
    b, engine, now = timed(monkeypatch, 47.0, stop_at=6.0)
    with pytest.raises(state.OutOfTime):
        trials(b)
    assert engine.item == "Ultimate Life Flask" and b.score == 1.0 and b.stopped is True and b.stop_at is None
    # both ends passed in one evaluation: the task's stop is the one that counts
    b, engine, now = timed(monkeypatch, 200.0, stop_at=12.0)
    with pytest.raises(state.OutOfTime):
        trials(b)
    assert b.stopped is True and b.stop_at is None


def test_no_end_no_price_or_the_switch_off_is_as_before(monkeypatch):
    b, engine, now = timed(monkeypatch, 47.0, log=[47.0], end=None)
    assert [s for s, _ in trials(b)] == pytest.approx([1.01, 0.99]) and b.settles == 3
    b, engine, now = timed(monkeypatch, 47.0, log=[47.0], end=math.inf)
    assert [s for s, _ in trials(b)] == pytest.approx([1.01, 0.99]) and b.settles == 3
    monkeypatch.setattr(state, "TRIAL_PRICED", False)
    b, engine, now = timed(monkeypatch, 47.0, log=[47.0])
    assert [s for s, _ in trials(b)] == pytest.approx([1.01, 0.99]) and b.settles == 3


def test_the_price_is_the_last_settles_mean():
    b = SimpleNamespace(settle_log=[])
    assert state.settle_price(b) == 0.0 and state.trials_that_fit(b, 10.0) is None
    for s in (90.0, 1.0, 2.0, 3.0, 2.0):
        state.note_settle(b, s)
    assert b.settle_log == [1.0, 2.0, 3.0, 2.0] and state.settle_price(b) == 2.0
    assert state.trials_that_fit(b, 10.0) == 4 and state.trials_that_fit(b, 1.0) == 0 and state.trials_that_fit(b, -5.0) == 0
    assert state.trials_that_fit(SimpleNamespace(), 1.0) is None
    state.note_settle(SimpleNamespace(), 1.0)  # (a stand-in build without the list)


def test_build_rare_and_the_quick_check_hand_their_end_to_the_trials(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: 100.0)
    seen = []
    g = Gear.__new__(Gear)
    g.build, g.pick_mins, g.lam = SimpleNamespace(item_trial_deadline=None), {}, 0.0
    g._build_rare = lambda slot, deadline, *a: seen.append(g.build.item_trial_deadline)
    g.build_rare("Belt", 104.0)
    g.build.item_trial_deadline = 102.0
    g.build_rare("Belt", 104.0)
    assert seen == [104.0, 102.0] and g.build.item_trial_deadline == 102.0  # (the nearer end; put back after)

    build = SimpleNamespace(item_trial_deadline=None, equipped={}, stats={}, score=1.0, objective=SimpleNamespace(deficits=lambda s: []))
    ends = []
    gear = SimpleNamespace(left_caps=None, build_rare=lambda slot, end: SimpleNamespace(raw="x", price=0.0), adjusted=lambda s, o: s, put=lambda s, o: None,
                           deltas=lambda slot, raws: ends.append(build.item_trial_deadline) or [(2.0, {})])
    monkeypatch.setattr(coarse_fill, "_budget", lambda s: (None, 0.0))
    coarse_fill.quick_gear(SimpleNamespace(gear=gear, build=build), 102.0, ["Belt"])
    coarse_fill.quick_gear(SimpleNamespace(gear=gear, build=build), 900.0, ["Belt"])
    assert ends == [102.0, 100.0 + coarse_fill.QUICK_RARE_SECONDS] and build.item_trial_deadline is None
