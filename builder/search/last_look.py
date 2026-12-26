"""(SEARCHB50 rows 12 and 13; FRESH1's D90, D56) The finish's last look at the build: what gives nothing, or hurts, goes.

What went wrong. The finish spends the passive points on the build as the search hands it over, often with no real gear and no
supports yet, then makes the gear, the supports and the presses, and never goes back to the tree: on seven finished builds 2 to
89 of 116 passives gave the score nothing, and taking them out and placing the points again gave +1% to +103% DPS (FRESH1's
wasted.py). And the support check that ends such a set (Gems._fill_dead: each support taken out for real) came inside the open
sockets' window, which a slow build's other groups use up: Hit and Run stayed on three delivered bows it cut to a third.

- `main_supports`: the main skill's supports, each taken out once for real, in a window of its own.
- `dead_passives`: every branch of the tree whose removal the score doesn't miss is freed, the points are placed again, the floors
  repaired. Kept only if the settled build scores higher and falls no further short of the request; then once more, until a round
  isn't kept or the time is up. Required passives and condition sources stay (Tree.branches leaves them out). The points still open
  when the growing stops are all filled (Tree.quick_fill), whatever the time; a round that the clock ends with more of them open than it
  found is not kept (A67-587: 52 points went out unspent).

(SEARCHT1 wrote the tree half on 9 Dec for the whole search, with a second tier that also freed passives that earn little; that
one lost a floor on one of the test builds and was never landed. Here: at the end only, and only what earns nothing.)
POE2_SEARCH_LAST_LOOK=0: off."""
from __future__ import annotations

import os
from typing import Any

from builder import clock
from builder.search.state import EPSILON, SETTLE_NOISE, OutOfTime, unstopped

DEAD_LOSS = 1e-4  # (ln score a point, SEARCHT1's: 0.01% of the damage; LOW, a search-effort setting)
ROUND_SECONDS = 8.0  # (LOW, a time budget: a round isn't started with less; FRESH1's took 13 to 96 s to the last one)
SUPPORT_SECONDS = 30.0  # (LOW, a time budget: five removals, each settled: 5 to 30 s; what is put in instead is tried in it too)
TREE_SECONDS = 90.0  # (LOW, a time budget: FRESH1's builds took 13 to 96 s)
LEAST = 12.0  # (LOW, a time budget: what the supports' half gets of a finish that has none left)
TREE_LEAST = 30.0  # (LOW, a time budget: the passives' half; a round took 19 to 47 s on four builds, POE2T37628, and 14 s ended none: 37639)
GROW_SHARE = 0.7  # (LOW: the part of a round's time the points are grown in; the floors and the attributes get the rest)
GROW_LEAST = 0.35  # (LOW: the part it keeps when the quick fill of what is left open needs the rest)
QUICK_POINT = 0.25  # (LOW, seconds a point of the quick fill where this finish hasn't timed one: 90 points in 20 s, POE2T37644)
QUICK_MOST = 60.0  # (LOW, a time budget: finalize's own cap for that fill, inner.QUICK_FILL_CAP)


def on() -> bool:
    return os.environ.get("POE2_SEARCH_LAST_LOOK", "1") != "0"


def main_supports(search: Any, deadline: float) -> bool:
    """Each support of the main skill taken out for real; one the build is no worse without gives its socket to the best
    other (Gems._fill_dead). The verdict is logged, so the open sockets' step doesn't try the same set again."""
    gems, build = search.gems, search.build
    group = gems.supports_group(build.groups(), False)
    if group is None or not group["enabled"]:
        return False
    index = group["index"]
    entry: dict = {"kind": "main", "tried": {}, "spirit": [], "dropped": {}, "cut": False, "untried": [],
                   "held": sum(bool(g.get("support")) for g in group.get("gems") or [])}
    gained = gems._fill_dead(index, False, "main", entry, deadline)
    search.last_look_supports = entry
    if not entry["cut"]:
        group = next(g for g in build.groups() if g["index"] == index)
        gems.dead_checked = (index, tuple(g["name"] for g in group["gems"]), round(build.score, 6))
    return gained


def dead_passives(search: Any, deadline: float) -> bool:
    """One round of the tree half (module note). True if it was kept; search.last_look_rows holds one row a round."""
    rows = search.__dict__.setdefault("last_look_rows", [])
    left = deadline - clock.now()
    if left < ROUND_SECONDS or rows and left < GROW_SHARE * rows[-1]["seconds"]:
        return False  # (not enough for a round like the last one)
    freed = frozenset().union(*(branch for loss, branch in search.tree.weakest_branches() if loss <= DEAD_LOSS))
    return bool(freed) and place_again(search, freed, deadline, rows)


