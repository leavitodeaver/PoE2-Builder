"""(U330) The stage log: where a search's time goes, stage by stage. A diagnostic, OFF; the search never reads it.

POE2_SEARCH_STAGE_LOG=<folder>: every process of a search (the run itself and each of its workers) appends to a file of
its own there, stages-<process id>.jsonl, one JSON line for each stage as it ends. A file for each process, since several
processes that append to one file can lose each other's lines on Windows. Read when a stage begins, so a test can set it.

A stage's line:
- `stage`, and `inside`: the stages it ran in, outermost first ("optimize_task", "jewels", ...)
- `begin`, `end`: the PC's clock (time.time()), so the lines of all processes stand on one time line
- `seconds`: end - begin; `worked`: the same on the search's own clock (builder.clock), which leaves out what that clock
  leaves out: the queue's holds, and in the finish the time its process waited for a processor
- `left`: the seconds to the stage's own deadline as it began, where it has one
- `tries`: quick what-ifs (Build.evals); `scorings`: whole re-scorings (Build.commits)
- `kept`: how often the build became better than it had been at any time in this stage
- `gain`: the score at its end less the score at its beginning; None where it was cut inside a trial (`cut` names the
  stop: the build then goes back to its last whole state) or where it had no build of its own (a whole task)
- `score`, `dps` at its end; `line`: the setup worked on; `run`: the process id of the run

Two more kinds of line: {"began": ...}, written as a stage begins, so one whose process was stopped in the middle is seen
too; and {"event": ...}, the run's own messages and the finish's step rows (inner.TimedTrace).

    python -m builder.search.stage_log <folder>

prints the table, and names the stages of a pass that no line reached.
"""

from __future__ import annotations

import contextlib
import functools
import json
import math
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from builder import clock

SWITCH = "POE2_SEARCH_STAGE_LOG"
BETTER = 1e-6  # a score this much higher counts as better

# The stages of one pass, in their order (Search.blocks; the tests hold the two together). Those a switch adds aren't here
PASS_STAGES = ("gear", "ascendancy", "supports", "tree rebuild", "tree", "attributes", "jewels", "conditions", "press rates",
               "condition sources", "persistent", "granted metas", "meta gems", "meta spells", "totems", "weaver", "marks",
               "mirages", "roar", "eclipse", "side presses", "prune and regrow")

open_stages: list[dict] = []  # the stages this process is in, outermost first
_files: dict[str, Any] = {}
_lock = threading.Lock()


def folder() -> str:
    return os.environ.get(SWITCH, "").strip()


def on() -> bool:
    return bool(folder())


LONGEST = 600  # characters of one text in the log


def _write(row: dict) -> None:
    where = folder()
    if not where:
        return
    try:
        with _lock:
            out = _files.get(where)
            if out is None:
                Path(where).mkdir(parents=True, exist_ok=True)
                out = _files[where] = open(Path(where) / f"stages-{os.getpid()}.jsonl", "a", encoding="utf-8")
            out.write(json.dumps(row, default=str) + "\n")
            out.flush()
    except (OSError, ValueError):  # (a diagnostic never stops a search)
        pass


def close() -> None:
    """The open files closed (a test's folder can then be removed)."""
    with _lock:
        while _files:
            _files.popitem()[1].close()


def _number(value: Any) -> float | None:
    return round(float(value), 4) if isinstance(value, (int, float)) and math.isfinite(value) else None


def _dps(build: Any) -> float | None:
    try:
        return _number(build.objective.dps(build.stats))
    except Exception:  # (a build with nothing loaded yet)
        return None


@contextlib.contextmanager
def _stage(build: Any, name: str, deadline: float | None) -> Iterator[None]:
    inside = [entry["stage"] for entry in open_stages]
    left = _number(deadline - clock.now()) if isinstance(deadline, (int, float)) else None
    entry = {"stage": name, "build": build, "tries": 0, "scorings": 0, "kept": 0}
    if build is not None:
        entry.update(evals=build.evals, commits=build.commits, before=build.score, best=build.score)
    begin, worked = time.time(), clock.now()
    head = {"pid": os.getpid(), "run": os.getppid(), "line": getattr(build, "label", None), "stage": name, "inside": inside}
    _write({"began": round(begin, 3), **head})
    open_stages.append(entry)
    cut = None
    try:
        yield
    except BaseException as error:
        cut = type(error).__name__
        raise
    finally:
        while open_stages and open_stages.pop() is not entry:  # (what a stop left open goes with it)
            pass
        end, row = time.time(), {}
        if build is not None:
            entry["tries"], entry["scorings"] = build.evals - entry["evals"], build.commits - entry["commits"]
            row = {"gain": None if cut else _number(build.score - entry["before"]), "score": _number(build.score),
                   "dps": _dps(build)}
        if open_stages and open_stages[-1]["build"] is None:  # (a whole task: what its stages did, together)
            for key in ("tries", "scorings", "kept"):
                open_stages[-1][key] += entry[key]
        _write({**head, "begin": round(begin, 3), "end": round(end, 3), "seconds": round(end - begin, 3),
                "worked": round(clock.now() - worked, 3), "left": left, "tries": entry["tries"],
                "scorings": entry["scorings"], "kept": entry["kept"], "gain": None, **row, "cut": cut})


