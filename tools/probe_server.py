r"""The probe server (PERF22, 24-25 Nov 2026): runs the lanes' read-only probes at once, OUTSIDE the PC queue.

Why: the lanes ran ~260 probe bookings in ~2.5 days, a median 0.5 min of running each, after a median 15.3 min wait
for a queue place. The user, 25 Nov ~01:10: "if it's that light, keep it going at all times outside the queue".

    python tools/probe_server.py start     the standing server and its keeper (each restarts the other if it dies)
    python tools/probe_server.py stop      no new probes; running ones finish (12 min at most); both end
    python tools/probe_server.py status    what is up, held or running, what waits
    python tools/probe_server.py serve     (what the keeper starts; not for lanes)

Lanes use tools/probe.py (one line from Python or the command line); it books a normal queue place whenever the
server is down, held, busy, or the probe needs more than the server gives.

EXACTLY A BOOKING'S ANSWER: every probe runs in a FRESH process, with the probe's own command line, folder and the
sender's POE2_* / PYTHON* / UV_* settings (the server's own are removed first), and PC_QUEUE_KIND=test as inside a
booking (so builder/pob/slots.py limits its engines the same way). Nothing is shared between two probes.

THE OTHER PROJECTS' SAFETY (the user's condition):
- At most JOBS_AT_ONCE (2) probes at once by default, all in ONE Windows job object of the server's own: 5 GB of committed
  memory and 48 processes for the server and its 2 runs together (a run is stopped past 2 GB), a hard cap of CPU_PERCENT
  (25 %) of the processor, Below Normal, never on the user's processors 0 and 1 (the limits a PoE2 queue run has).
  (PERF27, 5 Dec) `probe_server.py jobs N` (1-4; SPOOL\settings.json) changes how many run at once WHILE THE SERVER
  RUNS (read every few seconds): the job's limits are per run (job_limits: 2 GB + 24 processes + 12.5 % of the processor
  a run, + 1 GB for the server), so each run keeps the share it has at 2, and the job's limits are raised before a 3rd
  run starts and lowered only once the runs fit. Runs 3 and 4 get a second set of 6 LuaJIT slots (two runs a set). A server started from a
  manager's session is not held back by worker_clamp.py (it leaves managers' sessions alone), so the server sets all of
  this itself; if the job can't be made, it still sets its own priority and processors, which its probes inherit.
  The job kills every probe if the server dies (no orphans).
- One set of 6 LuaJIT slots for all its probes (POE2_SLOT_SET): a lane's suite never loses a slot to a probe.
- HELD whenever the queue would hold or pause a PoE2 run, read with pc_queue.py's OWN checks (imported, never changed):
  `_user_holds("poe2", "test", no_gpu=True)` (HOLD_poe2, USER_IN_GAME, the user's CompanionVR game, SteamVR) and
  `_window_open(...)` (a measuring window open); and also while Beastking's MEASURING.lock exists (pc_queue.MEASURING).
  Held: no probe starts, and running probes are SUSPENDED (every process of them), as the queue pauses a PoE2 run;
  they go on GRACE_SECONDS (30, the queue's GAME_GRACE_S) after the hold ends. While CompanionVR's gpu_test.lock exists
  no probe starts (the queue starts nothing then either). A paused probe is NEVER stopped for its paused time, however
  long the hold (PERF23, the user 26 Nov ~02:22: "I don't like when jobs just have their results thrown away"): its
  minutes count running time only, as the queue excludes paused time from its stops; a booking would wait out the same
  hold. Only the memory stop and the running-time stop end a probe early.

CANCELS (PERF23): a client that gives up on a probe writes SPOOL\cancel\<id>; the server stops that probe (or never
starts it) and answers "cancelled by its client". The client books the queue only after that answer, after another
answer that ends the probe, or once the server's process is gone (its job object ended the probe with it): never while
the server may still run the probe, so the same work can't run twice.

Spool (one folder for every lane): SPOOL\inbox\<id>.json (requests), SPOOL\claimed\, SPOOL\out\<id>.log and
<id>.json (the answer), SPOOL\servers\<name>.json (the heartbeat), SPOOL\keeper.json, SPOOL\server.log (the log),
SPOOL\STOP (written by `stop`), SPOOL\cancel\<id> (a client's cancel).
"""

from __future__ import annotations

import ctypes
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPOOL = Path(os.environ.get("POE2_PROBE_SPOOL") or r"C:\PROJECTS\PoE2 Builder\scratch\probe_server")
PC_QUEUE = Path(r"C:\PROJECTS\PCQueue\pc_queue.py")
JOBS_AT_ONCE = 2  # the default; SPOOL\settings.json {"jobs": N} (set with `probe_server.py jobs N`) changes it live (PERF27)
MAX_JOBS = 4  # (PERF27, 5 Dec: measured ~0.9 processor and a median 0.55 GB a probe; see job_limits)
MEMORY_MB = 5120  # the server and its 2 runs together: above 2 x MEMORY_STOP_MB, so a run's own stop (a clean fallback) comes first
PROCESSES = 48  # 24 a run, as the queue gives a run (test_slots alone starts ~17 processes)
CPU_PERCENT = 25  # a hard cap on the whole job (4 of the 16 logical processors' worth)
# (the three above are job_limits(2); job_limits(n) scales them per run)
GRACE_SECONDS = float(os.environ.get("POE2_PROBE_HOLD_GRACE") or 30)  # the queue's GAME_GRACE_S
BEAT_SECONDS = 2.0
STALE_SECONDS = 20.0  # a heartbeat older than this: the server is gone or stuck
READ_TRIES = 6  # (PERF23) a heartbeat read that fails is tried again: os.replace makes it briefly unreadable on Windows
HOLD_POLL_SECONDS = 3.0
FORWARDED = ("POE2_", "PYTHON", "UV_")  # the client's own settings that reach its probe (and only the client's)
CREATE_NO_WINDOW, NEW_GROUP, BREAKAWAY = 0x08000000, 0x00000200, 0x01000000
# NEVER DETACHED_PROCESS (0x8): Windows ignores CREATE_NO_WINDOW beside it, so the process gets no console, and a venv's
# python.exe (a launcher) then gives the real Python a NEW, VISIBLE console window (the user saw them, 25 Nov ~02:40).
# Every process this server, its keeper or its client starts gets CREATE_NO_WINDOW: a hidden console its children share.
NO_WINDOW = CREATE_NO_WINDOW if os.name == "nt" else 0


def _now() -> float:
    return time.time()


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    temporary.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(temporary, path)


LATE_BEAT_SECONDS = 10.0  # (PERF29) a beat this late is logged with what was late (see Server.serve)
BEAT_REPLACE_TRIES = 5  # (PERF29) os.replace tries a beat (0.05 s apart) before it writes the file in place


