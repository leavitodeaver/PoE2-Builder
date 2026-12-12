"""(FINALIZE5; the manager's ruling 11 Dec 23:58 (2)) finalize's required tail: measured per run, reserved in every plan,
only its lighter forms past the hard end, and the Run page's shortest workable time. Pure: no PoB."""
from __future__ import annotations

import inspect
import json

from builder.search import inner, tail_costs


def test_costs_default_then_follow_the_median_of_recent_runs(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    assert tail_costs.costs(1) == tail_costs.DEFAULTS
    assert tail_costs.required_tail_seconds(1) == sum(tail_costs.DEFAULTS[s] for s in tail_costs.STEPS)
    for finish in (10.0, 20.0, 30.0, 40.0, 50.0, 60.0):  # (the last RECENT kept: 20-60, median 40)
        tail_costs.record(1, {"finish pass": finish, "fillers": 5.0, "press rates": 1.0, "bogus": 3.0}, warm=2.0)
    data = json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))
    assert data["1"]["finish pass"] == [20.0, 30.0, 40.0, 50.0, 60.0] and "bogus" not in data["1"]
    assert tail_costs.costs(1)["finish pass"] == 40.0 and tail_costs.costs(1)["warm"] == 2.0
    assert tail_costs.required_tail_seconds(1) == 46.0
    assert tail_costs.costs(3) == tail_costs.DEFAULTS  # (another worker count: its own record)
    assert tail_costs.required_tail_seconds(1, measured=False) == sum(tail_costs.DEFAULTS[s] for s in tail_costs.STEPS)


def test_a_stalled_reading_is_not_recorded_and_a_bad_file_reads_as_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    tail_costs.record(2, {"fillers": tail_costs.MAX_SECONDS + 1})
    assert tail_costs.costs(2) == tail_costs.DEFAULTS
    (tmp_path / "c.json").write_text("not json", encoding="utf-8")
    assert tail_costs.costs(2) == tail_costs.DEFAULTS
    tail_costs.record(2, {"fillers": 7.0})  # (a bad file is replaced, never raised on)
    assert tail_costs.costs(2)["fillers"] == 7.0


def test_the_switch_off_reserves_nothing_and_gives_no_hint(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")
    assert tail_costs.required_tail_seconds(1) == 0.0 and tail_costs.shortest_minutes(1) is None
    tail_costs.record(1, {"fillers": 5.0})
    assert not (tmp_path / "c.json").exists()


def test_the_shortest_workable_time_holds_the_tail(tmp_path, monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    seconds = tail_costs.shortest_seconds(1)
    assert seconds > tail_costs.required_tail_seconds(1) + run_module.MIN_PROBE
    assert tail_costs.shortest_minutes(1) == -(-seconds // 60)


def test_finalize_measures_its_required_steps_from_the_trace():
    trace = [["loaded", 0, 0.2, 0.2, 0], ["press rates", 0, 78.0, 78.0, 1], ["uptimes", 0, 100.5, 100.5, 1],
             ["fillers (trials' window ended)", 0, 129.8, 129.8, 1], ["finish passes 2", 0, 174.3, 174.3, 1]]
    out = inner.tail_costs(trace, 1)  # (POE2T20727's rows)
    assert out == {"press rates": 78.0 - 0.2, "fillers": 129.8 - 100.5, "finish pass": 174.3 - 129.8}
    assert inner.tail_costs(trace, 0).get("finish pass") is None  # (no pass run there: no reading)


def test_the_late_press_rounds_end_their_trials_by_the_hard_end(monkeypatch):
    monkeypatch.setattr(inner.clock, "now", lambda: 1000.0)
    hard = inner.FinalizeClock(20.0)
    assert inner.press_end(hard) == 1020.0 and inner.press_end(inner.FinalizeClock(None)) == float("inf")
    monkeypatch.setattr(inner, "PRESS_HARD", False)
    assert inner.press_end(hard) == float("inf")
    src = inspect.getsource(inner.finalize_task)
    assert 'press_round(float("inf"))' not in src and src.count("press_round(press_end(hard))") == 2
    assert '"tail_costs": tail_costs(trace, finish_here)' in src


def _run(seconds=120.0, workers=1, cpu_clock=False):
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    request = {"schema_version": 1, "name": "f5", "level": 90, "main_skill": "Arc", "ascendancies": ["Stormweaver"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    return run_module.Run(BuildRequest(**request), seconds=seconds, workers=workers, cpu_clock=cpu_clock)


def test_every_plan_reserves_the_required_tail_out_of_the_search(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    run = _run(600.0)
    _, finalize = run.plan(1)
    assert run.required_tail_seconds == tail_costs.required_tail_seconds(1) > 0
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")
    _, without = _run(600.0).plan(1)
    assert abs(finalize - without - run.required_tail_seconds) < 1e-9
    monkeypatch.delenv("POE2_SEARCH_REQUIRED_TAIL")
    tail_costs.record(1, {"finish pass": 1.0, "fillers": 1.0, "press rates": 1.0})
    gate = _run(600.0, cpu_clock=True)
    gate.plan(1)
    assert gate.required_tail_seconds == tail_costs.required_tail_seconds(1, measured=False)  # (the gates' clock: defaults)
    assert _run(600.0).plan(1) and tail_costs.required_tail_seconds(1) == 3.0  # (this PC's own, outside the gates)


def test_the_run_records_its_costs_and_keeps_the_reserve_out_of_the_polish():
    from builder.search import run as run_module

    src = inspect.getsource(run_module.Run.execute)
    assert 'tail_costs.record(self.workers, final.get("tail_costs")' in src and "not self.cpu_clock" in src
    assert 'getattr(self, "required_tail_seconds", 0.0)' in src


def test_the_settings_api_gives_the_run_pages_shortest_time(tmp_path, monkeypatch):
    from pathlib import Path

    from builder.web import app

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    monkeypatch.setattr(app.settings, "workers", lambda: 2)
    got = app.get_settings()
    assert got["workers"] == 2 and got["shortest_minutes"] == tail_costs.shortest_minutes(2) >= 1
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")
    assert app.get_settings()["shortest_minutes"] is None
    static = Path(app.__file__).resolve().parent / "static"
    html, js = (static / "index.html").read_text(encoding="utf-8"), (static / "app.js").read_text(encoding="utf-8")
    assert 'id="effort-hint"' in html
    assert "function effortHint()" in js and 'addEventListener("input", effortHint)' in js
    assert "shortestMinutes = s.shortest_minutes" in js and "shortestMinutes = now.shortest_minutes" in js
