"""Machine settings (data/settings.json), as opposed to per-build requests.

`workers` is how many PoB worker processes an optimizer run uses. Each one keeps a CPU thread
busy, so it's the knob for how hard a run works the computer. Counts come from the processors
this process may run on (its affinity mask), not the machine's thread count. Inside the PC queue
(a run booked through tools/pc_queue.py) the user's setting doesn't apply: a run uses the
processors its job gives it, at most 6 workers (builder/pob/slots.py).
"""

from __future__ import annotations

import ctypes
import json
import os

from builder.data import DATA_ROOT
from builder.pob.slots import POOL_MAX, available_processors, in_queue

SETTINGS_FILE = DATA_ROOT / "settings.json"


# (PERF187 row 3; the manager 18 Dec: "the product has the whole PC: workers = what RAM allows per PoB process") Each PoB
# worker is a process holding its own LuaJIT PoB: measured on THE USER's run1 (a big build: 14 groups, 4 weapon skeletons)
# at 900 s on 3 workers (POE2T33782, scratch/perf187/memsample2.ps1 every 15 s), each worker reached ~800 MB private in its
# first minute and stayed at 820-866 MB to the end; the orchestrator 255-279 MB; the whole run 2.85 GB (the queue's own
# peaks for 3-worker run1 runs: 2,781-2,866 MB). POE2T32781 (5 workers, a plain queue test: a 4 GB job limit) hit 4,097 MB
# and failed "not enough memory". WORKER_MB / ORCHESTRATOR_MB add ~15% headroom (LOW: one build measured; a bigger build
# may need more). The count is the room / WORKER_MB: the run's job memory limit inside a job that has one (the queue: 4 GB
# a plain test, 8 GB a --gate run), else the RAM available now less USER_HEADROOM_MB for the user's own programs.
# POE2_MEMORY_WORKERS=0: the processor counts alone (before).
MEMORY_AWARE = os.environ.get("POE2_MEMORY_WORKERS", "1") != "0"
WORKER_MB = 1000
ORCHESTRATOR_MB = 300
USER_HEADROOM_MB = 4096


def job_memory_limit_mb() -> int | None:
    """The committed-memory limit of the Windows job this process runs in (JOB_OBJECT_LIMIT_JOB_MEMORY), in MB; None
    when there is none (or not Windows)."""
    if os.name != "nt":
        return None
    try:
        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32),
                        ("SchedulingClass", ctypes.c_uint32)]

        class Extended(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        info = Extended()
        if not kernel32.QueryInformationJobObject(None, 9, ctypes.byref(info), ctypes.sizeof(info), None):
            return None  # (not in a job)
        if info.Basic.LimitFlags & 0x200 and info.JobMemoryLimit:  # JOB_OBJECT_LIMIT_JOB_MEMORY
            return int(info.JobMemoryLimit // (1024 * 1024))
    except (OSError, AttributeError, ValueError):
        pass
    return None


def available_memory_mb() -> int | None:
    """Physical memory available now (GlobalMemoryStatusEx), in MB; None when it can't be read."""
    if os.name != "nt":
        return None
    try:
        class Status(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32),
                        ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                        ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                        ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
                        ("ullAvailExtendedVirtual", ctypes.c_uint64)]

        status = Status()
        status.dwLength = ctypes.sizeof(status)
        if ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(status)):
            return int(status.ullAvailPhys // (1024 * 1024))
    except (OSError, AttributeError):
        pass
    return None


def memory_workers() -> int | None:
    """(PERF187 row 3) How many PoB workers the memory room holds (the note above); None when nothing limits it or the
    room can't be read."""
    if not MEMORY_AWARE:
        return None
    limit = job_memory_limit_mb()
    room = limit if limit is not None else (None if (free := available_memory_mb()) is None
                                             else free - USER_HEADROOM_MB)
    if room is None:
        return None
    return max(1, (room - ORCHESTRATOR_MB) // WORKER_MB)


def max_workers() -> int:
    """One per processor this process may use, leaving one for the web page and everything else;
    inside the PC queue, one per processor of its job, POOL_MAX at most. (PERF187) Never more than the memory holds
    (memory_workers)."""
    if in_queue():
        count = max(1, min(POOL_MAX, available_processors()))
    else:
        count = max(1, available_processors() - 1)
    by_memory = memory_workers()
    return count if by_memory is None else max(1, min(count, by_memory))


def recommended_workers() -> int:
    """Half the processors: most of the speed (8 of 16 threads gave ~73% of 14 workers' throughput
    in benchmarks/bench_pool.py) while leaving the computer comfortable to use. Inside the PC queue,
    as many as it allows (max_workers)."""
    if in_queue():
        return max_workers()
    return max(1, available_processors() // 2)


def load() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(settings: dict) -> None:
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def workers() -> int:
    if in_queue():  # the queue's limits, whatever the user chose for their own runs
        return max_workers()
    chosen = load().get("workers")
    if isinstance(chosen, int) and chosen >= 1:
        return min(chosen, max_workers())
    return recommended_workers()


def set_workers(count: int) -> int:
    count = max(1, min(int(count), max_workers()))
    settings = load()
    settings["workers"] = count
    save(settings)
    return count
