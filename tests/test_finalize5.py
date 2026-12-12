"""(FINALIZE5; the manager's ruling 11 Dec 23:25) finalize's quick point fill runs FIRST, before the optional steps, and
ends by the run's hard end under the build's hard stop, keeping what it committed; points still left are named. Pure: no
PoB."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

from builder.search import inner
from builder.search.state import OutOfTime

from tests.test_finalize4 import FillBuild, Now, _fill_tree


class SlowBuild(FillBuild):
    """FillBuild on a slow worker: each commit costs `cost` seconds, and Build.tick's hard stop fires after the commit is
    scored (stop_at cleared once), as state.Build does."""

    def __init__(self, now, cost=3.0):
        super().__init__()
        self.now, self.cost, self.stop_at, self.stopped = now, cost, None, False

    def allocate(self, add=(), remove=(), attribute=None):
        super().allocate(add, remove, attribute)
        self.now.t += self.cost
        if self.stop_at is not None and self.now.t > self.stop_at:
            self.stop_at, self.stopped = None, True
            raise OutOfTime()


def _slow_search(now, cost=3.0):
    t = _fill_tree()
    t.build = SlowBuild(now, cost)
    calls = []
    search = SimpleNamespace(tree=t, build=t.build, weigh_uptimes=lambda: calls.append("weigh"),
                             step=lambda phase, fn, *a: calls.append(phase) or fn(*a))
    return search, calls


def test_a_slow_worker_spends_points_inside_the_hard_end_and_names_the_rest(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    search, _ = _slow_search(now)
    trace = []
    end = now.t + 10.0  # (the hard end: 10 s left, each commit 3 s)
    spent = inner.quick_fill_round(search, end, trace)
    # (commits at 1003, 1006, 1009 in time; the fourth's recalculation ends at 1012, past the end: the stop fires there,
    # that point is kept (it doesn't score worse), and nothing more runs)
    assert spent == 4 and search.tree.points_left() == 6
    assert now.t <= end + search.build.cost  # (at most one evaluation past the end: the stop fires at the first one)
    assert search.points_stop == "time" and search.quick_filled
    assert "ended by the run's time limit" in trace[0][0] and "points left 10 -> 6" in trace[0][0]
    assert search.build.stop_at is None and not search.build.stopped  # (the build's own stop put back)
    row = inner.spent_points_row(SimpleNamespace(tree=search.tree, points_stop=search.points_stop,
                                                 unfinished=[], build=search.build))
    assert row is not None and "6 passive points unspent" in row["detail"]


def test_a_stop_inside_the_what_if_batch_commits_nothing_and_says_so(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    search, _ = _slow_search(now)

    def evaluate(cands):
        raise OutOfTime()
    search.tree.evaluate = evaluate
    trace = []
    inner.quick_fill_round(search, now.t + 5.0, trace)
    assert search.tree.points_left() == 10 and search.tree.quick_cut and search.points_stop == "time"


def test_a_commit_the_stop_cuts_is_still_taken_back_if_worse(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    search, _ = _slow_search(now)
    t = search.tree

    def evaluate(cands):  # (the loser, target 3, ranked first)
        for c in cands:
            c.value, c.stamp = (1.0 if c.id == 3 else 0.1) / c.cost, t.round
    t.evaluate = evaluate
    inner.quick_fill_round(search, now.t + 1.0, [])  # (its first commit's recalculation passes the end)
    assert 3 not in t.build.nodes and t.points_left() == 10 and t.quick_cut


def test_with_no_time_left_the_fill_spends_nothing_and_names_the_points(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    search, _ = _slow_search(now)
    trace = []
    inner.quick_fill_round(search, now.t - 1.0, trace)  # (finalize started past its hard end)
    assert search.tree.points_left() == 10 and search.points_stop == "time"


def test_after_the_first_step_fill_the_spend_window_only_refines(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "QUICK_FILL", True)
    search, calls = _slow_search(now, cost=0.0)
    search.build.budget = 20  # (more points than the fill's targets: some are left for the window)
    inner.quick_fill_round(search, now.t + 60.0, [])
    passes = []
    monkeypatch.setattr(inner, "tree_pass_round", lambda s, sec, tr, label="", weigh_first=True:
                        passes.append((label, sec, weigh_first)))
    calls.clear()
    inner.spend_points_round(search, 20.0, [])
    assert "quick point fill" not in calls  # (not a second time)
    assert passes == [("unspent points", 20.0, False)]  # (the refinement, without the extra weigh)


def test_finalize_runs_the_fill_before_the_optional_steps():
    src = inspect.getsource(inner.finalize_task)
    fill = src.index("quick_fill_round(search, hard.clamp(")
    assert fill < src.index('search.step("press rates"') < src.index("search.weigh_uptimes()")
    assert src.index("search.include_in_full_dps()") < fill  # (its score basis: Full DPS)


def test_the_switch_off_gives_finalize4s_order(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "QUICK_FILL", True)
    monkeypatch.setattr(inner, "QUICK_FILL_FIRST", False)
    search, calls = _slow_search(now, cost=0.0)
    inner.spend_points_round(search, 0.0, [])  # (no window: FINALIZE4's fill inside the spend, as before)
    assert calls[0] == "quick point fill" and search.tree.points_left() == 3
