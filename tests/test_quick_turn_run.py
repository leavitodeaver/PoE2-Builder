"""(U330 A and B) Every stage gets its turn within the time asked: the plan by shares (POE2_SEARCH_PLAN_TURNS) and the quick
turn (POE2_SEARCH_QUICK_TURN) in a whole run on a clock of its own, with a stand-in pool: no engine."""

from __future__ import annotations

import math

import pytest

from builder.search import finish_search, quick_turn, run as run_module, turn_plan
from tests.test_searchb46_partial_build import XML, Pool, finished
from tests.test_turn_plan import Timed, make, stages  # noqa: F401  (make: a fixture)


@pytest.fixture
def turns(monkeypatch):
    monkeypatch.setenv(turn_plan.SWITCH, "1")
    monkeypatch.setenv(quick_turn.SWITCH, "1")


@pytest.mark.parametrize("asked", [180.0, 600.0, 1800.0])
@pytest.mark.parametrize("workers", [2, 10])
@pytest.mark.parametrize("main", [None, "Explosive Spear"])
def test_a_run_gets_to_every_stage_in_the_time_asked(make, turns, asked, workers, main):
    result = make(asked, workers, **({"main_skill": main} if main else {})).execute()
    order = stages()
    names = [name for name, _ in order]
    assert names.index("quick turn") < names.index("finalize_task") and result["dps"]["full"] == 1234.0
    quick_at = next(at for name, at in order if name == "quick turn")
    fine = [(at, seconds) for kind, at, seconds, _ in Timed.log if kind == "optimize_task" and at > quick_at]
    assert fine and sum({at: s for at, s in fine}.values()) > 5  # (an improving round for each, whatever the time asked)
    begins = next(at for name, at in order if name == "finalize_task")
    assert begins <= asked - 0.5 * min(turn_plan.DELIVERY_MOST * asked, 126.0)  # (and the finish inside it)
    quick = [args for kind, _, _, args in Timed.log if kind == "quick turn"]
    assert len(quick) == len({run_module.Skeleton(**a["skeleton"]).label for a in quick})  # (each setup one)
    assert len(quick) <= max(workers, quick_turn.LINES) + 1
    assert Timed.at <= 1.25 * asked  # (a quarter over at most)


def test_the_choice_falls_between_whole_builds(make, turns):
    """The setup whose quick turn did best goes on, not the one the probes ranked first."""
    made = make(600.0, 2)
    real = Timed.run_tasks

    def best_last(self, tasks, **more):
        out = real(self, tasks, **more)
        if tasks and tasks[0][1].get("quick"):
            for i, answer in enumerate(out):
                answer["dps"] = answer["value"] = 1000.0 * (i + 1)
        return out

    Timed.run_tasks = best_last
    try:
        made.execute()
    finally:
        Timed.run_tasks = real
    quick = [args for kind, _, _, args in Timed.log if kind == "quick turn"]
    after = [args for kind, at, _, args in Timed.log if kind == "optimize_task"][-1]
    assert after["skeleton"] == quick[-1]["skeleton"] != quick[0]["skeleton"]
    assert after["state"]["xml"] == XML  # (from the quick turn's build)


def test_few_setups_need_no_probe(make, turns, monkeypatch):
    made = make(600.0, 10, main_skill="Explosive Spear")
    few = made.skeletons(Timed(2))[0][:2]
    monkeypatch.setattr(made, "skeletons", lambda pool: (few, []))
    Timed.log.clear()
    made.shares, Timed.at = None, 0.0  # (that was the test's own look)
    made.execute()
    first = next((kind, args) for kind, _, _, args in Timed.log if kind != "warm_task")
    assert first[0] == "quick turn" and first[1]["state"] is None
    shares = made.shares
    assert first[1]["seconds"] == pytest.approx(shares.choose + shares.quick)  # (they are set up inside it)


def test_a_quick_turn_that_fails_leaves_the_run_as_it_was(make, turns):
    """(Setups that had no probe get it then: something has to go to the finish.)"""
    made = make(600.0, 2)
    Pool.answers = {**Pool.answers, "optimize_task": lambda a: run_module.WorkerError("lost") if a.get("quick") else {
        **finished(a["skeleton"], 1234.0), "value": 1234.0, "goal": a["goal"], "evals": 1,
        "state": {"xml": XML, "equipped": {}, "active": {}, "press_choices": {}, "virtual": {}}}}
    real, Timed.run_tasks = Timed.run_tasks, plain
    try:
        assert made.execute()["dps"]["full"] == 1234.0
    finally:
        Timed.run_tasks = real


def plain(self, tasks, should_cancel=None, on_result=None, **_):
    out = Pool.run_tasks(self, tasks)
    for i, answer in enumerate(out):
        Timed.at += max(0.0, float(tasks[i][1].get("seconds", 5.0) or 0.0)) / self.size
        if on_result is not None:
            on_result(i, answer)
    return out


def test_without_the_plan_the_quick_turn_still_has_time(make, monkeypatch):
    """The quick turn alone: at 10 minutes the old plan leaves the rounds nothing, and the turn takes its time from the finish."""
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    make(600.0, 2).execute()
    quick = [seconds for kind, _, seconds, _ in Timed.log if kind == "quick turn"]
    assert quick and sum(quick) / 2 >= quick_turn.SHARE_LEAST * 600 / math.ceil(len(quick) / 2) - 1e-6


def test_with_the_plan_no_engine_searches_on_beside_the_finish(make, turns, monkeypatch):
    """The rounds had their time; the time asked is the time taken."""
    asked = []
    monkeypatch.setattr(finish_search, "seconds_for", lambda end, cpu, quick=False: asked.append(bool(quick)) or 0.0)
    make(600.0, 2).execute()
    assert asked == [True]
