"""(U330, part B) The quick turn: every part of a build filled once, as a stage of its own that the plan pays for
(POE2_SEARCH_QUICK_TURN=1, OFF). Coarse, then fine: something that helps in every place, by the skill's tags and with
cheap rares, so that the fine turns have more time to go over each choice.

It is the quick first pass that exists (coarse_fill), changed in three ways:

- It has its own time, before the improving rounds. The pass as it was ran only if the plan left those rounds more than
  5 s, which it doesn't at 10 minutes.
- Its order and its forms are those with which the finish filled a build in POE2T39913: the passive points first (score
  -80.8 to -58.3 in 5 s), then the gear, which then finds its attributes (to +8.8 in 45 s), then the supports. The pass as
  it was began with the supports and left the points to later: on the same skill it got from -70.1 to -47.8 in 57 s.
- Nothing stays empty for a reason: side groups that deal damage get their picks too, and a tree without a jewel socket
  takes the nearest one, with a quick rare in it. The fine turns may replace every pick.

Each step has an end by the clock, by its weight; one that is stopped keeps what it found (inner.kept_stop). The setups
the probes ranked best get their quick turn, one for each engine and two at least, and the choice falls between whole
builds.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from typing import Any

from builder import clock

SWITCH = "POE2_SEARCH_QUICK_TURN"
STEPS = ("passives", "gear", "supports", "ascendancy", "jewels", "flasks", "spirit", "gem levels")
# The steps' parts of the time (LOW: from their seconds in POE2T39913's two finishes, on two engines of a shared PC). What a
# step leaves goes to those behind it
WEIGHTS = {"passives": 3.0, "gear": 9.0, "supports": 5.0, "ascendancy": 2.0, "jewels": 3.0, "flasks": 1.5, "spirit": 2.0,
           "gem levels": 0.5}
AGAIN = ("passives", "gear", "supports", "jewels")  # what is still open after the last step, in what is left of the time
WORK = 0.75  # of a step's time, until it begins nothing new
LEAST = 1.0  # seconds under which no step begins
LINES = 2  # setups that get a quick turn, at least
SHARE = 0.35  # of what is left before the finish, where no plan gives the turn its seconds (POE2_SEARCH_PLAN_TURNS off)
SHARE_LEAST = 0.15  # and never less than this of the time asked: the finish gives way
PLANNED_LEAST = 0.1  # the same under the plan, when the choosing ran far over
MOST = 200.0
JEWEL = 0.7  # of a new socket's time for its jewel, the rest for the points it leaves


def on() -> bool:
    return os.environ.get(SWITCH, "0") == "1"


# In a worker: one build's quick turn --------------------------------------------------------------------------------

def _open(search: Any, name: str) -> bool:
    """Whether the build has something for this step to fill."""
    from builder.search import coarse_fill, inner

    build = search.build
    if name == "passives":
        return search.tree.points_left() > 0
    if name == "gear":
        return bool(coarse_fill.open_gear(search))
    if name == "supports":
        return bool(coarse_fill.open_sockets(search))
    if name == "jewels":  # (a tree without a socket takes one)
        sockets = search.jewels.sync()
        return not sockets or any(build.equipped.get(search.jewels.slot(s)) is None for s in sockets)
    if name == "ascendancy":
        return build.call("summary").get("ascendancyAllocated", 0) < search.tree.ascendancy_points()
    if name == "flasks":
        return any(inner.is_flask_slot(s) and build.equipped.get(s) is None and s not in build.locked_slots
                   for s in search.gear.slots)
    if name == "spirit":
        unreserved, floor = inner._spare_spirit(search)
        return unreserved > floor
    return True


def _deals(build: Any) -> float:
    """What the build deals, on the request's goal."""
    return float(build.objective.value(build.stats) or 0.0)


def _passives(search: Any, until: float, rows: list) -> Any:
    from builder.search import inner

    return search.tree.quick_fill(until, inner.QUICK_FILL_RANK)


