"""SEARCHB50, FRESH1's D2: a finish died of "ZeroDivisionError: division by zero" 291 s in, and that one line was all anybody had. A
crash of the finish's engines now goes to the run log and the event stream whole, as a search task's does (SEARCH46)."""

from __future__ import annotations

from builder.pob.pool import GaveUp, WorkerError
from builder.search import run as run_module

TRACE = ('Traceback (most recent call last):\n  File "inner.py", line 11420, in finalize_task\n    x = 1 / 0\n'
         "ZeroDivisionError: division by zero")


class Pool:
    def __init__(self, found):
        self.found = found

    def run_tasks(self, tasks, **_):
        assert len(tasks) == len(self.found)
        return self.found


def finished(found, floors=None):
    run, events = object.__new__(run_module.Run), []
    run.seconds, run.workers, run.cpu_clock, run.hands_over = 600.0, 3, False, False
    run.on_event, run.started, run.evals_done, run.live = events.append, 0.0, 0, {}
    run.waiting, run.should_cancel, run.floor_finals = {}, lambda: False, {}
    run._progress = lambda: None
    run.emit = lambda kind, **data: events.append({"kind": kind, **data})
    got = run.finish(Pool(found), [("builder.search.inner:finalize_task", {})], floors or {})
    return got, [e for e in events if e["kind"] == "task_failed"]


def test_a_crashed_finish_leaves_its_whole_traceback(capsys):
    got, failed = finished([WorkerError(TRACE)])
    assert isinstance(got[0], WorkerError)
    said = capsys.readouterr().err
    assert "finishing failed (finalize_task):" in said and "line 11420, in finalize_task" in said
    assert [e["traceback"] for e in failed] == [TRACE]


def test_so_does_a_crashed_score_of_the_starting_build_but_not_one_given_up(capsys):
    floor = {"seed": ("builder.search.inner:seed_finalize_task", {})}
    _, failed = finished([{"dps": 1.0}, WorkerError(TRACE)], floor)
    assert len(failed) == 1 and "seed_finalize_task" in capsys.readouterr().err
    _, failed = finished([{"dps": 1.0}, GaveUp("its score wasn't ready")], floor)
    assert not failed and not capsys.readouterr().err
