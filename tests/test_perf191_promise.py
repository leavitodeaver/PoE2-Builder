"""PERF191 row 3 (inner.PROMISE, OFF by default): finalize's time promise. Past the hard end less the export after it,
the running step is stopped (the build's persistent promise stop), every later step is skipped with a "the finish ran
out of time: <step> not done" row, and the best mark is delivered (the finished passes' state over any pre-finish one;
among pre-finish ones the highest score, so never below the handed build as weighed), then the per-apply cycle probe.
Stand-ins: no PoB."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import inner, unfinished
from builder.search.state import Build, OutOfTime


class _Objective:
    def dps(self, stats):
        return stats["dps"]


class _Build:
    def __init__(self, score):
        self.score, self.stats, self.objective = score, {"dps": 1000.0 * score}, _Objective()
        self.promise_end = self.stop_at = None
        self.stopped = False
        self.restores = 0

    def snapshot(self):
        return {"score": self.score}

    def restore(self, snap):
        self.restores += 1
        self.score = snap["score"]
        self.stats = {"dps": 1000.0 * snap["score"]}

    def evaluate(self, score):  # (Build._committed's tail: the tick, where the promise stop raises)
        self.score, self.stats = score, {"dps": 1000.0 * score}
        Build.tick(self)


def _search(score=5.0):
    build = _Build(score)
    build.report = None
    return SimpleNamespace(build=build, play_notes={"a": 1})


def _promise(monkeypatch, search, end_in=600.0):
    monkeypatch.setattr(inner, "PROMISE", True)
    monkeypatch.setattr(inner, "FINISH_CYCLE", False)  # (the probe needs models: off in these stand-ins)
    trace = []
    return inner.FinalizePromise(search, inner.FinalizeClock(end_in), 0.0, trace), trace


def test_off_by_default_and_inert(monkeypatch):
    assert inner.PROMISE is False or __import__("os").environ.get("POE2_FINALIZE_PROMISE") == "1"
    monkeypatch.setattr(inner, "PROMISE", False)
    search = _search()
    promise = inner.FinalizePromise(search, inner.FinalizeClock(-10.0), 0.0, [])
    promise.mark("weighed")
    assert promise.run("play", lambda: 7) == 7 and promise.fired is None and promise.best is None
    # (no hard end: inert too)
    monkeypatch.setattr(inner, "PROMISE", True)
    promise = inner.FinalizePromise(search, inner.FinalizeClock(None), 0.0, [])
    assert promise.run("play", lambda: 8) == 8 and not promise.on


def test_before_the_end_steps_run_and_marks_keep_the_best(monkeypatch):
    search = _search(5.0)
    promise, _ = _promise(monkeypatch, search)
    promise.mark("weighed")
    assert promise.run("play", lambda: search.build.evaluate(5.5) or "ran") == "ran"
    promise.mark("uptimes")
    assert promise.best["label"] == "uptimes" and promise.best["score"] == 5.5
    search.build.evaluate(5.2)
    promise.mark("lower")  # (a lower pre-finish state is no candidate: never below the best weighed one)
    assert promise.best["label"] == "uptimes"
    search.build.evaluate(5.1)
    promise.mark(inner.PROMISE_FINISHED)  # (the finished passes' state outranks every pre-finish mark)
    assert promise.best["label"] == inner.PROMISE_FINISHED
    search.build.evaluate(9.0)
    promise.mark("later")
    assert promise.best["label"] == inner.PROMISE_FINISHED
    assert search.build.promise_end is None


def test_the_stop_ends_the_step_running_and_delivers_the_best_mark(monkeypatch):
    search = _search(5.0)
    promise, trace = _promise(monkeypatch, search)
    promise.mark("weighed")
    search.play_notes["a"] = 2
    calls = []

    def step():  # (a step that catches one stop and goes on: the promise stop raises again at its next evaluation)
        promise.end = search.build.promise_end = clock.now() - 1.0  # (the promise's end passes during the step)
        try:
            search.build.evaluate(5.3)
        except OutOfTime:
            calls.append("caught")
        search.build.evaluate(5.4)
        calls.append("not reached")

    assert promise.run("fillers", step, default="skipped") == "skipped"
    assert calls == ["caught"]
    assert promise.fired == "fillers" and search.build.score == 5.0  # (the weighed mark back)
    assert search.play_notes == {"a": 1}  # (the search's rows of the mark back with it)
    assert search.build.promise_end is None  # (cleared: the export after it evaluates freely)
    assert search.finish_at_rest is False and search.finish_cut is True and search.finish_readings == [5000.0]
    parts = [r["part"] for r in unfinished.rows(search.build)]
    assert "the finish ran out of time: fillers not done" in parts and "the finish ran out of time" in parts
    assert "delivered the state weighed at 'weighed'" in trace[-1][0]
    # every later step is skipped, each with its row
    ran = []
    assert promise.run("finish passes", lambda: ran.append(1), default=None) is None and ran == []
    assert "the finish ran out of time: finish passes not done" in [r["part"] for r in unfinished.rows(search.build)]
    promise.mark(inner.PROMISE_FINISHED)  # (no mark once fired)
    assert promise.best["label"] == "weighed"


def test_a_step_that_returns_past_the_end_is_put_back_too(monkeypatch):
    search = _search(5.0)
    promise, _ = _promise(monkeypatch, search)
    promise.mark("weighed")

    def slow():
        search.build.evaluate(6.0)
        promise.end = clock.now() - 1.0  # (it ended past the promise's end without another evaluation)
        return True

    assert promise.run("uptimes", slow, False) is False  # (put back: its result is the default)
    assert promise.fired == "uptimes" and search.build.score == 5.0


def test_the_finished_state_is_kept_when_the_guide_runs_out(monkeypatch):
    search = _search(5.0)
    promise, _ = _promise(monkeypatch, search)
    promise.mark("weighed")
    search.build.evaluate(5.6)
    promise.mark(inner.PROMISE_FINISHED)
    search.finish_at_rest, search.finish_readings, search.finish_cut = True, [5600.0], False
    promise.end = clock.now() - 1.0

    def guide():
        search.build.evaluate(5.7)  # (the guide's re-score moves it: the stop fires here)

    assert promise.run("play guide", guide, ([], [])) == ([], [])
    assert search.build.score == 5.6 and search.finish_at_rest is True and search.finish_readings == [5600.0]


def test_no_mark_yet_leaves_the_state_and_says_so(monkeypatch):
    search = _search(5.0)
    promise, _ = _promise(monkeypatch, search)
    promise.end = clock.now() - 1.0
    assert promise.run("play", lambda: search.build.evaluate(5.5), None) is None
    assert search.build.score == 5.0 and search.build.restores == 0 and search.finish_readings == []


def test_build_tick_raises_at_every_evaluation_past_the_promise():
    build = _Build(1.0)
    build.report = None
    build.stop_at = None
    build.promise_end = clock.now() - 1.0
    for _ in range(3):
        with pytest.raises(OutOfTime):
            Build.tick(build)
    build.promise_end = None
    Build.tick(build)
    assert "promise_end" in Build.OWN_FIELDS  # (never carried by a snapshot: restore leaves it alone)


def test_finalize_marks_and_wraps_the_steps():
    src = inspect.getsource(inner.finalize_task)
    assert 'promise.mark("weighed")' in src and 'promise.mark("uptimes")' not in src  # (POE2T36116: no pre-fill mark)
    assert "promise.mark(PROMISE_FINISHED)" in src
    for name in ("play", "press rates", "granted presses", "flask charges", "uptimes", "final choices", "fillers",
                 "infused", "late fill", "finish passes", "play guide"):
        whole = "whole and " if name in ("fillers", "late fill") else ""  # (UI10: a one-part run's finish leaves these out)
        assert f'if {whole}promise.go("{name}"):' in src and f'with promise.stop("{name}"):' in src, name
    assert src.index('promise.mark("weighed")') < src.index('promise.go("play")')
    assert src.index('with promise.stop("finish passes")') < src.index("promise.mark(PROMISE_FINISHED)") < src.index(
        'promise.go("play guide")')
    # (the export, the reload check and the budget guards are never wrapped: they run on the delivered state)
    tail = src[src.index('with promise.stop("play guide")'):]
    assert "promise.go(" not in tail and "promise.stop(" not in tail[len('with promise.stop("play guide")'):]


def test_the_grace_moves_the_promise_end(monkeypatch):
    search = _search(5.0)
    monkeypatch.setattr(inner, "PROMISE_GRACE", 0.0)
    no_grace, _ = _promise(monkeypatch, search, end_in=100.0)
    monkeypatch.setattr(inner, "PROMISE_GRACE", 120.0)
    graced, _ = _promise(monkeypatch, search, end_in=100.0)
    assert abs((graced.end - no_grace.end) - 120.0) < 1.0
