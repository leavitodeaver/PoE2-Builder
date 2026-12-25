"""(FINALIZE5; the manager's ruling 11 Dec 23:58 (2)) finalize's REQUIRED TAIL, sized from what it measurably costs on this
PC at this worker count, reserved in every run's plan (run.Run.plan), and the Run page's shortest workable time.

The required tail is the steps finalize never skips (FINALIZE3's overcount guards and THE USER's rules): one finish pass,
the filler fill (no empty slot) and the press rates (the main's share of the player's time). POE2T20727 (bt3, 120 s, 1
loaded worker) ran them 44.5 + 29.3 + 16.4 s, all past its hard end, because no plan held time for them.

(SEARCHB50, FRESH1's D65; THE USER, 22 Dec 2026: "No, start fresh each time") Every plan reads DEFAULTS. Until then each
finished run recorded its steps' seconds in data/finalize_costs.json and the next runs' plans read them: a few cut runs taught
every later search to give the step that fills empty support sockets 0.1-0.2 s, in THE USER's own folder too, and the lanes'
test runs wrote the same file. Now a file is read and written only where POE2_FINALIZE_COSTS=<path> names one (the tests' own):
the median of its last RECENT runs at that worker count. Under the gates' CPU clock DEFAULTS alone, as before.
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
         "gem levels", "open sockets", "granted presses", "uptimes",
         # (FINALIZE6; the manager 12 Dec 01:19: the play guide, export, reload and checks' stats after the finish)
         "export",
         # (FINALIZE6; the manager 12 Dec 01:41 (3): the two short untimed steps between the fills)
         "play", "choices",
         # (FINALIZE7; the manager 12 Dec 02:48 (3): the reapply check's PLAIN re-settle comparison is REQUIRED: it is
         # what proves "delivered = re-settle"; the fresh load stays optional, "reapply fresh")
         "re-settle",
         # (FINALIZE12: the light support fill, gems.LIGHT_SUPPORTS: every open socket the full fill left, one form)
         "light supports")
# (LOW: measured on 1 loaded worker; each the middle of POE2T20723 / POE2T20727's readings: finish pass 24 / 44.5 s,
# fillers 38.5 / 29.3 s, press rates 0.8 / 16.4 s)
DEFAULTS = {"finish pass": 34.0, "fillers": 34.0, "press rates": 9.0, "warm": 5.0,
            # (A67-180, LOW: the quick fill took 4 s twice, POE2T20727 / 20728; the opening steps 7-11 s there, 32 s on
            # POE2T20723's slower worker)
            "quick fill": 10.0, "opening": 15.0,
            # (LOW: the middle of POE2T20727 / 20728 / 20729: gem levels 8.1 / 5.7 / 5.7, open sockets 20.6 / 14.4 /
            # 40.4, granted presses 13.6 / 12.3 / 6.5, uptimes 8.9 / 8.1 / 7.5 s)
            "gem levels": 6.0, "open sockets": 20.0, "granted presses": 12.0, "uptimes": 8.0,
            # (FINALIZE6, LOW: POE2T20730 / 20731's sync / meta notes + play guide + export + reload check + checks'
            # stats: 6.9 / 6.5 s; the fillers' fallback fill, Gear.fill_empty's "bare fill" part: ~17 s in 20731)
            "export": 7.0, "bare fill": 17.0,
            # (FINALIZE6, LOW: the coverage audit's one-time index build, not a required step: cut when it won't end by
            # the hard end; 107.8 s in POE2T20721, 41.3 s in POE2T20732)
            "audit index": 45.0,
            # (FINALIZE7, LOW: the per-item explanations, not a required step: cut when they won't end by the hard end;
            # 8.1 s in POE2T20738)
            "why items": 10.0,
            # (FINALIZE7, LOW: the reapply check's fresh load and score of the exported code, a check, not a required
            # step: cut when it won't end by the hard end (said in Not finished); 32.8 s in POE2T20739)
            "reapply fresh": 35.0,
            # (FINALIZE6, LOW: POE2T20731 / 20733: play + resolve (+ weapon sets) 5.3 / 5.0 s, choices 11.2 / 11.2 s)
            "play": 6.0, "choices": 11.0,
            # (FINALIZE7, LOW: the reapply check's rows where the fresh score was cut, so the plain re-settles alone:
            # 0.8 / 1.2 / 1.0 s in POE2T20737 / 20738 / 20740)
            "re-settle": 2.0,
            # (FINALIZE9, LOW: the finish's confirm pass, its median reading (confirm_cost); with none, one finish pass)
            "confirm pass": 34.0,
            # (FINALIZE12, LOW: run1 left 33 sockets of 7 side groups untried; one commit + resolve each, ~1-2 s: a
            # guess until runs record it)
            "light supports": 45.0}
EXTRA = ("warm", "quick fill", "opening", "bare fill", "audit index", "why items", "reapply fresh",  # (recorded and read, not part of the required tail's sum)
         "flask fill", "flask fill (light)")
# (FINALIZE10; POE2T24157, bt14 950 s / 3 workers on t179e: finalize ended 72 s past its hard end) the fillers' light form
# was read as the bare fill alone (43.1 s), but on t179 the fillers also run SEARCHB30's flask / charm fill (Gear.flask_fill,
# A67-195: bounded past the trials' window to ONE try a slot, never skipped), which took 112.5 s there (3 slots, each a
# what-if batch and a put / settle / uptime weigh), so the finish pass started with 42 s left and the export after it ran
# past. Its part of the fillers row ("flask fill X s") is now recorded and added to the fillers' light form, its SLOWEST
# recent reading (WORST: it scales with the empty flask / charm slots). LOW, a time budget. POE2_SEARCH_FLASK_RESERVE=0:
# the bare fill alone (before)
FLASK_RESERVE = os.environ.get("POE2_SEARCH_FLASK_RESERVE", "1") != "0"
# (FINALIZE6; the manager 12 Dec 00:51, answer 1: the reserve is sized from each required step's LIGHT form, since a bigger
# reserve than needed takes search time away, THE USER's "the search uses its full time") a reading of a step that
# STARTED past finalize's hard end is its light form (only the light forms run there) and is recorded twice: as it ran,
# and under "<step> (light)". The finish pass is read per pass (one pass is its light form) and the uptime weigh has one
# form only, so their readings are light as they stand.
LIGHT = " (light)"
ONE_FORM = ("finish pass", "uptimes", "export", "play", "choices", "re-settle", "light supports")
# (FINALIZE6; the manager 12 Dec 01:19: POE2T20731's finish pass took 44.3 s against its 33.5 s median, 36 s past the
# hard end with the fillers' fallback fill and the export) these read the SLOWEST of their recent readings, not the
# median: the finish pass, and the fillers' fallback fill (their light form: with no light reading, the fillers read it)
WORST = ("finish pass", "bare fill", "audit index", "why items", "reapply fresh", "flask fill", "flask fill (light)",
         # (PERF188 row 2: the play guide's re-score, the export and the checks' stats, the LAST required step: PERF187's
         # gate read 8.0-32.2 s against a median of 12.4 s; gb s1 / s2 ran 16-19 s past the hard end on it)
         "export")
# (FINALIZE11; the manager 13 Dec 14:56 (2), on FINALIZE10's finding: one loaded run's slowest readings (a 315 s finish
# pass) set the reserve for its next RECENT runs, so the 1-worker shortest time read 1,667 s and the search starved) a WORST
# step reads the ~90th percentile of its recent readings (QUANTILE, linear between them, as confirm_cost reads the finish
# pass), not the slowest; the finish pass's one-pass estimate reads its MEDIAN (the confirm pass keeps the ~90th
# percentile); and a run whose finalize worker got under LOADED_SHARE of the processor over its wall time (inner.cpu_share,
# its "cpu share" reading) is a loaded PC's run: none of its readings are recorded. LOW, time budgets: 0.9 is the manager's
# "~90th percentile"; 0.6 is mine (a quiet worker's single-threaded LuaJIT reads near 1). POE2_SEARCH_RESERVE_P90=0: the
# slowest reading, the finish pass's too, and every run recorded (before).
P90 = os.environ.get("POE2_SEARCH_RESERVE_P90", "1") != "0"
QUANTILE = 0.9
LOADED_SHARE = 0.6
MEDIAN_ONE_PASS = ("finish pass",)
RECENT = 5
# (FINALIZE7; POE2T20737) readings below these are not a cost: an "audit index" of ~0 s was a CUT index (inner labelled
# it "(index built)" until FINALIZE7), and with it the slowest recent read 0, so the audit was never cut. Read past.
FLOORED = {"audit index": 1.0}
MAX_SECONDS = 600.0  # (a reading past this is a stalled run, not a cost: not recorded)


def on() -> bool:
    return os.environ.get("POE2_SEARCH_REQUIRED_TAIL", "1") != "0"


def confirm_pass() -> bool:
    """(FINALIZE9; inner.FINISH_CONFIRM) the reserve holds a SECOND finish pass, for the confirm pass a finish runs when the
    hard end would end it after one move up (POE2_SEARCH_FINISH_CONFIRM=0: one pass, as before). Read when the plan is
    made, as inner reads its switch at import."""
    return os.environ.get("POE2_SEARCH_FINISH_CONFIRM", "1") != "0"


def path() -> Path | None:
    """The file of recorded costs, None when none is named: a search never learns from earlier ones (the head's note)."""
    named = os.environ.get("POE2_FINALIZE_COSTS", "").strip()
    return Path(named) if named else None


def _read() -> dict:
    p = path()
    if p is None:
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _median(runs: dict, key: str) -> float | None:
    """The median of `key`'s last RECENT readings (for a WORST step their QUANTILE, FINALIZE11, the slowest with P90 off;
    the finish pass's one-pass estimate its median), None with none."""
    values = [float(v) for v in (runs.get(key) or [])[-RECENT:] if isinstance(v, (int, float)) and v >= 0
              and not (key in FLOORED and v < FLOORED[key])]
    if not values:
        return None
    if key not in WORST or (P90 and key in MEDIAN_ONE_PASS):
        return statistics.median(values)
    return quantile(values, QUANTILE) if P90 else max(values)


def quantile(values: list[float], q: float) -> float:
    """The `q` quantile of `values` (non-empty), linear between the sorted readings."""
    ordered = sorted(values)
    at = q * (len(ordered) - 1)
    low = int(at)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (at - low) * (ordered[high] - ordered[low])


def loaded(measured: dict | None) -> bool:
    """(FINALIZE11) A run's readings came from a loaded PC: its finalize worker's "cpu share" under LOADED_SHARE."""
    share = (measured or {}).get("cpu share")
    return P90 and isinstance(share, (int, float)) and 0 <= share < LOADED_SHARE


# (PERF186 row 3; the manager 18 Dec 09:19: "the search must honour the time THE USER gives it") a worker count with
# no readings read DEFAULTS (fillers 34 s, a finish pass 34 s), and POE2T32783's first 3-worker run of run1 reserved
# that much for a tail its build took 250 + 122 s to run: the finish ran 355 s past its hard end. finalize runs on ONE
# engine whatever the count (its helpers aside), so the nearest count with readings (a tie: the larger count, the busier
# PC) is a far better estimate than DEFAULTS; DEFAULTS stay for a file with no readings at all. LOW, a time budget.
# POE2_SEARCH_NEAREST_COSTS=0: DEFAULTS for an unread count (before).
NEAREST = os.environ.get("POE2_SEARCH_NEAREST_COSTS", "1") != "0"


def runs_for(workers: int) -> dict:
    """The recorded readings at `workers`, else (NEAREST) at the nearest worker count with readings, else {}."""
    data = _read()
    count = max(1, int(workers))
    own = data.get(str(count)) or {}
    if own or not NEAREST:
        return own
    counts = [int(k) for k, v in data.items() if k.isdigit() and isinstance(v, dict) and v]
    if not counts:
        return {}
    nearest = min(counts, key=lambda c: (abs(c - count), -c))
    return data.get(str(nearest)) or {}


def costs(workers: int, measured: bool = True) -> dict[str, float]:
    """{step: seconds} for `workers` (`measured`; else DEFAULTS). A required step (STEPS) reads its LIGHT form
    (FINALIZE6): the median of its last RECENT light readings; with none yet, the lower of its as-run median (an upper
    bound: a full form costs at least its light form) and its DEFAULT (LOW); a one-form step its as-run median. The
    other rows (EXTRA): their as-run median, else DEFAULTS."""
    out = dict(DEFAULTS)
    if not measured:
        return out
    runs = runs_for(workers)
    for step in STEPS:
        light, as_run = _median(runs, step + LIGHT), _median(runs, step)
        bare = _median(runs, "bare fill") if step == "fillers" else None  # (FINALIZE6: the fillers' light form)
        # (FINALIZE10, finalize-2: the flask fill's light form, gear.FLASK_LIGHT, is read once it has run: that form is
        # what runs past the window, so the reserve holds it, not the full form's slowest reading)
        flask = None
        if step == "fillers" and FLASK_RESERVE:
            flask = _median(runs, "flask fill (light)")
            if flask is None:
                flask = _median(runs, "flask fill")
        if flask is not None:
            # (the flask / charm fill runs in the light form too; AUDIT91 NIT A67-228: no bare reading reads its DEFAULT)
            bare = (bare if bare is not None else DEFAULTS["bare fill"]) + flask
            # (a light fillers reading from before the flask fill existed holds none of it: the larger of the two, an
            # upper bound, since a light reading made with the flask fill already holds it)
            light = bare if light is None else max(light, bare)
        if light is not None:
            out[step] = light
        elif bare is not None:
            out[step] = bare
        elif as_run is not None:
            out[step] = as_run if step in ONE_FORM else min(as_run, DEFAULTS[step])
    for step in EXTRA:
        if (as_run := _median(runs, step)) is not None:
            out[step] = as_run
    out["confirm pass"] = confirm_cost(runs)
    return out


def confirm_cost(runs: dict) -> float:
    """(FINALIZE9; the manager 12 Dec 11:51 on AUDIT90's A67-219) The confirm pass's reserve and its fit test: a SLOW
    pass, CONFIRM_QUANTILE (~90th percentile, linear between the recent finish-pass readings), not the median (812f99b7d:
    about half the passes overran it) nor the slowest (0ba0ef3e6: 115 s made the 1-worker hint 643 s); DEFAULTS' finish
    pass with none. The pass runs only if this much still ends by the hard end (inner.finish_to_rest). LOW, a time budget."""
    values = [float(v) for v in (runs.get("finish pass") or [])[-RECENT:] if isinstance(v, (int, float)) and v >= 0]
    if not values:
        return DEFAULTS["finish pass"]
    return quantile(values, CONFIRM_QUANTILE)


CONFIRM_QUANTILE = 0.9  # (the manager 12 Dec 11:51: "the ~90th percentile of recent pass times"; LOW)


def as_run_costs(workers: int) -> dict[str, float]:
    """(FINALIZE6, for the record) each step's as-run median (full and light forms mixed), else DEFAULTS."""
    out = dict(DEFAULTS)
    runs = runs_for(workers)
    for step in (*STEPS, *EXTRA):
        if (value := _median(runs, step)) is not None:
            out[step] = value
    return out


def required_tail_seconds(workers: int, measured: bool = True, run_seconds: float | None = None) -> float:
    """The seconds the plan keeps for finalize's required tail, each step's light form (0 with the switch off). With
    `run_seconds` (the asked time) at most RESERVE_SHARE of it (FINALIZE6; the manager 12 Dec 00:51, answer 2: on a short
    run the steps beyond the reserve run in their light forms past the hard end, and the result says so: short_note)."""
    if not on():
        return 0.0
    c = costs(workers, measured)
    total = sum(c[s] for s in STEPS) + (c["confirm pass"] if confirm_pass() else 0.0)
    return total if run_seconds is None else min(total, RESERVE_SHARE * max(0.0, run_seconds))


# (FINALIZE6; the manager 12 Dec 00:51, answer 2) the reserve never takes more than half the asked time. LOW: the
# manager's number, a time budget, not a game number
RESERVE_SHARE = 0.5


def record(workers: int, measured: dict | None, warm: float | None = None) -> None:
    """Add a finished run's step costs (finalize's tail_costs) and its warm-up seconds to the file POE2_FINALIZE_COSTS names
    (none named: nothing is kept), unless the run was a loaded PC's (FINALIZE11: loaded); never raises (a check's bookkeeping is never a reason to lose a result). Written atomically (a temporary file, then a rename)."""
    p = path()
    if p is None or not on() or loaded(measured):  # (FINALIZE11: a loaded PC's readings would size the next runs' reserve)
        return
    try:
        data = _read()
        runs = data.setdefault(str(max(1, int(workers))), {})
        items = dict(measured or {})
        if warm is not None:
            items["warm"] = warm
        for step, value in items.items():
            if step not in (*STEPS, *EXTRA, *(x + LIGHT for x in STEPS)) or not isinstance(value, (int, float)) or not 0 <= value <= MAX_SECONDS:
                continue
            runs[step] = ([*(runs.get(step) or []), round(float(value), 2)])[-RECENT:]
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=1, sort_keys=True)
        os.replace(tmp, p)
    except Exception:
        return


