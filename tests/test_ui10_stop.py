"""(UI10; the manager 22 Dec 02:14 (5)) A search stopped by a Stop or an edit keeps its last whole build, in one-part runs too,
and a finish under way can be told that its time is up. No PoB."""

import multiprocessing as mp
import time
from types import SimpleNamespace

import pytest

from builder.pob import pool as pools
from builder.pob.pool import CANCEL, HURRY, Cancelled, EnginePool


# The pool's part ---------------------------------------------------------------------------------------------------------

def ending_task(engine, report, seen):
    report.hurry = lambda: seen.append("hurried")
    report(None)
    report(None)
    return seen


def test_a_hurried_task_is_told_once_and_goes_on():
    parent, child = mp.Pipe()
    parent.send(HURRY)
    assert pools._run_task(child, None, "test_ui10_stop:ending_task", {"seen": []}) == ["hurried"]
    parent.send(HURRY)  # (a task that takes no notice isn't hurt)
    assert pools._run_task(child, None, "test_ui10_stop:plain_task", {}) == "whole"
    parent.send(CANCEL)
    with pytest.raises(Cancelled):
        pools._run_task(child, None, "test_ui10_stop:plain_task", {})


def plain_task(engine, report):
    report(None)
    return "whole"


def test_a_pool_takes_over_anothers_engines():
    ours, theirs = object.__new__(EnginePool), object.__new__(EnginePool)
    ours._conns, ours._procs, ours.size = ["a"], ["A"], 1
    theirs._conns, theirs._procs, theirs.size = ["b"], ["B"], 1
    assert ours.adopt(theirs) == 1 and ours._conns == ["a", "b"] and ours._procs == ["A", "B"] and ours.size == 2
    assert theirs._conns == [] and ours.adopt(theirs) == 0


# A stopped search keeps its last whole build -----------------------------------------------------------------------------

class FakeBuild:
    """A build whose report raises Cancelled at every evaluation once the parent asked it to stop, as Build.tick does."""

    def __init__(self, score=1.0):
        self.score, self.stats, self.stop_at, self.cancelled = score, {}, None, False
        self.report = self.tick

    def tick(self, payload=None):
        if self.cancelled:
            raise Cancelled()

    def snapshot(self):
        return {"score": self.score, "stats": {}}

    def restore(self, snap):
        self.score = snap["score"]
        if self.report is not None:
            self.report(None)


def searching(build, steps):
    from builder.search.inner import Search

    search = object.__new__(Search)
    search.build, search.feasible, search.boundary, search._kept = build, None, None, (None, None)
    search.note_feasible = lambda: None
    search._ascend = lambda deadline, start, best, escalate: steps(search, start, best)
    return search


def test_a_cancel_inside_a_trial_goes_back_to_the_last_whole_build():
    build = FakeBuild(1.0)

    def steps(search, start, best):
        search._kept = (best, start)
        build.score = 5.0
        search.boundary = build.snapshot()  # (a finished step)
        build.score = 0.2  # (a trial under way)
        build.cancelled = True
        build.tick()

    with pytest.raises(Cancelled):
        searching(build, steps).run(0.0)
    assert build.score == 5.0


def test_a_cancel_keeps_the_best_build_seen_before_a_kick():
    build = FakeBuild(1.0)

    def steps(search, start, best):
        search._kept, search.boundary, build.score = ({"score": 9.0, "stats": {}}, start), {"score": 3.0, "stats": {}}, 0.1
        build.cancelled = True
        build.tick()

    with pytest.raises(Cancelled):
        searching(build, steps).run(0.0)
    assert build.score == 9.0


def test_stopping_a_one_part_run_keeps_what_it_found(monkeypatch):
    from builder.search import focus

    build = FakeBuild(1.0)
    search = SimpleNamespace(build=build, boundary=None, shortfall=lambda stats: 0.0, weigh_uptimes=lambda: build.tick() if build.report else None)

    def step(phase, fn):
        fn()
        search.boundary = build.snapshot()
        return True

    def helmet():
        if build.score == 1.0:
            build.score = 4.0  # (the first pass's find)
        else:
            build.score, build.cancelled = 0.3, True  # (the second pass is stopped inside a trial)
            build.tick()

    search.step = step
    monkeypatch.setattr(focus, "focus_steps", lambda *a: [("gear", lambda d: helmet(), (None,))])
    monkeypatch.setattr(focus, "fingerprint", lambda s: {})
    monkeypatch.setattr(focus, "held_changes", lambda *a: [])
    noted = []
    monkeypatch.setattr(focus.unfinished, "note", lambda *a: noted.append(a[-1]))
    report = focus.run_focus(search, {"kind": "slot", "slot": "Helmet"}, time.time() * 10)
    assert build.score == 4.0 and report["passes"] == 2 and "stopped" in noted[0]


# A Stop during the finish ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("stop", [False, True])
def test_a_stop_during_the_finish_leaves_out_the_improvement_steps_still_to_come(monkeypatch, stop):
    # (seen on real PoB: Stop pressed before the Spirit step began, and it still took its whole 12.6 s)
    from unittest.mock import MagicMock

    from builder import clock
    from builder.search import inner

    class Reached(Exception):
        pass

    search, given = MagicMock(), {}
    search.ctx.request.focus = None
    search.build = MagicMock(score=1.0, evals=0, stop_at=None, **{"snapshot.return_value": {"score": 1.0}})

    def report(payload):
        pass

    def points(search, seconds, trace, **how):
        given["points"] = seconds
        if stop:
            report.hurry()

    def polish(deadline, **how):
        given["polish"] = deadline - clock.now()
        raise Reached()

    search.run = polish
    monkeypatch.setattr(inner, "Search", lambda *a, **k: search)
    monkeypatch.setattr(inner, "use_cpu_clock", lambda *a: None)
    monkeypatch.setattr(inner, "tree_spend_first", lambda *a: False)
    monkeypatch.setattr(inner, "quick_fill_round", lambda *a: None)
    monkeypatch.setattr(inner, "spend_points_round", points)
    monkeypatch.setattr(inner, "spend_spirit_round", lambda search, seconds, trace, room=0.0: given.update(spirit=seconds) or 0.0)
    monkeypatch.setattr(inner, "spend_jewels_round", lambda search, seconds, trace: given.update(jewels=seconds))
    with pytest.raises(Reached):
        inner.finalize_task(None, report, {}, {}, {}, 60.0, spend=10.0, hard_end=500.0)
    assert given["points"] == 10.0
    if stop:
        assert max(given["spirit"], given["jewels"], given["polish"]) <= 0.0, given
    else:
        assert min(given["spirit"], given["jewels"]) > 5.0 and given["polish"] > 30.0, given
