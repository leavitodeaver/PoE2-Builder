"""SEARCHB47 row 2 (POE2T32173: 2 engines with 1.7 GB between them, "every search task failed", no build): a task whose
engine ran out of memory is tried once more, on fewer engines, and a run with nothing to show says why in plain words.
No PoB: the pool's workers are threads behind real pipes."""
from __future__ import annotations

import multiprocessing as mp
import os
import threading
from types import SimpleNamespace

import pytest

from builder.pob import pool as pool_module
from builder.pob.pool import DIED, EnginePool, WorkerError
from builder.search import partial_build, run as run_module

OOM = "Traceback ...\nbuilder.pob.engine.PobError: setConfig: not enough memory"


class ThreadPool(EnginePool):
    """EnginePool with threads for engines. `act(task name, engines alive, try number)` gives an answer, or raises."""

    def __init__(self, size, act):
        self.act, self.tries, self.log, self.alive, self.lock = act, {}, [], 0, threading.Lock()
        self._conns, self._procs, self._spent, self._dead = [], [], set(), set()
        self.memory_limit, self.silence_limit = 64 * 1024**3, 60.0
        self.replaced = self.memory_short = self.booted = 0
        self.start_error, self.size = "", size
        for _ in range(size):
            conn, proc = self._spawn()
            self._conns.append(conn)
            self._procs.append(proc)

    def _spawn(self):
        parent, child = mp.Pipe()
        gone = threading.Event()

        def kill():
            if not gone.is_set():
                gone.set()
                self.alive -= 1

        self.alive += 1
        self.booted += 1

        def serve():
            while True:
                try:
                    message = child.recv()
                except (EOFError, OSError):
                    return
                if message in (None, pool_module.CANCEL):
                    continue
                name = message[0][5:]
                with self.lock:
                    self.tries[name] = self.tries.get(name, 0) + 1
                    self.log.append((name, self.alive))
                    answer = self.act(name, self.alive, self.tries[name])
                if answer is DIED:
                    child.close()
                    return
                child.send(("error", answer) if answer is OOM else ("ok", answer))

        threading.Thread(target=serve, daemon=True).start()
        return parent, SimpleNamespace(pid=os.getpid(), kill=kill, join=lambda timeout=None: None, is_alive=lambda: False)

    def _receive(self, conn, proc=None):
        return 0.0


def tasks(*names):
    return [(n, {}) for n in names]


def always(_results):
    return True


def test_too_many_engines_shrink_until_the_tasks_fit():
    pool = ThreadPool(3, lambda name, alive, tried: OOM if alive > 1 else f"{name} done")
    assert pool.run_tasks(tasks("a", "b", "c"), retry=always) == ["a done", "b done", "c done"]
    assert pool.size == 1 == len(pool._conns) and pool.memory_short >= 2
    # and the next round starts on what is left, with nothing failing
    before = pool.memory_short
    assert pool.run_tasks(tasks("d", "e"), retry=always) == ["d done", "e done"] and pool.memory_short == before


def test_one_engine_short_of_memory_gets_a_fresh_process():
    pool = ThreadPool(1, lambda name, alive, tried: OOM if tried == 1 else "done")
    assert pool.run_tasks(tasks("a"), retry=always) == ["done"]
    assert pool.replaced == 1 and pool.size == 1


def test_a_task_gets_one_more_try_not_more():
    pool = ThreadPool(2, lambda name, alive, tried: OOM)
    found = pool.run_tasks(tasks("a", "b"), retry=always)
    assert all(isinstance(r, WorkerError) and pool_module.out_of_memory(r) for r in found)
    assert pool.tries == {"a": 2, "b": 2}


def test_without_retry_as_before():
    pool = ThreadPool(2, lambda name, alive, tried: OOM if name == "a" else "done")
    found = pool.run_tasks(tasks("a", "b"))
    assert isinstance(found[0], WorkerError) and found[1] == "done" and pool.tries["a"] == 1 and pool.size == 2


def test_a_second_try_nobody_wants_keeps_the_first_error():
    pool = ThreadPool(1, lambda name, alive, tried: OOM if name == "a" else "done")
    heard = []
    found = pool.run_tasks(tasks("a", "b"), retry=lambda results: "done" not in results,
                           on_result=lambda i, r: heard.append(i))
    assert isinstance(found[0], WorkerError) and found[1] == "done" and pool.tries["a"] == 1
    assert sorted(heard) == [0, 1]


def test_a_dead_process_is_tried_again_too():
    pool = ThreadPool(2, lambda name, alive, tried: DIED if name == "a" and tried == 1 else "done")
    assert pool.run_tasks(tasks("a", "b"), retry=always) == ["done", "done"]
    assert pool.size == 2 and pool.memory_short == 0


def test_another_error_is_no_second_try():
    pool = ThreadPool(1, lambda name, alive, tried: "x")
    pool.act = lambda name, alive, tried: OOM.replace("not enough memory", "no such skill")
    pool.run_tasks(tasks("a"), retry=always)
    assert pool.tries["a"] == 1


def stub_run(pool=None, workers=3):
    run = run_module.Run.__new__(run_module.Run)
    run.best, run.workers, run.notes, run.unfinished, run.pool = None, workers, [], [], pool
    run.emit = lambda *a, **k: None
    run.should_cancel = lambda: False
    run._base = lambda status: {"status": status, "notes": run.notes}
    return run


def test_the_run_goes_on_with_the_engines_left_and_says_so():
    run = stub_run()
    run.fewer_engines(SimpleNamespace(size=1, memory_short=2))
    assert run.workers == 1 and "Not enough memory for 3 PoB engines" in run.notes[0]
    run.fewer_engines(SimpleNamespace(size=1, memory_short=2))
    assert len(run.notes) == 1
    run = stub_run()
    run.fewer_engines(SimpleNamespace(size=1, memory_short=0))  # (engines ended for another reason)
    assert run.workers == 3 and not run.notes


def test_a_run_with_no_build_says_not_enough_memory():
    result = stub_run(SimpleNamespace(memory_short=3)).result_infeasible(["every search task failed"])
    assert result["status"] == "unfinished" and result["feasible"] is None and result["out_of_memory"]
    assert result["reasons"][0].startswith("Not enough memory: this PC ran out of memory")
    assert result["stop_context"] == ["every search task failed"]
    other = stub_run(SimpleNamespace(memory_short=0)).result_infeasible(["every search task failed"])
    assert other["status"] == "infeasible" and "out_of_memory" not in other


@pytest.mark.parametrize("error, says", [(MemoryError(), True), (WorkerError(OOM), True), (ValueError("x"), False)])
def test_an_error_that_ends_the_run_too(error, says):
    def execute(self):
        raise error

    run = stub_run()
    if says:
        assert partial_build.never_empty(execute)(run)["out_of_memory"]
    else:
        with pytest.raises(ValueError):
            partial_build.never_empty(execute)(run)
