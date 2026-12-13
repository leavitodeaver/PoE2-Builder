"""FINALIZE11 (the manager 13 Dec 14:56 (2)): the reserve reads the ~90th percentile of a slow step's recent readings,
not the slowest; the finish pass's one-pass estimate its median (the confirm pass keeps the ~90th percentile); a run
whose finalize worker got under LOADED_SHARE of the processor records nothing."""
import inspect
import time

import pytest

from builder.search import inner, tail_costs


def _record(workers, rows):
    for row in rows:
        tail_costs.record(workers, row)


def test_one_slow_run_no_longer_sets_the_reserve(tmp_path, monkeypatch):
    # (FINALIZE10's costs_1w: four quiet finish passes and one loaded 315 s pass)
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    _record(1, [{"finish pass": v, "flask fill": f} for v, f in ((40.0, 50.0), (44.0, 52.0), (315.0, 208.0),
                                                                  (38.0, 55.0), (42.0, 60.0))])
    c = tail_costs.costs(1)
    assert c["finish pass"] == pytest.approx(42.0)  # (the median pass, not 315)
    # (the confirm pass: the ~90th percentile, linear: 44 + 0.6 x (315 - 44))
    assert c["confirm pass"] == pytest.approx(44.0 + 0.6 * (315.0 - 44.0))
    assert tail_costs._median({"flask fill": [50.0, 52.0, 208.0, 55.0, 60.0]}, "flask fill") == pytest.approx(
        60.0 + 0.6 * (208.0 - 60.0))  # (a WORST step: the ~90th percentile, not 208)
    monkeypatch.setattr(tail_costs, "P90", False)  # (POE2_SEARCH_RESERVE_P90=0: the slowest, as before)
    assert tail_costs.costs(1)["finish pass"] == 315.0


def test_a_loaded_runs_readings_are_not_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    tail_costs.record(1, {"finish pass": 40.0, "cpu share": 0.95})
    tail_costs.record(1, {"finish pass": 315.0, "cpu share": 0.31}, warm=9.0)  # (a loaded PC: nothing recorded)
    assert tail_costs._read()["1"] == {"finish pass": [40.0]}
    tail_costs.record(1, {"finish pass": 41.0})  # (no reading of the share: recorded, as before)
    assert tail_costs._read()["1"]["finish pass"] == [40.0, 41.0]
    monkeypatch.setattr(tail_costs, "P90", False)
    tail_costs.record(1, {"finish pass": 315.0, "cpu share": 0.31})
    assert tail_costs._read()["1"]["finish pass"] == [40.0, 41.0, 315.0]
    assert "cpu share" not in tail_costs._read()["1"]  # (the share is a test, not a step cost)


def test_finalize_reads_its_workers_processor_share():
    cpu, wall = time.process_time(), time.perf_counter()
    end = time.perf_counter() + 0.05
    while time.perf_counter() < end:  # (busy: near 1)
        pass
    assert inner.cpu_share(cpu, wall) > 0.5
    cpu, wall = time.process_time(), time.perf_counter()
    time.sleep(0.1)  # (idle, as a worker waiting for the processor: near 0)
    assert inner.cpu_share(cpu, wall) < tail_costs.LOADED_SHARE
    src = inspect.getsource(inner.finalize_task)
    assert '"cpu share": cpu_share(cpu_started, wall)' in src and "cpu_started = time.process_time()" in src


class _Objective:
    def __init__(self, scale, flask_part):
        self.scale, self.flask_uptime_factor = scale, flask_part

    def dps(self, stats):
        return stats["FullDPS"] * self.scale


class _Build:
    def __init__(self, scale, flask_part):
        self.objective = _Objective(scale, flask_part)
        self.stats = {"FullDPS": 1.0e6, "CombinedDPS": 1.0e6}
        self.equipped = {}

    def call(self, name, **_):
        assert name == "noFlaskDps"
        return {"FullDPS": 1.0e6, "CombinedDPS": 1.0e6}


def test_the_fight_takes_the_flasks_off_once(monkeypatch):
    from builder.search import flasks

    # (scored x0.44 of Full DPS, of which the flask slots' own x0.6: PoB's no-flask reading has them off already)
    once = flasks.fight_length(_Build(0.44, 0.6))
    twice = flasks.fight_length(_Build(0.44, 1.0))
    assert once[0] == pytest.approx(twice[0] * 0.6)
    assert "the flask and charm slots' own x0.600 taken out" in once[1]
    assert flasks.fight_length(_Build(0.9, 0.5))[0] == pytest.approx(twice[0] * 0.44)  # (capped at x1: never shorter)
    monkeypatch.setattr(flasks, "FIGHT_FLASK_ONCE", False)  # (POE2_SEARCH_FIGHT_FLASK_ONCE=0: as before)
    assert flasks.fight_length(_Build(0.44, 0.6))[0] == pytest.approx(twice[0])