def _write_beat(path: Path, data: dict) -> str:
    """(PERF29, 5 Dec) Write a heartbeat even while readers hold the file. Every waiting client reads every heartbeat
    every 0.5 s (tools/probe.py -> servers()); Python's open() shares read / write but not DELETE, and os.replace onto a
    file any reader holds open fails (WinError 5; a POSIX-semantics rename fails too, error 32: scratch/perf29/
    posixrename.py). With 80 readers (8 x 10, scratch/perf29/beatrace.py, 5 Dec 18:24) 47 of 51 beats failed all their
    tries, so the heartbeat went stale while the server worked: that is the 'stuck' server at 96 % CPU (a Below Normal
    reader that opened the file is descheduled before it closes it, so holds get long exactly when the PC is busy).
    So: os.replace first (atomic; a few quick tries); if every try is refused, the SAME file is overwritten in place
    (readers share write), the text padded with trailing spaces (JSON allows them) to at least the file's old length so
    it is never truncated: a reader sees the old text, the new text, or (mid-write) a text that doesn't parse, which
    _read_beat already reads again (READ_TRIES). Returns 'replaced' or 'in place'; raises OSError if both fail."""
    text = json.dumps(data, indent=1)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(text, encoding="utf-8")
        written = True
    except OSError:
        written = False
    for attempt in range(BEAT_REPLACE_TRIES if written else 0):
        try:
            os.replace(temporary, path)
            return "replaced"
        except OSError:
            if attempt < BEAT_REPLACE_TRIES - 1:
                time.sleep(0.05)
    if not path.exists():
        raise OSError(f"the heartbeat {path} could not be written")
    raw = text.encode("utf-8")
    with open(path, "r+b") as out:  # (no truncation: a shorter text is padded)
        old = out.seek(0, os.SEEK_END)
        out.seek(0)
        out.write(raw + b" " * max(0, old - len(raw)))
    try:
        temporary.unlink()
    except OSError:
        pass
    return "in place"


UNSURE_STOP = "?unsure"  # (PERF31) _stop_text: STOP can't be read just now, or is only just there and still empty
EMPTY_STOP_SECONDS = 2.0  # (PERF31) an empty STOP counts as a stop once it has stayed empty this long


def _write_stop(spool: Path, text: str) -> None:
    """(PERF31) STOP written atomically (a temporary file, then os.replace): a server never reads it half written. With
    write_text the file appears empty first, and an empty STOP read by a handover's new server meant 'stop'."""
    spool.mkdir(parents=True, exist_ok=True)
    temporary = spool / f"STOP.{os.getpid()}.{threading.get_ident()}.tmp"
    temporary.write_text(text, encoding="utf-8")
    for attempt in range(BEAT_REPLACE_TRIES):
        try:
            os.replace(temporary, spool / "STOP")
            return
        except OSError:  # a server reading STOP just now (Windows): try again
            if attempt == BEAT_REPLACE_TRIES - 1:
                raise
            time.sleep(0.05 * (attempt + 1))


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


_LOG_LOCK = threading.Lock()  # (PERF29) two threads appending at once overwrote each other's line (Windows' append isn't atomic)


def _log(spool: Path, text: str) -> None:
    try:
        with _LOG_LOCK, open(spool / "server.log", "a", encoding="utf-8") as out:
            out.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{os.getpid()}] {text}\n")
    except OSError:
        pass


def _alive(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    code = ctypes.c_ulong()
    kernel32.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
    kernel32.CloseHandle(ctypes.c_void_p(handle))
    return code.value == 259  # STILL_ACTIVE


def _kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, creationflags=NO_WINDOW)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def _detached(command: list[str], log: Path) -> subprocess.Popen:
    """A hidden process that outlives its starter (away from the starter's job where Windows allows it): a console of its
    own that no one sees (CREATE_NO_WINDOW), its own process group; never DETACHED_PROCESS (see NO_WINDOW)."""
    out = open(log, "a", encoding="utf-8")
    flags = (NEW_GROUP | CREATE_NO_WINDOW) if os.name == "nt" else 0
    away = BREAKAWAY if os.name == "nt" and not os.environ.get("POE2_PROBE_NO_BREAKAWAY") else 0  # (tests stay in their job)
    try:
        return subprocess.Popen(command, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                creationflags=flags | away, close_fds=True)
    except OSError:  # the starter's job allows no breakaway
        return subprocess.Popen(command, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                creationflags=flags, close_fds=True)


class _OneOnly:
    """A byte-range lock on SPOOL\\<name>.lock for the life of this process (Windows lets it go if the process dies):
    one keeper and one server at a time, whoever starts them."""

    def __init__(self, path: Path) -> None:
        self.path, self.handle = path, None

    def take(self) -> bool:
        import msvcrt

        self.handle = open(self.path, "a+b")
        try:
            self.handle.seek(0)
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            self.handle.close()
            self.handle = None
            return False


def probe_env(base: dict[str, str], wanted: dict[str, str], slot_set: str) -> dict[str, str]:
    """The probe's environment: the server's without any forwarded kind of setting or queue setting, then the client's
    own forwarded settings, then what a queue booking gives a run (PC_QUEUE_KIND=test) and the server's slot set."""
    env = {k: v for k, v in base.items() if not k.upper().startswith(FORWARDED) and not k.upper().startswith("PC_QUEUE_")}
    env.update({k: v for k, v in wanted.items() if k.upper().startswith(FORWARDED)})
    env["PC_QUEUE_KIND"] = "test"
    env["POE2_SLOT_SET"] = slot_set
    # (FINALIZE5; the manager 11 Dec 23:58) the run saves its compiled code: the Claude Code environment's
    # PYTHONDONTWRITEBYTECODE=1 made every run compile builder/search/models.py (4.8 MB) from source
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    return env


MEMORY_STOP_MB = int(os.environ.get("POE2_PROBE_MEMORY_STOP_MB") or 2048)  # a run past this is stopped and booked


def job_limits(jobs: int) -> tuple[int, int, float]:
    """The server's job limits for `jobs` runs at once: (committed memory MB, processes, CPU percent of the processor).
    Per run what 2 runs have always had: MEMORY_STOP_MB (each run's own stop comes before the job's limit) + 24 processes +
    12.5 % (2 of 16 logical processors; a probe measured ~0.9 of one, 5 Dec 12:45), and 1 GB for the server itself.
    job_limits(2) == (MEMORY_MB, PROCESSES, CPU_PERCENT) exactly."""
    jobs = max(1, int(jobs))
    return jobs * MEMORY_STOP_MB + 1024, 24 * jobs, 12.5 * jobs


def jobs_setting(spool: Path, default: int = JOBS_AT_ONCE) -> int:
    """How many runs at once SPOOL/settings.json asks for (1..MAX_JOBS), or `default` without a readable setting."""
    data = _read_json(spool / "settings.json") or {}
    try:
        return max(1, min(MAX_JOBS, int(data.get("jobs", default))))
    except (TypeError, ValueError):
        return default


# (5 Dec 2026, THE USER via the manager: "take off the time limits for now. you're essentially the only project running, so there's no
# reason to cancel a poe2 run so another poe2 run can go instead") SPOOL/settings.json {"time_limit": false} (set with
# `probe_server.py time-limit off`) turns off the stop at a run's own minutes (minutes x SERVER_SLOWDOWN), live. A run is then
# published with NO_LIMIT_MINUTES as its minutes, so no client's own overdue cancel (tools/probe.py: minutes x SERVER_SLOWDOWN
# + OVERDUE_SECONDS) fires either, whatever client version a lane runs. The memory stop and cancels are unchanged. Without the
# setting (or with "time_limit": true) everything is as before.
NO_LIMIT_MINUTES = 10 ** 6


