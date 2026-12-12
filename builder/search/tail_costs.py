"""(FINALIZE5; the manager's ruling 11 Dec 23:58 (2)) finalize's REQUIRED TAIL, sized from what it measurably costs on this
PC at this worker count, reserved in every run's plan (run.Run.plan), and the Run page's shortest workable time.

The required tail is the steps finalize never skips (FINALIZE3's overcount guards and THE USER's rules): one finish pass,
the filler fill (no empty slot) and the press rates (the main's share of the player's time). POE2T20727 (bt3, 120 s, 1
loaded worker) ran them 44.5 + 29.3 + 16.4 s, all past its hard end, because no plan held time for them.

Each finished run records what they cost (finalize's `tail_costs`: wall seconds per step, the finish per pass) with its
worker count in data/finalize_costs.json (POE2_FINALIZE_COSTS=<path>: another file, the tests' own); the plan reads the
median of the last RECENT runs at that worker count, or DEFAULTS when none is recorded. Under the gates' CPU clock the
plan reads DEFAULTS only and nothing is recorded (a gate pair's plan must not move with the PC's wall times).
POE2_SEARCH_REQUIRED_TAIL=0: no reserve and no hint (before). Time budgets (LOW), not game numbers.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import tempfile
from pathlib import Path

STEPS = ("finish pass", "fillers", "press rates",
         # (the manager 11 Dec 00:44: every step THE USER's rules require; each its form as it ran, an upper bound for
         # its light form: LOW)
         "gem levels", "open sockets", "granted presses", "uptimes")
# (LOW: measured on 1 loaded worker; each the middle of POE2T20723 / POE2T20727's readings: finish pass 24 / 44.5 s,
# fillers 38.5 / 29.3 s, press rates 0.8 / 16.4 s)
DEFAULTS = {"finish pass": 34.0, "fillers": 34.0, "press rates": 9.0, "warm": 5.0,
            # (A67-180, LOW: the quick fill took 4 s twice, POE2T20727 / 20728; the opening steps 7-11 s there, 32 s on
            # POE2T20723's slower worker)
            "quick fill": 10.0, "opening": 15.0,
            # (LOW: the middle of POE2T20727 / 20728 / 20729: gem levels 8.1 / 5.7 / 5.7, open sockets 20.6 / 14.4 /
            # 40.4, granted presses 13.6 / 12.3 / 6.5, uptimes 8.9 / 8.1 / 7.5 s)
            "gem levels": 6.0, "open sockets": 20.0, "granted presses": 12.0, "uptimes": 8.0}
EXTRA = ("warm", "quick fill", "opening")  # (recorded and read, not part of the required tail's sum)
RECENT = 5
MAX_SECONDS = 600.0  # (a reading past this is a stalled run, not a cost: not recorded)


def on() -> bool:
    return os.environ.get("POE2_SEARCH_REQUIRED_TAIL", "1") != "0"


def path() -> Path:
    override = os.environ.get("POE2_FINALIZE_COSTS", "").strip()
    if override:
        return Path(override)
    from builder.data import DATA_ROOT

    return DATA_ROOT / "finalize_costs.json"


def _read() -> dict:
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def costs(workers: int, measured: bool = True) -> dict[str, float]:
    """{step: seconds} for `workers`: the median of the last RECENT recorded runs per step (`measured`), else DEFAULTS."""
    out = dict(DEFAULTS)
    if not measured:
        return out
    runs = (_read().get(str(max(1, int(workers)))) or {})
    for step in (*STEPS, *EXTRA):
        values = [float(v) for v in (runs.get(step) or [])[-RECENT:] if isinstance(v, (int, float)) and v >= 0]
        if values:
            out[step] = statistics.median(values)
    return out


def required_tail_seconds(workers: int, measured: bool = True) -> float:
    """The seconds the plan keeps for finalize's required tail (0 with the switch off)."""
    if not on():
        return 0.0
    c = costs(workers, measured)
    return sum(c[s] for s in STEPS)


def record(workers: int, measured: dict | None, warm: float | None = None) -> None:
    """Add a finished run's step costs (finalize's tail_costs) and its warm-up seconds to the file; never raises (a
    check's bookkeeping is never a reason to lose a result). Written atomically (a temporary file, then a rename)."""
    if not on():
        return
    try:
        p = path()
        data = _read()
        runs = data.setdefault(str(max(1, int(workers))), {})
        items = dict(measured or {})
        if warm is not None:
            items["warm"] = warm
        for step, value in items.items():
            if step not in (*STEPS, *EXTRA) or not isinstance(value, (int, float)) or not 0 <= value <= MAX_SECONDS:
                continue
            runs[step] = ([*(runs.get(step) or []), round(float(value), 2)])[-RECENT:]
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=1, sort_keys=True)
        os.replace(tmp, p)
    except Exception:
        return


def shortest_seconds(workers: int) -> float | None:
    """(the Run page's hint) The shortest run time that holds the required tail on this PC at `workers`: the warm-up, one
    wave of the shortest probes, finalize's least polish and point spend, and the required tail (run.py's own numbers).
    None with the switch off."""
    if not on():
        return None
    from builder.search import run as run_module
    from builder.search.inner import SPEND_POINTS_MIN

    c = costs(workers)
    return (c["warm"] + run_module.MIN_PROBE * run_module.PROBE_OVERRUN + run_module.FINALIZE_WRAP + 5.0
            + SPEND_POINTS_MIN + required_tail_seconds(workers))


def shortest_minutes(workers: int) -> int | None:
    seconds = shortest_seconds(workers)
    return None if seconds is None else max(1, math.ceil(seconds / 60.0))
