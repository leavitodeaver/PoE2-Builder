"""(U330, part D) A jewel round whose parts take turns, so that none of them starves (POE2_SEARCH_JEWEL_TURNS=1, OFF).

As it was, every part of a round got the whole rest of its time as its deadline, in one fixed order, and looked at the
clock between two trials only. "The jewels" on a finished build without a jewel (POE2T39910): the third part, items that
have jewel sockets, took 255 s of the 237 left and gained nothing; the parts behind it, among them the one that takes a
jewel socket in the tree, never began. Here:

- Empty sockets are filled first, the tree's and the items'.
- Every other part gets SHARE of what is left at most (more when fewer than 1 / SHARE parts are waiting), and its end is
  by the clock: the build's own hard stop. A part that is stopped keeps the best whole state it had reached.
- The part that has waited longest comes next. Which round each part last had its turn in goes on with the line, so what
  one round didn't reach the next one begins with. A tree without a jewel socket always tries to take one first.
- What is left after that goes to the parts that were stopped, if they'd now get more time than they were stopped with,
  and to one more socket where the last one paid.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from typing import Any

from builder import clock
from builder.search.state import EPSILON, OutOfTime

SWITCH = "POE2_SEARCH_JEWEL_TURNS"
SHARE = 0.25  # of what is left, for one part (the manager's word, 30 Dec 2026)
WORK = 0.7  # of its share, until a part begins no further trial; the rest is for ending the one it is in
LEAST = 2.0  # seconds under which no part begins
MORE = 1.25  # a stopped part goes again only with this much more time than it was stopped with
LAPS = 3  # turns one part may have in a round
SETTLES = 2  # of a state that a stop cut into, before it is compared (as inner.KEPT_SETTLES)
FILL = 0.6  # of a new socket's time for its jewel, the rest for the passives round it

FILLED = "filled sockets"
# The trials of a full round, in the order in which they go while none has had a turn: what gained most in the measured
# rounds first (jewels.py, JEWEL10's note: a new socket and the items' sockets, unlocks, Zarokh's Gift)
TRIALS = ("try_new_socket", "item_socket_trial", "timeless_trial", "unlock_round", "zarokh_trial", "radius_trial",
          "cadigan_trial", "exposure_trial", "adorned_trial", "granting_trial")


def on() -> bool:
    return os.environ.get(SWITCH, "0") == "1"


def part_of(deadline: float, share: float) -> float:
    """The time until `deadline`, cut to `share` of it with the switch on; else `deadline` as it is."""
    return clock.now() + share * max(0.0, deadline - clock.now()) if on() and math.isfinite(deadline) else deadline


def _shortfall(build: Any, stats: dict) -> float:
    from builder.search.gear import deficit_shortfall

    return deficit_shortfall(build.objective.deficits(stats))


def _keep(jewels: Any, start: dict, base: tuple[float, float], best: dict) -> bool:
    """A stop came inside a trial: the better of the state it is in and the best whole one a trial began from, settled, if
    that is no worse than where the part began; else the part's start. True when the build got better."""
    build = jewels.build
    whole = build.score >= base[0] - EPSILON and _shortfall(build, build.stats) <= base[1] + 1e-9
    if best is not start and (not whole or best["score"] > build.score + EPSILON):
        build.restore(best)
    elif not whole:
        build.restore(start)
        return False
    for _ in range(SETTLES):
        before = build.score
        jewels.gear.settle()
        if abs(build.score - before) <= EPSILON:
            break
    if build.score < base[0] - EPSILON or _shortfall(build, build.stats) > base[1] + 1e-9:
        build.restore(start)
        return False
    return build.score > base[0] + EPSILON


def turn(jewels: Any, name: str, end: float, fn: Callable, *args: Any) -> tuple[bool, bool]:
    """One part under the build's hard stop at `end`: (the build got better, the part was stopped). A stop of the task's
    own goes on up, as it did."""
    build = jewels.build
    start = best = build.snapshot()
    base = (build.score, _shortfall(build, build.stats))
    armed, stopped = getattr(build, "stop_at", None), getattr(build, "stopped", False)
    take = build.snapshot

    def watched() -> dict:
        nonlocal best
        snap = take()
        if snap["score"] > best["score"] + EPSILON and _shortfall(build, snap["stats"]) <= base[1] + 1e-9:
            best = snap
        return snap

    build.snapshot = watched
    if math.isfinite(end):
        build.stop_at = end if armed is None else min(armed, end)
    try:
        return bool(jewels._part(name, fn, *args)), False
    except OutOfTime:
        promise = getattr(build, "promise_end", None)
        if (armed is not None and clock.now() > armed) or (promise is not None and clock.now() > promise):
            armed, stopped = None, True  # (Build.tick's own way: the stop fires once)
            raise
        build.snapshot = take
        build.stop_at, build.stopped = armed, stopped
        return _keep(jewels, start, base, best), True
    finally:
        build.snapshot = take
        build.stop_at, build.stopped = armed, stopped


