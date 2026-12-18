"""PERF186 row 3 (the manager 18 Dec 09:19: the search honours the time THE USER gives it): each round's search tasks end
on their own deadline (run.task_close), an unread worker count reads the nearest measured one's finish costs
(tail_costs.runs_for), and the light support fill ends where the required steps after it still fit (inner.HARD_TAIL)."""
import json
from types import SimpleNamespace

from builder.search import inner, run as run_module, tail_costs


def test_task_close_is_the_slowest_search_tasks_wall_past_its_seconds():
    tasks = [("builder.search.inner:optimize_task", {"seconds": 43.9}),
             ("builder.search.inner:optimize_task", {"seconds": 43.9}),
             ("builder.search.coarse:wrapped", {"target": "builder.search.inner:optimize_task", "seconds": 18.8})]
    raw = [{"wall": 69.0}, {"wall": 46.1}, {"wall": 33.7}]
    assert abs(run_module.task_close(tasks, raw, 0.0) - 25.1) < 1e-9


def test_task_close_keeps_the_last_reading_without_a_timed_search_task():
    assert run_module.task_close([("builder.pob.pool:warm_task", {})], [None], 7.5) == 7.5
    # (a failed task: no wall) and never below 0
    tasks = [("builder.search.inner:optimize_task", {"seconds": 60.0})] * 2
    assert run_module.task_close(tasks, [RuntimeError("x"), {"wall": 59.0}], 3.0) == 0.0


def test_an_unread_worker_count_reads_the_nearest_measured_one(tmp_path, monkeypatch):
    path = tmp_path / "costs.json"
    path.write_text(json.dumps({"1": {"fillers": [250.0]}, "5": {"fillers (light)": [90.0]}}), encoding="utf-8")
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(path))
    assert tail_costs.runs_for(1) == {"fillers": [250.0]}
    assert tail_costs.runs_for(2) == {"fillers": [250.0]}  # (1 is nearer than 5)
    assert tail_costs.runs_for(3) == {"fillers (light)": [90.0]}  # (a tie: the larger count)
    assert tail_costs.costs(3)["fillers"] == 90.0
    monkeypatch.setattr(tail_costs, "NEAREST", False)
    assert tail_costs.runs_for(3) == {}
    assert tail_costs.costs(3)["fillers"] == tail_costs.DEFAULTS["fillers"]


def test_no_readings_at_all_still_read_the_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "none.json"))
    assert tail_costs.runs_for(3) == {}
    assert tail_costs.costs(3)["finish pass"] == tail_costs.DEFAULTS["finish pass"]


def _search(seen):
    build = SimpleNamespace(score=1.0, stop_at=None, stopped=False, snapshot=lambda: "s", restore=lambda s: None,
                            unfinished=[])
    return SimpleNamespace(build=build, gems=SimpleNamespace(light_fill=lambda deadline=None: seen.setdefault(
        "deadline", deadline) and {}))


def test_the_light_support_fill_ends_where_the_steps_after_it_fit(monkeypatch):
    monkeypatch.setattr(inner, "HARD_TAIL", True)
    seen: dict = {}
    hard = inner.FinalizeClock(100.0)  # (the hard end 100 s from now)
    inner.light_supports(_search(seen), [], hard=hard, owe=95.0)
    assert seen["deadline"] <= hard.end - 95.0 + 1e-6


def test_no_time_left_skips_the_light_support_fill_and_says_so(monkeypatch):
    monkeypatch.setattr(inner, "HARD_TAIL", True)
    noted = []
    monkeypatch.setattr(inner.unfinished, "note", lambda build, step, part, **kw: noted.append((step, part)))
    seen: dict = {}
    trace: list = []
    hard = inner.FinalizeClock(10.0)
    assert inner.light_supports(_search(seen), trace, late=True, hard=hard, owe=60.0) == {}
    assert "deadline" not in seen
    assert noted == [("finalize", "light supports (late)")]
    assert trace[-1][0] == "light supports (late): cut by the run's time limit"


def test_the_switch_off_keeps_finalize6s_light_supports(monkeypatch):
    monkeypatch.setattr(inner, "HARD_TAIL", False)
    seen: dict = {}
    hard = inner.FinalizeClock(10.0)
    inner.light_supports(_search(seen), [], hard=hard, owe=60.0)
    assert seen["deadline"] > hard.end  # (its own window, past the end)


def test_no_hard_end_keeps_the_window():
    seen: dict = {}
    inner.light_supports(_search(seen), [], hard=inner.FinalizeClock(None), owe=60.0)
    assert "deadline" in seen
