"""(PERF192 row 4) Finalize's idle engines weigh the part-time effects beside it.

finalize runs on ONE engine while the pool's others wait. Its largest repeated step is Search.weigh_uptimes: one build
state, and for each part-time effect "off, settle, read, on, settle" (inner._without), then the same with groups of them
off (inner._off_stats, for the shared flags and the floors). THE USER's build: ~130 CPU s a weighing, 8 effects and the
all-off readings (POE2T37060). Those readings don't depend on each other, so each is a job any engine holding the same
state can do.

- run.py starts `helper_task` on the workers the finalists and the floors leave idle, and runs finalize_task through
  `wrapped`, which opens the pipe (`Side`; the design is SEARCHT1's FinalizeScatter, 456fef345).
- `ahead(search, effects)` sends the state (Search.state() and Build.snapshot(): the PoB code, the configuration, every value
  the models carry) to each helper, then hands out the jobs, the helpers and finalize's own engine taking the next one as
  each is done. The answers are what inner._without / inner._off_stats themselves return, run by the same code on the
  helper; the weighing that follows reads them instead of making them.
- a helper that fails, is late or leaves costs nothing but its job, which finalize's own engine then does.

POE2_SEARCH_SIDE_ENGINES: "0" = off (the default until its A/B is read), "1" = on, "check" = on, and finalize's own engine
makes every reading as well: `Side.differs` holds each pair further apart than SAME."""
from __future__ import annotations

import contextlib
import os
import threading
import time
import types
from collections import deque
from multiprocessing.reduction import ForkingPickler
from typing import Any

from builder import clock

SWITCH = "POE2_SEARCH_SIDE_ENGINES"
CONNECT_SECONDS = 60.0  # (a helper waits this long for finalize's pipe, then returns)
HEARTBEAT = 60.0  # (a helper's progress at least this often: the pool replaces a worker silent 180 s)
LATE = 3.0  # (a job is given up once it has taken this many times the longest finished one, at least LATE_LEAST)
LATE_LEAST = 45.0


def _view(values: dict) -> Any:
    return types.MappingProxyType(values)


# (POE2T37065 / 37076: "cannot pickle 'mappingproxy' object" took both helpers out of their first round, so neither ever made
# a reading) the conditions publish their inputs on the build as a read-only view (conditions._share_stats, CHARGE_STATS), which a
# snapshot carries and pickle can't send: sent as its dict and made a view again on the other side
ForkingPickler.register(types.MappingProxyType, lambda view: (_view, (dict(view),)))
SAME = 1e-3  # ("check": the ratios' allowed difference, inner.UPKEEP_REST: what a settled reading may still move by)


def mode() -> str:
    text = os.environ.get(SWITCH, "0").strip().lower()
    return text if text in ("1", "check") else "0"


def spec(helpers: int) -> dict | None:
    """For run.py: the pipe finalize listens on and `helpers` helper_tasks connect to; None when off or none is idle."""
    if mode() == "0" or helpers < 1:
        return None
    from multiprocessing.connection import arbitrary_address

    return {"address": arbitrary_address("AF_PIPE" if os.name == "nt" else "AF_UNIX"), "authkey": os.urandom(16),
            "helpers": int(helpers)}


def tasks(payload: dict, made: dict | None) -> list[tuple[str, dict]]:
    """The helper tasks of `spec`'s answer, for the pool."""
    if not made:
        return []
    return [("builder.search.side_engines:helper_task",
             {"payload": payload, "address": made["address"], "authkey": made["authkey"]})] * made["helpers"]


CURRENT: "Side | None" = None  # (the pipe of the task running in this worker: a worker runs one task at a time)


def wrap(task: tuple[str, dict], made: dict | None) -> tuple[str, dict]:
    """A pool task run through `wrapped` when `spec` made a pipe for it; else the task as it is."""
    return ("builder.search.side_engines:wrapped", {"side_target": task[0], "side": made, **task[1]}) if made else task


def wrapped(engine: Any, report: Any, side_target: str, side: dict, **kwargs: Any) -> Any:
    """Run `side_target` with finalize's end of the pipe open, closed however it ends (the helpers then return)."""
    global CURRENT
    import importlib

    module_name, function_name = side_target.split(":")
    CURRENT = Side(side)
    try:
        result = getattr(importlib.import_module(module_name), function_name)(engine, report, **kwargs)
        if isinstance(result, dict):
            result["side_engines"] = {"rounds": CURRENT.rounds, "differs": CURRENT.differs}
        return result
    finally:
        CURRENT.close()
        CURRENT = None


