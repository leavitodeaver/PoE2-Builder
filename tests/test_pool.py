"""The worker pool's task watchdog. Boots real engines (a few seconds each)."""

from __future__ import annotations

import time

from builder.pob.pool import EnginePool, GaveUp, WorkerError


def quiet_task(engine, report, seconds: float) -> str:
    """A task that reports nothing for `seconds`, like an engine call that never returns."""
    time.sleep(seconds)
    return "done"


def test_a_silent_worker_is_replaced_and_the_pool_keeps_working():
    with EnginePool(1, silence_limit=3.0) as pool:
        stuck, = pool.run_tasks([("test_pool:quiet_task", {"seconds": 60})])
        assert isinstance(stuck, WorkerError) and "silent" in str(stuck)
        assert pool.replaced == 1
        fine, = pool.run_tasks([("test_pool:quiet_task", {"seconds": 0})])
        assert fine == "done"


def test_a_spare_task_never_holds_the_others_back():
    """(UI10, 21 Dec) The starting build's score beside the finished result: given up when `give_up` says so, its worker
    ended; the pool goes on, with no worker left too."""
    asked = []

    def give_up(waited: float, results: list) -> bool:
        asked.append((waited, results[0]))
        return waited >= 1.0

    quick, slow = ("test_pool:quiet_task", {"seconds": 0}), ("test_pool:quiet_task", {"seconds": 60})
    with EnginePool(2) as pool:
        started = time.time()
        done, late = pool.run_tasks([quick, slow], spare=[1], give_up=give_up)
        assert done == "done" and isinstance(late, GaveUp) and 1.0 <= time.time() - started < 15
        assert asked[0][1] == "done" and pool.replaced == 0
        # one worker left: the spare one waits its turn, and is dropped before it starts
        assert [type(r) for r in pool.run_tasks([quick, slow], spare=[1])] == [str, GaveUp]
        assert pool.run_tasks([quick, quick], spare=[1], give_up=lambda *a: False) == ["done", "done"]
        assert isinstance(pool.run_tasks([slow], spare=[0], give_up=give_up)[0], GaveUp)
        assert pool.run_tasks([quick]) == ["done"], "a pool with no worker left boots one"