def quick_seconds(tree: Any) -> float:
    """What the quick fill needs for the points open now, by what a point took it earlier in this finish."""
    return max(0, tree.points_left()) * (getattr(tree, "quick_rate", None) or QUICK_POINT)


def grow_end(tree: Any, deadline: float) -> float:
    """When the growing stops: at its share of the time left, or sooner where the quick fill needs more, never under GROW_LEAST of it."""
    now = clock.now()
    left = max(0.0, deadline - now)
    return now + max(GROW_LEAST * left, GROW_SHARE * left - quick_seconds(tree))


def fill_open_points(tree: Any) -> bool:
    """Every open point spent, whatever the time (Tree.quick_fill: a point spent beats a point left, the user's rule). True when it was
    the clock that ended it with points still open."""
    if tree.points_left() <= 0:
        return False
    end = clock.now() + min(QUICK_MOST, max(ROUND_SECONDS, 3 * quick_seconds(tree)))
    tree.quick_fill(end)
    return tree.points_left() > 0 and (bool(getattr(tree, "quick_cut", False)) or clock.now() >= end)


def place_again(search: Any, freed: frozenset, deadline: float, rows: list) -> bool:
    """One round: `freed` off, the points placed again, the floors repaired to where they were; kept on the module's rule."""
    from builder.search.tree import FULL_EVERY

    build, tree = search.build, search.tree
    # (A67-639) after an undone tree pass (inner.TREE_PASS_GUARD) the round is judged on weighed scores: only they showed that loss
    weigh = getattr(search, "weigh_uptimes", None) if getattr(search, "tree_pass_undone", False) else None
    if weigh is not None:
        weigh()
    started, snap, before, short, found = clock.now(), build.snapshot(), build.score, tree.shortfall(), tree.points_left()
    checkpoint, tree.checkpoint = tree.checkpoint, None  # (a stop inside goes back to before the round, not into it)
    held, back = tree.held(), False
    try:
        back = tree.remove_branch(freed)  # (many branches at once, which may be every path to a required passive: Tree.take_out)
        tree.candidates.clear()
        if tree.resolve is not None:
            tree.resolve()  # (a freed passive may have been a condition's source)
        try:
            tree.grow(grow_end(tree, deadline))
            tree.repair_floors(deadline - ROUND_SECONDS / 2, short)
            tree.grow(grow_end(tree, deadline))
        except OutOfTime:  # (what is open is filled all the same, and the whole round judged)
            pass
        with unstopped(build):
            cut = fill_open_points(tree)
            tree.attributes_round()
            if tree.resolve is not None:
                tree.resolve()
            if weigh is not None:
                weigh()
    finally:
        tree.checkpoint = checkpoint
    tree.round += 1
    tree.allocations_since_full = FULL_EVERY
    left = tree.points_left()
    whole = held <= tree.held()  # (no shortfall names a required passive that is missing)
    kept = (left >= 0 and not (cut and left > found) and whole and tree.shortfall() <= short + EPSILON
            and build.score > before + SETTLE_NOISE)
    rows.append({"freed": len(freed), "gain": round(build.score - before, 4), "short": round(tree.shortfall() - short, 4),
                 "kept": kept, "seconds": round(clock.now() - started, 1), "open": max(0, left - max(0, found)), "back": back, "whole": whole})
    if not kept:
        build.restore(snap)
        tree.candidates.clear()
        if weigh is not None:
            weigh()
    elif tree.checkpoint is not None:
        tree.checkpoint()
    return kept


def told_supports(entry: dict | None) -> str:
    """The trace row's text for the supports' half."""
    dead = (entry or {}).get("dead") or {}
    if entry and not entry.get("held", 1):
        return "last look, main supports: the main skill has none"
    said = [f"{name} gave nothing, " + (f"now {', '.join(row['replaced'])}" if row["replaced"] else "nothing better found")
            for name, row in dead.items()]
    return "last look, main supports: " + ("; ".join(said) or ("not finished" if (entry or {"cut": True})["cut"] else "each one counts"))


def told(rows: list[dict], cut: bool = False) -> str:
    """The trace row's text."""
    if not rows:
        return "last look, passives: " + ("not finished" if cut else "each one counts")
    return "last look, passives: " + "; ".join(f"{r['freed']} gave nothing, placed again {r['gain']:+.4f} in {r['seconds']:.0f} s"
                                               + (", a required passive's path first" if r.get("back") else "")
                                               + ("" if r.get("whole", True) else ", a required passive went missing")
                                               + (f", {r['open']} more point(s) open" if r.get("open") else "")
                                               + ("" if r["kept"] else " (put back)") for r in rows)