class Side:
    """Finalize's end of the pipe: takes up to `helpers` connections in the background."""

    def __init__(self, made: dict) -> None:
        from multiprocessing.connection import Listener

        self.conns: list = []
        self.rounds: list[dict] = []  # (one row per weighing: its jobs, who did them, seconds)
        self.differs: list[dict] = []  # ("check")
        self._listener = Listener(made["address"], authkey=made["authkey"])
        self._wanted = int(made.get("helpers") or 1)
        self._lock = threading.Lock()
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        for _ in range(self._wanted):
            try:
                conn = self._listener.accept()
            except Exception:  # noqa: BLE001 (closed, or a stranger without the key)
                return
            with self._lock:
                self.conns.append(conn)

    def ready(self) -> list:
        with self._lock:
            return list(self.conns)

    def drop(self, conn: Any) -> None:
        with self._lock:
            if conn in self.conns:
                self.conns.remove(conn)
        with contextlib.suppress(Exception):
            conn.close()

    def close(self) -> None:
        for conn in self.ready():
            with contextlib.suppress(Exception):
                conn.send(("stop",))
            self.drop(conn)
        with contextlib.suppress(Exception):
            self._listener.close()


# Finalize's side -----------------------------------------------------------------------------------------------------

def jobs_of(search: Any, effects: dict[str, tuple[float, dict]]) -> list[tuple[str, tuple[str, ...]]]:
    """A weighing's readings: ("one", (var,)) for each effect, ("off", the vars) for each group weigh_uptimes reads with all of
    them off: the slots that share a flag (inner._weigh_shared_flags) and every effect at once (Search.floor_without).
    The either / or groups' and the negated boxes' further states depend on these answers: finalize's own engine's."""
    from builder.search import flasks, inner

    out = [("one", (var,)) for var in sorted(effects)]
    slots = {var[len(inner.FLASK_VAR):].split(":", 1)[0]: var for var in effects if var.startswith(inner.FLASK_VAR)}
    groups = [tuple(sorted(slots[slot] for slot in group)) for group in flasks.shared_flag_groups(slots).values()]
    if len(effects) > 1:
        groups.insert(0, tuple(sorted(effects)))
    return out + [("off", names) for names in dict.fromkeys(groups)]


def do(search: Any, job: tuple[str, tuple[str, ...]], infos: dict[str, dict], on_stats: dict, on: float) -> Any:
    """One reading, by the weighing's own code."""
    from builder.search import inner

    kind, names = job
    if kind == "distance":
        return search.distance_arm(*names)
    if kind == "one":
        return inner._without(search, names[0], infos[names[0]], on_stats, on)
    return inner._off_stats(search, {var: infos[var] for var in names})


def ahead(search: Any, effects: dict[str, tuple[float, dict]], on_stats: dict, on: float, skip: frozenset = frozenset()) -> dict:
    """{job: answer} for the weighing about to be made on this state (at rest, every effect on), {} with no helper: inner's
    weigh_uptimes puts it in search.side_ahead for its length."""
    if CURRENT is None or not CURRENT.ready():
        return {}
    jobs = [job for job in jobs_of(search, effects) if not (job[0] == "one" and job[1][0] in skip)]
    return share(search, jobs, {var: info for var, (_, info) in effects.items()}, on_stats, on)


def missing(search: Any, effects: dict[str, tuple[float, dict]], names: list[str], floors: tuple[str, ...] | None,
            on_stats: dict, on: float) -> dict:
    """{job: answer} for the readings a settle is about to make itself (Search.follow_uptimes): each effect the line has no
    ratio for (`names`), and every effect off at once for the defence floors (`floors`, None when they are known); {}
    with no helper or a single reading. THE USER's build: five effects and the floors in its first settle, 106 CPU s."""
    if CURRENT is None or not CURRENT.ready():
        return {}
    jobs = [("one", (var,)) for var in names] + ([("off", floors)] if floors and len(floors) > 1 else [])
    return share(search, jobs, {var: info for var, (_, info) in effects.items()}, on_stats, on)


def distances(search: Any, candidates: list[float], natural: float) -> dict[float, tuple]:
    """{metres: Search.distance_arm's answer} for the distances choose_distance is about to try, each settled from the state
    as it stands; {} with no helper."""
    if CURRENT is None or not CURRENT.ready():
        return {}
    done = share(search, [("distance", (metres, natural)) for metres in candidates], {}, {}, 0.0)
    return {names[0]: answer for (_, names), answer in done.items()}


