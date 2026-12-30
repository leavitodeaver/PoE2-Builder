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

What the steps ask is what-ifs alone. The items' batches made real trials of their best few beside them (Build.reassume):
on one engine six items took 75 s with them (score -60.4 to 6.9) and all ten 38 s without (to 9.5; Ice Shot, 30 Dec 2026).
And the effects that are up for part of the fight are read once, by the weighing at the end: each settling read every one that
had just appeared (Search.follow_uptimes), 12.8 s after the gear alone. Until then they count in full.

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
# The steps' parts of the time (LOW: from their seconds on one engine of a shared PC: 114 points 12 s, ten items 38 s, two
# groups' supports 5 s, the ascendancy 4 s). What a step leaves goes to those behind it
WEIGHTS = {"passives": 4.0, "gear": 11.0, "supports": 6.0, "ascendancy": 3.0, "jewels": 3.0, "flasks": 1.5, "spirit": 3.0,
           "gem levels": 0.5}
WEIGHING = (0.1, 0.35)  # of the time, kept back for the one weighing at the end: at least, at most (weighing_seconds)
SLOTS = 10  # gear slots, for the weight above
AGAIN = ("passives", "supports", "gear", "jewels")  # what is still open after the last step, in what is left of the time
WORK = 0.75  # of a step's time, until it begins nothing new
LEAST = 1.0  # seconds under which no step begins
LINES = 2  # setups that get a quick turn, at least
SHARE = 0.35  # of what is left before the finish, where no plan gives the turn its seconds (POE2_SEARCH_PLAN_TURNS off)
SHARE_LEAST = 0.15  # and never less than this of the time asked: the finish gives way
PLANNED_LEAST = 0.1  # the same under the plan, when the choosing ran far over
MOST = 200.0
JEWEL = 0.7  # of a new socket's time for its jewel, the rest for the points it leaves
FAR = 12  # points to a first jewel socket, while the tree has that many left
TOGETHER = 12  # points left, until they go one by one
MAIN = 0.75  # of the supports' time, at most, for the main skill's
FIRST, AHEAD = 60, 12  # supports asked for the first socket, by their tags; the best of them, asked again for each next one
MISSES = 6  # picks taken back, until the main skill's rest is the quick pass's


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


def weighing_seconds(search: Any, whole: float) -> float:
    """What the weighing at the end takes: a trial's price for each effect that is up for part of the fight (8 effects at 1.6 and
    2.2 s took 15.6 and 15.4 s on a loaded PC). `whole`: the turn's seconds."""
    from builder.search import inner

    try:
        cost = len(inner._part_time(search)) * inner.trial_price(search.build)
    except Exception:  # noqa: BLE001 (a stand-in build)
        cost = 0.0
    return min(WEIGHING[1] * whole, max(WEIGHING[0] * whole, cost))


def _weight(search: Any, name: str) -> float:
    """A step's part of the time; the gear's by how many slots are open."""
    from builder.search import coarse_fill

    return WEIGHTS[name] * (min(1.0, len(coarse_fill.open_gear(search)) / SLOTS) if name == "gear" else 1.0)


def _deals(build: Any) -> float:
    """What the build deals, on the request's goal."""
    return float(build.objective.value(build.stats) or 0.0)