def _gear(search: Any, until: float, rows: list) -> Any:
    from builder.search import coarse_fill

    got = coarse_fill.quick_gear(search, until, coarse_fill.open_gear(search))
    if got:
        search.settle()
    tried = getattr(search, "coarse_tried", None)
    if tried is None:
        tried = search.coarse_tried = set()
    tried.update(key for key, _ in coarse_fill.part_keys(search, coarse_fill.census(search))["gear"])  # (not again below)
    return got


def _supports(search: Any, until: float, rows: list) -> Any:
    from builder.search import coarse_fill

    return coarse_fill._quick_pass(search, until, "quick turn", clock.now(), rows).get("filled")


def _ascendancy(search: Any, until: float, rows: list) -> Any:
    """The best full allocation by one batch of what-ifs, without the round's real trials (POE2T39916: with them 5 and 8 s
    weren't enough for any; in the finish the same points brought +0.7 and +1.5)."""
    tree = search.tree
    tree.quick_round = True
    try:
        return tree._ascendancy_round(None)
    finally:
        tree.quick_round = False


def _jewels(search: Any, until: float, rows: list) -> Any:
    return quick_jewels(search.jewels, until)


def _flasks(search: Any, until: float, rows: list) -> Any:
    return search.gear.flask_fill(None, clock.now() - 1.0)  # (a stop already past: its light form, a short list for each slot)


def _spirit(search: Any, until: float, rows: list) -> Any:
    from builder.search import inner

    return inner.spend_spirit_round(search, max(0.0, until - clock.now()), rows)


def _gem_levels(search: Any, until: float, rows: list) -> Any:
    from builder.search import inner

    return inner.relevel_all(search, "quick turn")


FILL: dict[str, Callable[[Any, float, list], Any]] = {
    "passives": _passives, "gear": _gear, "supports": _supports, "ascendancy": _ascendancy, "jewels": _jewels,
    "flasks": _flasks, "spirit": _spirit, "gem levels": _gem_levels}