def time_limit_setting(spool: Path) -> bool:
    """Does SPOOL/settings.json keep the stop at a run's own minutes? (True without a readable setting.)"""
    data = _read_json(spool / "settings.json") or {}
    return data.get("time_limit", True) is not False
LONG_MINUTES = 30  # (PERF29) a request booked for more minutes than this is a LONG run (see long_rule)


def long_rule(spool: Path, jobs: int) -> tuple[float, int]:
    """(PERF29, 5 Dec) (long_minutes, long_at_once): at most `long_at_once` LONG runs (booked > long_minutes) run at once,
    so short probes always keep the other slots. At 18:14 three of the 4 slots held runs booked 90 / 90 / 100 min (each
    also paused ~18 min by a measuring window) while 81 short probes waited on ONE slot (53 of them requeued at 17:10).
    Order stays the asked order: a long request that would pass the cap keeps its place and is claimed first when a long
    run ends; a short one behind it may start meanwhile. Defaults 30 min and half the slots (2 of 4, 1 of 2 or 3, 1 of
    1: a single slot reserves nothing); SPOOL/settings.json "long_minutes" / "long_at_once" change them live (bounded
    1..jobs). Only WHEN a run starts changes, never how it runs: same command, folder, settings, limits and stops."""
    data = _read_json(spool / "settings.json") or {}
    try:
        minutes = float(data.get("long_minutes", LONG_MINUTES))
    except (TypeError, ValueError):
        minutes = LONG_MINUTES
    try:
        at_once = int(data.get("long_at_once", max(1, jobs // 2)))
    except (TypeError, ValueError):
        at_once = max(1, jobs // 2)
    return minutes, max(1, min(max(1, jobs), at_once))


def is_long(request: dict, long_minutes: float) -> bool:
    try:
        return float(request.get("minutes", 12)) > long_minutes
    except (TypeError, ValueError):
        return False


TEST_MINUTES_MAX = 10  # a test run the lane expects to take longer goes to the queue
SERVER_SLOWDOWN = 1.6  # (the manager, 25 Nov) work on the server takes ~1.5x a booking's time (the 25 % CPU cap, two runs
#   at once: PERF22's proof 5.5 vs 3.6 min). JEWEL4's 7.7-min set ran past its declared 10 minutes at 11:12 and was stopped
#   with its work lost. THE USER's point (11:58): ~12 min on the server still beats a 30-60 min queue wait, so the
#   server's stop allows the declared minutes x this (a run sized for 10 booked minutes gets 16 here), instead of refusing
#   such runs up front (5e783bab's first try, undone here)
SUITE_FILES = ("test_engine_models.py",)  # the train's part 1 alone; the halves / part 3 are refused by size below
REFUSED_LABELS = ("gate4", "gate ", "train", "calibrat", "whole suite", "full suite", "part 3", "part 1/", "part 2/", "--part")
PYTEST_VALUE_OPTIONS = {"-p", "-k", "-m", "-c", "-o", "-n", "--tb", "--junitxml", "--basetemp", "--rootdir", "--durations",
                        "--maxfail", "--dist", "--deselect", "--ignore", "-W", "--confcutdir", "--log-level"}


def _is_pytest(word: str) -> bool:
    return word == "pytest" or word.endswith(("pytest", "pytest.exe"))


def is_test_run(argv: list[str]) -> bool:
    return any(_is_pytest(a) for a in argv)


def test_targets(argv: list[str]) -> list[str]:
    """The files / folders a pytest command names (its arguments after pytest that aren't options or option values)."""
    after = argv[next(i for i, a in enumerate(argv) if _is_pytest(a)) + 1:]
    found, skip = [], False
    for a in after:
        if skip:
            skip = False
            continue
        if a in PYTEST_VALUE_OPTIONS:
            skip = True
            continue
        if a.startswith("-"):
            continue
        found.append(a)
    return found


def _serial_seconds(target: str, cwd: str) -> float | None:
    """A test file's serial seconds from the folder's tests/suite_durations.json (None if unknown)."""
    try:
        files = json.loads((Path(cwd) / "tests" / "suite_durations.json").read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError):
        return None
    return files.get(Path(target.split("::")[0]).name)


class ProgramNotFound(ValueError):
    """A request's program is a relative path that names no file in its own folder."""


def program_in(cwd: str | Path, program: str) -> str:
    """The request's program as the server must start it: a RELATIVE path is resolved against the REQUEST's folder.

    (PERF26, MECHC87's find, 3 Dec) Windows' CreateProcess (and shutil.which) resolve a relative program path such as
    ".venv/Scripts/python.exe" against the SERVER's own folder, not the Popen cwd: such a probe ran the probe worktree's
    .venv, i.e. main's code (MECHC86's POE2T0887 / 0888 / 0890 / 0891). So:
    - an absolute path is kept;
    - a path with a folder part (".venv/Scripts/python.exe", "scratch\\x\\run.bat") becomes <cwd>\\<it> (trying the
      PATHEXT endings, as Windows does, when it has none); if no such file exists, ProgramNotFound;
    - a bare name ("uv", "python") names a file in the request's folder only if one is there (Windows searches the
      current folder before PATH, as a booking in that folder would); otherwise it is kept for the PATH search.
    """
    if not program or os.path.isabs(program):
        return program
    base = Path(cwd)
    endings = [""] + ([] if Path(program).suffix else
                      [e.lower() for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e])
    for ending in endings:
        candidate = base / (program + ending)
        if candidate.is_file():
            return str(candidate.resolve())
    if os.path.dirname(program.replace("\\", "/")):
        raise ProgramNotFound(f"the program {program!r} is a relative path and names no file in {base}: give its full "
                              f"path (e.g. {str(base / program)!r}) or `uv run python ...`")
    return program


def qualifies(argv: list[str], minutes: float, label: str, cwd: str) -> str | None:
    """Why this request may NOT run on the server (a one-line reason), or None. Probes always may; a pytest run only
    when it is a small targeted run: named test files, about 10 minutes at most, not a suite part, gate, train or
    calibration (the manager's rule, 25 Nov 01:20)."""
    if not is_test_run(argv):
        return None  # (the manager, 25 Nov 08:20: the label check below is for TEST RUNS only; before, it ran first and
        #              refused plain probes whose label held "train" / "gate " / "calibrat": a calibration probe, a probe
        #              "after TRAIN 146", even "investigate the ..." fell back to a booking)
    lowered = label.lower()
    if any(word in lowered for word in REFUSED_LABELS):
        return f"its label looks like a suite part, gate, train or calibration ({label!r}): those stay in the queue"
    if minutes > TEST_MINUTES_MAX:
        return f"a test run of {minutes:g} min: the server takes test runs of {TEST_MINUTES_MAX} min or less"
    if any(a == "-n" or (a.startswith("-n") and a[2:].isdigit()) or a.startswith("--numprocesses") for a in argv):
        return "a parallel (-n) test run: those take several engines and stay in the queue"
    targets = test_targets(argv)
    if not targets:
        return "a pytest run naming no test file (the whole suite) stays in the queue"
    for target in targets:
        path = target.split("::")[0].replace(chr(92), "/").rstrip("/")
        if not path.endswith(".py"):
            return f"{target!r} is a folder, not a test file: suites stay in the queue"
        if Path(path).name in SUITE_FILES:
            return f"{Path(path).name} is the train's part 1 (12 min alone): it stays in the queue"
    known = [_serial_seconds(t, cwd) for t in targets if "::" not in t]
    total = sum(k for k in known if k)
    if total > TEST_MINUTES_MAX * 60:
        return (f"its files took {total / 60:.0f} min in the last serial suite: more than {TEST_MINUTES_MAX} min, "
                "so it stays in the queue")
    return None


def _tree_memory_mb(root: int) -> float:
    """The committed memory (private bytes) of a process and everything below it."""
    if os.name != "nt":
        return 0.0

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("PageFaultCount", ctypes.c_uint32), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    psapi = ctypes.WinDLL("psapi")
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    total = 0
    for pid in _descendants(root):
        handle = kernel32.OpenProcess(0x1000 | 0x0010, False, pid)  # QUERY_LIMITED_INFORMATION | VM_READ
        if not handle:
            continue
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        if psapi.GetProcessMemoryInfo(ctypes.c_void_p(handle), ctypes.byref(counters), counters.cb):
            total += counters.PagefileUsage
        kernel32.CloseHandle(ctypes.c_void_p(handle))
    return total / (1024 * 1024)


def _read_beat(path: Path) -> dict | None:
    """A heartbeat file, read again on a failure (PERF23). The server replaces it every BEAT_SECONDS (os.replace); on
    Windows a read at that moment fails with a sharing violation, which _read_json turns into None: measured 117 empty
    reads in 183,323 against a file replaced 778 times (scratch/perf23/race.py). One such read made the client think the
    server had ended (POE2T9501, POE2T9604) and book a probe the server still ran."""
    for attempt in range(READ_TRIES):
        beat = _read_json(path)
        if beat or not path.exists():
            return beat
        time.sleep(0.05 * (attempt + 1))
    return None


def servers(spool: Path = SPOOL) -> list[dict]:
    """Every server heartbeat; its "state" is the server's own ('accepting', 'held: <why>', 'draining'), or 'gone'
    (process ended), 'stuck' (heartbeat stale while the process lives) or 'unreadable' (the file is there but every read
    failed: NOT gone; a caller must not take it for an ended server)."""
    found = []
    for path in sorted((spool / "servers").glob("*.json")):
        beat = _read_beat(path)
        if not beat:
            if path.exists():
                found.append({"job": path.stem, "pid": 0, "state": "unreadable", "running": []})
            continue
        if not _alive(int(beat.get("pid", 0))):
            beat["state"] = "gone"
        elif _now() - float(beat.get("beat", 0)) > STALE_SECONDS:
            beat["written_state"] = beat.get("state")  # (PERF28) the server's own last state: a late 'draining' stays one
            beat["state"] = "stuck"
        found.append(beat)
    return found


# ---- what the queue would do: pc_queue.py's own checks ----

class Holds:
    """pc_queue.py loaded as a module (as tools/pc_queue.py loads it), its checks called read-only. PC_QUEUE_DIR, if set
    for the server, moves its state and hold files to that folder (pc_queue's own proof switch: the server's tests)."""

    def __init__(self) -> None:
        spec = importlib.util.spec_from_file_location("pc_queue_shared_probe", PC_QUEUE)
        self.q = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.q)
        self.me = {"pid": -1, "no_gpu": True, "project": "poe2", "kind": "test"}

    def why_held(self) -> str | None:
        """Why a PoE2 run would be held or paused now, or None."""
        why = self.q._user_holds("poe2", "test", True)
        if why:
            return why
        if self.q._window_open(self.me):
            return "a measuring window is open"
        if os.path.exists(self.q.MEASURING):
            return "MEASURING.lock is held"
        return None

    def why_no_start(self) -> str | None:
        """Why no new probe starts now (a hold, or CompanionVR's gpu_test.lock: the queue starts nothing then)."""
        return self.why_held() or ("gpu_test.lock is held" if os.path.exists(self.q.GPU_LOCK) else None)


# ---- the server's own Windows job, and pausing a probe's processes ----

class _Limits(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _Limits), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


class _CpuRate(ctypes.Structure):
    _fields_ = [("ControlFlags", ctypes.c_uint32), ("CpuRate", ctypes.c_uint32)]


BELOW_NORMAL = 0x4000


def _off_users_processors(mask: int) -> int:
    kept = mask & ~0x3
    return kept or mask


def _set_job_limits(kernel32, job, affinity: int, jobs: int) -> tuple[bool, bool]:
    """The job's memory / process / processor / priority limits and its CPU hard cap for `jobs` runs (job_limits)."""
    memory_mb, processes, cpu_percent = job_limits(jobs)
    limits = _ExtendedLimits()
    basic = limits.BasicLimitInformation
    # JOB_MEMORY 0x200, ACTIVE_PROCESS 0x8, AFFINITY 0x10, PRIORITY_CLASS 0x20, KILL_ON_JOB_CLOSE 0x2000
    basic.LimitFlags = 0x200 | 0x8 | 0x10 | 0x20 | 0x2000
    basic.ActiveProcessLimit = processes
    basic.Affinity = affinity
    basic.PriorityClass = BELOW_NORMAL
    limits.JobMemoryLimit = memory_mb * 1024 * 1024
    ok = kernel32.SetInformationJobObject(ctypes.c_void_p(job), 9, ctypes.byref(limits), ctypes.sizeof(limits))
    rate = _CpuRate(0x1 | 0x4, int(cpu_percent * 100))  # ENABLE | HARD_CAP, in 1/100 of a percent
    capped = kernel32.SetInformationJobObject(ctypes.c_void_p(job), 15, ctypes.byref(rate), ctypes.sizeof(rate))
    return bool(ok), bool(capped)


def relimit(jobs: int) -> bool:
    """(PERF27) Change the running server's job limits to job_limits(jobs); False if this process has no job."""
    job = getattr(confine_self, "job", None)
    if os.name != "nt" or not job:
        return False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    ok, capped = _set_job_limits(kernel32, job, confine_self.affinity, jobs)
    return ok and capped


def confine_self(jobs: int = JOBS_AT_ONCE) -> dict:
    """Put this process (and so every probe it starts) in a job of its own with the limits for `jobs` runs (job_limits);
    whatever the job can't do, set on the process itself. Returns what was set."""
    done = {"job": False, "priority": False, "processors": False}
    if os.name != "nt":
        return done
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    kernel32.CreateJobObjectW.restype = ctypes.c_void_p
    kernel32.GetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
    kernel32.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    me = kernel32.GetCurrentProcess()
    process, system = ctypes.c_size_t(), ctypes.c_size_t()
    kernel32.GetProcessAffinityMask(me, ctypes.byref(process), ctypes.byref(system))
    affinity = _off_users_processors(process.value)
    done["processors"] = bool(kernel32.SetProcessAffinityMask(me, affinity))
    done["priority"] = bool(kernel32.SetPriorityClass(me, BELOW_NORMAL))
    job = kernel32.CreateJobObjectW(None, None)
    if job:
        ok, done["cpu_cap"] = _set_job_limits(kernel32, job, affinity, jobs)
        if ok and kernel32.AssignProcessToJobObject(ctypes.c_void_p(job), me):
            done["job"] = True
            confine_self.job = job  # keep the handle for the process's life (closing it would kill the probes)
            confine_self.affinity = affinity
        else:
            done["job_error"] = ctypes.get_last_error()
    return done


def _descendants(root: int) -> list[int]:
    """root and every process below it (a Toolhelp snapshot)."""
    if os.name != "nt":
        return [root]

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_uint32), ("cntUsage", ctypes.c_uint32), ("th32ProcessID", ctypes.c_uint32),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", ctypes.c_uint32), ("cntThreads", ctypes.c_uint32),
                    ("th32ParentProcessID", ctypes.c_uint32), ("pcPriClassBase", ctypes.c_long), ("dwFlags", ctypes.c_uint32),
                    ("szExeFile", ctypes.c_wchar * 260)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    children: dict[int, list[int]] = {}
    entry = Entry()
    entry.dwSize = ctypes.sizeof(Entry)
    ok = kernel32.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(entry))
    while ok:
        children.setdefault(entry.th32ParentProcessID, []).append(entry.th32ProcessID)
        ok = kernel32.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(entry))
    kernel32.CloseHandle(ctypes.c_void_p(snap))
    found, todo = [], [root]
    while todo:
        pid = todo.pop()
        if pid in found:
            continue
        found.append(pid)
        todo.extend(children.get(pid, []))
    return found


