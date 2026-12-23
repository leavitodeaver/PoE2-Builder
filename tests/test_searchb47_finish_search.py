"""SEARCHB47 row 1 (the manager, 22 Dec 17:17: "the idle engines are the cheapest win"): the engines the finish leaves idle
search on, then finish what they found by the same hard end; the best finished build is delivered. No PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.pob.pool import Cancelled, WorkerError
from builder.search import finish_search, inner, run as run_module
from test_searchb46_partial_build import Pool, finished, run  # noqa: F401  (the whole-run harness; `run` is its fixture)

SHORT = [{"label": "Life", "amount": 0.1, "hard": False}]


def build(name, dps=100.0, short=()):
    return {"label": name, "skeleton": {"main_skill": name}, "dps": dps, "value": dps, "clear": 0.0, "score": dps / 100, "evals": 5,
            "deficits": list(short), "state": {"xml": name}}


def test_an_idle_engine_searches_for_its_share_and_only_on_the_real_clock(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_FINISH_SEARCH", raising=False)
    assert finish_search.seconds_for(360.0, False) == pytest.approx(144.0)
    assert finish_search.seconds_for(60.0, False) == 0.0  # (too short to load a state and find anything)
    assert finish_search.seconds_for(360.0, True) == 0.0 and finish_search.seconds_for(None, False) == 0.0
    assert finish_search.seconds_for(360.0, False, quick=True) == 0.0
    monkeypatch.setenv("POE2_SEARCH_FINISH_SEARCH", "0")
    assert finish_search.seconds_for(360.0, False) == 0.0


def test_the_required_skills_setup_comes_first_then_the_best_then_the_others():
    best, ice, other = build("Plague Bearer"), build("Ice Shot"), build("Toxic Domain")
    names = lambda taken: [t["label"] for t in taken]  # noqa: E731
    assert names(finish_search.targets([best, other, ice], {"ice shot"}, 1)) == ["Ice Shot"]
    assert names(finish_search.targets([best, other, ice], {"ice shot"}, 3)) == ["Ice Shot", "Plague Bearer", "Toxic Domain"]
    assert names(finish_search.targets([ice, other], {"ice shot"}, 2)) == ["Ice Shot", "Toxic Domain"]
    again = finish_search.targets([best], set(), 3)
    assert [bool(t["state"].get("restarted")) for t in again] == [False, True, True]  # (else they repeat each other)
    assert "restarted" not in best["state"]


def test_the_later_finish_has_what_is_left_of_the_time():
    args = {"seconds": 50.0, "regrow": 0.0, "spend": 45.0, "spend_fit": 45.0, "hard_end": 360.0}
    assert finish_search.windows(args, 144.0, 300.0, 60.0, 10.0) == {**args, "seconds": 50.0, "spend_fit": 45.0}
    late = finish_search.windows(args, 144.0, 230.0, 60.0, 10.0)  # (86 s left: the polish's 60, then 26 of the points' 45)
    assert late["seconds"] == 50.0 and late["spend_fit"] == pytest.approx(26.0) and late["spend"] == 45.0
    assert finish_search.windows(args, 144.0, 100.0, 60.0, 10.0)["seconds"] == 5.0
    held = finish_search.windows({**args, "tail": 300.0}, 144.0, 300.0, 60.0, 10.0)  # (never more than the time it has)
    assert held["tail"] == pytest.approx(180.0) and held["hard_end"] == 360.0  # (the task itself takes the seconds it used off)


class Task:
    """search_then_finish_task over stand-ins for its two halves."""

    def __init__(self, monkeypatch, found, stop=False):
        self.search, self.finish, self.now = None, None, 0.0
        self.report = SimpleNamespace(hurry=None)

        def optimize(engine, report, payload, skeleton, state=None, **search):
            self.search = {"state": state, **search}
            self.now += search["seconds"]
            if stop:
                self.report.hurry()
                with pytest.raises(Cancelled):
                    report({"evals": 1})
            if isinstance(found, BaseException):
                raise found
            return found

        def finalize(engine, report, payload, skeleton, state, **finish):
            self.finish = {"state": state, "hurry": self.report.hurry, **finish}
            return {**build("done", 900.0)}

        monkeypatch.setattr(inner, "optimize_task", optimize)
        monkeypatch.setattr(inner, "finalize_task", finalize)
        monkeypatch.setattr(finish_search.clock, "now", lambda: self.now)

    def __call__(self, start):
        args = {"payload": {"request": {"objective": "boss"}}, "skeleton": start["skeleton"], "state": start["state"], "seconds": 50.0,
                "regrow": 0.0, "spend": 45.0, "spend_fit": 45.0, "hard_end": 360.0, "tail": 200.0}
        name, given = finish_search.task(args, start, 144.0, {"seed": 7, "last": True})
        assert name == "builder.search.finish_search:search_then_finish_task"

        class Report:
            hurry = None

            def __call__(self, payload):
                return None

        self.report = Report()
        return finish_search.search_then_finish_task(None, self.report, **given)


def test_what_it_found_is_finished_in_the_time_left(monkeypatch):
    task = Task(monkeypatch, build("new", 400.0))
    final = task(build("start"))
    assert task.search == {"state": {"xml": "start"}, "seconds": 144.0, "seed": 7, "last": True}
    assert task.finish["state"] == {"xml": "new"} and task.finish["hard_end"] == pytest.approx(216.0)
    assert task.finish["tail"] == 200.0 and task.finish["hurry"] is None  # (the finish sets its own)
    assert final["searched_on"] == {"seconds": 144.0, "from_dps": 100.0, "dps": 400.0, "score": 4.0, "short": 0, "kept": True}
    assert final["evals"] == 10


@pytest.mark.parametrize("found", [build("worse", 50.0), build("short", 100.0, SHORT), Cancelled()])
def test_a_search_that_found_nothing_better_finishes_its_start(monkeypatch, found):
    task = Task(monkeypatch, found)
    final = task(build("start"))
    assert task.finish["state"] == {"xml": "start"} and not final["searched_on"]["kept"]


def test_a_stop_ends_the_search_and_leaves_the_least_finish(monkeypatch):
    task = Task(monkeypatch, build("new", 400.0), stop=True)
    task(build("start"))
    assert task.finish["state"] == {"xml": "new"} and task.finish["hard_end"] == 0.0 and task.finish["seconds"] == 5.0
    assert "spend" not in task.finish and "regrow" not in task.finish


def test_an_engine_out_of_memory_loses_its_own_line_only(monkeypatch):
    with pytest.raises(MemoryError):  # (the pool gives a WorkerError for it; pick_final skips it)
        Task(monkeypatch, MemoryError())(build("start"))
    key = lambda final: -final["dps"]  # noqa: E731
    assert run_module.pick_final([build("plain"), WorkerError("not enough memory")], key) == 0


MEMORY = WorkerError("LuaError: not enough memory")


@pytest.mark.parametrize("error,later,tries,delivered", [
    (MEMORY, 900.0, 2, 1300.0), (WorkerError("the worker process died"), 900.0, 2, 1300.0),
    (MEMORY, 5000.0, 1, 5000.0),  # (the finished line already beats what the best read while searching: 1,234)
    (WorkerError("a Lua error"), 900.0, 1, 900.0)])  # (not memory: it would fail the same way)
def test_the_best_build_gets_its_second_finish_when_memory_ran_out(run, monkeypatch, error, later, tries, delivered):  # noqa: F811
    """AUDIT109's A67-560: another line finished, so the best one, out of memory, was given up and the lesser delivered."""
    monkeypatch.delenv("POE2_SEARCH_FINISH_SEARCH", raising=False)
    run.seconds, run.workers = 600.0, 3
    asked = []

    def finish(args):
        asked.append(args)
        return error if len(asked) == 1 else finished(args["skeleton"], 1300.0)

    Pool.answers = {"finalize_task": finish, "search_then_finish_task": lambda a: finished(a["skeleton"], later)}
    result = run.execute()
    assert len(asked) == tries and result["dps"]["full"] == delivered and Pool.made[0].renewed == tries - 1
    assert any("finished again, more briefly" in n for n in result["notes"]) == (tries == 2)
    if tries == 2:
        assert asked[1]["seconds"] == 5.0 and asked[1]["state"] == asked[0]["state"] and "spend" not in asked[1]