_OFF = contextlib.nullcontext()


def stage(build: Any, name: str, deadline: float | None = None) -> contextlib.AbstractContextManager:
    """`with stage(build, "jewels", deadline):` one stage of the search; does nothing with the switch off. `build` None: a
    whole task, whose tries are those of the stages in it."""
    return _stage(build, name, deadline) if on() else _OFF


def timed(name: str) -> Callable:
    """A method of the search (self.build) as a stage of its own."""
    def wrap(method: Callable) -> Callable:
        @functools.wraps(method)
        def run(self: Any, *args: Any, **kwargs: Any) -> Any:
            if not on():
                return method(self, *args, **kwargs)
            with stage(self.build, name):
                return method(self, *args, **kwargs)
        return run
    return wrap


def committed(build: Any) -> None:
    """The build was scored anew (Build._committed): counted where that is the best a stage has seen."""
    for entry in open_stages:
        if entry["build"] is build and build.score > entry["best"] + BETTER:
            entry["best"] = build.score
            entry["kept"] += 1


def moved(build: Any) -> str | None:
    """The build's settings (PoB's Configuration: conditions, enemy states, the models' own lines) that differ from the last call's:
    a finish step whose score falls with nothing taken out has moved one of them (POE2T39933's polish: 12.34 to 12.16)."""
    if not on():
        return None
    try:
        now = dict(build.call("getConfig")["input"])
    except Exception:  # (a diagnostic never stops a search)
        return None
    was, build.logged_settings = getattr(build, "logged_settings", None), now
    if was is None:
        return None
    parts = []
    for key in sorted(set(was) | set(now)):
        a, b = was.get(key), now.get(key)
        if a == b:
            continue
        if isinstance(a, str) and isinstance(b, str) and "\n" in a + b:  # (the models' lines, one text)
            old, new = a.splitlines(), b.splitlines()
            parts += [f"-{x[:70]}" for x in old if x not in new] + [f"+{x[:70]}" for x in new if x not in old]
        else:
            parts.append(f"{key} {str(a)[:30]} -> {str(b)[:30]}")
    return "; ".join(parts)


def event(kind: str, **data: Any) -> None:
    """A message of the run, or a step row of the finish; its plain values only."""
    if on():
        _write({"event": kind, "at": round(time.time(), 3), "pid": os.getpid(), "run": os.getppid(),
                "inside": [entry["stage"] for entry in open_stages],
                **{k: v[:LONGEST] if isinstance(v, str) else v for k, v in data.items()
                   if v is None or isinstance(v, (str, int, float, bool))}})


# The reader ------------------------------------------------------------------------------------------------------------

def read(where: Path) -> list[dict]:
    """Every line of the folder's files, a half-written last one left out."""
    rows = []
    for path in sorted(Path(where).glob("stages-*.jsonl")):
        for text in path.read_text(encoding="utf-8").splitlines():
            with contextlib.suppress(ValueError):
                rows.append(json.loads(text))
    return rows


