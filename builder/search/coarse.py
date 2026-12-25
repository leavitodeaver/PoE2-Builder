"""(SEARCHB18) The coarse-to-fine search's floor handling: POE2_SEARCH_COARSE_FLOORS=1 (OFF by default; meant with
POE2_SEARCH_GRADED_FLOORS=1, whose curve prices the floors it leaves open).

THE USER, 3 Dec ~15:50: "maybe we should do some kind of "coarse" pass first, where the optimizer tries to get close to all
stat requirements (while still abiding by prerequisite skills/gear/passives/etc.), doing quick searches and hitting as many
combinations as possible, recording which ones gave the biggest wins while being within tweaking range of the floors that
can be tweaked later.  once it's settled on the bones of the build, then it can go thru in detail and figure out how to hit
all the floors while pushing DPS even further." ("yeah, do it", after the manager's answer.) And THE USER's 30 Nov floor
ruling: "the first answer is always going to be 'look harder for a way to hit every single build requirement'".

How run.py uses this module (its probe / halving ranking and focus stage, on loan from SEARCH):
- WITHIN TWEAKING RANGE IS MEASURED ON THE BUILD, never a flat tolerance: a CLOSING STEP (close_task) loads a line's build,
  holds every request floor (the met ones and the short ones) at today's full price (objective.held_floors), and runs the
  search's own floor-moving steps (gear, prune and regrow, tree, the gear polish) cheapest-kind first until the floors are
  met or its time is up. Each step's DPS cost and the floors it closed are a row. The closing is KEPT only if its DPS cost is
  no more than what THE USER's graded curve says the closed gaps are worth, each closed gap credited at least the curve's
  "couple of points" anchor (objective.GRADE_SMALL: closing ~2 points of a floor is worth up to 5% DPS: accept), plus the
  curve's change on the floors it narrowed or opened; else the build goes back as it was. So a gap's price in the ranking
  is its MEASURED closing cost on that build (the closed build's DPS) when it can be closed for that, and the strict graded
  price when it can't (out of reach).
- COARSE STAGE (probes + halving; only with more than one skeleton: one skeleton has nothing to rank): each skeleton's
  best probe result gets a closing step (CLOSE_SHARE of a probe), and the kept closed build stands for that skeleton in the
  ranking. Each skeleton's best result and gaps are recorded ("coarse" events, and the result's notes).
- LATE BLOOMERS (guard): a halving keeps the top half AND the best skeleton of each kind (ascendancy, main skill, weapon)
  that would be cut, so a kind whose value shows only later isn't dropped on a short probe.
- FINE STAGE: every focus task and finalize HOLD the request floors its line meets (state["coarse_held"]): the DPS push
  never trades a met floor back. Before finalize, a closing step on each final line (the runner-up lines and skeletons
  included); the delivered build is the best by the graded rank among the closed / kept lines and any earlier result that
  met every request floor.
"""
from __future__ import annotations

import json
import math
import os
from typing import Any

from builder import clock
from builder.search import both_halves
from builder.search import objective as objective_module
from builder.search.objective import GRADE_SMALL, HELD_SWITCH, RESIST_FIELDS, gentle_cost, grade_cost, number, rank_key

SWITCH = "POE2_SEARCH_COARSE_FLOORS"
# LOW, a search-effort setting: a coarse-stage closing step's time, as a share of the probe's seconds
CLOSE_SHARE = 0.5
# LOW, a search-effort setting: the closing step before finalize gets this many probe-lengths (a gate's probe is 60 s)
CLOSE_FINAL_PROBES = 1.0
# LOW, a search-effort setting: the closing step's gear part gets at most this share of its time
GEAR_SHARE = 0.6


def on() -> bool:
    """POE2_SEARCH_COARSE_FLOORS=1 (read at call time: a gate arm sets it per run)."""
    return os.environ.get(SWITCH, "0").strip() == "1"


# Labels -------------------------------------------------------------------------------------------------------------

