"""(SEARCH46; the manager 28 Nov 15:40) A failed search task keeps its whole traceback: the note stays one line, the
run log (stderr) and the event stream get all of it (gate4 tasks died with "ZeroDivisionError" and no one had it)."""
from builder.pob.pool import WorkerError
from builder.search import run as run_module


def test_a_failed_task_keeps_its_whole_traceback(capsys):
    events = []
    r = object.__new__(run_module.Run)
    r.notes, r.on_event, r.started, r.evals_done, r.live = [], events.append, 0.0, 0, {}
    tb = 'Traceback (most recent call last):\n  File "inner.py", line 9, in f\n    x = 1 / 0\nZeroDivisionError: division by zero'
    assert r._record([WorkerError(tb)]) == []
    assert r.notes == ["a search task failed: ZeroDivisionError: division by zero"]
    assert "line 9, in f" in capsys.readouterr().err
    assert events[-1]["kind"] == "task_failed" and events[-1]["traceback"] == tb