def test_a_second_finish_that_fails_too_delivers_the_line_that_finished(run, monkeypatch):  # noqa: F811
    monkeypatch.delenv("POE2_SEARCH_FINISH_SEARCH", raising=False)
    run.seconds, run.workers = 600.0, 3
    Pool.answers = {"finalize_task": MEMORY, "search_then_finish_task": lambda a: finished(a["skeleton"], 900.0)}
    result = run.execute()
    assert result["dps"]["full"] == 900.0 and Pool.made[0].ran.count("finalize_task") == 2
    assert any("which failed too" in n for n in result["notes"])


def test_a_starting_build_that_never_uses_the_required_skill_is_no_floor(run):  # noqa: F811
    """AUDIT109's A67-561."""
    from builder.search import trial_pick

    unused = {"label": f"{trial_pick.USED_LABEL}: Ice Shot", "amount": 1.0, "hard": True}
    seed, new = build("seed", 9000.0, [unused]), build("new", 100.0, [{"label": "Life", "amount": 1.2, "hard": False}])
    assert run.floor_key(new) < run.floor_key(seed)
    assert run.floor_key(build("a", 100.0)) < run.floor_key(new) and run.floor_key(build("b", 200.0)) < run.floor_key(build("a", 100.0))


@pytest.mark.parametrize("later,delivered", [(5000.0, 5000.0), (900.0, 1300.0)])
def test_a_whole_run_delivers_the_best_finished_build(run, monkeypatch, later, delivered):  # noqa: F811
    monkeypatch.delenv("POE2_SEARCH_FINISH_SEARCH", raising=False)
    run.seconds, run.workers = 600.0, 3
    given = []

    def search_then_finish(args):
        given.append(args)
        return {**finished(args["skeleton"], later), "searched_on": {"seconds": 144.0, "score": 2.0, "kept": True}}

    Pool.answers = {"finalize_task": lambda a: finished(a["skeleton"], 1300.0), "search_then_finish_task": search_then_finish}
    result = run.execute()
    ran = Pool.made[0].ran
    assert ran.count("finalize_task") == 1 and ran.count("search_then_finish_task") == 2  # (one engine each)
    assert len({a["search"]["seed"] for a in given}) == 2 and all(a["search"]["seconds"] >= finish_search.LEAST for a in given)
    assert all("seconds" in a["finish"] and "state" not in a["finish"] for a in given)
    assert result["dps"]["full"] == delivered
    told = [n for n in result["notes"] if n.startswith("While one engine finished")]
    assert len(told) == (1 if later > 1300.0 else 0)
    assert [("searched_on" in row) for row in result["final_lines"]] == [False, True, True]


def test_the_gates_clock_finishes_one_build_as_before(run, monkeypatch):  # noqa: F811
    monkeypatch.delenv("POE2_SEARCH_FINISH_SEARCH", raising=False)
    run.seconds, run.workers, run.cpu_clock = 600.0, 3, True
    Pool.answers = {"finalize_task": lambda a: finished(a["skeleton"], 1300.0)}
    run.execute()
    assert "search_then_finish_task" not in Pool.made[0].ran
    if run_module.FINAL_LINES == 1:
        assert Pool.made[0].ran.count("finalize_task") == 1