def _finite(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and math.isfinite(value) else 0.0


def table(rows: list[dict]) -> dict:
    """What the lines say together: `start` and `end` of it all, `stages` (one row a stage and the place it ran in, by
    when it first began), `never` (a pass's stages with no line), `stopped` (begun, and no end), `events`."""
    ended = [r for r in rows if "seconds" in r]
    events = sorted((r for r in rows if "event" in r), key=lambda r: r["at"])
    began = [r for r in rows if "began" in r]
    times = [r["began"] for r in began] + [r["at"] for r in events] + [r["begin"] for r in ended]
    if not times:
        return {"start": None, "end": None, "stages": [], "never": list(PASS_STAGES), "stopped": [], "events": []}
    start = min(times)
    stages: dict[tuple, dict] = {}
    for r in sorted(ended, key=lambda r: r["begin"]):
        key = (*r["inside"], r["stage"])
        total = stages.setdefault(key, {"stage": r["stage"], "inside": r["inside"], "first": round(r["begin"] - start, 1),
                                        "times": 0, "seconds": 0.0, "worked": 0.0, "tries": 0, "scorings": 0, "kept": 0,
                                        "gain": 0.0, "cut": 0, "lines": set()})
        total["times"] += 1
        for field in ("seconds", "worked", "tries", "scorings", "kept", "gain"):
            total[field] += _finite(r.get(field))
        total["cut"] += r.get("cut") is not None
        total["lines"].add(r.get("line"))
    closed = {(r["pid"], r["stage"], r["begin"]) for r in ended}
    stopped = [r for r in began if (r["pid"], r["stage"], r["began"]) not in closed]
    seen = {r["stage"] for r in ended} | {r["stage"] for r in stopped}
    return {"start": start, "end": max([r["end"] for r in ended] + times),
            "stages": sorted(stages.values(), key=lambda t: t["first"]),
            "never": [name for name in PASS_STAGES if name not in seen], "stopped": stopped, "events": events}


def tree_order(stages: list[dict]) -> list[dict]:
    """The rows with each stage's own parts right under it."""
    def under(place: list) -> Iterator[dict]:
        for row in stages:
            if row["inside"] == place:
                yield row
                yield from under([*place, row["stage"]])
    ordered = list(under([]))
    return ordered + [row for row in stages if row not in ordered]  # (a place whose own end was never written)


def text(rows: list[dict]) -> str:
    found = table(rows)
    if found["start"] is None:
        return "No stage has been logged here."
    lines = [f"{found['end'] - found['start']:.0f} s from the first line to the last, "
             f"{len({r['pid'] for r in rows})} process(es).", "",
             f"{'stage':<44}{'first':>7}{'times':>7}{'seconds':>9}{'worked':>8}{'tries':>8}{'scored':>8}{'kept':>6}"
             f"{'gain':>9}{'cut':>5}"]
    named: dict[tuple, float] = {}  # (what a stage's own named parts took, so the rest of it can be said)
    for row in found["stages"]:
        named[tuple(row["inside"])] = named.get(tuple(row["inside"]), 0.0) + row["seconds"]
    rest: dict[tuple, float] = {}
    for row in tree_order(found["stages"]):
        name = "  " * len(row["inside"]) + row["stage"]
        lines.append(f"{name[:43]:<44}{row['first']:>7.0f}{row['times']:>7}{row['seconds']:>9.1f}{row['worked']:>8.1f}"
                     f"{row['tries']:>8.0f}{row['scorings']:>8.0f}{row['kept']:>6.0f}{row['gain']:>9.3f}{row['cut']:>5}")
        parts = named.get((*row["inside"], row["stage"]))
        if parts is not None and row["seconds"] - parts >= 1:
            rest[(*row["inside"], row["stage"])] = row["seconds"] - parts
    if rest:
        lines += ["", "In no named part: " + ", ".join(f"{' > '.join(k)} {v:.0f} s" for k, v in
                                                             sorted(rest.items(), key=lambda kv: -kv[1]))]
    lines += ["", "Stages of a pass that never began: " + (", ".join(found["never"]) or "none")]
    for row in found["stopped"]:
        lines.append(f"Begun at {row['began'] - found['start']:.0f} s and never ended: {' > '.join([*row['inside'], row['stage']])}"
                     f" ({row.get('line') or 'no line'})")
    if found["events"]:
        lines += ["", "The run's messages and the finish's steps:"]
        for row in found["events"]:
            rest = {k: v for k, v in row.items() if k not in ("event", "at", "pid", "run", "inside") and v is not None}
            lines.append(f"{row['at'] - found['start']:>7.0f}  {row['event']}: "
                         + ", ".join(f"{k} {v}" if k not in ("message", "step") else str(v) for k, v in rest.items()))
    return "\n".join(lines)


def main(arguments: list[str]) -> int:
    if len(arguments) != 1 or not Path(arguments[0]).is_dir():
        print("python -m builder.search.stage_log <the folder POE2_SEARCH_STAGE_LOG named>")
        return 2
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(text(read(Path(arguments[0]))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
