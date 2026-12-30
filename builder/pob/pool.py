"""A pool of worker processes, each running its own PobEngine.

Every worker holds the same loaded build (set with `broadcast`), so a batch of what-if cases can
be split across workers with `scatter`. Chunks go to whichever worker is free, and results come
back in the original case order.

Workers can also run whole Python tasks next to their engine (`run_tasks`): a task is a function
`fn(engine, report, **kwargs)` named "module:function". Running the search loop inside the worker
avoids a pipe round trip per PoB call. `report(payload)` streams progress to the parent and raises
`Cancelled` once the parent has asked the task to stop. A task that can end early in good order puts a
function on `report.hurry`: it is called once when the parent says the time is up.
"""

from __future__ import annotations

import importlib
import multiprocessing as mp
import os
import sys
import traceback
from collections.abc import Callable, Iterable
from multiprocessing.connection import Connection, wait
from pathlib import Path
from typing import Any

from builder import clock
from builder.pob import slots

CANCEL = "cancel"
HURRY = "hurry"  # (UI10, 22 Dec) the time the task was given ends now: unlike CANCEL it never raises (run_tasks' `hurry`)
# Watchdog for tasks: a worker over this much memory, or silent this long, is replaced and its
# task reported as failed. Healthy workers sit at 0.5-1 GB and report about once a second.
WORKER_MEMORY_LIMIT = 4 * 1024**3
# A worker that dies while it STARTS (before it has taken its end of the pipe) never closes the pipe: with "spawn" on Windows the parent holds a
# duplicate of the child's end until the child collects it, so a plain conn.recv() then waits for ever with no CPU (POE2T6685, 29 Nov 2026: a child
# died of MemoryError importing its main module and the gate sat dead for 125 minutes). So every wait for a worker's answer also looks, every
# ALIVE_POLL_S, whether its process still runs. There is deliberately NO time limit: a queue run is suspended for measures, sometimes for an hour,
# and a clock would call a healthy paused worker dead.
ALIVE_POLL_S = 1.0
BOOT_RETRIES = 1  # a worker that dies while starting is started again this many times (a passing memory squeeze), then the pool fails with a clear error
TASK_SILENCE_LIMIT = 180.0
# (SEARCHB46 row 1; TRAIN189A's memory-cap runs, POE2T36638 / 36639) what a task says when its engine ran out of memory.
# 0xe24c4a04 is LuaJIT's own: its exception code 0xe24c4a00 with LUA_ERRMEM, 4 (checked: lj_err.c's LJ_EXCODE, lua.h). The
# engine keeps what filled it, so its next task fails the same way: it gets a fresh process first
MEMORY_ERRORS = ("not enough memory", "MemoryError", "0xe24c4a04", "WinError 1455", "bad allocation", "Cannot allocate memory")


DIED = "the worker process died"


def out_of_memory(error: object) -> bool:
    return any(text in str(error) for text in MEMORY_ERRORS)


def default_workers() -> int:
    """The user's chosen worker count (builder/settings.py), or half the processors this process may use; inside the PC queue, the processors its
    job gives, 6 at most."""
    from builder.settings import workers

    return workers()


def _lower_priority() -> None:
    """Let everything else on the computer go first: workers still use idle CPU at full speed,
    but games, browsers and the desktop stay responsive."""
    try:
        if os.name == "nt":
            import ctypes

            BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            # Declared types matter: undeclared, the -1 pseudo-handle is truncated to 32 bits on
            # 64-bit Windows and the call silently targets nothing
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            kernel32.SetPriorityClass.restype = ctypes.c_int
            kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass


class Cancelled(Exception):
    """Raised inside a task when the parent cancels it; tasks catch it to return what they have."""


def _run_task(conn: Connection, engine: Any, name: str, kwargs: dict) -> Any:
    from builder.search import stage_log

    module_name, function_name = name.split(":")
    function = getattr(importlib.import_module(module_name), function_name)
    cancelled = False

    def report(payload: Any) -> None:
        nonlocal cancelled
        while conn.poll():
            message = conn.recv()
            if message == CANCEL:
                cancelled = True
            elif message == HURRY and callable(report.hurry):
                report.hurry()
        if payload is not None:
            conn.send(("progress", payload))
        if cancelled:
            raise Cancelled()

    report.hurry = None
    with stage_log.stage(None, function_name):  # (U330: the whole task's line; OFF)
        return function(engine, report, **kwargs)