def shortest_seconds(workers: int, measured: bool = True) -> float | None:
    """(the Run page's hint) The shortest run time that holds the required tail on this PC at `workers`: the warm-up, one
    wave of the shortest probes, finalize's least polish and point spend, and the whole required tail in its light forms
    (run.py's own numbers), and (FINALIZE6) never less than the time whose RESERVE_SHARE holds that tail uncapped.
    (FINALIZE8) With run.PROBES_FIRST, never less than the time whose share after the probe round (1 - PROBE_FIT_SHARE
    of it, less the warm-up, finalize's least polish and point spend) holds the tail. None with the switch off."""
    if not on():
        return None
    from builder.search import run as run_module
    from builder.search.inner import SPEND_POINTS_MIN

    c = costs(workers, measured)
    tail = required_tail_seconds(workers, measured)
    other = c["warm"] + run_module.FINALIZE_WRAP + 5.0 + SPEND_POINTS_MIN
    shortest = max(other + run_module.MIN_PROBE * run_module.PROBE_OVERRUN + tail, tail / RESERVE_SHARE)
    if run_module.PROBES_FIRST:  # (FINALIZE8, the manager 12 Dec 09:43: the skeleton tries keep their share first)
        # the probe round may take PROBE_FIT_SHARE of the time less finalize's other parts, so the reserve must fit in
        # the rest: the shortest time that holds both
        shortest = max(shortest, other + tail / max(1e-9, 1.0 - run_module.PROBE_FIT_SHARE))
    return shortest


def short_note(run_seconds: float, workers: int, measured: bool = True) -> str | None:
    """(FINALIZE6) The 'Not finished' detail when the asked time is below the shortest workable time, else None."""
    shortest = shortest_seconds(workers, measured)
    if shortest is None or run_seconds >= shortest:
        return None
    tail = required_tail_seconds(workers, measured)
    reserved = required_tail_seconds(workers, measured, run_seconds)
    return (f"asked {run_seconds:.0f} s; the shortest workable time on {max(1, int(workers))} worker(s) is "
            f"{math.ceil(shortest):.0f} s: finalize's required steps were reserved {reserved:.0f} of the {tail:.0f} s "
            "their light forms usually take (at most half the asked time), and what didn't fit ran past the time "
            "limit in its light form")


def shortest_minutes(workers: int) -> int | None:
    seconds = shortest_seconds(workers)
    return None if seconds is None else max(1, math.ceil(seconds / 60.0))