def run(search: Any, end: float, where: str = "quick turn") -> dict:
    """Every step once until `end`; the build is weighed after the last. coarse_fill.coarse_pass's row: seconds, before,
    after, filled, whole, cut (steps with something open that had no turn, or were stopped), steps (seconds each)."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled
    from builder.search import coarse_fill, fine_turns, inner

    build, started = search.build, clock.now()
    before = coarse_fill.census(search)
    rows: list = []
    order = list(STEPS)
    weigh = search.weigh_uptimes  # (once, after the last step: the Spirit step weighed twice and had no time left to try)
    steps: dict[str, float] = {}
    filled: dict[str, Any] = {}
    cut: list[str] = []
    busy, search._coarse_busy = getattr(search, "_coarse_busy", False), True  # (no refill inside)
    search.weigh_uptimes = lambda: None
    try:
        for i, name in enumerate(order + list(AGAIN)):
            now, again = clock.now(), i >= len(order)
            if end - now <= LEAST:
                cut += [s for s in order[i:] if _open(search, s)]
                break
            if not _open(search, name):
                continue
            later = AGAIN[i - len(order):] if again else order[i:]
            stop = now + (end - now) * WEIGHTS[name] / sum(WEIGHTS[s] for s in later)
            until = now + WORK * (stop - now)
            got: list = []

            def fill(name: str = name, until: float = until, got: list = got) -> bool:
                got.append(FILL[name](search, until, rows))
                return bool(got[0])

            snap, score, deals = build.snapshot(), build.score, _deals(build)
            try:
                _, stopped = inner.kept_stop(search, stop, f"quick {name}", fill)
            except (PobError, Cancelled) as error:  # (as coarse_fill: the build as it was, the next step goes on)
                build.restore(snap)
                if isinstance(error, Cancelled):
                    raise
                rows.append([f"quick {name} failed: {str(error)[:120]}; the build as it was", round(build.score, 4)])
                stopped = True
            # (a fill never costs. Supports that deal more stay though a requirement reads lower: their cost, which the gear and
            # the fine turns mend. POE2T39916: ten good picks came out again for that, and the sockets stayed empty)
            if build.score < score - coarse_fill.QUICK_SLACK and not (name == "supports" and _deals(build) > deals):
                build.restore(snap)
                got = []
            elif stopped and not got and build.score > score:
                got = ["in part"]
            if stopped and name not in cut:
                cut.append(name)
            if got and got[0]:
                filled[name] = got[0]
                if callable(getattr(search, "checkpoint", None)):
                    search.checkpoint()
            took = clock.now() - now
            steps[name] = round(steps.get(name, 0.0) + took, 2)
            rows.append([f"quick {name}{' again' if again else ''} ({took:.0f} s{', stopped' if stopped else ''})",
                         round(build.score, 4)])
        cut = [name for name in cut if _open(search, name)]
        weigh()
    finally:
        search._coarse_busy, search.weigh_uptimes = busy, weigh
    fine_turns.quick_steps(search, {name: True for name in filled})  # (U330 C)
    after = coarse_fill.census(search)
    row = {"where": where, "quick": True, "seconds": round(clock.now() - started, 2), "before": coarse_fill._counts(before),
           "after": coarse_fill._counts(after), "filled": {k: v if isinstance(v, (int, float, str)) else True for k, v in filled.items()},
           "whole": coarse_fill.whole(after), "cut": cut, "steps": steps,
           "rows": [r for r in rows if isinstance(r, list)][:20]}
    search.coarse_rows = [*(getattr(search, "coarse_rows", None) or []), row]
    return row


# Jewels: a cheap rare in every open socket ---------------------------------------------------------------------------

def quick_jewel(jewels: Any, socket: int, until: float) -> bool:
    """One plain rare built by `until`, in where the build reads no worse with it (a part-filled jewel beats an empty
    socket). No unique, no radius base: those are the fine turns'."""
    from builder.search.jewels import plain_bases
    from builder.search.state import EPSILON

    build, gear, slot = jewels.build, jewels.gear, jewels.slot(socket)
    rare = jewels.build_rare(slot, until, bases=plain_bases())
    if rare is None or (rare.price or 0.0) > gear.left_for(slot) + 1e-9:
        return False
    score = build.item_deltas([{"slot": slot, "raw": rare.raw}])[0][0]
    if gear.adjusted(score, rare) <= gear.adjusted(build.score, build.equipped.get(slot)) + EPSILON:
        return False
    snap, before = build.snapshot(), build.score
    build.equip(slot, rare)
    gear.settle()
    if build.worse(before):
        build.restore(snap)
        return False
    jewels.plain_rare = rare
    return True


def take_socket(jewels: Any, until: float) -> bool:
    """The nearest jewel socket, room made for it out of the weakest branches, a quick rare in it, the points left spent
    again. Kept only if it pays."""
    from builder.search import inner
    from builder.search.jewels import SOCKET_REACH
    from builder.search.state import EPSILON

    build, tree = jewels.build, jewels.tree
    nodes = [n for n in build.call("frontier", maxDistance=SOCKET_REACH, sockets="only")["nodes"]
             if not tree.forbidden.intersection(n["path"])]
    if not nodes:
        return False
    target = min(nodes, key=lambda n: (n["distance"], n["id"]))
    snap, before = build.snapshot(), build.score
    for _, branch in tree.weakest_branches():
        if tree.points_left() >= target["distance"]:
            break
        if not branch & set(target["path"]):
            tree.remove_branch(branch)
    if tree.points_left() >= target["distance"]:
        build.allocate(add=[target["id"]], attribute=tree.attribute)
        tree.round += 1
        now = clock.now()
        if quick_jewel(jewels, target["id"], now + JEWEL * max(0.0, until - now)):
            if tree.points_left() > 0:
                tree.quick_fill(until, inner.QUICK_FILL_RANK)
            if build.score > before + EPSILON and not build.worse(before):
                return True
    build.restore(snap)
    tree.round += 1
    return False