def _filled_sockets(jewels: Any, tree: list[int], items: list[tuple], first: list[bool], deadline: float) -> bool:
    """The sockets that hold a jewel, looked at again."""
    improved = False
    for socket in tree:
        if clock.now() > deadline:
            break
        rebuild, first[0] = first[0], False
        improved = jewels.fill(socket, deadline, rebuild) or improved
    for slot, bases in items:
        if clock.now() > deadline:
            break
        improved = jewels.fill_item_socket(slot, bases, deadline) or improved
    return improved


def _trials(jewels: Any) -> list[str]:
    from builder.search import jewels as module

    # (by_seed: the search over all seeds is on, or the request names the number on its own jewel)
    off = {name for name, there in (("timeless_trial", jewels.by_seed), ("exposure_trial", module.EXPOSURE_JEWEL),
                                    ("adorned_trial", module.ADORNED_JEWEL)) if not there}
    return [name for name in TRIALS if name not in off]


def jewel_round(jewels: Any, deadline: float, full: bool = True) -> bool:
    """Jewels._jewel_round with its parts taking turns."""
    build, last = jewels.build, jewels.turns
    jewels.full_rounds += 1 if full else 0
    this = last["round"] = last.get("round", 0) + 1
    tree, items = jewels.sync(), jewels.item_sockets()
    first = [full]  # (the round's first jewel is built anew, as before; the next sockets take a copy where it pays)

    def fill(socket: int, until: float) -> bool:
        rebuild, first[0] = first[0], False
        return jewels.fill(socket, until, rebuild)

    empty = [("fill tree socket", lambda until, s=s: fill(s, until)) for s in tree if build.equipped.get(jewels.slot(s)) is None]
    empty += [("fill item socket", lambda until, s=slot, b=bases: jewels.fill_item_socket(s, b, until))
              for slot, bases in items if build.equipped.get(slot) is None]
    held = ([s for s in tree if build.equipped.get(jewels.slot(s)) is not None],
            [(slot, bases) for slot, bases in items if build.equipped.get(slot) is not None])
    rest: list[tuple[str, Callable]] = []
    if held[0] or held[1]:
        rest.append((FILLED, lambda until: _filled_sockets(jewels, *held, first, until)))
    if full:
        rest += [(name, getattr(jewels, name)) for name in _trials(jewels)]
    # A look over the Timeless jewels' seeds that the time cut short goes on first: it holds for the build it began on
    begun = full and jewels.by_seed and jewels.seeds().goes_on()
    rest.sort(key=lambda part: -1 if part[0] == ("timeless_trial" if begun else "try_new_socket" if not tree else None)
              else last.get(part[0], 0))
    queue, later = empty + rest, []
    had: dict[str, tuple[int, float]] = {}  # part -> (turns in this round, the seconds of its last one)
    improved = False
    while queue:
        left = deadline - clock.now()
        if left <= LEAST:
            break
        name, fn = queue.pop(0)
        given = left * max(SHARE, 1.0 / (len(queue) + len(later) + 1))
        turns, before = had.get(name, (0, 0.0)) if name in TRIALS else (0, 0.0)
        if turns and before < 0 and given < -before * MORE:  # (stopped, and it would only be stopped there again)
            continue
        now = clock.now()
        gained, cut = turn(jewels, name, now + given, fn, now + WORK * given)
        last[name] = this
        had[name] = (turns + 1, -given if cut else given)
        if gained:
            improved = True
            if (checkpoint := getattr(jewels, "checkpoint", None)) is not None:
                checkpoint()  # (SEARCHD1 hook, F1: a hard stop later in the round keeps it)
        if name in TRIALS and turns + 1 < LAPS and (cut or (gained and name == "try_new_socket")):
            later.append((name, fn))
        if not queue:
            queue, later = later, []
    return improved


def next_trials(jewels: Any, ranked: list, key: Callable[[Any], str], count: int) -> list:
    """The `count` trials to make now, of `ranked` (best first): of the best three times `count`, those tried least often
    come first, so a round goes on where the last one stopped instead of making the same trials again; none is dropped for
    good. Each counts as tried once it has begun. With the switch off, the best `count`."""
    if not on():
        return ranked[:count]
    return sorted(ranked[:3 * count], key=lambda entry: jewels.turns.get(key(entry), 0))[:count]


def began(jewels: Any, key: str) -> None:
    if on():
        jewels.turns[key] = jewels.turns.get(key, 0) + 1
