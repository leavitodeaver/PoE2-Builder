"""(SEARCHB32, for UI13; the manager 12 Dec 12:24) A saved result's build code scored with TODAY's search, so a reopened
result can show 'today: N DPS' beside the DPS it was saved with.

It is the score finalize's reload check gives a delivered build (inner.fresh_score): the code loaded into a new Search on
a PoB engine, the ledger's passive corrections put on (SEARCH63, since 9181e5b56: GGG1's note is already met there), the
request's boss config, then the steps finalize runs on a finished build (settles, conditions, play, resolve, press rates,
Life / uptime weighting), and last the press choices the result was delivered with (FINALIZE5's FRESH_PRESS), so a re-score
reads the delivered play, not a new one. A result saved since this change also carries its 1.0 virtual ascendancy
(result["virtual"], master_at_arms.virtual_state), which the PoB code can't hold; an older result (no "virtual" key) is
scored on its code's host class alone, and the answer says so (virtual_unsaved: for a build with a 1.0 virtual ascendancy,
Master at Arms or the Knight, for example, today's number then misses it).

Use: rescore_saved(result, pool) with the web server's EnginePool (one worker is enough); the task itself is
inner.rescore_task. Nothing in `result` is changed."""
from __future__ import annotations

from typing import Any

# (the same tolerance the reload check uses for "the same number": inner.SETTLE_NOTE_SHARE, 0.5%)
SAME_SHARE = 0.005


def rescore_payload(result: dict, prices_table: Any = None) -> dict:
    """The pool task's kwargs for `result` (a saved optimizer result: its request, skeleton, code, press_choices and,
    when saved, virtual)."""
    from builder.request.schema import BuildRequest
    from builder.search import play_state
    from builder.search.context import make_payload

    request = BuildRequest.model_validate(result["request"])
    press = result.get("press_choices")
    return {"payload": make_payload(request, prices_table), "skeleton": result["skeleton"],
            "code": play_state.code_of(result),  # (SEARCHB44: with its play; an older result's press rates and distance)
            # (a result saved before FINALIZE5 has no press_choices key: None lets the fresh search choose its own)
            "press": dict(press) if isinstance(press, dict) else None,
            "virtual": result.get("virtual") or None}


def compare(result: dict, today: dict) -> dict:
    """The page's answer: the saved DPS, today's, and whether they differ by more than SAME_SHARE."""
    saved = float(((result.get("dps") or {}).get("full")) or 0.0)
    now = float(today.get("dps") or 0.0)
    differs = abs(now / saved - 1.0) > SAME_SHARE if saved > 0 else now > 0
    return {"saved_dps": saved, "today_dps": now, "differs": differs,
            "change": (now / saved - 1.0) if saved > 0 else None,
            "press_dropped": list(today.get("press_dropped") or []),
            "virtual_unsaved": "virtual" not in result,
            "made_with_now": today.get("made_with")}


def rescore_saved(result: dict, pool: Any, prices_table: Any = None) -> dict:
    """Score `result`'s code with today's search on `pool` (builder.pob.pool.EnginePool) and compare it with the DPS it
    was saved with. Raises the task's error (a WorkerError) when the task failed."""
    from builder.pob.pool import WorkerError

    out = pool.run_tasks([("builder.search.inner:rescore_task", rescore_payload(result, prices_table))])[0]
    if isinstance(out, (WorkerError, Exception)):
        raise out
    if out is None:
        raise RuntimeError("the re-score task was cancelled")
    return compare(result, out)
