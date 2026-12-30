"""(U330, part A) The time asked is shared out before the search begins, the finish last (POE2_SEARCH_PLAN_TURNS=1, OFF).

As it was, Run.plan kept the whole finish back first (333 of 600 s), the skill screen could take a quarter of the time
asked and the probes two fifths of the rest, and the improving rounds got what was left: -57 s of 180, -45 s of 600, on
any number of engines (tools/plan_table.py's table in the report on U330). A build then went to the finish with its
points unspent and its slots empty, and never saw its supports, its tree or its jewels.

Here, of the time asked less the start (measured) and the delivery:

- choosing the skill and the setup (screen and probes together) gets CHOOSE, or CHOOSE_NAMED where the request names it;
- the quick turn, every stage once on every line kept (quick_turn), at most QUICK and QUICK_MOST;
- the fine turns get the rest, and what the stages before them leave over;
- the delivery is what has to be read on the finished build: tail_costs' reading steps, at most DELIVERY_MOST of the time
  asked. The finish's filling steps get no time of their own: what they fill, the quick turn has filled.

The finish's hard end, after which only the required reading goes on, is the time asked (finish_seconds); it was a tenth
past it, and the finish filled and looked again until then (POE2T39916: 300 s asked, 669 taken on a loaded PC). A second
line's finish isn't waited for past that tenth once the best line's is done (other_lines): there it held the run for 146 s.

A stage that runs over takes its time from all that follow, not from the fine turns alone (left_for_quick), and the
skill screen hands out one setup at a time, so that it runs over by one setup at most, not by a chunk of six.

The seconds behind the delivery are LOW (tail_costs).
"""

from __future__ import annotations

import dataclasses
import math
import os
from typing import Any

SWITCH = "POE2_SEARCH_PLAN_TURNS"
CHOOSE = 0.25
CHOOSE_NAMED = 0.12
SCREEN = 2.0 / 3.0  # of choosing, where the skill is still open; the rest is for the probes
QUICK = 0.35
QUICK_MOST = 200.0  # seconds
DELIVERY_MOST = 0.35  # of the time asked
# tail_costs' steps that read or settle the finished build; the others there fill what is still open
READINGS = ("opening", "finish pass", "confirm pass", "press rates", "uptimes", "play", "choices", "export", "re-settle")
POLISH = 5.0  # what the finish's own polish gets (its least)
FINISH_LEAST = 20.0  # seconds
QUICK_NEED = 75.0  # what a quick turn takes on a loaded PC (POE2T39916: 3.5 s placed a third of the points, 15 s four of ten items)
QUICK_NEED_MOST = 0.45  # of the rest, for a run so short that QUICK of it is less than that


def on() -> bool:
    return os.environ.get(SWITCH, "0") == "1"


@dataclasses.dataclass(frozen=True)
class Shares:
    """Seconds of the run; the ends are run times."""
    start: float
    choose: float
    screen_end: float
    choose_end: float
    quick: float
    fine: float
    delivery: float


def delivery(asked: float, costs: dict[str, float]) -> float:
    return min(DELIVERY_MOST * asked, sum(float(costs.get(step, 0.0) or 0.0) for step in READINGS))


def shares(asked: float, start: float, named: bool, screened: bool, costs: dict[str, float]) -> Shares:
    """`start`: the run time as the choosing begins. `named`: the request says which skill the build is made round.
    `screened`: a skill screen runs before the probes."""
    last = delivery(asked, costs)
    rest = max(0.0, asked - start - last)
    choose = (CHOOSE_NAMED if named else CHOOSE) * rest
    quick = min(max(QUICK * rest, min(QUICK_NEED, QUICK_NEED_MOST * rest)), QUICK_MOST)
    return Shares(start=start, choose=choose, screen_end=start + (SCREEN * choose if screened else 0.0),
                  choose_end=start + choose, quick=quick, fine=rest - choose - quick, delivery=last)


def of(run: Any, screened: bool = False, named: bool = True) -> Shares:
    """The run's shares, made the first time they are asked for (`run.shares`): by the skill screen, or by the plan where
    the request leaves no skill to choose."""
    from builder.search import stage_log, tail_costs

    found = getattr(run, "shares", None)
    if found is None:
        costs = tail_costs.costs(getattr(run, "workers", 1) or 1, measured=not getattr(run, "cpu_clock", False))
        found = run.shares = shares(run.seconds, run.elapsed(), named, screened, costs)
        stage_log.event("shares", **{k: round(v, 1) for k, v in dataclasses.asdict(found).items()})
    return found


def screen_seconds(run: Any, share: float, named: bool) -> float:
    """The skill screen's seconds from now: `share` of the time asked, as before, or up to the screen's end. `named`: the
    request names a skill the build may be made round."""
    return max(5.0, of(run, True, named).screen_end - run.elapsed()) if on() else share * run.seconds


