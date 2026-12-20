"""PERF186 row 3 (the manager 18 Dec 09:19: the search honours the time THE USER gives it): each round's search tasks end
on their own deadline (run.task_close), an unread worker count reads the nearest measured one's finish costs
(tail_costs.runs_for), and the light support fill ends where the required steps after it still fit (inner.HARD_TAIL)."""
import json
from types import SimpleNamespace

from builder.search import inner, run as run_module, tail_costs


def test_task_close_is_the_slowest_search_tasks_wall_past_its_seconds(monkeypatch):
    monkeypatch.setattr(run_module, "TASK_CLOSE_MEDIAN", False)  # (PERF188 row 1: the median by default)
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


class _FinishBuild:
    """A build whose every finish pass raises the DPS (never at rest): snapshot / restore its reading."""

    def __init__(self):
        self.score, self.stats = 1.0, {"dps": 100.0}
        self.objective = SimpleNamespace(dps=lambda stats: stats["dps"])
        self.restored = None

    def snapshot(self):
        return (self.score, dict(self.stats))

    def restore(self, snap):
        self.restored = snap
        self.score, self.stats = snap[0], dict(snap[1])


def _finish(monkeypatch, hard_end, switch=True, end_in_pass_one=False):
    monkeypatch.setattr(inner, "HARD_TAIL", switch)
    build = _FinishBuild()
    search = SimpleNamespace(build=build)
    hard = inner.FinalizeClock(hard_end)
    ran = []

    def one_pass():
        ran.append(1)
        build.score += 1.0
        build.stats["dps"] += 50.0
        if end_in_pass_one and len(ran) == 1:
            hard.end = inner.clock.now() + 1.0  # (the hard end comes during the first pass: no second pass fits)

    readings = inner.finish_to_rest(search, one_pass, done=1, hard=hard, ahead=60.0, confirm_ahead=60.0)
    return search, build, ran, readings


def test_past_the_hard_end_one_pass_runs_then_the_lower_state_is_delivered(monkeypatch):
    search, build, ran, _ = _finish(monkeypatch, 10_000.0, end_in_pass_one=True)
    assert len(ran) == 1 and search.finish_cut is True and search.finish_at_rest is False
    assert build.stats["dps"] == 100.0 and build.restored is not None  # (the lower of the two readings: before the pass)
    assert "the lower shown" in search.finish_note and "cut by the run's time limit" in search.finish_note


def test_with_the_switch_off_the_capped_last_pass_runs_past_the_end(monkeypatch):
    _, _, ran, _ = _finish(monkeypatch, 10_000.0, switch=False, end_in_pass_one=True)
    assert len(ran) >= 2  # (FINALIZE3: the capped last pass, past the end; POE2T32788's 115 s)


def test_with_time_left_the_passes_run_as_before(monkeypatch):
    _, _, on, _ = _finish(monkeypatch, 10_000.0)
    _, _, off, _ = _finish(monkeypatch, 10_000.0, switch=False)
    assert len(on) == len(off) >= 2
