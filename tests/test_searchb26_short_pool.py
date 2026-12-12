"""SEARCHB26 (the manager 10 Dec 20:07): a search whose engine pool started short of the engines asked says so in a plain
note and carries both counts, and the gate harness voids its reading. Why: gate runs POE2T17053 and 17055 each started 1
of 3 engines beside another gate run (the PC's 6 PoB slots, builder/pob/slots.py) and lost their A/B silently. Pure: no
engine boots (a stand-in pool)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))

import gate_median  # noqa: E402

from builder.search.run import Run, short_pool  # noqa: E402


class FakePool:
    def __init__(self, size: int) -> None:
        self.size = size


def bare_run(workers: int) -> Run:
    run = object.__new__(Run)  # (no request or engines: only what pool_started reads)
    run.workers = workers
    run.notes = []
    run.events = []
    run.emit = lambda kind, **fields: run.events.append((kind, fields))
    return run


def test_short_pool_reason():
    assert short_pool({"workers": 1, "workers_asked": 3}) == "short pool: 1 of 3 PoB engines started"
    assert short_pool({"workers": 3, "workers_asked": 3}) is None
    assert short_pool({"workers": 1}) is None  # (a result from before the count was kept: no claim either way)
    assert short_pool({}) is None


def test_pool_started_short_notes_it():
    run = bare_run(3)
    run.pool_started(FakePool(1))
    assert (run.workers, run.workers_asked) == (1, 3)
    assert len(run.notes) == 1 and "Only 1 of the 3 PoB engines" in run.notes[0]
    assert ("status", {"message": "Short of engines: 1 of 3 started"}) in run.events
    assert short_pool({"workers": run.workers, "workers_asked": run.workers_asked})


def test_pool_started_full_says_nothing():
    run = bare_run(3)
    run.pool_started(FakePool(3))
    assert (run.workers, run.workers_asked) == (3, 3)
    assert run.notes == [] and run.events == []


def row(name: str, dps: float, void: str | None) -> dict:
    return {"name": name, "dps": dps, "ratio": 1.0, "feasible": True, "passed": None if void else True,
            "floors_from": "fair", "reference_dps": dps, "void": void}


def test_gate_median_leaves_void_rows_out(tmp_path, capsys):
    path = tmp_path / "gate4-x.json"
    path.write_text(json.dumps({"seed_base": 0, "commit": None, "rows": [
        row("full", 100.0, None), row("short", 5.0, "short pool: 1 of 3 PoB engines started")]}), encoding="utf-8")
    runs = gate_median.load([str(path)])
    assert list(runs) == ["full"]
    assert "[VOID] short in gate4-x.json: short pool: 1 of 3 PoB engines started: left out" in capsys.readouterr().out