def _suspend(pids: list[int], resume: bool) -> None:
    if os.name != "nt":
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    ntdll = ctypes.WinDLL("ntdll")
    call = ntdll.NtResumeProcess if resume else ntdll.NtSuspendProcess
    for pid in pids:
        handle = kernel32.OpenProcess(0x0800, False, pid)  # PROCESS_SUSPEND_RESUME
        if handle:
            call(ctypes.c_void_p(handle))
            kernel32.CloseHandle(ctypes.c_void_p(handle))


# ---- the server ----

class Server:
    def __init__(self, name: str, spool: Path, jobs_at_once: int = JOBS_AT_ONCE, holds: Holds | None = None,
                 minutes: float | None = None, live_setting: bool = False) -> None:
        self.name, self.spool = name, spool
        self.jobs_at_once = jobs_at_once
        self.live_setting = live_setting  # (PERF27) follow SPOOL\settings.json while running (not with an explicit --jobs)
        self.limited_for = jobs_at_once  # the runs the job's limits are set for now
        self.started = _now()
        self.end_at = self.started + minutes * 60 if minutes else None  # (tests: a server that ends by itself)
        self.running: dict[str, dict] = {}
        self.done = 0
        self.timed = time_limit_setting(spool)  # (5 Dec: SPOOL/settings.json "time_limit"; read again at each reap)
        self.slot_set = f"probe-server-{name}"
        self.beat_path = spool / "servers" / f"{name}.json"
        self.holds = holds
        self.held: str | None = None  # why running probes are suspended now
        self.no_start: str | None = None  # why no probe starts now
        self.clear_since: float | None = None
        self.confined: dict = {}
        self.claim_after = 0.0  # (PERF29) see _claim
        self._empty_stop_since: float | None = None  # (PERF31) see _stop_text
        for folder in ("inbox", "claimed", "out", "servers", "cancel"):
            (spool / folder).mkdir(parents=True, exist_ok=True)

    def _handover_stop(self) -> bool:
        """(PERF27) SPOOL/STOP written by `handover` for THIS server ("handover <name>"): it drains the OLD server (and
        ends the old keeper) while this one, started beside it, goes on accepting. A plain `stop` overwrites it."""
        return self._stop_text() == f"handover {self.name}"

    def _stop_text(self) -> str | None:
        """(PERF31) STOP's text: None when there is no STOP; UNSURE_STOP while a read can't tell (the file can't be read,
        or it is still empty and only just appeared). Before PERF31 a read that failed, or that caught STOP between its
        creation and its text (write_text creates the file empty first; slow on a busy PC), counted as a plain stop, so
        the NEW server of a handover drained and, with nothing running, ENDED; the old one drained too, and waiting
        probes went to the queue (test_a_handover_replaces_the_server_with_no_gap_and_loses_no_probe under load:
        POE2T11952, POE2T11961). STOP is now written atomically (_write_stop); an empty STOP still counts as a stop once
        it has stayed empty EMPTY_STOP_SECONDS (a STOP made by hand)."""
        path = self.spool / "STOP"
        for attempt in range(READ_TRIES):
            try:
                text = path.read_text(encoding="utf-8").strip()
            except FileNotFoundError:
                self._empty_stop_since = None
                return None
            except OSError:  # a sharing violation while a writer replaces it: read again
                time.sleep(0.05 * (attempt + 1))
                continue
            if text:
                self._empty_stop_since = None
                return text
            since = self._empty_stop_since = self._empty_stop_since or _now()
            return "" if _now() - since >= EMPTY_STOP_SECONDS else UNSURE_STOP
        return UNSURE_STOP

    def _stopping(self) -> bool:
        text = self._stop_text()
        return text is not None and text != UNSURE_STOP and text != f"handover {self.name}"

    def _end_handover(self) -> None:
        """(PERF27) Once no other server's process is up, the handover is over: remove its STOP, so this server's keeper
        check starts a keeper again and later stops work as before."""
        if not self._handover_stop():
            return
        others = [b for b in servers(self.spool) if b.get("job") != self.name and b.get("state") not in ("gone",)]
        if not others:
            try:
                (self.spool / "STOP").unlink()
                _log(self.spool, f"handover done: the old server has ended; {self.name} serves alone")
            except OSError:
                pass

    def state(self) -> str:
        if self._stopping() or (self.end_at and _now() >= self.end_at):
            return "draining"
        if self.held or self.no_start:
            return f"held: {self.held or self.no_start}"
        return "accepting"

    def beat(self) -> str:
        for attempt in range(3):  # (PERF23) a reader holding the file makes os.replace fail: try again, don't skip the beat
            try:  # (PERF29: _write_beat now writes in place when every replace is refused; this loop is the last guard)
                return self._beat_once() or ""
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(0.1)

    def _beat_once(self) -> str:
        return _write_beat(self.beat_path, self._beat_data())

    def _beat_data(self) -> dict:
        running = list(self.running.items())  # (PERF29) a copy: the main loop adds / removes runs while this thread beats
        return {
            "job": self.name, "pid": os.getpid(), "started": self.started, "beat": _now(), "state": self.state(),
            "stop_at": self.end_at, "jobs_at_once": self.jobs_at_once, "confined": self.confined,
            "waiting": len(list((self.spool / "inbox").glob("*.json"))),
            "running": [{"id": rid, "label": job["request"].get("label", ""), "since": job["since"], "pid": job["proc"].pid,
                         "minutes": job["minutes"] if self.timed else NO_LIMIT_MINUTES, "held": bool(job["paused_at"]),
                         "paused_s": round(job["paused"] + ((_now() - job["paused_at"]) if job["paused_at"] else 0), 1)}
                        for rid, job in running],
            "done": self.done}

    def _claim(self) -> dict | None:
        if _now() < self.claim_after:  # (PERF29) only capped long requests waited at the last look: read the inbox again in 2 s
            return None
        request = self._claim_now()
        if request is None and any((self.spool / "inbox").glob("*.json")):
            self.claim_after = _now() + 2.0
        return request

    def _claim_now(self) -> dict | None:
        waiting = []
        for path in (self.spool / "inbox").glob("*.json"):
            request = _read_json(path)
            if request:
                waiting.append((float(request.get("asked", 0)), path, request))
        long_minutes, long_at_once = long_rule(self.spool, self.jobs_at_once)  # (PERF29) short probes keep a slot
        long_full = sum(1 for job in self.running.values() if is_long(job["request"], long_minutes)) >= long_at_once
        for _, path, request in sorted(waiting, key=lambda row: row[0]):
            if long_full and is_long(request, long_minutes):
                continue  # (it keeps its place in the asked order)
            try:
                os.replace(path, self.spool / "claimed" / path.name)  # atomic: one claimer gets it
            except OSError:
                continue
            try:  # (PERF23) who holds it: its client watches THIS process, not every heartbeat, to tell "gone"
                _write_json(self.spool / "claimed" / path.name, {**request, "claimed_by": os.getpid(), "server": self.name})
            except OSError:
                pass
            return request
        return None

    def _cancelled(self, rid: str) -> bool:
        return (self.spool / "cancel" / rid).exists()

    def _start(self, request: dict) -> None:
        rid = request["id"]
        if self._cancelled(rid):  # (PERF23) its client gave up before the server got to it
            self._finish(rid, request, None, _now(), "cancelled by its client before it started (the client books it normally)")
            return
        log = open(self.spool / "out" / f"{rid}.log", "w", encoding="utf-8", errors="replace")
        argv = list(request["argv"])
        try:
            argv[:1] = [program_in(request["cwd"], argv[0])] if argv else []  # (PERF26) a client before PERF26 sends it as typed
        except ProgramNotFound as error:
            log.write(f"probe_server: {error}\n")
            log.close()
            self._finish(rid, request, None, _now(), f"program not found: {error}")  # (no fall-back: a booking would fail too)
            return
        found =shutil.which(argv[0], path=request.get("path")) or shutil.which(argv[0]) if argv else None
        if found:
            argv[0] = found
        since = _now()
        refused = qualifies(request["argv"], float(request.get("minutes", 12)), request.get("label", ""), request["cwd"])
        if refused:
            log.write(f"probe_server: refused: {refused}\n")
            log.close()
            self._finish(rid, request, None, since, f"refused: {refused} (the client books it normally)")
            return
        slot_set = self._slot_set_for_a_new_run()
        env = probe_env(dict(os.environ), request.get("env", {}), slot_set)
        test = is_test_run(argv)
        if test:
            env["POE2_POOL_TURN"] = slot_set  # tests/conftest.py: the server's test runs open PoB pools one at a time
            if not any(a.startswith("--junitxml") for a in argv):
                argv.append(f"--junitxml={self.spool / 'out' / (rid + '.xml')}")
        try:
            proc = subprocess.Popen(argv, cwd=request["cwd"], env=env, stdout=log, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except OSError as error:
            log.write(f"probe_server: could not start {argv!r}: {error}\n")
            log.close()
            self._finish(rid, request, None, since, f"could not start: {error}")
            return
        _log(self.spool, f"{'test run' if test else 'probe'} {rid} started: {request.get('label', '')!r} in {request['cwd']}")
        self.running[rid] = {"request": request, "proc": proc, "log": log, "since": since, "paused": 0.0, "paused_at": None, "suspended": [],
                             "minutes": float(request.get("minutes", 12)), "test": test, "peak_mb": 0.0, "measured": 0.0,
                             "slot_set": slot_set}

    def _slot_set_for_a_new_run(self) -> str:
        """(PERF27) Two runs share a set of 6 LuaJIT slots, as the server's 2 always have: runs 3 and 4 get a second set,
        so a run's pool never has fewer slots than at 2 at once. The first set keeps its old name."""
        sets = [self.slot_set] + [f"{self.slot_set}-{k}" for k in range(1, (max(self.jobs_at_once, 1) + 1) // 2)]
        used = {name: 0 for name in sets}
        for job in self.running.values():
            if job.get("slot_set") in used:
                used[job["slot_set"]] += 1
        return min(sets, key=lambda name: (used[name], sets.index(name)))

    def _follow_setting(self) -> None:
        """(PERF27) SPOOL/settings.json's runs at once, followed while running: the job's limits go UP before more runs
        start, and DOWN only once the runs fit (never below what running probes may use)."""
        if self.live_setting:
            wanted = jobs_setting(self.spool, self.jobs_at_once)
            if wanted != self.jobs_at_once:
                _log(self.spool, f"runs at once: {self.jobs_at_once} -> {wanted} (settings.json)")
                self.jobs_at_once = wanted
        target = self.jobs_at_once
        if target == self.limited_for or (target < self.limited_for and len(self.running) > target):
            return
        if relimit(target) or not self.confined.get("job"):
            memory_mb, processes, cpu = job_limits(target)
            _log(self.spool, f"job limits for {target} run(s): {memory_mb} MB, {processes} processes, {cpu:g} % of the processor")
            self.limited_for = target
        else:
            _log(self.spool, f"could not change the job's limits to {target} run(s): staying at {self.limited_for}")
            self.jobs_at_once = self.limited_for

    def _finish(self, rid: str, request: dict, code: int | None, since: float, error: str = "", peak_mb: float = 0.0) -> None:
        junit = self.spool / "out" / f"{rid}.xml"
        _write_json(self.spool / "out" / f"{rid}.json", {
            "id": rid, "code": code, "error": error, "server": self.name, "asked": request.get("asked"),
            "started": since, "ended": _now(), "label": request.get("label", ""), "peak_mb": round(peak_mb),
            "junit": str(junit) if junit.exists() else None})
        for leftover in (self.spool / "claimed" / f"{rid}.json", self.spool / "cancel" / rid):
            try:
                leftover.unlink()
            except OSError:
                pass
        self.done += 1
        _log(self.spool, f"run {rid} ended: exit {code}, peak {peak_mb:.0f} MB{'; ' + error if error else ''}")

    def _pause(self, job: dict, resume: bool) -> None:
        """Suspend a probe's processes once (Windows counts suspensions: each needs its own resume), or resume them."""
        if resume and job["paused_at"]:
            _suspend(job["suspended"], True)
            job["paused"] += _now() - job["paused_at"]
            job["paused_at"], job["suspended"] = None, []
        elif not resume and not job["paused_at"]:
            job["suspended"] = _descendants(job["proc"].pid)
            _suspend(job["suspended"], False)
            job["paused_at"] = _now()

    def _watch_holds(self) -> None:
        if self.holds is None:
            return
        held = self.holds.why_held()
        no_start = self.holds.why_no_start()
        if held:
            self.clear_since = None
            if not self.held:
                _log(self.spool, f"HELD ({held}): no new probe; {len(self.running)} running probe(s) paused")
            self.held = held
            for job in self.running.values():
                self._pause(job, resume=False)
        elif self.held:
            self.clear_since = self.clear_since or _now()
            if _now() - self.clear_since >= GRACE_SECONDS:
                _log(self.spool, f"hold over ({self.held}): {len(self.running)} probe(s) go on")
                self.held = None
                for job in self.running.values():
                    self._pause(job, resume=True)
        if no_start != self.no_start and not held:
            _log(self.spool, f"no new probe: {no_start}" if no_start else "probes may start again")
        self.no_start = None if held or self.held else no_start

    def _reap(self) -> None:
        timed = self.timed = time_limit_setting(self.spool)  # (5 Dec: no stop at a run's own minutes while it is off)
        for rid, job in list(self.running.items()):
            code = job["proc"].poll()
            error = ""
            if code is None:
                paused = job["paused"] + ((_now() - job["paused_at"]) if job["paused_at"] else 0)
                ran = _now() - job["since"] - paused
                limit = job["minutes"] * 60 * SERVER_SLOWDOWN  # (the declared minutes are a booking's; the server is slower)
                if not job["paused_at"] and _now() - job["measured"] >= 2:
                    job["measured"] = _now()
                    job["peak_mb"] = max(job["peak_mb"], _tree_memory_mb(job["proc"].pid))
                if self._cancelled(rid):
                    error = "cancelled by its client (the client books it normally)"
                elif job["peak_mb"] > MEMORY_STOP_MB:
                    error = (f"stopped: past {MEMORY_STOP_MB} MB ({job['peak_mb']:.0f} MB): too big for the server "
                             "(the client books it normally)")
                elif timed and ran > limit:
                    # (PERF26, 3 Dec) "stopped: past ..." for a probe too: every lane's client since 4008803d (25 Nov) books
                    # an error starting "stopped: past" normally. The old "stopped: the probe's own minutes ran out" matched
                    # no client's FALLBACK_ERRORS, so the client exited 1 and the work was lost (67 probes, 25 Nov - 3 Dec).
                    error = (f"stopped: past the {'test run' if job['test'] else 'probe'}'s own minutes on the server "
                             "(the client books it normally)")
                # (PERF23) NO stop for paused time: a hold's pause costs nothing, and stopping threw away the work
                # (MECH112's b15 and GEM46's Vine Arrow set, 26 Nov 02:17 / 02:28); the queue excludes paused time too
                else:
                    continue
                self._pause(job, resume=True)  # (resume before ending it)
                _kill_tree(job["proc"].pid)
                try:
                    job["proc"].wait(30)
                except subprocess.TimeoutExpired:
                    pass
                code = job["proc"].returncode
            job["log"].close()
            del self.running[rid]
            self.claim_after = 0.0  # (PERF29) a slot is free: look at the inbox at once
            self._finish(rid, job["request"], code, job["since"], error, job["peak_mb"])

    def serve(self, keeper: bool) -> int:
        stop = threading.Event()

        def beating() -> None:
            last = _now()
            while not stop.is_set():
                woke = _now()
                try:
                    how = self.beat()
                    if woke - last > LATE_BEAT_SECONDS or _now() - woke > LATE_BEAT_SECONDS:
                        # (PERF29) which part was late: the thread waking (the process descheduled) or the write itself
                        _log(self.spool, f"heartbeat late: {_now() - last:.1f} s since the last one (woke {woke - last:.1f} s "
                                         f"after it; the write took {_now() - woke:.1f} s, {how}); "
                                         f"{len(list((self.spool / 'inbox').glob('*.json')))} waiting")
                    last = _now()
                except Exception as error:  # (PERF29) any error skips one beat; none may end the heartbeat thread
                    if not isinstance(error, OSError):
                        _log(self.spool, f"heartbeat: {error!r} (the beat goes on)")
                stop.wait(BEAT_SECONDS)

        threading.Thread(target=beating, daemon=True).start()
        _log(self.spool, f"server {self.name} up: {self.confined}")
        next_hold, next_keeper = 0.0, _now() + 10
        try:
            while True:
                if _now() >= next_hold:
                    next_hold = _now() + HOLD_POLL_SECONDS
                    self._follow_setting()
                    self._end_handover()
                    try:
                        self._watch_holds()
                    except Exception as error:  # a check that fails holds the server (never runs blind)
                        self.held = f"the hold check failed: {error!r}"
                        _log(self.spool, f"HELD: {self.held}")
                        for job in self.running.values():
                            self._pause(job, resume=False)
                self._reap()
                if self.state() == "accepting":
                    while len(self.running) < min(self.jobs_at_once, self.limited_for):
                        request = self._claim()
                        if request is None:
                            break
                        self._start(request)
                elif self.state() == "draining" and not self.running:
                    break
                if keeper and _now() >= next_keeper and not (self.spool / "STOP").exists():
                    next_keeper = _now() + 10
                    info = _read_json(self.spool / "keeper.json")
                    if not info or not _alive(int(info.get("pid", 0))):
                        _log(self.spool, "the keeper is gone: starting it again")
                        _detached([sys.executable, str(Path(__file__).resolve()), "keep", "--spool", str(self.spool)],
                                  self.spool / "keeper.out")
                time.sleep(0.25)
        finally:
            stop.set()
            for rid, job in list(self.running.items()):
                self._pause(job, resume=True)
                _kill_tree(job["proc"].pid)
                job["log"].close()
                self._finish(rid, job["request"], None, job["since"], "stopped: the server ended (the client books it normally)")
            self.running.clear()
            try:
                self.beat_path.unlink()
            except OSError:
                pass
            _log(self.spool, f"server {self.name} down")
        return 0


SERVER_LOCKS = ("server.lock", "server-beside.lock")  # (PERF29) a handover's new server takes whichever one is free


def free_server_lock(spool: Path) -> str | None:
    """(PERF29, the manager 5 Dec 19:47) The server lock no running server holds, or None. A server holds its lock for
    life, so after PERF27's first handover the standing server held server-beside.lock and the next handover (which
    always wanted server-beside.lock) refused. The two locks now alternate: each handover's new server takes the free one."""
    for name in SERVER_LOCKS:
        holder = _OneOnly(spool / name)
        if holder.take():
            holder.handle.close()
            return name
    return None


def handover(spool: Path, wait_seconds: float = 90.0) -> int:
    """(PERF27) Replace the running server with this folder's code WITHOUT a gap: start a new server beside it (its own
    lock), and once that one is ACCEPTING, write STOP "handover <new name>": the old server drains (its running probes
    finish there; it claims nothing new), the old keeper ends, and the new server ignores that STOP. Clients waiting in
    the inbox see an accepting server the whole time, so none takes its probe back to the queue; the new server claims
    them. When the old server's process has ended, the new one removes STOP and starts its own keeper."""
    before = {b["job"] for b in servers(spool) if b.get("state") not in ("gone", "unreadable")}
    if not before:
        print("probe_server: no server is up: use `start`", file=sys.stderr)
        return 2
    lock = free_server_lock(spool)
    if lock is None:
        print(f"probe_server: both server locks ({', '.join(SERVER_LOCKS)}) are held: a handover is under way (the old "
              "server still drains); try again once it has ended", file=sys.stderr)
        return 2
    _detached([sys.executable, str(Path(__file__).resolve()), "serve", "--spool", str(spool), "--lock", lock],
              spool / "server.out")
    end = _now() + wait_seconds
    new = None
    while _now() < end and new is None:
        time.sleep(1)
        new = next((b["job"] for b in servers(spool) if b["job"] not in before and b.get("state") == "accepting"), None)
    if new is None:
        print("probe_server: the new server did not come up accepting: NOTHING was stopped (check server.out; the old server "
              "goes on)", file=sys.stderr)
        return 1
    _write_stop(spool, f"handover {new}")
    _log(spool, f"handover: {new} accepting; the old server(s) {sorted(before)} drain (their running probes finish)")
    print(f"probe_server: {new} is accepting; {sorted(before)} drain(s) and end when their running probes do")
    return 0


def keep(spool: Path) -> int:
    """Start the server, and start it again whenever it is gone, until SPOOL\\STOP appears."""
    only = _OneOnly(spool / "keeper.lock")
    if not only.take():
        return 0  # another keeper is up
    _write_json(spool / "keeper.json", {"pid": os.getpid(), "started": _now()})
    _log(spool, "keeper up")
    while not (spool / "STOP").exists():
        beats = servers(spool)
        for beat in beats:
            if beat.get("state") == "gone":  # a server that died: its heartbeat file goes
                try:
                    (spool / "servers" / f"{beat['job']}.json").unlink()
                except OSError:
                    pass
        up = [b for b in beats if b.get("state") != "gone"]
        if not up:
            _log(spool, "no server up: starting one")
            _detached([sys.executable, str(Path(__file__).resolve()), "serve", "--spool", str(spool)], spool / "server.out")
            time.sleep(15)  # (its first heartbeat)
            continue
        time.sleep(5)
    _log(spool, "keeper down (STOP)")
    try:
        (spool / "keeper.json").unlink()
    except OSError:
        pass
    return 0


def main(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="probe_server.py")
    sub = parser.add_subparsers(dest="what", required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--spool", default=str(SPOOL))
    serve.add_argument("--jobs", type=int, default=None, help="runs at once, fixed (tests); without it SPOOL\\settings.json, live")
    serve.add_argument("--minutes", type=float, default=None, help="(tests) end by itself after this long")
    serve.add_argument("--no-holds", action="store_true", help="(tests only) don't read the queue's holds")
    serve.add_argument("--no-keeper", action="store_true", help="(tests) don't start a keeper")
    serve.add_argument("--beside", action="store_true", help="(handover) a lock of its own, beside a draining old server")
    serve.add_argument("--lock", choices=SERVER_LOCKS, default=None, help="(PERF29: handover) the server lock to take")
    for name in ("start", "keep", "stop", "status", "handover"):
        sub.add_parser(name).add_argument("--spool", default=str(SPOOL))
    jobs = sub.add_parser("jobs", help="(PERF27) how many runs at once (1-4): the running server follows it within seconds")
    jobs.add_argument("n", type=int, nargs="?")
    jobs.add_argument("--spool", default=str(SPOOL))
    tl = sub.add_parser("time-limit", help="(5 Dec) on / off: stop a run at its own minutes; the running server follows within seconds")
    tl.add_argument("state", choices=("on", "off"), nargs="?")
    tl.add_argument("--spool", default=str(SPOOL))
    args = parser.parse_args(argv)
    spool = Path(args.spool)
    spool.mkdir(parents=True, exist_ok=True)
    if args.what == "serve":
        only = _OneOnly(spool / (args.lock or ("server-beside.lock" if args.beside else "server.lock")))
        if not only.take():
            print("probe_server: a server is already up on this spool", file=sys.stderr)
            return 0
        jobs = args.jobs if args.jobs is not None else jobs_setting(spool)
        server = Server(f"standing-{os.getpid()}", spool, jobs, None if args.no_holds else Holds(), args.minutes,
                        live_setting=args.jobs is None)
        server.confined = confine_self(jobs)
        return server.serve(keeper=not args.no_keeper)
    if args.what == "keep":
        return keep(spool)
    if args.what == "start":
        try:
            (spool / "STOP").unlink()
        except OSError:
            pass
        info = _read_json(spool / "keeper.json")
        if info and _alive(int(info.get("pid", 0))):
            print(f"probe_server: already running (keeper pid {info['pid']})")
            return 0
        proc = _detached([sys.executable, str(Path(__file__).resolve()), "keep", "--spool", str(spool)], spool / "keeper.out")
        print(f"probe_server: keeper started (pid {proc.pid}); it starts the server; log {spool / 'server.log'}")
        return 0
    if args.what == "handover":
        return handover(spool)
    if args.what == "time-limit":
        if args.state is None:
            print(f"probe_server: time limit: {'on' if time_limit_setting(spool) else 'off'} (settings.json)")
            return 0
        data = _read_json(spool / "settings.json") or {}
        _write_json(spool / "settings.json", {**data, "time_limit": args.state == "on", "set": time.strftime("%Y-%m-%d %H:%M:%S")})
        print(f"probe_server: time limit -> {args.state}; a running server with this code follows within seconds")
        return 0
    if args.what == "jobs":
        if args.n is None:
            print(f"probe_server: runs at once: {jobs_setting(spool)} (settings.json; default {JOBS_AT_ONCE}, at most {MAX_JOBS})")
            return 0
        if not 1 <= args.n <= MAX_JOBS:
            print(f"probe_server: runs at once must be 1-{MAX_JOBS}", file=sys.stderr)
            return 2
        data = _read_json(spool / "settings.json") or {}
        _write_json(spool / "settings.json", {**data, "jobs": args.n, "set": time.strftime("%Y-%m-%d %H:%M:%S")})
        memory_mb, processes, cpu = job_limits(args.n)
        print(f"probe_server: runs at once -> {args.n} ({memory_mb} MB, {processes} processes, {cpu:g} % of the processor "
              "for the server's job); a running server follows within seconds")
        return 0
    if args.what == "stop":
        _write_stop(spool, time.strftime("%Y-%m-%d %H:%M:%S"))
        print("probe_server: STOP written: no new probes; running ones finish; the server and keeper end")
        return 0
    if args.what == "status":
        info = _read_json(spool / "keeper.json")
        keeper_up = bool(info and _alive(int(info.get("pid", 0))))
        print(f"keeper: {'running, pid %s' % info['pid'] if keeper_up else 'not running'}{'; STOP is set' if (spool / 'STOP').exists() else ''}")
        for beat in servers(spool):
            if beat["state"] == "unreadable":
                print(f"server {beat['job']}: its heartbeat could not be read just now (try again)")
                continue
            print(f"server {beat['job']}: {beat['state']}, pid {beat['pid']}, up {(_now() - float(beat['started'])) / 60:.0f} min, "
                  f"{len(beat.get('running', []))} of {beat.get('jobs_at_once', JOBS_AT_ONCE)} running, {beat.get('waiting', 0)} waiting, "
                  f"{beat.get('done', 0)} done; "
                  f"confined {beat.get('confined')}")
            for job in beat.get("running", []):
                print(f"  running {job['id']} {job['label']} ({(_now() - job['since']) / 60:.1f} min, paused {job['paused_s']} s)")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