def points_at_once(tree: Any, until: float) -> int:
    """Points in a few commits: the nearest targets' what-ifs in one batch, the best of them, for half of the points left,
    allocated together; then the next frontier. No Keystone, no line with a drawback, no jewel socket, none that needs a
    resolve or that gains nothing: those are quick_fill's, one by one, as the last few points are. A set that costs score
    comes off again, and the rest goes one by one. (One by one 114 points took 85 commits and 12 s; Ice Shot, 30 Dec.)"""
    from builder.search import inner
    from builder.search.tree import costed_node

    build, start = tree.build, tree.points_left()
    while clock.now() < until and (left := tree.points_left()) >= TOGETHER:
        found = [c for c in tree.frontier(left, lines=True) if not c.socket and not costed_node(c)]
        if tree.enforce is not None and found:
            restricting = set(tree.restricting({c.id for c in found}))
            found = [c for c in found if c.id not in restricting]
        pool = sorted(found, key=lambda c: (c.cost, c.id))[:inner.QUICK_FILL_RANK]
        if not pool:
            break
        tree.evaluate(pool)
        picked, held = [], set()
        for c in sorted(pool, key=lambda c: (-c.value, c.cost, c.id)):
            path = set(c.path) | {c.id}
            if c.value <= 0 or (picked and len(held | path) > left // 2) or len(held | path) > left:
                continue
            if getattr(tree, "resolve", None) is not None and tree.mana_before_life(path):
                continue
            picked.append(c.id)
            held |= path
        if not picked:
            break
        snap, before = build.snapshot(), build.score
        build.allocate(add=picked, attribute=tree.attribute)
        tree.round += 1
        if build.worse(before) or tree.points_left() < 0:
            build.restore(snap)
            tree.round += 1
            break
    return start - tree.points_left()


def _passives(search: Any, until: float, rows: list) -> Any:
    from builder.search import inner

    return points_at_once(search.tree, until) + search.tree.quick_fill(until, inner.QUICK_FILL_RANK)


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


def main_supports(search: Any, until: float) -> list[str]:
    """The main skill's open sockets, one after the other: the FIRST best by their tags in one what-if batch, then the best of it,
    settled once and taken back where the build is worse with it (a cost paid in Life reads well until the models see it),
    then the best AHEAD of the last batch asked again. What gains nothing still takes a socket, by its tags. The quick pass
    asks 24 by their tags and judges all groups' picks together: for Comet most that raise it stood at places 27 to 54,
    and Atalui's Bloodletting among the picks took all five out again (30 Dec 2026)."""
    from builder.search import coarse_fill

    gems, build, put = search.gems, search.build, []
    target = next((t for t in coarse_fill.open_sockets(search) if t["kind"] == "main"), None)
    group = None if target is None else next((g for g in build.groups() if g["index"] == target["index"]), None)
    if group is None:
        return put
    index, data = group["index"], coarse_fill._role_gems(search)
    names, first, open_ = gems.socket_use(group, target.get("meta", True))
    names, barred, misses, ahead = list(names), set(), 0, None
    budget, spent = coarse_fill._budget(search)
    while len(put) < open_ and misses < MISSES and clock.now() < until:
        options = [c for c in gems._fill_options(index, names, first, build.groups()) if c not in barred]
        by_tags = sorted(options, key=lambda c: tuple(-x for x in coarse_fill.quick_prior(group, data, c)))[:FIRST]
        asked = by_tags if ahead is None else [c for c in ahead if c in options] or by_tags
        if not asked:
            break
        scored = build.gem_deltas([{"group": index, "slot": len(names) + 1, "gem": c} for c in asked])
        value = {c: score for (score, _), c in zip(scored, asked)}
        order = sorted(asked, key=lambda c: (-round(value[c], 6), tuple(-x for x in coarse_fill.quick_prior(group, data, c))))
        ahead = order[:AHEAD]
        taken = set().union(*(gems.families(n) for n in names[first:])) if names[first:] else set()
        pick = coarse_fill._choose(search, order, 1, taken, barred, budget, spent)
        if not pick:
            break
        snap, before = build.snapshot(), build.score
        gems.commit(index, names + pick, group, resolve=False)
        if coarse_fill._settled(search) < before - coarse_fill.QUICK_SLACK:
            build.restore(snap)
            barred.add(pick[0])
            misses += 1
            continue
        names += pick
        put += pick
    return put


def _supports(search: Any, until: float, rows: list) -> Any:
    from builder.search import coarse_fill

    main = main_supports(search, clock.now() + MAIN * max(0.0, until - clock.now()))
    if main:
        rows.append([f"quick supports of the main skill: {', '.join(main)}", round(search.build.score, 4)])
    others = coarse_fill._quick_pass(search, until, "quick turn", clock.now(), rows).get("filled")
    return others or bool(main)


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
    from builder.search import coarse_fill, fine_turns, inner, turn_notes

    build, started = search.build, clock.now()
    before = coarse_fill.census(search)
    rows: list = []
    order = list(STEPS)
    over, whole = end, max(0.0, end - started)
    # (once, after the last step, and what-ifs alone until then: the note at the top)
    weigh, follow, trials = search.weigh_uptimes, getattr(search, "follow_uptimes", None), getattr(build, "reassume", None)
    start = (build.snapshot(), build.score, _deals(build))
    steps: dict[str, float] = {}
    filled: dict[str, Any] = {}
    cut: list[str] = []
    busy, search._coarse_busy = getattr(search, "_coarse_busy", False), True  # (no refill inside)
    search.weigh_uptimes = search.follow_uptimes = lambda: None
    build.reassume = None
    try:
        for i, name in enumerate(order + list(AGAIN)):
            now, again = clock.now(), i >= len(order)
            end = over - weighing_seconds(search, whole)
            if end - now <= LEAST:
                cut += [s for s in order[i:] if _open(search, s)]
                break
            if not _open(search, name):
                continue
            later = AGAIN[i - len(order):] if again else order[i:]
            mine = _weight(search, name)
            stop = now + (end - now) * mine / (mine + sum(_weight(search, s) for s in later if s != name and _open(search, s)))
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
        search.follow_uptimes, build.reassume = follow, trials
        weigh()
        if filled and build.score < start[1] - coarse_fill.QUICK_SLACK and _deals(build) <= start[2]:
            build.restore(start[0])  # (what looked better with every effect always up)
            weigh()
            rows.append(["quick turn: no better once weighed; the build as it was", round(build.score, 4)])
            filled = {}
    finally:
        search._coarse_busy, search.weigh_uptimes, search.follow_uptimes, build.reassume = busy, weigh, follow, trials
    fine_turns.quick_steps(search, {name: True for name in filled})  # (U330 C)
    turn_notes.found(search, filled)  # (U330 F)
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
    reach = max(SOCKET_REACH, min(FAR, tree.points_left()))  # (farther while points are left to spend)
    nodes = [n for n in build.call("frontier", maxDistance=reach, sockets="only")["nodes"]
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
