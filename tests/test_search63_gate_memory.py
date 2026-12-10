"""SEARCH63 (PERF27's (2a), the manager's OK 5 Dec 13:38): gate4 out of PC memory while scoring a REFERENCE (POE2T10130
waited 8 h for its place, then died of MemoryError beside a 29 GB run) waits for free memory and scores it once more on
new engines; a second memory failure ends the run with a distinct 'out of PC memory' line and exit code. Pure: no PoB."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def gate4():
    spec = importlib.util.spec_from_file_location("gate4_memory", ROOT / "benchmarks" / "gate4.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_out_of_memory_knows_pythons_and_pobs_memory_errors(gate4):
    assert gate4.out_of_memory(MemoryError())
    assert gate4.out_of_memory(RuntimeError("facts: not enough memory"))
    assert not gate4.out_of_memory(ValueError("no skeleton for the reference's main"))


def test_wait_for_memory_waits_until_room_or_the_limit(gate4):
    from itertools import count

    ticks = count()
    clock = lambda: next(ticks) * 15.0  # noqa: E731 (each reading 15 s later)
    readings = iter([2.0, 3.0, 7.0])
    assert gate4.wait_for_memory(6.0, 600.0, free=lambda: next(readings), sleep=lambda s: None, clock=clock)[:2] == (True, 7.0)
    ticks = count()
    reached, last, waited = gate4.wait_for_memory(6.0, 60.0, free=lambda: 1.0, sleep=lambda s: None, clock=clock)
    assert (reached, last) == (False, 1.0) and waited >= 60.0
    assert gate4.wait_for_memory(6.0, 60.0, free=lambda: None, sleep=lambda s: None, clock=clock)[:2] == (False, None)


def test_a_reference_out_of_memory_is_scored_once_more_on_new_engines(gate4, capsys):
    calls, renewed = [], []

    def score():
        calls.append(1)
        if len(calls) == 1:
            raise MemoryError()
        return ("2b75d", "request", 1.0, {})

    found = gate4.retry_on_memory(score, "2b75d", lambda: renewed.append(1), wait=lambda: (True, 7.5, 30.0))
    assert found == ("2b75d", "request", 1.0, {}) and len(calls) == 2 and renewed == [1]
    assert "scoring it once more on new engines" in capsys.readouterr().out


def test_a_second_memory_failure_stops_the_gate_with_its_own_line_and_code(gate4, capsys):
    def score():
        raise RuntimeError("fairReference: not enough memory")

    with pytest.raises(SystemExit) as stop:
        gate4.retry_on_memory(score, "2b75e", lambda: None, wait=lambda: (False, 2.0, 600.0))
    assert stop.value.code == gate4.OUT_OF_MEMORY_EXIT == 75
    assert "out of PC memory" in capsys.readouterr().out


def test_other_errors_are_not_retried(gate4):
    renewed = []

    def score():
        raise ValueError("no skeleton")

    with pytest.raises(ValueError):
        gate4.retry_on_memory(score, "x", lambda: renewed.append(1), wait=lambda: (True, 9.0, 0.0))
    assert renewed == []
    assert gate4.retry_on_memory(lambda: None, "x", lambda: renewed.append(1)) is None  # (a skipped reference)


@pytest.mark.skipif(os.name != "nt", reason="GlobalMemoryStatusEx is Windows'")
def test_free_memory_reads_the_pc(gate4):
    free = gate4.free_memory_gb()
    assert free is not None and 0 < free < 4096


class _Stop(Exception):
    pass


def _main_with_fakes(gate4, monkeypatch, tmp_path, fair_reference):
    """gate4.main's reference loop with every PoB / price / search step faked; optimize stops the run, so `seen` holds
    what the loop handed on (the references) and `engines` how many engines were booted / closed."""
    from types import SimpleNamespace

    from builder.search import inner

    (tmp_path / "2b75x.txt").write_text("code", encoding="utf-8")
    engines = {"booted": 0, "closed": 0}

    class FakeEngine:
        def __init__(self):
            engines["booted"] += 1

        def call(self, method, **kw):
            return {"passives": [], "items": [], "skillGroups": []} if method == "facts" else {}

        def close(self):
            engines["closed"] += 1

    request = SimpleNamespace(main_skill="Spark", floors=SimpleNamespace(model_dump=lambda **kw: {}))
    seen = {}

    def optimize(request, **kw):
        raise _Stop()

    for name, value in {"PobEngine": FakeEngine, "REFERENCE_DIR": tmp_path, "GameData": lambda: SimpleNamespace(keystones=[]),
                        "reference_request": lambda *a, **k: request, "own_config_dps": lambda engine, req: 1000.0,
                        "fair_reference": fair_reference, "Context": lambda payload: None, "make_payload": lambda req: {},
                        "default_floors_note": lambda short: {"note": ""}, "optimize": optimize,
                        "codes": SimpleNamespace(decode=lambda text: "<xml/>"), "bosses": None,
                        "PriceFeed": lambda: SimpleNamespace(table=lambda *a, **k: SimpleNamespace(league="x", warnings=[])),
                        "code_root": lambda: "here", "commit": lambda: "c0ffee"}.items():
        monkeypatch.setattr(gate4, name, value)
    monkeypatch.setattr(inner, "apply_passive_corrections", lambda build, ctx: None)
    monkeypatch.setattr(gate4, "wait_for_memory", lambda *a, **k: (True, 8.0, 0.0))
    monkeypatch.setattr("sys.argv", ["gate4.py", "2b75x"])
    with __import__("pytest").raises(_Stop):
        gate4.main()
    return engines


def test_gate4_main_scores_its_references_through_the_retry(gate4, monkeypatch, tmp_path, capsys):
    calls = []

    def fair_reference(engine, xml, request, legal=False, main_group=None, main_active=None):  # (TRAIN176: SEARCH73 bac7ca995 passes main_active)
        calls.append(legal)
        if len(calls) == 1:
            raise MemoryError()  # (the first fair pass runs out of memory once)
        return {"dps": 500.0, "short": [], "floor_stats": {}}

    engines = _main_with_fakes(gate4, monkeypatch, tmp_path, fair_reference)
    out = capsys.readouterr().out
    assert "scoring it once more on new engines" in out and "2b75x: reference 1,000 with its own PoB config, 500" in out
    assert calls == [False, False, True]  # (the failed pass, then both passes again on the new engines)
    assert engines["booted"] >= 3 and engines["closed"] >= 1  # (own engine at start, fair; both renewed)
