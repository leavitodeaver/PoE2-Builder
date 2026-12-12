"""SEARCH64 (the manager 5 Dec 20:15; TRAIN168's question: a 40-s work-clock run takes 80 min of wall): finalize's trace
says each step's work seconds, wall seconds and PoB evaluations since finalize_task started. Pure: no PoB."""
import inspect
import pickle
from types import SimpleNamespace

from builder.search import inner


def test_each_entry_carries_its_work_wall_and_evaluations(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(inner.clock, "now", lambda: now[0])
    wall = [50.0]
    monkeypatch.setattr(inner.time, "perf_counter", lambda: wall[0])
    build = SimpleNamespace(evals=10)
    trace = inner.TimedTrace(build, 100.0, 50.0)
    trace.append(["loaded", 1.5])
    now[0], wall[0], build.evals = 112.34, 80.0, 45
    trace.append(["polish", 2.25])
    assert trace == [["loaded", 1.5, 0.0, 0.0, 0], ["polish", 2.25, 12.3, 30.0, 35]]
    plain = [list(entry) for entry in trace]
    assert type(plain) is list and pickle.loads(pickle.dumps(plain)) == plain  # (what the result carries)


def test_finalize_uses_it_and_returns_a_plain_list():
    source = inspect.getsource(inner.finalize_task)
    assert "TimedTrace(build, started, wall)" in source
    assert 'result["finalize_trace"] = [list(entry) for entry in trace]' in source
    for marker in ('"play guide + export"', '"reload check"', '"reapply check"'):
        assert marker in source
