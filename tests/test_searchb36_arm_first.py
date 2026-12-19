"""(SEARCHB36, the manager 19 Dec 15:28, from ROLES15) The time promise: a task that starts from a whole build arms its
hard stop BEFORE its first step (inner.ARM_FIRST_STEP), so that step can be cut and the build goes back to the state the
task got; a fresh build still waits for its first step (POE2T194); a step the early stop cut first runs uncut the next
time (Search.first_cut, carried in the line's state). Pure: a stand-in build and a fake clock, no PoB."""
import inspect
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.state import OutOfTime


class _Build:
    def __init__(self):
        self.score, self.stats, self.stop_at, self.evals, self.phase = 1.0, {}, None, 0, ""
        self.objective = SimpleNamespace(deficits=lambda stats: [], escalate=lambda stats: False)

    def snapshot(self):
        return {"score": self.score, "stats": dict(self.stats)}

    def restore(self, snap):
        self.score = snap["score"]


def _search(monkeypatch, now, whole=True, first_cut=None, step_cost=500.0, first="supports"):
    """A Search whose one pass is a single step `first` that runs `step_cost` s on the fake clock and changes the build;
    the build's stop raises OutOfTime when the step runs past an armed stop_at."""
    monkeypatch.setattr(inner.clock, "now", lambda: now[0])
    s = object.__new__(inner.Search)
    s.build, s.timing, s.overrun = _Build(), {}, {}
    s.whole_start, s.first_cut, s.task_steps = whole, first_cut, 0
    s.current_step, s.resume_step, s.line_short = None, first, None
    s.escalations, s.kicks_kept, s.kicked, s.problems = 0, 0, set(), []
    s.seen = []

    def work():
        s.seen.append(s.build.stop_at)
        s.build.score += 5.0  # (a half-made change the cut must undo)
        now[0] += step_cost
        if s.build.stop_at is not None and now[0] > s.build.stop_at:
            raise OutOfTime()

    def blocks(deadline):
        s.current_step = first
        s.step(first, work)
        s.current_step = None
        s.resume_step = None
        return False

    s.blocks = blocks
    for name in ("note_feasible", "keep_feasible", "resolve", "kick", "weigh_uptimes"):
        setattr(s, name, lambda *a, **k: None)
    s.ensure_required_items = lambda after_search=False: None
    s.tree = SimpleNamespace(ensure_required=lambda: False, trim_to_budget=lambda: None)
    return s


def test_a_whole_builds_first_step_is_cut_at_the_stop_and_put_back(monkeypatch):
    now = [0.0]
    s = _search(monkeypatch, now)
    s.run(100.0)
    assert s.seen and s.seen[0] is not None  # armed before the first step
    assert s.build.score == 1.0  # back to the build the task got
    assert s.first_cut == "supports" and s.resume_step == "supports"
    assert s.build.stop_at is None and s.boundary is None


def test_the_step_cut_first_runs_uncut_the_next_task(monkeypatch):
    now = [0.0]
    s = _search(monkeypatch, now, first_cut="supports")
    s.run(100.0)
    assert s.seen[0] is None  # not armed before the first step: it finishes once
    assert s.build.score == 6.0 and s.first_cut is None


def test_a_fresh_build_still_waits_for_its_first_step(monkeypatch):
    now = [0.0]
    s = _search(monkeypatch, now, whole=False)
    s.run(100.0)
    assert s.seen[0] is None and s.build.score == 6.0 and s.first_cut is None


def test_switch_off_is_as_before(monkeypatch):
    monkeypatch.setattr(inner, "ARM_FIRST_STEP", False)
    now = [0.0]
    s = _search(monkeypatch, now)
    s.run(100.0)
    assert s.seen[0] is None and s.build.score == 6.0


def test_a_first_step_inside_its_time_is_kept(monkeypatch):
    now = [0.0]
    s = _search(monkeypatch, now, step_cost=10.0)
    s.run(100.0)
    assert s.seen[0] is not None and s.build.score > 1.0 and s.first_cut is None


def test_the_cut_is_carried_in_the_lines_state_and_load_and_seed_mark_a_whole_build():
    assert '"first_cut": self.first_cut' in inspect.getsource(inner.Search.state)
    assert 'self.first_cut = line.get("first_cut")' in inspect.getsource(inner.Search.load)
    assert "self.whole_start = True" in inspect.getsource(inner.Search.load)
    assert "self.whole_start = True" in inspect.getsource(inner.Search.setup_seed)
    assert "whole_start" not in inspect.getsource(inner.Search.setup)