def share(search: Any, jobs: list[tuple], infos: dict[str, dict], on_stats: dict, on: float) -> dict:
    """The jobs made by the helpers and this engine at once, each from this state: {job: answer}."""
    side = CURRENT
    conns = side.ready() if side is not None else []
    if not conns or len(jobs) < 2:
        return {}
    started = time.perf_counter()
    message = ("state", search.skeleton.as_dict(), search.state(), search.build.snapshot())
    todo, done, took, by = deque(jobs), {}, [], {}
    running: dict[Any, tuple[Any, float]] = {}
    lock = threading.Condition()

    def feed(conn: Any) -> None:
        job = None
        try:
            conn.send(message)
            while True:
                with lock:
                    if not todo:
                        return
                    job = todo.popleft()
                    running[conn] = (job, time.perf_counter())
                conn.send(("job", job, infos, on_stats, on))
                kind, answer = conn.recv()
                if kind != "done":
                    raise RuntimeError(str(answer))
                with lock:
                    if job not in done:
                        done[job] = answer
                        by[job] = "helper"
                    took.append(time.perf_counter() - running.pop(conn)[1])
                    job = None
                    lock.notify_all()
        except Exception as error:  # noqa: BLE001 (its job goes back; the helper is not asked again)
            with lock:
                if running.pop(conn, None) is not None and job not in done:  # (not one `late` already took back)
                    todo.append(job)
                side.rounds.append({"lost": f"{type(error).__name__}: {error}"[:300]})
                lock.notify_all()
            side.drop(conn)

    threads = [threading.Thread(target=feed, args=(conn,), daemon=True) for conn in conns]
    for thread in threads:
        thread.start()
    while True:
        with lock:
            job = todo.popleft() if todo else None
            if job is None:
                if len(done) == len(jobs):
                    break
                now = time.perf_counter()
                bound = max(LATE_LEAST, LATE * max(took, default=0.0))
                late = [conn for conn, (_, since) in running.items() if now - since > bound]
                if not late and running:
                    with clock.waiting():
                        lock.wait(1.0)
                    continue
                if not late:  # (every thread ended and a job is still open: this engine's)
                    job = next(j for j in jobs if j not in done)
                else:
                    job = running.pop(late[0])[0]
                    side.rounds.append({"late": [job[0], list(job[1])], "bound": round(bound, 1)})
                    threading.Thread(target=side.drop, args=(late[0],), daemon=True).start()
        t = time.perf_counter()
        answer = do(search, job, infos, on_stats, on)
        with lock:
            took.append(time.perf_counter() - t)
            if job not in done:
                done[job], by[job] = answer, "own"
    row = {"jobs": len(jobs), "helpers": len(conns), "own": sum(1 for who in by.values() if who == "own"),
           "wall": round(time.perf_counter() - started, 1), "longest": round(max(took, default=0.0), 1)}
    side.rounds.append(row)
    if mode() == "check":
        for job, answer in done.items():
            if by[job] == "own":
                continue
            mine = do(search, job, infos, on_stats, on)
            dps = search.build.objective.dps
            a, b = ((x[0] for x in (answer, mine)) if job[0] in ("one", "distance") else (dps(x) / on for x in (answer, mine)))
            if abs(a - b) > SAME * max(abs(b), 1e-9):
                side.differs.append({"job": [job[0], list(job[1])], "helper": a, "own": b})
    return done


# The helper's side ---------------------------------------------------------------------------------------------------

def helper_task(engine: Any, report: Any, payload: dict, address: Any, authkey: bytes) -> dict:
    """A worker finalize leaves idle: connects to finalize's pipe, takes a state and its readings until finalize says stop
    or closes. Its progress is a heartbeat (no line's progress)."""
    from multiprocessing.connection import Client

    from builder.search import inner

    inner.use_cpu_clock(payload, engine)
    last, done = [time.monotonic()], 0

    def beat(progress: Any = None) -> None:
        if report is None:
            return
        if time.monotonic() - last[0] >= HEARTBEAT:
            last[0] = time.monotonic()
            report({"skeleton": "finalize helper", "phase": "helper", "score": float("-inf"), "dps": 0.0, "clear": 0.0,
                    "value": 0.0, "evals": 0, "evals_per_second": 0.0, "deficits": ["(helper)"]})
        else:
            report(None)  # (a cancel still stops it)

    conn, since = None, time.monotonic()
    while conn is None and time.monotonic() - since < CONNECT_SECONDS:
        try:
            conn = Client(address, authkey=authkey)
        except (OSError, EOFError):
            time.sleep(0.25)
    if conn is None:
        return {"helper": True, "jobs": 0, "note": "finalize's pipe never opened"}
    search = None
    try:
        while True:
            beat()
            if not conn.poll(1.0):
                continue
            message = conn.recv()
            if message[0] == "state":
                search = message  # (loaded with its first job, so finalize's send isn't held up)
            elif message[0] == "job":
                try:
                    if isinstance(search, tuple):
                        search = loaded(engine, beat, payload, *search[1:])
                    conn.send(("done", do(search, *message[1:])))
                    done += 1
                except (EOFError, OSError):
                    raise
                except Exception as error:  # noqa: BLE001 (said; finalize's own engine does the job)
                    import traceback

                    conn.send(("failed", f"{type(error).__name__}: {error} {traceback.format_exc()[-800:]}"))
            else:
                break
    except (EOFError, OSError):
        pass  # (finalize ended)
    finally:
        with contextlib.suppress(Exception):
            conn.close()
    return {"helper": True, "jobs": done}


def loaded(engine: Any, report: Any, payload: dict, skeleton: dict, state: dict, snap: dict) -> Any:
    """A search holding finalize's state as it stands: its state loaded, then the snapshot's model values, at rest."""
    from builder.search import inner

    search = inner.Search(engine, report, payload, skeleton, 1, full=True)
    search.distance_settles = inner.DISTANCE_SETTLES
    search.gems.choice_settles = inner.DISTANCE_SETTLES
    search.load(state)
    search.build.restore(snap)
    search.build.phase = "finalize helper"
    search.build.objective.uptime_factor, search.build.objective.floor_deltas = 1.0, []
    search.build.objective.flask_uptime_factor = 1.0
    inner._models_at_rest(search)
    return search