def request_labels(penalties: list) -> list[str]:
    """The labels of the floors typed into the request (not the soft default floor), and their 'Maximum' twins for
    resistances (Objective._deficits)."""
    labels: list[str] = []
    for penalty in penalties:
        if getattr(penalty, "soft", False):
            continue
        labels.append(penalty.label)
        if penalty.stat in RESIST_FIELDS:
            labels.append(f"Maximum {penalty.label}")
    return labels


def short_request(deficits: list[dict], labels: list[str]) -> dict[str, float]:
    """{label: gap} of the request floors a result is short of."""
    wanted = set(labels)
    return {d["label"]: d["amount"] for d in deficits if d.get("hard") is False and d["label"] in wanted
            and d["amount"] > 0}


def met_labels(deficits: list[dict], labels: list[str]) -> list[str]:
    """The request floors a result meets: held from here on in its line."""
    short = set(short_request(deficits, labels))
    return [label for label in labels if label not in short]


def annotate(results: list[Any], labels: list[str]) -> None:
    """Each result's state carries the request floors its build meets (coarse_held): the fine stage's tasks hold them.
    A state that already holds a floor keeps holding it only while the build still meets it."""
    for result in results:
        if isinstance(result, dict) and isinstance(result.get("state"), dict):
            result["state"]["coarse_held"] = met_labels(result.get("deficits") or [], labels)


# Workers: every task in a coarse run goes through `wrapped`, which sets the held floors for that task ---------------------

def set_held(labels: list[str] | None) -> None:
    os.environ[HELD_SWITCH] = json.dumps(sorted(set(labels or [])))


def wrap(task: tuple[str, dict], held: list[str] | None = None) -> tuple[str, dict]:
    """A pool task run through `wrapped` (held: the floors held; None: the state's own coarse_held)."""
    name, kwargs = task
    return ("builder.search.coarse:wrapped", {"target": name, "held": held, **kwargs})


def wrapped(engine: Any, report: Any, target: str, held: list[str] | None = None, **kwargs: Any) -> Any:
    """Run `target` with the held floors set in this worker (a worker runs one task at a time, so the setting is the
    task's own); the returned state keeps what it held."""
    import importlib

    if held is None:
        state = kwargs.get("state")
        held = list(state.get("coarse_held") or []) if isinstance(state, dict) else []
    set_held(held)
    try:
        module_name, function_name = target.split(":")
        result = getattr(importlib.import_module(module_name), function_name)(engine, report, **kwargs)
    finally:
        set_held([])
    if isinstance(result, dict) and isinstance(result.get("state"), dict):
        result["state"].setdefault("coarse_held", list(held))
    return result


# The closing step ---------------------------------------------------------------------------------------------------

def accept(before: dict[str, tuple[float, Any]], after: dict[str, tuple[float, Any]], value_before: float,
           value_after: float, targets: list[str]) -> tuple[bool, float, float]:
    """(kept, cost, credit): a closing is kept when its DPS cost (log-value) is at most the credit THE USER's graded curve
    gives it: each target floor it closed at least max(its curve price, the "couple of points" anchor GRADE_SMALL: 5% DPS),
    every other floor the curve's change (narrowed: +, opened or widened: -), soft floors their gentle price's change. A
    closing that breaks a game limit more than before is never kept. deficits: {label: (amount, hard)}."""
    hard_before = sum(a for a, h in before.values() if h is True)
    hard_after = sum(a for a, h in after.values() if h is True)
    cost = math.log1p(max(value_before, 0.0)) - math.log1p(max(value_after, 0.0))
    if hard_after > hard_before + 1e-9:
        return False, cost, 0.0
    credit = 0.0
    for label in set(before) | set(after):
        a0, h0 = before.get(label, (0.0, None))
        a1, h1 = after.get(label, (0.0, h0))
        hard = h0 if label in before else h1
        if hard is True:
            continue
        price = gentle_cost if hard is None else grade_cost
        if label in targets and a0 > 0 and a1 <= 0:
            credit += max(price(a0), GRADE_SMALL[1])
        else:
            credit += price(a0) - price(a1)
    return cost <= credit + 1e-9, cost, credit


