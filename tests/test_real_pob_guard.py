"""No real PoB engine in a pytest run the PC queue or the probe server didn't start (PERF27; tests/conftest.py,
builder/pob/slots.py refuse_outside_queue). Engine-free: nothing here boots PoB (a refused boot never loads it)."""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from builder.pob import slots

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def outside(monkeypatch):
    """This process as a guarded run outside the queue, whatever started the real run."""
    monkeypatch.delenv("PC_QUEUE_KIND", raising=False)
    monkeypatch.delenv(slots.PERF_OVERRIDE_VARIABLE, raising=False)
    monkeypatch.setenv(slots.GUARD_VARIABLE, "tests/test_x.py::test_boots_pob")


def test_a_boot_outside_the_queue_is_refused_and_names_the_test(outside, monkeypatch):
    monkeypatch.setattr(slots, "_held", None)
    with pytest.raises(slots.RealPobRefused) as refused:
        slots.take()
    text = str(refused.value)
    assert "tests/test_x.py::test_boots_pob" in text and "probe server" in text and "POE2_REAL_POB=0 is NOT a switch" in text
    assert slots._held is None  # refused before any slot was taken


def test_the_queue_and_the_probe_server_still_boot(outside, monkeypatch):
    """Both set PC_QUEUE_KIND for the run (the queue's run_env; probe_server.probe_env): the guard lets them through,
    even with the guard's variable inherited from an outer run."""
    monkeypatch.setenv("PC_QUEUE_KIND", "test")
    slots.refuse_outside_queue()  # no raise


def test_no_mark_no_guard(monkeypatch):
    """Outside pytest (gate4, probes, the user's own runs) nothing marks the process: nothing is refused."""
    monkeypatch.delenv("PC_QUEUE_KIND", raising=False)
    monkeypatch.delenv(slots.GUARD_VARIABLE, raising=False)
    slots.refuse_outside_queue()


def test_a_pool_is_refused_before_any_worker_starts(outside, monkeypatch):
    """(PERF31) 'no worker started' is checked directly: every way a pool starts a worker process is watched. The old
    proxy (refused in under 5 s) failed at ~96 % CPU in TRAIN 169's 11961 (25 s): under xdist, conftest's pool turn makes
    EnginePool wait for another worker's pool to close BEFORE it runs, so the clock measured that wait, not a spawn."""
    import multiprocessing.context as mp_context

    from builder.pob.pool import EnginePool

    spawned = []
    monkeypatch.setattr(EnginePool, "_spawn", lambda self: spawned.append("pool") or (_ for _ in ()).throw(AssertionError("spawned")))
    monkeypatch.setattr(mp_context.BaseContext, "Process", property(lambda self: spawned.append("mp") or (_ for _ in ()).throw(
        AssertionError("a process was made"))), raising=False)
    with pytest.raises(slots.RealPobRefused):
        EnginePool(workers=2)
    assert spawned == []  # no worker process was spawned


def test_a_child_process_inherits_the_guard(outside):
    """A script a test starts (a benchmark, a pool's worker) is refused too, before PoB loads."""
    code = "from builder.pob.engine import PobEngine\nPobEngine()\n"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=dict(os.environ), capture_output=True, text=True, timeout=120)
    assert out.returncode != 0 and "RealPobRefused" in out.stderr and "tests/test_x.py::test_boots_pob" in out.stderr


INNER = textwrap.dedent('''
    import os

    def test_boots_pob():
        from builder.pob.engine import PobEngine
        PobEngine().call("version")

    def test_says_its_mark():
        print("MARK=" + repr(os.environ.get("POE2_PYTEST_OUTSIDE_QUEUE")))
''')


def _inner_run(tmp_path, kind: str | None, test: str, *extra: str) -> subprocess.CompletedProcess:
    """tests/conftest.py loaded as a plugin into a pytest run on a file outside tests/, from this folder."""
    (tmp_path / "test_inner.py").write_text(INNER, encoding="utf-8")
    env = {k: v for k, v in os.environ.items()
           if k not in ("PC_QUEUE_KIND", slots.GUARD_VARIABLE, slots.PERF_OVERRIDE_VARIABLE, "PYTEST_ADDOPTS")}
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "tests"), str(ROOT)])
    if kind:
        env["PC_QUEUE_KIND"] = kind
    return subprocess.run([sys.executable, "-m", "pytest", "-s", *extra, "-p", "no:cacheprovider", "-p", "conftest",
                           "--rootdir", str(tmp_path), str(tmp_path / "test_inner.py") + "::" + test],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)


def test_conftest_refuses_a_local_runs_engine_and_names_the_test(tmp_path):
    """(TESTFIX1, eadfb0554; AUDIT75 A67-116) The refusal is reported as a SKIP, not a failure, and its reason carries
    the guard's refusal (RealPobRefused, its message naming the test): the engine is still never booted."""
    out = _inner_run(tmp_path, None, "test_boots_pob", "-rs")
    assert out.returncode == 0 and "1 skipped" in out.stdout, out.stdout[-3000:]
    assert "PoE2 guard: this run was not started by the PC queue or the probe server" in out.stdout  # the header
    assert "RealPobRefused" in out.stdout and "test_inner.py::test_boots_pob" in out.stdout
    assert "refused to boot a real PoB engine" in out.stdout


def test_conftest_leaves_a_queue_or_probe_server_run_unmarked(tmp_path):
    out = _inner_run(tmp_path, "test", "test_says_its_mark")
    assert out.returncode == 0, out.stdout[-3000:]
    assert "MARK=None" in out.stdout and "PoE2 guard" not in out.stdout


def test_conftest_marks_a_local_run_with_the_running_test(tmp_path):
    out = _inner_run(tmp_path, None, "test_says_its_mark")
    assert out.returncode == 0, out.stdout[-3000:]
    assert "MARK='test_inner.py::test_says_its_mark'" in out.stdout
