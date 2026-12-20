"""SEARCHB40: the fine pass re-chooses the main group's quick coarse picks (coarse_fill.fine_supports). POE2T35480 /
35481 (run1fixed 900 s seed 1, perf-186r): ON delivered the quick pass's tag-picked main set unchanged, 30,997 DPS
against OFF's 130,770, whose fine pass filled the empty main with real trials. Pure: stand-ins, no PoB."""
from __future__ import annotations

import pytest

from builder.search import coarse_fill, inner


class Build:
    def __init__(self, gems, score):
        self.gems, self.score = {1: list(gems)}, score

    def groups(self):
        return [{"index": i, "enabled": True, "main": i == 1,
                 "gems": [{"name": n, "support": k > 0} for k, n in enumerate(names)]} for i, names in self.gems.items()]

    def snapshot(self):
        return {"gems": {k: list(v) for k, v in self.gems.items()}, "score": self.score}

    def restore(self, snap):
        self.gems = {k: list(v) for k, v in snap["gems"].items()}
        self.score = snap["score"]


class Gems:
    """optimize_supports fills the main's open sockets with `fill` and sets the score to `end` (each kept move a
    checkpoint at `steps` scores)."""

    def __init__(self, build, fill, end, steps=()):
        self.build, self.fill, self.end, self.steps = build, fill, end, list(steps)
        self.required_supports = set()
        self.checkpoint = None
        self.calls, self.commits, self.shortlists, self.saved = [], [], [], []
        self.shortlist = ["old"]

    def supports_group(self, groups, meta, index=None):
        return next((g for g in groups if g["main"]), None)

    def commit(self, index, names, group=None, resolve=True):
        self.commits.append(list(names))
        self.build.gems[index] = list(names)
        self.build.score = 0.5  # (an emptier main reads lower)

    def _set_shortlist(self, meta, index, value):
        self.shortlists.append((meta, index, value))
        self.shortlist = value

    def optimize_supports(self, deadline, rounds=12, allow_sweep=True):
        self.calls.append((list(self.build.gems[1]), self.shortlist))
        for s in self.steps:
            self.build.score = s
            if self.checkpoint is not None:
                self.checkpoint()
        self.build.gems[1] = self.build.gems[1] + list(self.fill)
        self.build.score = self.end
        return True


class Search:
    def __init__(self, gems_list, picks, fill, end, steps=(), score=1.0):
        self.build = Build(gems_list, score)
        self.gems = Gems(self.build, fill, end, steps)
        self.coarse_parts = [{"kind": "supports", "part": "Main's group", "index": 1, "key": list(gems_list),
                              "pick": list(picks), "passes": 0}]
        self.gems.checkpoint = lambda: self.gems.saved.append((self.build.score, list(self.build.gems[1])))


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_COARSE_FILL", "1")
    monkeypatch.setenv("POE2_COARSE_QUICK", "1")
    monkeypatch.delenv("POE2_COARSE_REOPEN_MAIN", raising=False)


def test_the_main_quick_picks_are_taken_out_and_refilled_by_real_trials():
    s = Search(["Main", "A", "B"], ["A", "B"], ["X", "Y"], end=2.0)
    assert coarse_fill.fine_supports(s, 1e18) is True
    assert s.gems.commits == [["Main"]]  # the quick picks came out
    assert s.gems.calls == [(["Main"], None)]  # the fill saw the open sockets, from every candidate (no shortlist)
    assert s.build.gems[1] == ["Main", "X", "Y"]
    assert s.coarse_parts[0]["reopened"] is True
    assert s.coarse_parts[0]["reopen"] == "re-chosen: X, Y"


def test_a_lower_refill_puts_the_quick_set_back():
    s = Search(["Main", "A", "B"], ["A", "B"], ["X"], end=0.8)
    assert coarse_fill.fine_supports(s, 1e18) is False
    assert s.build.gems[1] == ["Main", "A", "B"] and s.build.score == 1.0
    assert s.coarse_parts[0]["reopen"] == "kept the quick picks: the re-fill read 0.8000 < 1.0000"


def test_a_stop_mid_fill_puts_the_quick_set_back_and_goes_on():
    class Stop(Exception):
        pass

    s = Search(["Main", "A", "B"], ["A", "B"], ["X"], end=2.0)
    hook = s.gems.checkpoint

    def cut(*a, **k):
        raise Stop

    s.gems.optimize_supports = cut
    with pytest.raises(Stop):
        coarse_fill.fine_supports(s, 1e18)
    assert s.build.gems[1] == ["Main", "A", "B"] and s.gems.checkpoint is hook


def test_the_hard_stop_never_goes_back_under_the_quick_set():
    s = Search(["Main", "A", "B"], ["A", "B"], ["X", "Y"], end=2.0, steps=(0.7, 0.9, 1.5))
    hook = s.gems.checkpoint
    coarse_fill.fine_supports(s, 1e18)
    assert [score for score, _ in s.gems.saved] == [1.5]  # 0.7 and 0.9 read under the quick set's 1.0
    assert s.gems.checkpoint is hook  # the search's own hook is back


def test_once_per_line_and_only_while_the_main_holds_the_quick_set():
    s = Search(["Main", "A", "B"], ["A", "B"], ["X", "Y"], end=2.0)
    coarse_fill.fine_supports(s, 1e18)
    coarse_fill.fine_supports(s, 1e18)
    assert s.gems.commits == [["Main"]]  # the second call: the plain step
    t = Search(["Main", "A", "B"], ["A", "B"], ["X"], end=2.0)
    t.build.gems[1] = ["Main", "A", "C"]  # the fine pass already changed the set
    coarse_fill.fine_supports(t, 1e18)
    assert t.gems.commits == [] and t.coarse_parts[0].get("reopened") is None


def test_the_flag_travels_with_the_line_state():
    s = Search(["Main", "A", "B"], ["A", "B"], ["X", "Y"], end=2.0)
    coarse_fill.fine_supports(s, 1e18)
    rows = coarse_fill.state(s)
    t = Search(["Main", "X", "Y"], [], [], end=2.0)
    coarse_fill.load(t, rows)
    assert t.coarse_parts[0]["reopened"] is True


def test_a_required_support_stays_in(monkeypatch):
    s = Search(["Main", "A", "B"], ["A", "B"], ["X"], end=2.0)
    s.gems.required_supports = {"B"}
    coarse_fill.fine_supports(s, 1e18)
    assert s.gems.commits == [["Main", "B"]]


@pytest.mark.parametrize("env", [("POE2_COARSE_REOPEN_MAIN", "0"), ("POE2_COARSE_QUICK", "0"),
                                 ("POE2_SEARCH_COARSE_FILL", "0")])
def test_off_switches_run_the_plain_step(monkeypatch, env):
    monkeypatch.setenv(*env)
    s = Search(["Main", "A", "B"], ["A", "B"], ["X"], end=2.0)
    coarse_fill.fine_supports(s, 1e18)
    assert s.gems.commits == [] and s.gems.calls == [(["Main", "A", "B"], ["old"])]


def test_the_search_pass_routes_its_supports_step_through_it():
    import inspect

    src = inspect.getsource(inner.Search.blocks)  # (the pass's step table)
    assert "coarse_fill.fine_supports" in src
