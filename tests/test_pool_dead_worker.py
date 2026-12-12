"""A pool worker that dies must fail the pool fast, never hang it (POE2T6685, 29 Nov 2026: 133 wall minutes lost).

QSOLVE1's test (scratch/qsolve1/poolfix), put in tests/ by SEARCH49 with pool_dead_worker.diff applied (commit on s49-pool). No PoB engine is booted. QSOLVE1 ran it against scratch\\qsolve1\\poolfix\\pool_patched.py
through POE2_POOL_UNDER_TEST (a path to a pool.py to load in place of builder.pob.pool); without that variable it tests the repository's own."""
import importlib.util
import multiprocessing as mp
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def _pool():
    path = os.environ.get("POE2_POOL_UNDER_TEST")
    if not path:
        from builder.pob import pool
        return pool
    spec = importlib.util.spec_from_file_location("pool_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _answers_late(conn, seconds):
    time.sleep(seconds)
    conn.send(("ready", 1.5))
    conn.recv()


def _answers_then_exits(conn):
    conn.send(("ready", 2.5))


def _exits_silently(conn):
    os._exit(7)


def _start(target, *args):
    context = mp.get_context("spawn")
    parent, child = context.Pipe()
    proc = context.Process(target=target, args=(child, *args), daemon=True)
    proc.start()
    child.close()
    return parent, proc


def test_a_slow_healthy_worker_is_waited_for():
    pool = _pool()
    conn, proc = _start(_answers_late, 3.0)   # (longer than ALIVE_POLL_S: several looks at a live process)
    assert pool.EnginePool._receive(conn, proc) == 1.5
    conn.send(None)
    proc.join(10)


def test_an_answer_sent_just_before_the_worker_ended_is_still_read():
    pool = _pool()
    conn, proc = _start(_answers_then_exits)
    proc.join(30)
    assert not proc.is_alive()
    assert pool.EnginePool._receive(conn, proc) == 2.5


def test_a_worker_that_ends_without_answering_raises_instead_of_hanging():
    pool = _pool()
    conn, proc = _start(_exits_silently)
    started = time.time()
    try:
        pool.EnginePool._receive(conn, proc)
    except pool.WorkerError as error:
        assert isinstance(error, pool.WorkerDied) and time.time() - started < 60
    else:
        raise AssertionError("no error for a dead worker")


def test_a_worker_that_dies_importing_its_main_module_fails_the_pool_in_seconds():
    """The real case: the spawned child dies before it has taken its end of the pipe, so the pipe never closes. A script of its own, because the
    child must fail while importing its MAIN module. Under the old pool this waits for ever (the time limit then fails the test)."""
    from builder.pob import slots

    if os.environ.get(slots.GUARD_VARIABLE):  # (TESTFIX1) the child's EnginePool is refused before it starts (PERF27's guard)
        pytest.skip("starts an EnginePool, refused outside the PC queue / probe server (tests/conftest.py guard)")
    script =HERE / "repro_hang.py" if (HERE / "repro_hang.py").exists() else HERE / "fixtures" / "pool_dead_worker_main.py"
    which = "patched" if os.environ.get("POE2_POOL_UNDER_TEST") else "tracked"
    out = subprocess.run([sys.executable, str(script), which], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                         stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert out.returncode == 3 and "FAILED FAST: WorkerDied" in out.stdout, (out.returncode, out.stdout[-400:])
    assert out.stdout.count("MemoryError") + out.stderr.count("MemoryError") >= 2   # (started once more, then gave up: BOOT_RETRIES = 1)


if __name__ == "__main__":
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    bad = 0
    for n, f in fns:
        try:
            f()
            print("PASS", n)
        except Exception as e:
            bad += 1
            print("FAIL", n, repr(e)[:500])
    print("%d passed, %d failed" % (len(fns) - bad, bad))
    sys.exit(1 if bad else 0)