def allow_bytecode() -> None:
    """(FINALIZE5; the manager 11 Dec 23:58) A PoB worker saves the compiled code of what it imports. The Claude Code
    environment sets PYTHONDONTWRITEBYTECODE=1 (not the project, not THE USER's launcher), the runs it starts inherit it,
    and each spawned worker then compiled builder/search/models.py (4.8 MB) from source on its first task: 43.5 s self
    time of `python -X importtime` here, 55-80 s of a run's clock on a busy PC (POE2T20723 / 20727). __pycache__ is
    git-ignored and Python writes a .pyc atomically (a temporary file, then a rename), so parallel workers are safe."""
    sys.dont_write_bytecode = False


def _worker_main(conn: Connection, pob_dir: Path | None) -> None:
    allow_bytecode()  # (FINALIZE5: first, before any import below)
    # Imported here so the parent process never boots an engine
    from builder.pob.engine import PobEngine

    _lower_priority()
    try:
        engine = PobEngine(pob_dir) if pob_dir else PobEngine()
        conn.send(("ready", engine.boot_seconds))
    except Exception:
        conn.send(("error", traceback.format_exc()))
        return
    while True:
        message = conn.recv()
        if message is None:
            return
        if message in (CANCEL, HURRY):  # arrived after its task finished
            continue
        method, kwargs = message
        try:
            if method.startswith("task:"):
                conn.send(("ok", _run_task(conn, engine, method[5:], kwargs)))
            else:
                conn.send(("ok", engine.call(method, **kwargs)))
        except Exception:
            conn.send(("error", traceback.format_exc()))


class WorkerError(RuntimeError):
    pass


class GaveUp(WorkerError):
    """(UI10, 21 Dec) A spare task run_tasks stopped waiting for (its `spare` / `give_up`): not a fault of the task."""


class WorkerDied(WorkerError):
    """The worker's process ended without answering."""


def statm_resident(text: str, page_size: int) -> int:
    """(PORT1) Resident bytes from a Linux /proc/<pid>/statm line ("size resident shared ..." in pages); 0 if unreadable."""
    try:
        return int(text.split()[1]) * page_size
    except (IndexError, ValueError):
        return 0


def process_memory(pid: int) -> int:
    """Working set of a process in bytes (Windows; on Linux its resident set from /proc, PORT1; 0 if it can't be read)."""
    if os.name != "nt":
        try:
            with open(f"/proc/{pid}/statm", encoding="ascii") as statm:
                return statm_resident(statm.read(), os.sysconf("SC_PAGE_SIZE"))
        except (OSError, ValueError, AttributeError):
            return 0
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

    kernel32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return 0
    try:
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        ok = psapi.GetProcessMemoryInfo(wintypes.HANDLE(handle), ctypes.byref(counters), counters.cb)
        return counters.WorkingSetSize if ok else 0
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(handle))