def _deficit_map(objective: Any, stats: dict) -> dict[str, tuple[float, Any]]:
    return {label: (amount, hard) for label, amount, hard in objective.deficits(stats)}


def close(search: Any, deadline: float, labels: list[str]) -> dict:
    """Close the build's short request floors with the search's own steps, held at full price; keep the closing only if
    `accept` says so. Returns {"targets", "rows", "kept", "cost", "credit", "dps_before", "dps_after", "closed",
    "still_short", "seconds"}."""
    from builder.pob.pool import Cancelled
    from builder.search.state import OutOfTime

    started = clock.now()
    build = search.build
    objective = build.objective
    search.weigh_uptimes()
    before = _deficit_map(objective, build.stats)
    targets = [label for label in labels if label in before and before[label][1] is False and before[label][0] > 0]
    value_before, dps_before = objective.value(build.stats), objective.dps(build.stats)
    info = {"targets": {t: round(before[t][0], 6) for t in targets}, "rows": [], "kept": False, "cost": 0.0,
            "credit": 0.0, "dps_before": dps_before, "dps_after": dps_before, "closed": [], "still_short": list(targets)}
    if not targets:
        info["seconds"] = round(clock.now() - started, 2)
        return info
    met = [label for label in labels if label not in before]
    start = build.snapshot()
    set_held(met + targets)
    build.refresh()
    # gear first, a full round's work on every slot (rares built, sockets filled: the remembered top few per slot may hold
    # no option carrying the floor's stat), at most GEAR_SHARE of the time so the tree still gets a turn
    gear_end = clock.now() + GEAR_SHARE * max(0.0, deadline - clock.now())
    steps = [("gear", search.gear.gear_round, (gear_end, True, list(search.gear.slots))),
             ("prune and regrow", search.tree.swap_round, (deadline,)),
             ("tree", search.tree.grow, (deadline,))]
    polish = getattr(search.gear, "polish", None)
    if polish is not None:
        steps.append(("gear polish", lambda d: polish(d, reweigh=search.weigh_uptimes), (deadline,)))
    for name, fn, args in steps:
        if clock.now() >= deadline:
            break
        was = _deficit_map(objective, build.stats)
        dps_was = objective.dps(build.stats)
        try:
            search.step("closing: " + name, fn, *args)
            search.weigh_uptimes()
        except (OutOfTime, Cancelled):
            break
        now = _deficit_map(objective, build.stats)
        closed = [t for t in targets if t in was and t not in now]
        info["rows"].append({"step": name, "dps_before": round(dps_was, 2), "dps_after": round(objective.dps(build.stats), 2),
                             "closed": closed, "short": [t for t in targets if t in now]})
        if not any(t in now for t in targets):
            break
    after = _deficit_map(objective, build.stats)
    value_after = objective.value(build.stats)
    kept, cost, credit = accept(before, after, value_before, value_after, targets)
    info.update(kept=kept, cost=round(cost, 6), credit=round(credit, 6), dps_after=objective.dps(build.stats),
                closed=[t for t in targets if t not in after], still_short=[t for t in targets if t in after])
    if not kept:
        build.restore(start)
    held = [label for label in labels if label not in _deficit_map(objective, build.stats)]
    set_held(held)
    build.refresh()
    info["seconds"] = round(clock.now() - started, 2)
    return info


