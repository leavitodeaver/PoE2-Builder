"""SEARCH71 (the manager 9 Dec 19:53): SEARCHT1's finalize tree pass (tree-r10 1511dcf90, inner.tree_pass_round /
finalize_tree_seconds) wired into run.py's plan: its own reserve plus the later steps' growth, both out of the search's
time; finalize_task gets `tree_pass`. Pure. The first two tests are SEARCHT1's (tests/test_searcht1_reclaim.py on tree-r10)."""
from builder.search import run as run_module


def test_finalize_tree_seconds_sizes_and_switch(monkeypatch):
    """(SEARCHT1) finalize's tree pass time: 20% of the run, at most 150 s, none under 15 s or with the switch at 0."""
    from builder.search import inner

    monkeypatch.delenv("POE2_SEARCH_FINALIZE_TREE", raising=False)
    assert inner.finalize_tree_seconds(600) == 0.0  # (SEARCH73, launch: OFF by default, ungated)
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TREE", "1")
    assert inner.finalize_tree_seconds(600) == 120.0
    assert inner.finalize_tree_seconds(3600) == 150.0
    assert inner.finalize_tree_seconds(60) == 0.0
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TREE", "0")
    assert inner.finalize_tree_seconds(600) == 0.0


def test_tree_pass_round_repeats_while_it_gains(monkeypatch):
    """(SEARCHT1) the tree pass calls Tree.grow up to 3 times while it gains, weighs the uptimes, writes one trace row."""
    from builder.search import inner

    class B:
        score = 1.0

    class T:
        def __init__(self):
            self.calls, self.left = 0, 5
            self.reclaim_rows = []

        def points_left(self):
            return self.left

        def grow(self, deadline):
            self.calls += 1
            if self.calls == 1:
                self.left = 0
                S.build.score += 0.5
                return True
            if self.calls == 2:
                self.reclaim_rows.append({"tier": "dead", "freed": 12, "kept": True})
                S.build.score += 0.2
                return True
            return False

    class S:
        build, tree, weighed = B(), T(), 0

        @classmethod
        def weigh_uptimes(cls):
            cls.weighed += 1

        @classmethod
        def step(cls, phase, fn, *args):
            before = cls.build.score
            fn(*args)
            return cls.build.score > before + 1e-6

    trace = []
    assert inner.tree_pass_round(S, 100.0, trace)
    assert S.tree.calls == 3 and S.weighed == 3
    assert len(trace) == 1 and "points left 5 -> 0" in trace[0][0] and "dead 12" in trace[0][0]
    assert trace[0][1] == 1.7


def test_the_reserve_is_the_pass_and_the_later_growth(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TREE", "1")  # (SEARCH73: OFF by default since the launch flip)
    assert run_module.finalize_tree_reserve(600) == (120.0, run_module.FINALIZE_TREE_LATER)
    assert run_module.finalize_tree_reserve(3600) == (150.0, run_module.FINALIZE_TREE_LATER)
    assert run_module.finalize_tree_reserve(100) == (20.0, 20.0)  # (the growth never more than the pass)
    assert run_module.finalize_tree_reserve(60) == (0.0, 0.0)
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TREE", "0")
    assert run_module.finalize_tree_reserve(600) == (0.0, 0.0)


def _plan(monkeypatch, seconds, on):
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TREE", "1" if on else "0")
    r = object.__new__(run_module.Run)
    r.seconds, r.workers, r.request = seconds, 3, None
    r.remaining = lambda: seconds
    _, finalize = run_module.Run.plan(r, 6)
    return r, finalize


def test_the_plan_keeps_the_pass_out_of_the_search_and_out_of_the_polish(monkeypatch):
    """The plan's finalize grows by the pass and the later growth (the search's time shrinks by both); the tail (which
    the polish's window leaves out) holds the growth; with the switch off the plan is as before."""
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")  # (FINALIZE5: the required tail's reserve off)
    off, f_off = _plan(monkeypatch, 600.0, False)
    on, f_on = _plan(monkeypatch, 600.0, True)
    assert off.tree_pass_seconds == 0.0 and on.tree_pass_seconds == 120.0
    # (FINALIZE1: with the tree pass off, the plan reserves finalize's point spend instead, inner.spend_points_seconds)
    assert on.spend_seconds == 0.0 and off.spend_seconds == 45.0
    assert abs(f_on - f_off - 120.0 - run_module.FINALIZE_TREE_LATER + off.spend_seconds) < 1e-9
    assert abs(on.tail_seconds - off.tail_seconds - run_module.FINALIZE_TREE_LATER) < 1e-9
    # the polish's own share (execute's `base`) is the same in both
    base = lambda r, f: (f - r.regrow_seconds - r.complement_seconds - r.tail_seconds - r.tree_pass_seconds
                         - r.spend_seconds)
    assert abs(base(on, f_on) - base(off, f_off)) < 1e-9
