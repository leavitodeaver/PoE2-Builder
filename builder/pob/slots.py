"""How many PoB engines may run, and on how many processors (POE2Q1, 6 Nov 2026).

Inside the user's shared PC queue (a run booked through tools/pc_queue.py, which sets PC_QUEUE_KIND) PoE2 has one test place, on the conditions the other
projects' managers set: at most 6 LuaJIT processes in all, on the processors the queue's job gives the run (2 and up), and about 8 GB (the queue's job
object enforces that, and the process count as a backstop).

The 6 is held here, in code, not by convention: every process that boots a PoB engine first takes one of 6 named slots (Windows mutexes in this session,
"Local\\PoE2Builder.queue.LuaJIT.<n>"; a queue proof's own set, see slot_name). A process keeps its slot for its life, however many engines it boots (they share its one LuaJIT process), and
Windows frees it when the process ends, even killed. A seventh process gets PoolFull instead of an engine. The pool sizes itself to the slots still free,
so a script that boots an engine of its own before its pool still fits in 6.

Outside the queue (the user's own runs from the web page) nothing here limits anything: the pool follows the user's setting (builder/settings.py), from
the processors this process may use.
"""

from __future__ import annotations

import ctypes
import hashlib
import os

POOL_MAX = 6


def slot_name() -> str:
    """The slots' mutex names. A queue proof or test (PC_QUEUE_DIR set: the queue's state folder isn't the real one) gets
    slots of its own, named from that folder, so it never shares the 6 with live PoE2 runs (7 Nov 2026: the proof's
    p2pool scene found them all held by a gate run). Every process of a run inherits the variable, so they agree.

    Real runs get one set of 6 per PoE2 folder (the main checkout and each worker's worktree), named from the folder this
    code lives in, so the queue can run one PoE2 run per folder at once without one starving another's engines (12 Nov
    2026: the user stopped the other projects and PoE2's test places went above one; each run is still held to 6).

    POE2_SLOT_SET=<name> (PERF22, 24-25 Nov 2026: the standing probe server, tools/probe_server.py, sets it for every
    probe and test run it starts) names a set of 6 of its own: the server's runs from many folders all share its 6, and
    a probe never takes a slot from its folder's own suite. A queue proof's PC_QUEUE_DIR still wins over it (test_slots'
    own proofs, run by the server, keep slots of their own; the server never passes PC_QUEUE_DIR to a run)."""
    folder = os.environ.get("PC_QUEUE_DIR")
    if folder:
        tag = hashlib.sha1(os.path.normcase(os.path.abspath(folder)).encode("utf-8")).hexdigest()[:12]
        return "Local\\PoE2Builder.proof." + tag + ".LuaJIT.%d"
    named = os.environ.get("POE2_SLOT_SET", "").strip()
    if named:
        tag = hashlib.sha1(named.encode("utf-8")).hexdigest()[:12]
        return "Local\\PoE2Builder.set." + tag + ".LuaJIT.%d"
    root = os.path.normcase(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return "Local\\PoE2Builder.queue." + hashlib.sha1(root.encode("utf-8")).hexdigest()[:12] + ".LuaJIT.%d"


SLOT_NAME = slot_name()
WAIT_OBJECT_0, WAIT_ABANDONED = 0x0, 0x80

_held: int | None = None  # this process's slot handle, once taken
_held_index: int | None = None  # and which slot it is (a thread may take a mutex it owns again, so free() must skip it)


class PoolFull(RuntimeError):
    pass


def in_queue() -> bool:
    """Is this process part of a run the PC queue started? (The queue sets PC_QUEUE_KIND for the command it starts, and children inherit it.)"""
    return bool(os.environ.get("PC_QUEUE_KIND"))


def available_processors() -> int:
    """The logical processors this process may run on: its affinity mask (inside the queue's job, processors 2 and up), not the machine's count."""
    if os.name == "nt":
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.GetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
            process, system = ctypes.c_size_t(), ctypes.c_size_t()
            if kernel32.GetProcessAffinityMask(kernel32.GetCurrentProcess(), ctypes.byref(process), ctypes.byref(system)):
                return max(1, bin(process.value).count("1"))
        except (OSError, AttributeError):
            pass
    elif hasattr(os, "sched_getaffinity"):
        return max(1, len(os.sched_getaffinity(0)))
    return os.cpu_count() or 1


def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    kernel32.ReleaseMutex.argtypes = kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    return kernel32


def _try(kernel32, index: int):
    """The slot's handle, owned now, or None if another process has it."""
    handle = kernel32.CreateMutexW(None, False, SLOT_NAME % index)
    if not handle:
        return None
    if kernel32.WaitForSingleObject(handle, 0) in (WAIT_OBJECT_0, WAIT_ABANDONED):
        return handle
    kernel32.CloseHandle(handle)
    return None


GUARD_VARIABLE = "POE2_PYTEST_OUTSIDE_QUEUE"  # tests/conftest.py sets it (to the running test's id) in a pytest run outside the queue
PERF_OVERRIDE_VARIABLE = "POE2_PERF_OUTSIDE_QUEUE"  # PERF's own runs by hand (the user, 13 Nov 2026), with the queue's protections


class RealPobRefused(RuntimeError):
    """A pytest run the PC queue / probe server didn't start tried to boot a real PoB engine (PERF27)."""


def refuse_outside_queue() -> None:
    """In a pytest run the PC queue or the probe server didn't start (tests/conftest.py marks it with GUARD_VARIABLE, and
    every child process inherits it), booting a real PoB engine raises RealPobRefused, before any PoB is loaded. Why
    (the manager, 3-4 Dec 2026): four lanes' local pytest runs booted real PoB outside the queue for 1-3 minutes each,
    believing POE2_REAL_POB=0 switched it off (it doesn't: builder/pob/replay.py real_pob()). Inside the queue or the
    probe server (both set PC_QUEUE_KIND for the run) nothing changes; outside pytest nothing changes either."""
    test = os.environ.get(GUARD_VARIABLE)
    if not test or in_queue():
        return
    raise RealPobRefused(
        f"PoE2 guard (tests/conftest.py): refused to boot a real PoB engine for {test}: this pytest run was not started "
        "by the PC queue or the probe server (no PC_QUEUE_KIND). Locally, run only engine-free test files "
        "(POE2_REAL_POB=0 is NOT a switch; POE2_REPLAY_POB=1 replays recorded answers, but an answer the recording lacks "
        "still needs a real engine). Run a file that boots PoB through the probe server "
        "(python tools/probe.py POE2T<n> <minutes> \"<LANE>: <JOB> targeted\" --tests <files>) or the queue "
        "(python tools/pc_queue.py run POE2T<n> test <minutes> \"PoE2 <LANE>: ...\" -- uv run python -m pytest ...).")


def take() -> None:
    """Before booting a PoB engine in this process: inside the queue, own one of the POOL_MAX slots for the life of the process (once per process),
    or raise PoolFull. Call it on the thread that lives as long as the engine (the process's main thread): Windows ties a mutex to its thread.
    In a pytest run outside the queue and the probe server, raise RealPobRefused instead (refuse_outside_queue)."""
    global _held, _held_index
    refuse_outside_queue()
    if _held is not None or not in_queue() or os.name != "nt":
        return
    kernel32 = _kernel32()
    for index in range(POOL_MAX):
        handle = _try(kernel32, index)
        if handle:
            _held, _held_index = handle, index
            return
    raise PoolFull(f"{POOL_MAX} processes of this run already have a PoB engine: PoE2's place in the PC queue allows {POOL_MAX} LuaJIT "
                   "processes at most (builder/pob/slots.py)")


def free() -> int | None:
    """Inside the queue, how many slots no process holds now (this process's own counts as taken); None outside it."""
    if not in_queue() or os.name != "nt":
        return None
    kernel32 = _kernel32()
    count = 0
    for index in range(POOL_MAX):
        if index == _held_index:
            continue
        handle = _try(kernel32, index)
        if handle:
            count += 1
            kernel32.ReleaseMutex(handle)
            kernel32.CloseHandle(handle)
    return count