def screen_chunk(size: int) -> int:
    """How many setups one of the screen's tasks has."""
    return 1 if on() else size


def left_for_quick(run: Any, finalize: float, fresh: bool = False) -> float:
    """The quick turn's seconds as it begins: its share, or its part of what is left when the choosing ran over. `fresh`:
    nothing was chosen by probes, what is left of that time is the quick turn's too."""
    found = of(run)
    both = found.quick + found.fine
    unused = max(0.0, found.choose_end - run.elapsed()) if fresh else 0.0
    left = max(0.0, run.remaining() - finalize - unused)
    return unused + (min(found.quick, left * found.quick / both) if both > 0 else 0.0)


def plan(run: Any, count: int, least: float, most: float, fit: float) -> tuple[float, float]:
    """Run.plan's (probe seconds, finish seconds) for `count` setups, and the reserves the run and the finish read: no
    filling step has one. `least`, `most`: a probe's bounds; `fit`: the share of the window the probes are fitted to."""
    found = of(run)
    run.regrow_seconds = run.complement_seconds = run.tree_pass_seconds = run.fill_extra_seconds = run.tail_seconds = 0.0
    run.spend_seconds = 0.0
    run.required_tail_seconds = max(0.0, found.delivery - POLISH)
    window = max(0.0, found.choose_end - run.elapsed())
    run.probe_finalize = max(found.delivery, run.remaining() - window)  # (the probes end with the choosing)
    waves = math.ceil(count / max(1, run.workers))
    return min(most, max(least, fit * window / max(1, waves))), found.delivery


def finish_seconds(run: Any, hard_end: float | None) -> float | None:
    """The finish's seconds to its hard end: until the time asked, and FINISH_LEAST where the search ran over."""
    return hard_end if hard_end is None or not on() else min(hard_end, max(FINISH_LEAST, run.remaining()))


def late_window(seconds: float, empty: bool) -> float:
    """What an improving step of the finish gets though the hard end leaves it less: `seconds` as before, but only while
    something is `empty`. (POE2T39920: open sockets 29 s, the last look at the passives 60 and granted presses 18, all
    begun at the end or past it, for a build with nothing open.)"""
    return seconds if empty or not on() else 0.0


def last_choice(search: Any, clock: Any, owe: float) -> tuple[Any, float]:
    """(The finish's last choice of the main skill's stat set and the distance, the seconds that must be left for the steps after
    it.) As it was, it began wherever the hard end wasn't past, and had no end: 52 s of a finish that was over (POE2T39962, 771 s
    taken for 600). Now it begins only if what follows still fits, and is stopped where that would no longer. `clock`: the
    finish's (inner.FinalizeClock); one without an end leaves it whole."""
    if not on() or getattr(clock, "end", None) is None:
        return search.final_choices, 0.0
    from builder.search import inner

    return lambda: bool(inner.kept_stop(search, clock.before(owe), "final choices", search.final_choices)[0]), owe


def part_wrap(run: Any, wrap: float) -> float:
    """The seconds a one-part run (Run.execute_focus) keeps back for its finish: `wrap`, or what reading the finished build
    takes. As it was, the finish had 36 of 360 s and no end: 759 s taken on a loaded PC (POE2T39914)."""
    from builder.search import tail_costs

    if not on():
        return wrap
    costs = tail_costs.costs(getattr(run, "workers", 1) or 1, measured=not getattr(run, "cpu_clock", False))
    return max(wrap, delivery(run.seconds, costs))


def part_end(run: Any) -> float | None:
    """A one-part run's finish's seconds to its hard end, as a whole search's has (None: no end, as it was)."""
    from builder.search.run import finalize_hard_seconds

    return finish_seconds(run, finalize_hard_seconds(run.seconds, run.elapsed(), run.cpu_clock)) if on() else None


def other_lines(run: Any, lines: int) -> dict:
    """pool.run_tasks' arguments for `lines` finishes side by side, the best line's first: the others are given up once that
    one is done and the run is past the time asked and its grace."""
    if not on() or lines < 2:
        return {}
    from builder.search.run import finalize_hard_seconds

    def give_up(waited: float, results: list) -> bool:
        return isinstance(results[0], dict) and finalize_hard_seconds(run.seconds, run.elapsed()) == 0.0

    return {"spare": range(1, lines), "give_up": give_up}


def choosing_over(run: Any, probe: float, setups: int) -> bool:
    """Whether another round of `setups` probes would run past the choosing's end."""
    return on() and run.elapsed() + probe * math.ceil(setups / max(1, run.workers)) > of(run).choose_end