def close_task(engine: Any, report: Any, payload: dict, skeleton: dict, state: dict, seconds: float,
               goal: str | None = None, full: bool = False) -> dict:
    """A line's build loaded, its short request floors closed (`close`), returned as a search result (inner.Search
    .summary + state) with its "closing" record. Run through `wrapped` (its held floors are set inside)."""
    from builder.search import inner

    inner.use_cpu_clock(payload, engine)
    deadline = clock.now() + seconds
    search = inner.Search(engine, report, payload, skeleton, 1, goal=goal, full=full)
    halves = both_halves.begin(search, None)  # (MISSING6, U104: a balanced result's clear is its map side's)
    search.load(state)
    if halves is not None:
        halves.resume(state.get("halves"))
    if full:
        search.include_in_full_dps()
    labels = request_labels(search.build.objective.penalties)
    info = close(search, deadline, labels)
    if halves is not None:
        halves.finish()
    summary = search.summary()
    summary["closing"] = info
    summary["wall"] = info["seconds"]
    out = search.state()
    out["coarse_held"] = [label for label in labels if label not in
                          {d["label"] for d in summary["deficits"] if d["hard"] is False}]
    if halves is not None:
        out["halves"] = halves.carried()
        halves.close()
    return {**summary, "state": out}


# The run's side (run.py) --------------------------------------------------------------------------------------------

def kind(skeleton: dict) -> tuple:
    """A build's kind for the late-bloomer guard: its ascendancy, main skill and weapon."""
    return skeleton.get("ascendancy"), skeleton.get("main_skill"), skeleton.get("weapon")


def guard(ranked: list[dict], keep: int) -> list[dict]:
    """The top `keep` of `ranked` (best first) plus the best of each kind not among them, while the survivors stay fewer
    than `ranked` (a halving still shrinks)."""
    kept = list(ranked[:keep])
    kinds = {kind(r["skeleton"]) for r in kept}
    for result in ranked[keep:]:
        if len(kept) >= len(ranked) - 1:
            break
        k = kind(result["skeleton"])
        if k not in kinds:
            kept.append(result)
            kinds.add(k)
    return kept


def closing_note(info: dict) -> str | None:
    """A result note for one closing step (the delivered build's)."""
    if not info or not info.get("targets"):
        return None
    pct = lambda a, b: (b / a - 1.0) * 100.0 if a > 0 else 0.0  # noqa: E731
    steps = "; ".join(f"{r['step']}: {', '.join(r['closed']) or 'nothing closed'} "
                      f"({r['dps_before']:,.0f} -> {r['dps_after']:,.0f} DPS, {pct(r['dps_before'], r['dps_after']):+.1f}%)"
                      for r in info.get("rows") or [])
    head = (f"Floor closing (look harder first): short of {', '.join(info['targets'])}; "
            + (f"closed {', '.join(info['closed'])}" if info.get("closed") else "closed none"))
    verdict = ("kept" if info.get("kept") else "NOT kept (it cost more DPS than the floors' graded price: the build "
               "is delivered as it was)")
    return (f"{head} for {pct(info['dps_before'], info['dps_after']):+.1f}% DPS "
            f"({info['dps_before']:,.0f} -> {info['dps_after']:,.0f}), {verdict}"
            + (f". Steps: {steps}" if steps else "") + ".")


def final_pick(candidates: list[dict], labels: list[str]) -> dict | None:
    """The delivered line: the best by the graded rank among the closing step's outputs and every result that met all
    request floors."""
    pool = [c for c in candidates if isinstance(c, dict)]
    return min(pool, key=rank_key) if pool else None


__all__ = ["SWITCH", "on", "request_labels", "short_request", "met_labels", "annotate", "wrap", "wrapped", "accept",
           "close", "close_task", "guard", "closing_note", "final_pick", "number", "objective_module"]


def run_labels(run: Any) -> list[str]:
    return request_labels(list(getattr(run.ctx.compiled, "penalties", []) or []))


def note_results(run: Any, raw: list[Any]) -> None:
    """(run.py, after each wave) annotate the states with the floors they meet, and keep the best result that met every
    request floor (a candidate for the delivered build)."""
    labels = run_labels(run)
    annotate(raw, labels)
    for result in raw:
        if isinstance(result, dict) and result.get("state") is not None and "search_value" in result \
                and not short_request(result.get("deficits") or [], labels):
            best = getattr(run, "coarse_met", None)
            if best is None or rank_key(result) < rank_key(best):
                run.coarse_met = result