def quick_jewels(jewels: Any, until: float) -> bool:
    build = jewels.build
    sockets, improved = jewels.sync(), False
    empty = [s for s in sockets if build.equipped.get(jewels.slot(s)) is None]
    items = [(slot, bases) for slot, bases in jewels.item_sockets() if build.equipped.get(slot) is None]
    parts: list[Callable[[float], bool]] = [lambda end, s=s: quick_jewel(jewels, s, end) for s in empty]
    parts += [lambda end, s=slot, b=bases: jewels.fill_item_socket(s, b, end) for slot, bases in items]
    if not sockets:
        parts.append(lambda end: take_socket(jewels, end))
    for i, part in enumerate(parts):
        now = clock.now()
        if now >= until:
            break
        improved = part(now + (until - now) / (len(parts) - i)) or improved
    return improved


# In the run: which setups get one, and for how long -------------------------------------------------------------------

def lines(workers: int) -> int:
    return max(LINES, workers)


def seconds(run: Any, finalize: float, waves: int, fresh: bool = False) -> float:
    """One wave's seconds: the plan's (turn_plan), or a share of what is left before the finish. `fresh`: the setups had no
    probe and are set up inside this turn, so it gets the choosing's time too."""
    from builder.search import turn_plan

    if turn_plan.on():
        whole = max(PLANNED_LEAST * run.seconds, turn_plan.left_for_quick(run, finalize, fresh))
    else:
        whole = min(MOST, max(SHARE * (run.remaining() - finalize), SHARE_LEAST * run.seconds))
    return whole / max(1, waves)


def turn(run: Any, pool: Any, setups: list, states: dict, by_line: dict, finalize: float) -> list | None:
    """Run.execute's quick turn: one task for each of `setups` (the probes' order, best first), from its best probe where
    it had one (`states`). Every line of a setup goes on from its result. The setups in the order of their whole builds;
    None: none came back, all is as before."""
    from builder.search import trial_pick
    from builder.search.run import FOCUS_FULL_DPS, replica_goals
    from builder.search.skeletons import Skeleton

    if not setups or run.should_cancel():
        return None
    each = seconds(run, finalize, math.ceil(len(setups) / max(1, run.workers)), fresh=not states)
    goal = replica_goals(run.request.objective, 1)[0]
    run.emit("status", message=f"A quick turn for every part of {len(setups)} setup(s), {each:.0f} s each")
    tasks = [("builder.search.inner:optimize_task", {
        "payload": run.payload, "skeleton": s.as_dict(), "seconds": each, "seed": run.task_seed(7907 + i),
        "state": run.line_state(by_line, states, s.label, 0, goal), "goal": goal, "full": FOCUS_FULL_DPS, "quick": True})
        for i, s in enumerate(setups)]
    close = getattr(run, "task_close", None)
    raw = run._tasks(pool, tasks)
    if close is not None:  # (as the coarse round: its close-out isn't a fine turn's)
        run.task_close = close
    results = run._record(raw)
    run.keep_states(states, results)
    for result in results:
        for replica in range(max(1, run.workers)):
            by_line[(result["label"], replica, goal or "")] = result["state"]
    run.coarse_rows = [*getattr(run, "coarse_rows", []), *(
        {**r["coarse"], "line": r.get("label"), "round": "quick turn"} for r in raw if isinstance(r, dict) and r.get("coarse"))]
    ranked = sorted(results, key=trial_pick.trial_key)
    for r in ranked:
        run.emit("probe", skeleton=r["label"], dps=r["dps"], clear=r.get("clear"), value=r.get("value"), score=r["score"],
                 deficits=[d["label"] for d in r["deficits"]])
    if not ranked:
        return None
    kept = run.with_required(ranked[:max(1, run.workers // 3)], ranked)
    return [Skeleton(**r["skeleton"]) for r in kept]