class EnginePool:
    def __init__(self, workers: int | None = None, pob_dir: Path | None = None,
                 memory_limit: int = WORKER_MEMORY_LIMIT, silence_limit: float = TASK_SILENCE_LIMIT) -> None:
        """`pob_dir` selects a PoB checkout other than the pinned one (e.g. a release to compare).
        The limits are the task watchdog's (see WORKER_MEMORY_LIMIT)."""
        slots.refuse_outside_queue()  # a pytest run outside the queue / probe server: refused before any worker starts (PERF27)
        self.memory_limit = memory_limit
        self.silence_limit = silence_limit
        self.size = workers or default_workers()
        if (room := slots.free()) is not None:  # inside the PC queue: within PoE2's 6 LuaJIT processes (builder/pob/slots.py)
            if room < 1:
                raise slots.PoolFull(f"no LuaJIT slot is free for a pool: {slots.POOL_MAX} processes of this run already have a PoB engine")
            self.size = min(self.size, room)
        self._context = mp.get_context("spawn")
        self._pob_dir = pob_dir.resolve() if pob_dir else None
        self._conns: list[Connection] = []
        self._procs: list[mp.Process] = []
        self.replaced = 0  # workers the watchdog replaced
        self._spent: set[Connection] = set()  # (SEARCHB46) out of memory: replaced before the next task
        self._dead: set[Connection] = set()  # (SEARCHB46) no engine could be started in this place: it gets no task
        self.start_error = ""  # (SEARCHB46) why
        self.memory_short = 0  # (SEARCHB47 row 2) tasks whose engine ran out of memory
        started = clock.now()
        for _ in range(self.size):
            conn, proc = self._spawn()
            self._conns.append(conn)
            self._procs.append(proc)
        self.boot_seconds = []
        unstarted: list[int] = []
        failed: WorkerError | None = None
        for index in range(self.size):
            for attempt in range(BOOT_RETRIES + 1):
                try:
                    self.boot_seconds.append(self._receive(self._conns[index], self._procs[index]))
                    break
                except WorkerError as error:
                    if attempt == BOOT_RETRIES or not (isinstance(error, WorkerDied) or out_of_memory(error)):
                        failed = error
                        unstarted.append(index)
                        break
                    self._conns[index].close()
                    self._conns[index], self._procs[index] = self._spawn()
                    self.replaced += 1
        if failed is not None:
            # (SEARCHB46 row 1; THE USER: a partial build beats an empty one) one engine that can't start ended the whole
            # run; the others go on, `size` counts them (Run.pool_started says it). None started: the error, as before
            if len(unstarted) == self.size:
                self.close()
                raise failed
            self.start_error = str(failed)
            for index in reversed(unstarted):
                self._procs[index].kill()
                self._conns[index].close()
                del self._conns[index], self._procs[index]
            self.size = len(self._conns)
        self.startup_seconds = clock.now() - started

    def _spawn(self) -> tuple[Connection, mp.Process]:
        parent, child = self._context.Pipe()
        proc = self._context.Process(target=_worker_main, args=(child, self._pob_dir), daemon=True)
        proc.start()
        child.close()
        return parent, proc

    def _replace(self, conn: Connection) -> Connection:
        """Kill a worker and boot a fresh one in its place; returns the new connection. (SEARCHB46 row 1) One that can't
        start, tried BOOT_RETRIES more times, is marked dead (it gets no task) instead of ending the whole run."""
        index = self._conns.index(conn)
        self._procs[index].kill()
        self._procs[index].join(timeout=5)
        conn.close()
        self._spent.discard(conn)
        self.replaced += 1
        for _ in range(BOOT_RETRIES + 1):
            try:
                new_conn, proc = self._spawn()
            except (OSError, MemoryError) as error:
                self.start_error = f"{type(error).__name__}: {error}"
                continue
            self._conns[index], self._procs[index] = new_conn, proc
            try:
                self._receive(new_conn, proc)
                return new_conn
            except WorkerError as error:
                self.start_error = str(error)
                proc.kill()
                proc.join(timeout=5)
        self._dead.add(self._conns[index])
        return self._conns[index]

    def adopt(self, other: "EnginePool") -> int:
        """(UI10, 22 Dec) Take over another pool's idle engines (web/start_check.py's, its score done), booted and warm.
        `other` is left with none. Returns how many came."""
        came = len(other._conns)
        self._conns += other._conns
        self._procs += other._procs
        other._conns, other._procs = [], []
        self.size += came
        return came

    def _retire(self, conn: Connection) -> None:
        """(UI10, 21 Dec) End a worker whose task nobody waits for any more, with none booted in its place (run_tasks boots
        one if a pool left with no worker is asked for more): booting takes as long as the wait it would save."""
        index = self._conns.index(conn)
        proc = self._procs[index]
        proc.kill()
        proc.join(timeout=5)
        conn.close()
        del self._conns[index], self._procs[index]

    def broadcast(self, method: str, **kwargs: Any) -> list[Any]:
        """Run the same call on every worker (e.g. load a build) and return every result."""
        for conn in self._conns:
            conn.send((method, kwargs))
        return [self._receive(conn, proc) for conn, proc in zip(self._conns, self._procs)]

    def scatter(self, method: str, cases: list[Any], chunk_size: int = 32, **kwargs: Any) -> list[Any]:
        """Split `cases` across workers as calls to `method(cases=chunk, **kwargs)`.

        The method must return {"results": [...]} with one entry per case.
        """
        chunks = [cases[i:i + chunk_size] for i in range(0, len(cases), chunk_size)]
        results: list[list[Any] | None] = [None] * len(chunks)
        pending = list(range(len(chunks)))
        busy: dict[Connection, int] = {}

        def dispatch(conn: Connection) -> None:
            index = pending.pop(0)
            conn.send((method, {**kwargs, "cases": chunks[index]}))
            busy[conn] = index

        for conn in self._conns:
            if pending:
                dispatch(conn)
        while busy:
            for conn in wait(list(busy)):
                index = busy.pop(conn)
                results[index] = self._receive(conn)["results"]
                if pending:
                    dispatch(conn)
        return [result for chunk in results for result in chunk]

    def run_tasks(
        self,
        tasks: list[tuple[str, dict]],
        on_progress: Callable[[int, Any], None] | None = None,
        on_result: Callable[[int, Any], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
        spare: Iterable[int] = (),
        give_up: Callable[[float, list[Any]], bool] | None = None,
        hurry: Callable[[], bool] | None = None,
        retry: Callable[[list[Any]], bool] | None = None,
    ) -> list[Any]:
        """Run Python tasks ("module:function", kwargs) on whichever worker is free.

        Returns results in task order; a task that raised gives a WorkerError in its place, so one
        failure doesn't lose the others. `should_cancel` is polled about twice a second; once it
        returns True, running tasks are asked to stop and queued ones are skipped (None).

        (UI10, 21 Dec) `spare`: the indices of tasks the others' results must never be held back for. Once every other
        task is done, `give_up(seconds waited since, results)` is asked about twice a second; when it says True (at once
        with no `give_up`) the spare tasks not done are dropped, each with a GaveUp in its place, and their workers ended.

        (UI10, 22 Dec) `hurry` is polled the same way; once it returns True the running tasks are told, once, that their
        time ends now (`report.hurry`), and go on to a whole result. Queued ones still start.

        (SEARCHB47 row 2) With `retry`, a task whose engine ran out of memory, or whose process died, is tried once more,
        from its own arguments, when `retry(results so far)` agrees at that moment. An engine that ran out of memory isn't
        started again while another one works: its memory goes to the others (`size` drops). The last one is, so the second
        try can have the memory to itself. Before, each task failed for good and its engine came back to run short again
        (POE2T32173: 2 engines with 1.7 GB, "every search task failed").
        """
        if not self._conns:  # (every worker was retired by an earlier call)
            conn, proc = self._spawn()
            self._conns.append(conn)
            self._procs.append(proc)
            self._receive(conn, proc)
        spare = set(spare)
        needed = set(range(len(tasks))) - spare
        waited_from: float | None = None
        results: list[Any] = [None] * len(tasks)
        pending = list(range(len(tasks)))
        busy: dict[Connection, int] = {}
        heard: dict[Connection, float] = {}
        cancelling = hurried = False
        last_check = 0.0
        again: dict[int, WorkerError] = {}  # (SEARCHB47) tasks waiting for, or on, their second try: the first one's error

        def dispatch(conn: Connection) -> None:
            while pending and pending[0] in again and not retry(results):  # (nobody wants that second try any more)
                index = pending.pop(0)
                finished(index, again[index])
            if not pending:
                return
            if conn in self._spent:  # (SEARCHB46: its engine ran out of memory)
                if retry and len(self._conns) - len(self._dead) > 1:  # (SEARCHB47: its memory goes to the others)
                    self._retire(conn)
                    self.size = len(self._conns) - len(self._dead)
                    return
                conn = self._replace(conn)
            if conn in self._dead:
                return
            index = pending.pop(0)
            name, kwargs = tasks[index]
            conn.send(("task:" + name, kwargs))
            busy[conn] = index
            heard[conn] = clock.now()

        def finish(conn: Connection, result: Any) -> None:
            index = busy.pop(conn)
            heard.pop(conn, None)
            if isinstance(result, WorkerError) and out_of_memory(result):
                self._spent.add(conn)
                self.memory_short += 1
            if (retry and isinstance(result, WorkerError) and index not in again and not cancelling
                    and (out_of_memory(result) or str(result) == DIED)):
                again[index] = result
                pending.append(index)
                return
            finished(index, result)

        def finished(index: int, result: Any) -> None:
            results[index] = result
            if on_result:
                on_result(index, result)

        def dropped() -> bool:
            """Only spare tasks are left, and they aren't waited for any longer: they are given up."""
            nonlocal waited_from
            if needed & (set(pending) | set(busy.values())):
                return False
            if waited_from is None:
                waited_from = clock.now()
            waited = clock.now() - waited_from
            if give_up is not None and not give_up(waited, results):
                return False
            for index in pending:
                results[index] = GaveUp("not started: nothing waited for it")
            pending.clear()
            for conn, index in list(busy.items()):
                finish(conn, GaveUp(f"not done {waited:.0f} s after the other tasks"))
                self._retire(conn)
            return True

        for conn in list(self._conns):  # (a copy: `dispatch` may end an engine)
            if pending:
                dispatch(conn)
        while busy:
            if should_cancel and not cancelling and should_cancel():
                cancelling = True
                pending.clear()
                for conn in busy:
                    conn.send(CANCEL)
            if hurry and not hurried and hurry():
                hurried = True
                for conn in busy:
                    conn.send(HURRY)
            for conn in wait(list(busy), timeout=0.5):
                if conn not in busy:  # (its spare task was given up a moment ago, below)
                    continue
                try:
                    status, payload = conn.recv()
                except (EOFError, OSError):
                    finish(conn, WorkerError(DIED))
                    conn = self._replace(conn)
                else:
                    heard[conn] = clock.now()
                    if status == "progress":
                        if on_progress:
                            on_progress(busy[conn], payload)
                        continue
                    finish(conn, payload if status == "ok" else WorkerError(payload))
                if spare and dropped():
                    continue
                if pending and not cancelling:
                    dispatch(conn)
            if spare and dropped():
                break
            now = clock.now()
            if now - last_check >= 2.0:
                last_check = now
                for conn in list(busy):
                    proc = self._procs[self._conns.index(conn)]
                    memory = process_memory(proc.pid)
                    silent = now - heard[conn]
                    if memory > self.memory_limit or silent > self.silence_limit:
                        reason = (f"worker used {memory / 1024**3:.1f} GB" if memory > self.memory_limit
                                  else f"worker silent for {silent:.0f}s")
                        finish(conn, WorkerError(f"{reason}; replaced it (runaway engine, see PLAN.md Phase 2 findings)"))
                        fresh = self._replace(conn)
                        if pending and not cancelling:
                            dispatch(fresh)
            if retry and pending and not cancelling:  # (SEARCHB47: a task put back wakes an engine with nothing to do)
                for conn in [c for c in self._conns if c not in busy and c not in self._dead]:
                    if pending:
                        dispatch(conn)
        for index in [i for i in again if results[i] is None]:  # (cancelled before its second try, or no engine for it)
            finished(index, again[index])
        if pending and not cancelling:  # (SEARCHB46: every worker's place is dead)
            for index in pending:
                if results[index] is None:
                    results[index] = WorkerError(f"no PoB engine could be started: {self.start_error}")
        return results

    def renew(self, size: int = 1) -> int:
        """(SEARCHB46 row 1) Every worker ended and `size` fresh ones booted, so a task that failed is tried again on an
        engine that holds nothing, with the idle engines' memory free. Returns how many started."""
        self.close()
        for conn in self._conns:
            conn.close()
        self._conns, self._procs = [], []
        self._spent, self._dead = set(), set()
        for _ in range(size):
            try:
                conn, proc = self._spawn()
            except (OSError, MemoryError) as error:
                self.start_error = f"{type(error).__name__}: {error}"
                continue
            self._conns.append(conn)
            self._procs.append(proc)
            try:
                self._receive(conn, proc)
            except WorkerError as error:
                self.start_error = str(error)
                proc.kill()
                proc.join(timeout=5)
                self._dead.add(conn)
        self.size = len(self._conns) - len(self._dead)
        return self.size

    def close(self) -> None:
        for conn in self._conns:
            try:
                conn.send(None)
            except (BrokenPipeError, OSError):
                pass
        for proc in self._procs:
            proc.join(timeout=5)
            if proc.is_alive():
                proc.terminate()

    def __enter__(self) -> EnginePool:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @staticmethod
    def _receive(conn: Connection, proc: mp.Process | None = None) -> Any:
        if proc is not None:
            while not conn.poll(ALIVE_POLL_S):
                if not proc.is_alive() and not conn.poll(0):  # (gone, and nothing it sent is still in the pipe)
                    raise WorkerDied(f"a pool worker's process (pid {proc.pid}) ended with exit code {proc.exitcode} before it answered "
                                     "(it died while starting or working; its own error, if any, is in this run's output above)")
        try:
            status, payload = conn.recv()
        except (EOFError, OSError) as error:
            raise WorkerDied(f"a pool worker closed its pipe without answering ({type(error).__name__})") from error
        if status == "error":
            raise WorkerError(payload)
        return payload