def _close_tasks(run: Any, entries: list[tuple[dict, bool]], seconds: float) -> list[tuple[str, dict]]:
    return [wrap(("builder.search.coarse:close_task", {
        "payload": run.payload, "skeleton": result["skeleton"], "state": result["state"], "seconds": seconds,
        "goal": result.get("goal") if result.get("goal") != run.request.objective else None, "full": full}))
        for result, full in entries]


def _closing_events(run: Any, raw: list[Any], stage: str) -> None:
    for out in raw:
        if isinstance(out, dict) and out.get("closing"):
            info = out["closing"]
            run.emit("closing", stage=stage, skeleton=out.get("label"), targets=info.get("targets"),
                     closed=info.get("closed"), still_short=info.get("still_short"), kept=info.get("kept"),
                     cost=info.get("cost"), credit=info.get("credit"), dps_before=info.get("dps_before"),
                     dps_after=info.get("dps_after"), rows=info.get("rows"), seconds=info.get("seconds"))


def coarse_close(run: Any, pool: Any, best_of: dict[str, dict], states: dict, probe: float) -> None:
    """(the coarse stage, more than one skeleton) Each skeleton's best probe result with request floors short gets a
    closing step; a kept closing stands for its skeleton in the ranking (its gaps priced at their measured cost)."""
    labels = run_labels(run)
    for label, result in best_of.items():  # (the record THE USER asked for: each skeleton's best and its gaps)
        run.emit("coarse", skeleton=label, dps=result["dps"], value=result.get("value"),
                 gaps={k: round(v, 6) for k, v in short_request(result["deficits"], labels).items()})
    entries = [(r, False) for r in best_of.values() if short_request(r["deficits"], labels) and r.get("state")]
    if not entries or run.should_cancel():
        return
    raw = run._tasks(pool, _close_tasks(run, entries, CLOSE_SHARE * probe))
    _closing_events(run, raw, "coarse")
    for out in run._record(raw):
        if (out.get("closing") or {}).get("kept"):
            best_of[out["label"]] = out
            run.keep_states(states, [out])
    note_results(run, raw)


def final_seconds(probe: float) -> float:
    """The time the closing step before finalize keeps back from the focus stage."""
    return CLOSE_FINAL_PROBES * probe


def final_close(run: Any, pool: Any, tasks: list[tuple[str, dict]], raw: list[Any], seconds: float) -> None:
    """(before finalize) Every final line gets a closing step; the delivered line is the best by the graded rank among
    their outputs (closed and kept, or as they were) and the best result that met every request floor (run.coarse_met).
    Sets run.best and records the delivered line's closing for its notes."""
    entries = [(result, bool(args.get("full"))) for (_, args), result in zip(tasks, raw)
               if isinstance(result, dict) and result.get("state") is not None]
    if not entries or seconds <= 5 or run.should_cancel():
        return
    run.emit("status", message=f"Closing the floors of {len(entries)} line(s) for {seconds:.0f}s (look harder first)")
    out_raw = run._tasks(pool, _close_tasks(run, entries, seconds))
    _closing_events(run, out_raw, "final")
    outs = run._record(out_raw)
    note_results(run, out_raw)
    candidates = list(outs) + ([run.coarse_met] if getattr(run, "coarse_met", None) is not None else [])
    pick = final_pick(candidates, run_labels(run))
    if pick is not None:
        run.best = pick
        run.emit("best", skeleton=pick["label"], dps=pick["dps"], clear=pick.get("clear"), value=pick.get("value"),
                 score=pick["score"], deficits=[d["label"] for d in pick["deficits"]], closing=True)
        if note := closing_note(pick.get("closing") or {}):
            run.notes.append(note)
