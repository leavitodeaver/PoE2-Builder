"""(SEARCHB47 row 1; the manager 22 Dec 17:17: "the search should get what the finish doesn't use, and the idle engines are
the cheapest win") The engines the finish leaves idle go on SEARCHING, then finish what they found, by the same hard end.

What went wrong: at 600 s on 3 engines the plan keeps 405 s for the finish (60 s of polish, 45 s for points, 300 s for the
required steps), so no improving round ever runs. The finish does use that time (POE2T37166: 509 s of its own clock on
run1fixed, with steps still cut), but on ONE engine, on a build one 60 s trial old, while the others did nothing or
finished other builds as bare.

Now the first engine finishes the run's best build at once, as before, so the result is at least that. Each other one
searches on from its setup's best state for SHARE of the time to the hard end, then finishes the better of what it found and
what it began with. The best FINISHED build is delivered (Run.finished_key). No more time, no more engines. Runs on the real
clock only: the gates' processor clock charges every task. POE2_SEARCH_FINISH_SEARCH=0: off."""
from __future__ import annotations

import os
from typing import Any

from builder import clock
from builder.search import trial_pick
from builder.search.objective import goal_value

SHARE = 0.4  # (of the time to the hard end; a time budget, LOW: each result's `final_lines` says what it brought)
LEAST = 40.0  # (seconds, LOW: loading a state alone took 12 processor seconds in POE2T37167; under this, builds are finished as they stand)


def on() -> bool:
    return os.environ.get("POE2_SEARCH_FINISH_SEARCH", "1") != "0"


def seconds_for(hard_end: float | None, cpu_clock: bool, quick: Any = False) -> float:
    """How long an idle engine searches on before it finishes (0: it doesn't)."""
    if not on() or cpu_clock or quick or hard_end is None:
        return 0.0
    seconds = SHARE * hard_end
    return seconds if seconds >= LEAST else 0.0


def targets(finalists: list[dict], required: set[str], count: int) -> list[dict]:
    """The `count` builds the idle engines go on from. `finalists`: the run's best first (another engine finishes that one as
    it stands), then other setups' best. A setup built round a required damage skill comes first, then the best, then the
    others; with engines left over, the same again, each marked to leave its start (Run.diverge: the search repeats itself
    from one state)."""
    def around(result: dict) -> bool:
        return str((result.get("skeleton") or {}).get("main_skill")).lower() in required

    best, *others = finalists
    order = [*(r for r in others if around(r)), best, *(r for r in others if not around(r))]
    taken = []
    for i in range(max(0, count)):
        result = order[i % len(order)]
        again = {"state": {**result["state"], "restarted": True}} if i >= len(order) else {}
        taken.append({**result, **again})
    return taken


def windows(args: dict, seconds: float, remaining: float, base: float, wrap: float) -> dict:
    """finalize_task's `args` for a finish that starts `seconds` later (Run.execute's own sums, on what is left then). What it
    holds back for the required steps (`tail`) keeps its share of the finish's time, as it shrinks with a shorter run."""
    left = remaining - seconds - args.get("regrow", 0.0) - args.get("complement", 0.0) - args.get("tree_pass", 0.0)
    fit = min(args["spend_fit"], max(0.0, left - base)) if args.get("spend_fit") is not None else None
    polish = max(5.0, min(base, left - (fit or 0.0)) - wrap)
    end = args.get("hard_end")
    held = args["tail"] * max(0.0, end - seconds) / end if end and args.get("tail") else args.get("tail")
    return {**args, "seconds": polish, **({"spend_fit": fit} if fit is not None else {}), **({"tail": held} if held is not None else {})}


def task(args: dict, searched: dict, seconds: float, search: dict) -> tuple[str, dict]:
    """The pool task: `args` (finalize_task's) after `seconds` more of searching. `search`: optimize_task's other arguments."""
    finish = {k: v for k, v in args.items() if k not in ("payload", "skeleton", "state")}
    return ("builder.search.finish_search:search_then_finish_task", {
        "payload": args["payload"], "skeleton": args["skeleton"], "state": args["state"], "finish": finish,
        "search": {"seconds": seconds, **search},
        "searched": {k: searched.get(k) for k in ("dps", "clear", "score", "deficits")}})


def ranked(result: dict, objective: str) -> tuple:
    """A build's rank as the run ranks its trials, on the request's goal (a line may have been searched on another)."""
    value = goal_value(objective, result.get("dps") or 0.0, result.get("clear") or 0.0)
    return trial_pick.trial_key({**result, "value": value})


class Searching:
    """The searching half's report. Stop (pool.HURRY) ends that half at its next evaluation: optimize_task answers
    Cancelled with the best it has, and the finish follows."""

    def __init__(self, report: Any) -> None:
        self._report, self.stopped = report, False

    def stop(self) -> None:
        self.stopped = True

    def __call__(self, payload: Any) -> None:
        self._report(payload)
        if self.stopped:
            from builder.pob.pool import Cancelled

            raise Cancelled


def search_then_finish_task(engine: Any, report: Any, payload: dict, skeleton: dict, state: dict, finish: dict, search: dict,
                            searched: dict) -> dict:
    from builder.pob.pool import Cancelled
    from builder.search import inner

    started = clock.now()
    half, found = Searching(report), None
    report.hurry = half.stop
    try:
        found = inner.optimize_task(engine, half, payload, skeleton, state=state, **search)
    except Cancelled:  # (before its first step: the build it began with is finished)
        pass
    finally:
        report.hurry = None
    goal = str((payload.get("request") or {}).get("objective") or "boss")
    better = found is not None and found.get("state") is not None and ranked(found, goal) < ranked(searched, goal)
    took = clock.now() - started
    if finish.get("hard_end") is not None:
        finish = {**finish, "hard_end": max(0.0, finish["hard_end"] - took)}
    if half.stopped:  # (Stop: this finish's end is now, as inner.finalize_task's own `hurry` sets it for one under way)
        finish = {k: v for k, v in finish.items() if k not in ("regrow", "tree_pass", "complement", "spend", "spend_fit", "fill")}
        finish.update({"seconds": 5.0, "hard_end": 0.0})
    final = inner.finalize_task(engine, report, payload, skeleton, found["state"] if better else state, **finish)
    found = found or {}
    final["evals"] = final.get("evals", 0) + (found.get("evals") or 0)
    final["searched_on"] = {"seconds": round(took, 1), "from_dps": searched.get("dps"), "dps": found.get("dps"),
                            "score": found.get("score"), "short": len(found.get("deficits") or []), "kept": better}
    return final
