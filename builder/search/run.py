"""The outer loop (PLAN.md §5.1) and the final result.

1. Compile the request; enumerate every legal skeleton (shortlisting main skills by a quick DPS
   screen when the request names none).
2. Probe every skeleton across the worker pool; halve the field and continue the survivors until
   a few remain.
3. Spend the remaining time on the best K, several workers each (different seeds, kicks).
4. Finalize the best build on Full DPS, export it, reload the code to verify it, and check every
   requirement line by line. Anything failing makes the result infeasible, with the reason.
"""

from __future__ import annotations

import json
import copy
import math
import os
import re
import sys
import time
from collections.abc import Callable
from typing import Any

from builder import clock
from builder.search import tail_costs  # (FINALIZE5: the required tail's measured costs)
from builder.search import known_build  # (UI10: the starting build's score, bounded and reused)
from builder.search import coarse_fill  # (SEARCHB34: the coarse pass first, then the fine pass)
from builder.search import quick_turn, turn_plan  # (U330 A and B: every stage gets its turn in the time asked; OFF)
from builder.search import fit_order, quick_waves  # (U330 J and I: which setups get a quick turn, and how many; OFF)
from builder.search import share_finds  # (U330 G: the engines of one setup share what they find; OFF)
from builder.search import probe_drop  # (U330 E: a setup that isn't ready at half its probe gives its place away; OFF)
from builder.search import both_halves  # (MISSING6, U104: a balanced search's boss side and map side)
from builder.data import unique_versions
from builder.data.trade import TradeClient
from builder.pob import codes
from builder.pob.pool import DIED, EnginePool, GaveUp, WorkerError, default_workers, out_of_memory
from builder.report.checklist import checklist
from builder.report.shopping import shopping_list
from builder.request.constraints import fmt, fmt_against
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.gear import OWNED, SEED_LABELS  # (SEARCHB3: the user's own items, listed apart from the budget)
from builder.search.objective import (PACK_SIZE, SUSTAIN_FLOOR, SUSTAIN_LEFT_OUT, boss_recovery, goal_value, number, rank_key,
                                      shortfall, sustain)
from builder.search import required_items  # (SEARCHD3)
from builder.search import afford  # (ITEMS30)
from builder.search import missing9  # (O10)
from builder.search import granted_sources  # (U270: the last check of a delivered build)
from builder.search import screen_order
from builder.search import screen_rank  # (SEARCHD12)
from builder.search import stage_log  # (U330: where a search's time goes; OFF)
from builder.search import djinn_main  # (SEARCHB49: a djinn's Command a request names)
from builder.search import involvement as involvement_mod  # (SEARCH71: the named main's share)
from builder.search import advice as advice_mod  # (ADVICE1: alternative advice past the named-main rule)
from builder.search.skeletons import (SCREEN_HELD, NoMainSkill, Skeleton, candidate_skills, central_hold, central_of, dear_candidates, enumerate_skeletons, granted_by_request, granted_candidates, granted_words,
                                      lazy_twins, triggered_held_names, weapon_archetypes)
from builder.search import unfinished
from builder.search.state import merge_unloadable, recalc_failed_row, unloadable_row  # (SEARCH73, A67-105; PARSE2)
from builder.search import side_engines  # (PERF192: finalize's idle engines)
from builder.search import partial_build, play_state, screen_first  # (SEARCHB46: a found build is always delivered)
from builder.search import finish_search  # (SEARCHB47: the finish's idle engines search on, then finish)
from builder.search import verdict  # (SEARCHB50: which of the search's problem lines are reasons)
from builder.search import trial_pick  # (SEARCHB47: how trials rank, which are finished, required skills used)
from builder.search import coarse  # (SEARCHB18: POE2_SEARCH_COARSE_FLOORS, the coarse-to-fine floors)
from builder.search.jewels import final_round_on  # (JEWEL7: the finishing jewel round's time, plan)
from builder.pob import data10  # (REL11: one overlay for the whole search, data10.held())

FINALIZE_SHARE = 0.12
def error_text(error: object, limit: int | None = None) -> str:
    """(SEARCH69; COV76's bt1 (c) via the manager 9 Dec 05:37) An error for a note: its FIRST line (a Lua error's own
    message) with its LAST (the dispatcher frame a Lua traceback ends on); a Python traceback's last line alone (the
    exception). Before, only the last line was kept: "finalizing failed once:
    bridge.lua:10353" (bridge_dispatch's xpcall frame) lost the Lua message, so the failure couldn't be diagnosed."""
    lines = [line.strip() for line in str(error).strip().splitlines() if line.strip()]
    if not lines:
        return ""
    if lines[0].startswith("Traceback"):
        return lines[-1][:limit] if limit else lines[-1]  # (a Python traceback: its last line is the exception)
    first, last = lines[0], lines[-1]
    text = last if first == last else f"{first} ... {last}"
    return text[:limit] if limit else text


def sustain_only_note(failing: list[str]) -> str | None:
    """A build short only on skill-cost sustain says what that share leaves out, never a silent rejection (the user, 12
    Nov: "regen is not the only source of recovery, not by a longshot"; SEARCH9)."""
    if failing != ["Skill costs sustained"]:
        return None
    return ("the build is short only on skill-cost sustain, and that share leaves out " + SUSTAIN_LEFT_OUT
            + ": if the build has one of those, it may sustain its costs in play")


RECOVERY_NOTE = ("Life, Energy Shield and Mana regeneration, leech, on-hit recovery, flasks (at the rate a boss fight refills "
                 "them), recoup and gains on Block, Life / Mana from kills, Remnants, charms and events (at the build's own "
                 "rates), less skill costs, against the boss's damage per second after mitigation (PoB's boss "
                 "preset: its hits that land, after evade and block, which red-flash hits ignore; less Deflection, LOW against "
                 "red-flash hits). Mana counts only for damage Mind over Matter sends to "
                 "it; Energy Shield recharge at the share of the fight it runs between the boss's landed hits (each "
                 "restarts its delay, as does the damage over time a hit leaves and the build's own damage: its steady damage "
                 "over time stops it, Heartbound Loop's damage on each minion death restarts it; MEDIUM); Life recharge "
                 "(Eternal Youth, Tetzlapokal's Desire) at the same share")


def recovery_text(recovery: dict) -> str:
    if recovery["incoming"] <= 0:
        return "the boss's hits never land"
    parts = ", ".join(f"{pool} {value:,.0f}/s" for pool, value in recovery["parts"].items() if value > 0) or "none"
    text = f"{min(recovery['share'], 9.99):.0%} ({recovery['recovery']:,.0f}/s of {recovery['incoming']:,.0f}/s; {parts})"
    if recovery.get("recharging"):
        text += f"; Energy Shield recharge runs {recovery['recharging']:.0%} of the fight"
    if recovery.get("life_recharging"):
        text += f"; Life recharge runs {recovery['life_recharging']:.0%} of the fight"
    for pool in recovery.get("recharge_stopped") or []:  # (SEARCH15, A28-2: the build's own damage over time)
        text += f"; {pool} recharge never starts: the build's own damage over time keeps resetting its delay"
    if recovery.get("deflect"):  # (MECHC5: Deflection against red-flash hits is LOW, #78)
        text += f"; without Deflection {min(recovery['no_deflect_share'], 9.99):.0%}"
    if recovery.get("life_reserved_open") is not None:  # (MECHC32: Widow's Reign, objective.life_reserved_open)
        text += (f"; Life recovery counted {recovery['life_reserved_open']:.0%} of the fight (damage reserves Life until "
                 "a damage-free window: Widow's Reign)")
    if "biggest_share" in recovery:  # (MECHC32: the manager's 03:28 ruling, the biggest-hit row; boss_hits.biggest_reading)
        from builder.search.boss_hits import BIGGEST_LABEL
        text += f"; {BIGGEST_LABEL}:{min(recovery['biggest_share'], 9.99):.0%}"
    if recovery.get("corrupted_blood", 0) > 0:  # (MECHD35, AUDIT78 A67-139: 1.0's Corrupted Blood on you, LOW, visible)
        text += (f"; ASSUMPTION (LOW): the boss's damage taken includes {recovery['corrupted_blood_how']}"
                 + (f"; without that Life loss (the 0.5 rules count none; also the reading if a hit inflicts little): "
                    f"{min(recovery['no_blood_share'], 9.99):.0%}" if "no_blood_share" in recovery else ""))
    return text
FINALIZE_MAX = 60.0
# What finalize does after its polish (export, reload check, blind spots, facts): 3-10 s in the gate runs of 8 Nov, so
# the polish ends this much before the run's time is up and the whole run fits the time the user gave it
FINALIZE_WRAP = 10.0
# (SEARCH69; COV78's bt01 F4 via the manager 9 Dec 05:37: a 600 s run took 948.5 s, 58% over) FINALIZE_WRAP's "3-10 s" is
# from 8 Nov; finalize has since grown an untimed tail after its polish: the open-socket fill (up to FILL_SECONDS past
# it), presses, uptimes, the finish passes, the play guide and export, the reload check and the reapply check. Measured
# (TimedTrace, gate POE2T16916, 2b75d --work 610 s): finalize 167 s of work, the polish window's ~60 s of it; the tail
# ~107 s (fill 28, presses 12, finish passes 35, export 5, reapply 31). The plan reserves FINALIZE_TAIL_SHARE of the run,
# at most FINALIZE_TAIL_MAX, out of the SEARCH's time (the polish keeps its window), so a run ends near the seconds asked.
# A time budget (LOW), not a game number; POE2_SEARCH_FINALIZE_TAIL=0 is the old plan
FINALIZE_TAIL_SHARE = 0.18
FINALIZE_TAIL_MAX = 150.0


# (FINALIZE3; UIBREAK3 F41, the manager's ruling 11 Dec 10:27 (a)) finalize's HARD END: the user's time plus a grace of
# FINALIZE_GRACE_SHARE of it, at least FINALIZE_GRACE_MIN. A 120 s run on 1 worker finalized for 438-1,551 s past its
# search (POE2T20708 / 20709 / 20716: the filler and bare fills, gem levels, finish passes, the reapply check have no
# window). finalize_task gets the seconds left to it at dispatch (`hard_end`) and inner.FinalizeClock gates its untimed
# steps on it: a cut step is named in "Not finished"; an overcount guard is never skipped silently. Time budgets (LOW),
# not game numbers. POE2_SEARCH_FINALIZE_HARD=0: no hard end (before); none under the gates' CPU clock.
FINALIZE_GRACE_SHARE = 0.10
FINALIZE_GRACE_MIN = 30.0


def busy_note(final: Any) -> str | None:
    """(PERF192) What the player reads when a busy PC made the finish longer (inner.finish_clock): BUSY_TOLD seconds or more."""
    busy = number(final.get("busy_seconds")) if isinstance(final, dict) else 0.0
    if busy < BUSY_TOLD:
        return None
    return f"Your PC was busy during the finish, so it took {busy:.0f} s longer than planned instead of skipping steps."


BUSY_TOLD = 30.0  # (seconds; the finish's least grace, FINALIZE_GRACE_MIN)
PAUSED_TOLD = 10.0  # (seconds)


def paused_note(seconds: float) -> str | None:
    """What the player reads when the search's processes stood still (builder.clock leaves that time out of every limit, so the search
    got all of its own): by the wall clock it ended that much later."""
    if seconds < PAUSED_TOLD:
        return None
    return (f"The search stood still for {seconds:.0f} s (it was paused, or the PC slept). That time isn't counted: it still had all the "
            "time you gave it.")

# (SEARCHB51; AUDIT112's A67-588, the manager 25 Dec 17:16) What the page says of a finish that ended LATE_TOLD seconds or more
# after the time asked. The steps that fill what is empty may run past it, and they are named as the reason where they took at
# least as long as the run is late: without them it would have ended in time. FILL_ROWS: their rows in finalize's trace.
LATE_TOLD = 5.0
FILL_ROWS = ("unspent points", "quick point fill", "ascendancy points", "empty jewel sockets", "bare supports", "bare gear",
             "light supports", "coarse fill", "open sockets", "fillers", "late fill")


def late_finish(late: float, trace: Any, busy: Any = 0.0) -> str | None:
    """(LATE_TOLD's note) The page's sentence for a run that ended `late` seconds after its time, from finalize's `trace` rows
    ([label, score, work s, wall s, evaluations], the seconds since the finish began). (AUDIT112, A67-660) No reason beside a PC that
    was `busy` for BUSY_TOLD seconds: busy_note gives that one; and the fills are named as tried, some may have stayed empty."""
    if late < LATE_TOLD:
        return None
    rows = [row for row in trace or [] if isinstance(row, list) and len(row) > 3]
    filling = sum(max(0.0, number(row[3]) - number(before[3])) for before, row in zip([[0] * 4, *rows], rows)
                  if str(row[0]).startswith(FILL_ROWS))
    return (f"Finishing took {late:.0f} s longer than you asked"
            + (", to fill empty slots, supports and passives." if filling >= late and number(busy) < BUSY_TOLD else "."))


def finalize_costs_args(run: "Run", quick: bool) -> dict:
    """(FINALIZE5, A67-180) finalize_task's measured costs: `tail` (the plan's required tail), `fill_cost` (the quick
    fill's) and `opening` (the steps before the spend), from tail_costs at the run's workers ({} for a quick retry, or
    the switch off)."""
    if quick or not tail_costs.on():
        return {}
    c = tail_costs.costs(getattr(run, "workers", 1) or 1, measured=not getattr(run, "cpu_clock", False))
    return {"tail": getattr(run, "required_tail_seconds", 0.0), "fill_cost": c["quick fill"], "opening": c["opening"],
            # (the 00:44 ruling's light windows; FINALIZE6: every required step's light form, inner.owed's look-ahead)
            "light": {**{k: c[k] for k in tail_costs.STEPS}, "audit index": c["audit index"],
                      "why items": c["why items"], "reapply fresh": c["reapply fresh"],  # (FINALIZE7: their look-ahead cuts)
                      "confirm pass": c["confirm pass"]}}  # (FINALIZE9: the finish's confirm pass, its median)


# (PERF186 row 3; the manager 18 Dec 09:19: "each phase ends on its own deadline") a search task's wall time runs past
# the seconds it is asked for by its close-out: the step running at the deadline ends at its next check, then the best
# state is put back, kept feasible and its required items checked (Search.run), and the summary and state are made.
# POE2T32786 (run1, 900 s, 3 workers): probes 60 s -> 60.7-76.3 s, focus 43.9 s -> 46.1-69.0 s, 18.8 s -> 31.7-33.7 s.
# The focus rounds' seconds leave the last round's close-out (its slowest task's wall less its seconds, the next round
# reads it); the last focus round's overrun is what took the finish's time. POE2_SEARCH_TASK_CLOSE=0: off (before).
TASK_CLOSE = os.environ.get("POE2_SEARCH_TASK_CLOSE", "1") != "0"
# (PERF188 row 1; SEARCHB39's POE2T35041: run1fixed, 900 s, 3 workers) the SLOWEST close-out was a single probe task's
# ascendancy step running 127.65 s past its deadline (the other two: 2.05 / 2.59 s); ~131 s then came off each focus
# round, which left both under 5 s, so neither ran (ON x0.3 of OFF's DPS). One task's step overrun says little
# about the next round's tasks (it is that step's own leak, named in the task's "overrun"): the round's reading is now the
# MEDIAN close-out of its tasks (TASK_CLOSE_MEDIAN), and what comes off a focus round is at most TASK_CLOSE_SHARE of its
# seconds, so the fine pass always keeps most of its time; what a round still runs over comes off the next round's seconds
# (they are read from the stage's end) and, after the last, from finalize's hard end. 0.25 is a time budget (LOW).
# POE2_SEARCH_TASK_CLOSE_MEDIAN=0: the slowest again; POE2_SEARCH_TASK_CLOSE_SHARE=1: no cap (both: PERF186's rule).
TASK_CLOSE_MEDIAN = os.environ.get("POE2_SEARCH_TASK_CLOSE_MEDIAN", "1") != "0"
TASK_CLOSE_SHARE = float(os.environ.get("POE2_SEARCH_TASK_CLOSE_SHARE", "0.25"))


def task_close(tasks: list[tuple[str, dict]], raw: list[Any], last: float) -> float:
    """The close-out of a round's search tasks (wall seconds less the seconds asked): their median (TASK_CLOSE_MEDIAN;
    else the slowest), or `last` when the round held no timed search task (a warm-up, a screen)."""
    closes = sorted(float(r["wall"]) - float(t[1]["seconds"]) for t, r in zip(tasks, raw)
                    if isinstance(r, dict) and isinstance(r.get("wall"), (int, float))
                    and isinstance(t[1].get("seconds"), (int, float))
                    and "optimize_task" in (str(t[0]).rsplit(":", 1)[-1], str(t[1].get("target", "")).rsplit(":", 1)[-1]))
    if not closes:
        return last
    if not TASK_CLOSE_MEDIAN:
        return max(0.0, closes[-1])
    half = len(closes) // 2
    return max(0.0, closes[half] if len(closes) % 2 else (closes[half - 1] + closes[half]) / 2)


def close_cut(close: float, seconds: float) -> float:
    """(PERF188 row 1) The seconds a focus round's close-out takes off the `seconds` it has: the close-out, at most
    TASK_CLOSE_SHARE of them (and never below 5 s left, PERF186's floor)."""
    return min(close, TASK_CLOSE_SHARE * seconds, max(0.0, seconds - 5.0))


def finalize_hard_seconds(seconds: float, elapsed: float, cpu_clock: bool = False) -> float | None:
    """(FINALIZE3, F41) The seconds finalize has left to its hard end, at dispatch (never below 0), or None (off)."""
    if cpu_clock or os.environ.get("POE2_SEARCH_FINALIZE_HARD", "1") == "0":
        return None
    grace = max(FINALIZE_GRACE_MIN, FINALIZE_GRACE_SHARE * max(0.0, seconds))
    return max(0.0, seconds + grace - elapsed)


def finalize_tail_seconds(seconds: float, on: bool | None = None) -> float:
    """(SEARCH69) The seconds the plan keeps back from the search for finalize's untimed tail (FINALIZE_TAIL_SHARE)."""
    on = os.environ.get("POE2_SEARCH_FINALIZE_TAIL", "0") != "0" if on is None else on
    return min(FINALIZE_TAIL_MAX, FINALIZE_TAIL_SHARE * max(0.0, seconds)) if on else 0.0

# (SEARCH71; the manager 9 Dec 19:53: SEARCHT1's finalize tree pass, wired) finalize's tree pass (inner.tree_pass_round:
# Tree.grow on the finished build, up to 3 times while it gains; inner.finalize_tree_seconds: 20% of the run, at most 150 s;
# POE2_SEARCH_FINALIZE_TREE=0 off) gets its own reserve in the plan, and the steps after it (relevel, the support fill,
# presses, finish passes, export, reapply) run on a bigger tree: FINALIZE_TREE_LATER more seconds for them (the manager's
# 30-60 s; a time budget, LOW, not measured yet: the 2b75b gate pair's TimedTrace reads it). THE USER's time rule: both
# come out of the search's time, so a run still ends near the seconds asked
FINALIZE_TREE_LATER = 45.0


def scatter_helpers(run: "Run", busy: int, quick: bool, tree_pass: float, best: dict) -> tuple[dict | None, list]:
    """(SEARCH72; SEARCHT1's idea B, scratch/searcht1/run_tree_pass_scatter.patch in tree-r10's folder, the manager 9 Dec
    21:23) (the pipe spec for the best finalist's finalize_task, the helper tasks) for the pool's workers `busy` leaves
    idle (the finalists and the seed's floor), or (None, []): a quick (retry / cancelled) finalize, no tree pass, no idle
    worker, POE2_SEARCH_FINALIZE_SCATTER off (inner.finalize_scatter_spec's None), or an inner.py without tree-r10's
    456fef345 (finalize_scatter_spec / finalize_helper_task / finalize_task's `scatter`): guarded, so until tree-r10 lands
    this is exactly as before."""
    from builder.search import inner as inner_module

    spec_fn = getattr(inner_module, "finalize_scatter_spec", None)
    idle = getattr(run, "workers", 1) - busy
    if spec_fn is None or quick or tree_pass <= 0 or idle < 1:
        return None, []
    spec = spec_fn(idle)
    if not spec:
        return None, []
    task = ("builder.search.inner:finalize_helper_task", {"payload": run.payload, "skeleton": best["skeleton"], **spec})
    return spec, [task] * int(spec["helpers"])


# (SEARCH72; the 2b75d regression: SEARCH69's FINALIZE_TAIL keeps back finalize_tail_seconds + late_steps_seconds, 110 +
# 90 s of a 610 s run, and the tree pass 122 + 45 s more, so at HEAD a 610 s run's search gets ~93 s after the pool's
# ~90 s start: its tasks never reach gear (POE2T16962: 4,487 against 46,702 with SEARCH69's switches off). THE USER's
# rule (memory search-uses-full-time, the manager's ruling 10 Dec 05:17): the request's time is the budget, runs don't end
# past it, finalize mustn't starve the search; decided by gates between two arms:
# - arm A, POE2_SEARCH_LATE_RESERVE=0: late_steps_seconds isn't kept back (Gear.late_fill's 60 s runs only on an empty
#   or white slot, which EMPTY_GEAR_FIRST and Gear.bare_fill now cover; the late support fill's 30 s);
# - arm B, POE2_SEARCH_FINALIZE_FRACTION=f: finalize's whole reserve is at most f of the run: the tail (with the late
#   steps) and the tree pass are scaled down together (the polish, regrow and complement keep theirs), and at finalize the
#   tree pass also takes any time the search left unspent. f is a time budget (LOW), set by the gates.
def late_reserve_on() -> bool:
    """(SEARCH72, arm A) "0": the plan keeps no time back for finalize's two late steps."""
    return os.environ.get("POE2_SEARCH_LATE_RESERVE", "1") != "0"


def finalize_fraction() -> float | None:
    """(SEARCH72, arm B) POE2_SEARCH_FINALIZE_FRACTION as a share of the run in (0, 1), or None (off)."""
    try:
        value = float(os.environ.get("POE2_SEARCH_FINALIZE_FRACTION", "") or "nan")
    except ValueError:
        return None
    return value if 0.0 < value < 1.0 else None


def fit_finalize_fraction(seconds: float, finalize: float, tail: float, tree: float) -> tuple[float, float, float]:
    """(SEARCH72, arm B) (tail, tree pass, finalize) with the tail and tree pass scaled by one factor so finalize is at
    most finalize_fraction() of `seconds` (the rest of finalize, the polish's window and the regrow / complement, kept);
    unchanged with the switch off or when it already fits."""
    fraction = finalize_fraction()
    extra = tail + tree
    if fraction is None or extra <= 0:
        return tail, tree, finalize
    room = max(0.0, fraction * max(0.0, seconds) - (finalize - extra))
    if extra <= room:
        return tail, tree, finalize
    k = room / extra
    return tail * k, tree * k, finalize - extra + room


def finalize_tree_reserve(seconds: float) -> tuple[float, float]:
    """(SEARCH71) (the tree pass's seconds, the later steps' extra seconds) for a run of `seconds`: (0, 0) with the pass
    off or too short (inner.finalize_tree_seconds)."""
    from builder.search.inner import finalize_tree_seconds

    tree = finalize_tree_seconds(seconds)
    return tree, (min(FINALIZE_TREE_LATER, tree) if tree > 0 else 0.0)


def made_with_now() -> dict:
    """(SEARCHB30) inner.made_with for a result whose finalize didn't record it."""
    from builder.search.inner import made_with

    return made_with()


# (FINALIZE9; BUILDTEST6 bt14 via the manager 12 Dec 11:14 / 12:06: "scale it with the run") the main group's open-socket
# fill had a FIXED gems.FILL_SECONDS (90 s) whatever the run's length: bt14 (Deadeye Lightning Arrow, 950 s, 3 workers)
# left 2 of the main's 5 sockets empty, "the fill's 90 s ran out". A longer run now gives it MAIN_FILL_SHARE of the asked
# time, at most MAIN_FILL_MAX; the seconds past FILL_SECONDS are planned like the point spend's (out of the search's time,
# so the run still ends near the seconds asked) and handed to finalize_task (`fill`). 600 s and under: no change (90 s).
# LOW, time budgets. POE2_SEARCH_MAIN_FILL_SCALE=0: the fixed 90 s (before)
MAIN_FILL_SHARE = 0.15
MAIN_FILL_MAX = 300.0


def main_fill_extra_seconds(seconds: float) -> float:
    """(FINALIZE9) The main fill's seconds past gems.FILL_SECONDS for a run of `seconds` (0 with the switch off)."""
    if os.environ.get("POE2_SEARCH_MAIN_FILL_SCALE", "1") == "0":
        return 0.0
    from builder.search.gems import FILL_SECONDS

    return max(0.0, min(MAIN_FILL_MAX, MAIN_FILL_SHARE * max(0.0, seconds)) - FILL_SECONDS)


def spend_points_seconds(seconds: float) -> float:
    """(FINALIZE1) finalize's point-spend reserve for a run of `seconds` (inner.spend_points_seconds: none with the tree
    pass on, which spends them itself, or with POE2_SEARCH_SPEND_POINTS=0)."""
    from builder.search.inner import spend_points_seconds as seconds_for

    return seconds_for(seconds)


def late_steps_seconds(polish: float, on: bool | None = None) -> float:
    """(SEARCH70; the manager's ruling 9 Dec 09:54: THE USER's time rule holds, so the reserve includes the new finalize
    steps) The most finalize's two late steps can take past FINALIZE_TAIL_SHARE's measured tail, on a finalize of
    `polish` seconds (the seconds finalize_task gets): Gear.late_fill (SEARCHB16's hook, landed 92bb7986a: min(its
    LATE_FILL_SECONDS 60, LATE_FILL_RATIO x polish), only when a gear slot is empty or white; SEARCHB16 measured a slot
    at 46-62 s, so a run with one takes its cap) and the late support fill (inner.late_support_fill_seconds: min(30, half of polish), only on groups
    the fill never saw). Each switch off reserves nothing. The wider socket fill (SUPPORT_STRICT's batches) stays inside the
    fill's own window (finalize_windows) and needs none. A time budget from the steps' caps (LOW); the 2b75b gate pair
    reads their real cost from TimedTrace."""
    from builder.search import gear as gear_module
    from builder.search import inner as inner_module

    on = os.environ.get("POE2_SEARCH_FINALIZE_TAIL", "0") != "0" if on is None else on
    if not on:
        return 0.0  # (the old plan: FINALIZE_TAIL's switch keeps back neither part)
    total = 0.0
    if gear_module.late_fill_on():
        total += min(gear_module.LATE_FILL_SECONDS, gear_module.LATE_FILL_RATIO * max(0.0, polish))
    if os.environ.get("POE2_SEARCH_LATE_SUPPORT_FILL", "1") != "0":
        total += inner_module.late_support_fill_seconds(polish)
    return total

# (SEARCH35; SEARCHB2's Tree.final_regrow, the manager's 17:48 "YOUR NEXT TOP ITEM": the search never regrew the tree on
# the finished gear, finalize turns the tree rebuild off; SEARCHB2's probe on the delivered builds, every floor met:
# 2b75d x1.39, 2b75b x2.40) finalize's last tree regrow gets its own time, taken from the search: FINAL_REGROW_SHARE of the
# run, at most FINAL_REGROW_MAX (SEARCHB2's probe: 178-240 s on real PoB). LOW, a time budget (on a 600 s gate: 150 s);
# a gate pair measures it. MEASURED LOWER, so OFF by default (POE2_SEARCH_FINAL_REGROW=1 turns it on): 2b75b seed 0, 600 s
# (the default run's length too), ON 10,335 vs OFF 38,066 (POE2T5552 / 5553): the regrow runs on one worker while the
# others wait, so its 150 s cost ~28% of the search's task time, the lines' last focus round (where the gear fills) was
# lost, and every line ended with 5-6 empty gear slots
FINAL_REGROW = os.environ.get("POE2_SEARCH_FINAL_REGROW", "0") == "1"
FINAL_REGROW_SHARE = 0.25
FINAL_REGROW_MAX = 240.0
FINAL_REGROW_MIN = 30.0  # (under this, a cleared tree can't grow back: a run under 120 s gets no regrow)
# (SYNERGY6, inner.COMPLEMENTS_AT_FINISH, the manager's 5 Dec 15:43 order) the complement / payoff / chain step once on the
# finished build gets its own time, taken from the search as the final regrow's is: COMPLEMENT_FINISH_SHARE of the run,
# at most COMPLEMENT_FINISH_MAX; none under COMPLEMENT_FINISH_MIN. LOW, a time budget (a 610 s gate: 122 s); its gate pair
# measures it. The final regrow's lesson applies (FINAL_REGROW's note: finalize runs on ONE worker while the others
# wait), so the share is kept under the regrow's; POE2T11197 / 11198 (the step uncut on two finished builds) size it
COMPLEMENT_FINISH_SHARE = 0.2
COMPLEMENT_FINISH_MAX = 240.0
COMPLEMENT_FINISH_MIN = 30.0


def complement_finish_seconds(seconds: float) -> float:
    """(SYNERGY6) finalize's complement-step time for a run of `seconds`: 0 unless POE2_SEARCH_COMPLEMENTS_AT_FINISH is
    on, or when the share is under COMPLEMENT_FINISH_MIN (a short run)."""
    from builder.search.inner import COMPLEMENTS_AT_FINISH

    share = min(COMPLEMENT_FINISH_MAX, COMPLEMENT_FINISH_SHARE * seconds)
    return share if COMPLEMENTS_AT_FINISH and share >= COMPLEMENT_FINISH_MIN else 0.0


def joint_regrow_on() -> bool:
    """(SEARCH36; the manager's 11:50 22 Nov) SEARCHB3's joint move (Tree.joint_regrow, landing via SEARCHB4) switched on:
    POE2_SEARCH_JOINT_REGROW=1, read at call time by Tree.joint_enabled; False while that isn't on main. OFF by default.
    It takes finalize's regrow time as the final regrow does (FINAL_REGROW_SHARE of the run, at most FINAL_REGROW_MAX;
    each regrow step that is on gets that much)."""
    from builder.search.tree import Tree

    enabled = getattr(Tree, "joint_enabled", None)
    return callable(enabled) and hasattr(Tree, "joint_regrow") and bool(enabled())
MIN_PROBE = 15.0
MAX_PROBE = 60.0
# (FINALIZE2; UIBREAK3's F41 via the manager 11 Dec 07:28, THE USER's time rule: a run keeps near the time asked) the probe
# round probes every skeleton for at least MIN_PROBE: a 120 s bt3 run on 1 worker probed 6 skeletons, one after another,
# 130 s of task time (POE2T20708: walls 15.8-27.8 s, mean 21.7 s for 15 s probes, PROBE_OVERRUN 1.45), before any focus or
# finalize. When the round can't fit PROBE_FIT_SHARE of the search's time, only the skeletons that fit are probed (taken
# across main skills, the seed's first) and the rest are named (Run.fit_probes). Time budgets (LOW). Off under the gates'
# CPU clock; POE2_SEARCH_PROBE_FIT=0: every skeleton probed (before). OFF BY DEFAULT ("1" = on): on POE2T20709 (bt3,
# 120 s, 1 worker) it probed 1 of 6 skeletons, unranked (100 DPS against POE2T20708's 169), to save ~90 s of a run whose
# finalize tail alone took ~1,400 s: the overrun is finalize's untimed steps, not the probes (the manager's call)
# (FINALIZE3; the manager's RULING 11 Dec 13:03) ON by default again ("0" = every skeleton probed): fitted at MIN_PROBE
# since 23b843c7b (AUDIT79-OK), it cuts only a round that can't fit even at 15 s probes, so no skeleton that fits is
# dropped; with finalize's hard end in place the probe round was the run's biggest overrun (POE2T20719-20722: 6 x 15 s
# probes walled 228-264 s of a 120 s run on 1 loaded worker). The result names how many were probed and how long
PROBE_FIT = os.environ.get("POE2_SEARCH_PROBE_FIT", "1") != "0"
PROBE_FIT_SHARE = 0.5
PROBE_OVERRUN = 1.45
WARM_NOTE_SECONDS = 10.0  # (FINALIZE5: a warm-up this long is said in the result's notes; LOW, a wording threshold)


# (FINALIZE8; the manager's RULING 12 Dec 09:43, THE USER: DPS first, the search uses the full time) the reserve must
# NEVER take the skeleton tries' time: the reserve's A/B (POE2T20745 / 20746, bt3 300 s on 1 worker, 4 seeds an arm)
# probed 1-2 of 6 skeletons with it and 5 of 6 without, median 206 against 4,048 DPS. So the probe round's length, its
# fit (fit_probes) and the halving rounds read the run's time less finalize's planned time WITHOUT the required tail's
# reserve (tail_costs); the reserve comes out of the focus rounds' time only (they and every later stop read the full
# finalize). When the asked time can't hold both, the required steps run in their light forms past the hard end (the
# manager 12 Dec 00:51) and the Run page's hint (tail_costs.shortest_seconds) asks for the time that holds both.
# POE2_SEARCH_PROBES_FIRST=0: the reserve comes out of the probe round's time too (before)
PROBES_FIRST = os.environ.get("POE2_SEARCH_PROBES_FIRST", "1") != "0"


def probe_finalize(finalize: float, reserve: float) -> float:
    """(FINALIZE8) finalize's planned seconds as the skeleton tries read them: less the required tail's `reserve` with
    PROBES_FIRST (never below 0), else all of it."""
    return max(0.0, finalize - max(0.0, reserve)) if PROBES_FIRST else finalize


# (FINALIZE9; AUDIT90's HOLD A67-211, the manager 12 Dec 11:28) from round 2 the halving rounds stopped at probe_finalize
# + 2 probes while the improvement rounds stop at the FULL finalize, so a halving round could run into the required
# tail's reserve, and finalize then started short: AUDIT90's sim, 300 s / 1 worker / 6 skeletons, ~33 s past the hard end
# after the grace. Round 1 (its length and fit_probes) still reads probe_finalize, as ruled 09:43; ANOTHER halving round
# runs only if its real length (its waves of probes at PROBE_OVERRUN, and its coarse close when more than one skeleton
# goes on) still leaves the FULL finalize (the reserve with it): the halving rounds may take all the improvement time
# (the closing step before finalize sizes itself from what is left: final_close's remaining - finalize), never the
# reserve. PROBES_FIRST=0: the stop before 8a68a379c (finalize + 2 probes).
def halving_stop(finalize: float, probe_final: float, probe: float, survivors: int, workers: int,
                 coarse_on: bool) -> float:
    """(FINALIZE9) The time that must remain for another halving round of `survivors` skeletons to run."""
    if not PROBES_FIRST:
        return probe_final + 2 * probe
    waves = math.ceil(max(1, survivors) / max(1, workers))
    close = coarse.CLOSE_SHARE * probe if coarse_on and survivors > 1 else 0.0
    return finalize + waves * probe * PROBE_OVERRUN + close


def probes_that_fit(search_seconds: float, probe: float, workers: int, count: int) -> int:
    """(FINALIZE2, F41) How many skeletons the first probe round can take in PROBE_FIT_SHARE of `search_seconds`, at
    least one wave of `workers`, at most `count`."""
    waves = max(1, math.floor(PROBE_FIT_SHARE * max(0.0, search_seconds) / (max(probe, 1e-9) * PROBE_OVERRUN)))
    return min(count, waves * max(1, workers))


def spread_by_skill(skeletons: list) -> list:
    """(FINALIZE2, F41) The skeletons in turns across their main skills (each skill's first setup, then each one's
    second, ...), in their own order within a turn: a cut list keeps every main skill it can."""
    turn: dict[str, int] = {}
    keyed = []
    for index, s in enumerate(skeletons):
        n = turn.get(s.main_skill, 0)
        turn[s.main_skill] = n + 1
        keyed.append((n, index, s))
    return [s for _, _, s in sorted(keyed, key=lambda k: k[:2])]
SHORTLIST_SKILLS = 4
SCREEN_CHUNK = 6
# (SEARCH59; SEARCHD10's find via the manager 3 Dec 16:35) under the gates' work / CPU clock the run's clock only moves
# after the skill screen ends (elapsed() is the time handed out), so the screen was never cut at its SCREEN_SHARE and the
# screen ORDER (POE2_SCREEN_RELEVANCE) could not matter in a gate (2b75b s1 182,611.07 and 2b75e s1 980,490.99 both arms).
# With POE2_SEARCH_SCREEN_WORK_CUT=1 a cpu_clock run keeps the setups IN SCREEN ORDER while their summed own work stays
# within workers x SCREEN_SHARE x seconds (what a real-time run's workers screen in their wall share), and stops the
# screen once the finished in-order prefix is past it: deterministic (each setup's work is its own clock's, the cut
# follows the order, not which chunk finished first). OFF by default: open-request gate series under way keep their clock.
SCREEN_WORK_CUT = os.environ.get("POE2_SEARCH_SCREEN_WORK_CUT", "0") == "1"


def screen_cut(chunks: list, budget: float) -> tuple[list, bool]:
    """(SEARCH59) The screen chunks' results kept in order while their entries' summed "work" stays within `budget`
    (the first entry always kept); (the kept chunks, each a list, None for a chunk not reached; True once the finished
    in-order prefix is past the budget, so the rest can be cancelled). A chunk not finished (None) ends the prefix:
    nothing after it is decided yet; a failed chunk (a WorkerError) counts as finished with nothing screened."""
    kept: list = []
    used, past, open_, count = 0.0, False, False, 0
    for chunk in chunks:
        if past or open_:
            kept.append(None)
            continue
        if chunk is None:
            kept.append(None)
            open_ = True  # (undecided: an unfinished chunk ends the prefix)
            continue
        if not isinstance(chunk, list):  # (a chunk whose task failed: finished, nothing screened, as the real-time path)
            kept.append(None)
            continue
        part = []
        for entry in chunk:
            work = max(number(entry.get("work")), 0.0)
            if count and used + work > budget:
                past = True
                break
            used, count = used + work, count + 1
            part.append(entry)
        kept.append(part or None)
    return kept, past
SCREEN_SHARE = 0.25  # most of the run the main-skill screen may take
# Balanced mode: every BOSS_EVERY-th search of a skeleton maximizes boss DPS instead, so the
# hard-hitting builds a balanced search walks away from (attack and movement speed pay twice
# there) are still found. Each goal's searches continue from that goal's best state; the final
# pick ranks every result on the balanced value (PLAN.md §5.5).
BOSS_EVERY = 3
# The focus stage runs in rounds; after each but the last, a line far behind the best on its skeleton and goal starts
# again from the best line's state with a new seed. Gate 4, 8 Nov (POE2T188): a run's five lines ended at 24K, 29K,
# 414K, 414K and 582K, so two fifths of the run went into lines that could never win, and the result swung run to run
FOCUS_ROUNDS = 2
RESTART_BELOW = 0.5  # of the best line's value
# The focus stage scores PoB's Full DPS, as the delivered build is (PLAN.md, Phase 0: main-skill DPS for screening,
# Full DPS for finalists). On main-skill DPS, 2b75b's lines all ended on the same main group at 26-29K, and what
# finalize then measured (x2.4-x8.7 the reference) rested on groups the search never weighed (POE2T189, 8 Nov).
# OFF: one 2b75d run with it on gave x1.77 (lines within 30%, two of them stalled in the second round), against x2.91
# with the restarts alone (POE2T190-191); a Full DPS what-if costs about twice as much. Needs more runs per build
FOCUS_FULL_DPS = False
# (SPEED1, the manager 23 Nov 07:30: proposal 4) Only the LAST focus round scores Full DPS: a multi-fidelity schedule (the
# main skill's DPS, the cheap score, for the probe and round 1; the delivered score where the line ends). Finalize's
# Full DPS supports sweep alone moved 2b75d POE2T6320 by x2.6 and finalize adds x1.22 (median of 99 gate runs) over the
# search's last best, because the search picks supports on the main skill; with the last round on Full DPS that round's
# passes build on the supports the delivered score values. OFF by default (POE2_SEARCH_FULL_LAST=1)
FULL_LAST = os.environ.get("POE2_SEARCH_FULL_LAST", "0") == "1"


def replica_goals(goal: str, count: int) -> list[str | None]:
    """The goal of each of a skeleton's `count` searches: None keeps the request's."""
    if goal != "balanced":
        return [None] * count
    return ["boss" if r % BOSS_EVERY == 1 else None for r in range(count)]


def _score(entry: Any) -> float:
    return entry["score"] if isinstance(entry, dict) and "score" in entry else -math.inf



def _finalize_clock() -> bool:
    """(SEARCH65) inner.FINALIZE_CLOCK, read where the UNSETTLED note says whether the fresh score ran."""
    from builder.search import inner

    return bool(getattr(inner, "FINALIZE_CLOCK", False))


# (FINALIZE12; the manager's Q5, 13 Dec 17:40, restated 15 Dec 21:40: "while delivered and fresh disagree by >5%, show the
# LOWER as the headline, flagged 'unsettled', with both numbers") The rule was a note only: the UNSETTLED note named the
# other readings, but the headline (result["dps"]["full"]) stayed the delivered one, also when a re-settle or the fresh
# score of the same build read lower (an OVERCOUNT in what THE USER sees). Now the lowest of the delivered DPS, its
# re-settles and its fresh score is the headline when it is more than UNSETTLED_HEADLINE_SHARE under the delivered one;
# the delivered number stays in dps["delivered"] and the note. A higher reading leaves the headline as delivered (the
# lower one already is it). POE2_SEARCH_UNSETTLED_HEADLINE=0: the delivered number (before)
UNSETTLED_HEADLINE = os.environ.get("POE2_SEARCH_UNSETTLED_HEADLINE", "1") != "0"
UNSETTLED_HEADLINE_SHARE = 0.05


def unsettled_headline(final: dict) -> tuple[float, float | None]:
    """(FINALIZE12, Q5) The headline DPS and, when it isn't the delivered number, the delivered number."""
    delivered = final["dps"]
    drift = final.get("reapply_drift") or {}
    readings = [x for x in [*(drift.get("after") or []), drift.get("fresh")] if isinstance(x, (int, float))]
    if not UNSETTLED_HEADLINE or not readings or not isinstance(delivered, (int, float)) or delivered <= 0:
        return delivered, None
    low = min(readings)
    if low < delivered * (1.0 - UNSETTLED_HEADLINE_SHARE):
        return low, delivered
    return delivered, None


def shown_dps(final: dict) -> float:
    """(SEARCHB50, FRESH1's D27) The DPS the page shows for a finished build. Every comparison of two finished builds reads it:
    "a run never returns a build worse than the one it was given" weighed the higher reading of an unsettled build, so
    10,000 that settles at 4,000 beat a start of 6,000 and the page showed 4,000."""
    return unsettled_headline(final)[0]


def put_aside_note(finals: list[Any], chosen: int) -> str | None:
    """(inner.FRESH_SHORT) The note on a finished build that read higher than the one delivered until its code was read afresh
    (or it was settled again): put aside for the best one that holds. None without one."""
    if not 0 <= chosen < len(finals) or not isinstance(finals[chosen], dict):
        return None
    shown = shown_dps(finals[chosen])
    fell = [unsettled_headline(f) for i, f in enumerate(finals) if i != chosen and isinstance(f, dict)]
    low, first = max(((low, first) for low, first in fell if first is not None and first > shown), key=lambda r: r[1], default=(0.0, None))
    if first is None:
        return None
    return (f"Another build this run finished read {first:,.0f} DPS at first, but only {low:,.0f} when the same build was read again, "
            f"so it was put aside: the build shown is the best one whose number held ({shown:,.0f}).")


def dps_gate_on_headline(checks: list[dict], gate: float | None, headline: float, pob_full: float | None = None) -> None:
    """(SEEDFIX1; AUDIT97 A67-318, an OVERCOUNT in the verdict) The request's DPS gate is met by the Full DPS headline the
    result shows (unsettled_headline's: Objective.dps with the press rates, uptimes and the tool's models), not PoB's
    raw FullDPS / CombinedDPS, which constraints' dps_check reads: ROLES1's after arm was called "all requirements met"
    on raw 201,055 (Sword Slash counted nonstop at 0 presses) while its headline was 166,530 against 200,000 asked."""
    if not gate or not isinstance(headline, (int, float)):
        return
    for check in checks:
        if check["label"] == "DPS gate":
            raw = "" if pob_full is None else f"; PoB's own FullDPS reads {fmt(pob_full)}"
            check.update(delivered=fmt_against(headline, gate), ok=headline >= gate, have=headline,
                         note="the Full DPS headline (press rates, uptimes and the tool's models)" + raw)


def floors_at_full_uptime(checks: list[dict], penalties: list, stats: dict, floor_deltas: list[dict]) -> None:
    """The request's floors count an effect only at full uptime (the user's rule): finalize's facts are read with every
    part-time effect on (conditions, flasks, ledger shares), so each floor is checked on the worst of those stats and the
    stats with the part-time effects off (floor_deltas, Search.floor_without: the deltas the search's own deficits read).
    A floor met only with a part-time effect on fails here, as it scores short in the search."""
    if not floor_deltas:
        return
    for penalty in penalties:
        on = number(stats.get(penalty.stat))
        worst = min([on, *(on + number(d.get(penalty.stat)) for d in floor_deltas if penalty.stat in d)])
        if worst >= on:
            continue
        requested = f"≥ {fmt(penalty.floor)}"
        for check in checks:
            if check["label"] == penalty.label and check["requested"] == requested:
                check.update(delivered=f"{fmt_against(worst, penalty.floor)} with part-time effects off ({check['delivered']} with them on)",
                             ok=worst >= penalty.floor, have=worst,
                             note="floors count an effect only at full uptime: checked with the effects the build keeps "
                                  "up for part of the fight off")
                break


def same_state_text(xml: str | None) -> str | None:
    """(SPEED2, on loan; the work clock only, POE2_SEARCH_WORK_CLOCK=1, read here because gate4 --work sets it after this
    module is imported) A state's XML as Run.diverge compares it. PoB writes an item's alternative bases in an order LuaJIT
    picks anew in each process (PERF16; replay.table_order_free), so two workers' copies of one build can read as different
    states, and whether a duplicate line gets its kick then changes from run to run (2b75d POE2T7818-7820: the same seed
    kicked different round-1 lines). Off the work clock the comparison stays as it was."""
    if xml and os.environ.get("POE2_SEARCH_WORK_CLOCK", "0") == "1":
        from builder.pob.replay import table_order_free

        return table_order_free(xml)
    return xml


SEED_STRIDE = 1_000_003  # (Run.seed_base: well past every task seed a run makes on its own)

# (SEARCH64; SEARCHB21's find via the manager 5 Dec 17:35: "a search that holds a better build and delivers a worse one
# loses DPS on every build") finalize took ONE state, the run's best by rank_key, so a line whose finish lands short
# (2b75d s2 POE2T10165: in-search best 132,378 with no requirement short; finalized, Movement speed short in one half of
# a two-state cycle, 76,645 delivered) was delivered though the run held other lines. With POE2_SEARCH_FINAL_LINES=N
# (N > 1; OFF = 1 until gated) the N best DISTINCT states the run kept are finalized side by side on the workers
# finalize leaves idle (finalize ran one task, two with a seed's floor, on a pool of 3+), and the build delivered is the
# best of them FINISHED, by the same key as the seed's floor (Run.floor_key: requirements short first, then the goal):
# never below the best finalist, each read by the same finishing steps
# (SEARCHB47 row 1) By default 3 in a run on the real clock, the best of each setup first (trial_pick.finalists), on
# engines the finish left idle: THE USER's Ice Shot request finished one setup on one of 3 engines for 418 of its 716 s.
# The gates' CPU clock charges each task, so it keeps 1 unless the variable says otherwise.
FINAL_LINES = max(1, int(os.environ.get("POE2_SEARCH_FINAL_LINES", "1") or 1))
FINAL_SETUPS = 1 if os.environ.get("POE2_SEARCH_FINAL_LINES") else 3


FAR_MORE = 1.5  # (SEARCHB49, a display bound: how much more damage another finished build needs to be named beside the one delivered)


def final_lines(cpu_clock: bool) -> int:
    """How many builds a run finishes side by side (at most: only on engines the finish leaves idle)."""
    return FINAL_LINES if cpu_clock else max(FINAL_LINES, FINAL_SETUPS)


def final_candidates(seen: list[dict], best: dict, count: int) -> list[dict]:
    """(SEARCH64, FINAL_LINES) The run's best result first, then the best of each other setup, then the next best whose
    states differ from every one taken (same_state_text), up to `count` in all (SEARCHB47: trial_pick.finalists)."""
    return trial_pick.finalists(seen, best, count, same_state_text, near=turn_plan.on())  # (U330 A)


def pick_final(finals: list[Any], key: Callable[[dict], Any]) -> int:
    """(SEARCH64, FINAL_LINES) The index of the finished build to deliver: the best by `key` (lowest) among those that
    finished (not a WorkerError); ties go to the earlier (the run's own ranking). -1 when none finished."""
    best = -1
    for i, final in enumerate(finals):
        if final is None or isinstance(final, WorkerError):
            continue
        if best < 0 or key(final) < key(finals[best]):
            best = i
    return best


def preview_tree_note() -> str | None:
    """(GGG1) On PoB tree 1_0 (builder/pob/tree10.active()) the result says it's planned on GGG's 1.0 PREVIEW tree.
    (GGG2) The same note goes into the result's PoB code (its Notes tab: inner's export, codes.with_note)."""
    from builder.pob import tree10

    return tree10.preview_note()


def assumption_notes(assumptions: list) -> list[str]:
    """The result's notes for its assumptions (Run.result). (SEARCH59; JEWEL14's POE2T0345: a plain-string entry crashed
    here and the gate lost its result) An entry is a dict (label / value / basis / confidence); a plain string, as
    SEARCH46's unsettled-finish note was before inner.finish_note_entry, is kept as its own note rather than crash."""
    notes = []
    for assumption in assumptions:
        if not isinstance(assumption, dict):
            notes.append(f"* {assumption}")
            continue
        notes.append(f"* {assumption.get('label')}: {assumption.get('value')} (assumed, since PoB doesn't model it: "
                     f"{assumption.get('basis')}; confidence: {assumption.get('confidence')}). The PoB code doesn't "
                     "carry this, so PoB itself shows different numbers there.")
    return notes


# (UI10, 22 Dec) what the web page's `should_cancel` answers: the user stops the run, or edited its request, so the next
# search goes on from this one's best build. Any other true answer stops it, as ever
STOP, EDIT = "stop", "edit"
HANDED = "handed over"  # (Run.result_handed's status: a build as the search left it, not finished)
STOPPED_REASON = ("Stopped before any build was found: the search was stopped before it had a build to show, so "
                  "whether the request can be met isn't judged. Run it again and let it finish.")
# (FINALIZE2; UIBREAK3's F39) a run whose time ran out in the skill screen before any setup it screened dealt damage
NOT_FINISHED_REASON = ("Not finished: the search's time ran out while it was still screening main skills ({screened} of "
                       "{of} skill setups screened, none of them dealing damage yet), so it has no build to show and "
                       "whether the request can be met isn't judged. Run it again with a longer search time.")
# (SEARCHB47 row 2; POE2T32173: "every search task failed" was all a player was told)
NO_MEMORY_REASON = ("Not enough memory: this PC ran out of memory for the search's PoB engines, even with one engine at a "
                    "time, so there is no build to show and whether the request can be met isn't judged. An engine needs "
                    "about 1 GB free. Close other programs, then search again.")
# POE2_SEARCH_SCREEN_TIMEOUT (ON; "0" = before: the screen ends at its share and the run says "Infeasible")
SCREEN_TIMEOUT = os.environ.get("POE2_SEARCH_SCREEN_TIMEOUT", "1") != "0"
# POE2_SEARCH_MEMORY_RETRY=0: a search task that runs out of memory fails for good (before SEARCHB47)
MEMORY_RETRY = os.environ.get("POE2_SEARCH_MEMORY_RETRY", "1") != "0"
SCREEN_MORE_MIN = 5.0  # (s, LOW: a time budget) the least extra screen time worth starting


class SearchTreeRefused(RuntimeError):
    """(GGG2; AUDIT75 A67-121) No search on a tree PoB can't build on (builder.data.search_tree_refusal says why)."""


def line_debug(tag: str, results: list[dict], picked: Any = None) -> None:
    """(SEARCHB41 row 2, POE2_SEARCH_COARSE_DEBUG=1) one line per result a round ranks: its line, value, shortfall and
    hard deficits, whether its state was a restart copy, and its main group's coarse row (re-chosen / kept / not yet)."""
    if os.environ.get("POE2_SEARCH_COARSE_DEBUG") != "1":
        return
    for n, result in enumerate(results):
        if not isinstance(result, dict) or result.get("state") is None:
            continue
        state = result["state"]
        rows = [r for r in state.get("coarse_parts") or [] if r.get("kind") == "supports" and r.get("pick")]
        mains = [f"#{r.get('index')} reopened={bool(r.get('reopened'))} {r.get('reopen') or ''}".strip() for r in rows
                 if r.get("reopened") or r.get("reopen")]
        hard = [d.get("label") for d in result.get("deficits") or [] if d.get("hard") is True]
        print("COARSE_DEBUG lines", tag, n, result.get("label"), "goal", result.get("goal"),
              "value", round(float(result.get("search_value", result.get("value", result.get("dps"))) or 0), 2),
              "dps", round(float(result.get("dps") or 0), 1), "short", round(shortfall(result.get("deficits") or []), 6),
              "hard", hard, "restarted", bool(state.get("restarted")), "picked", result is picked,
              "main rows", mains or "none", flush=True)


class Run:
    hands_over = False  # (UI10, 22 Dec; runs.WebRun) an edit ends the search with its best build unfinished: `result_handed`
    waiting: dict = {}  # (UI10, 22 Dec; runs.WebRun) floors being scored on an engine of their own: {name: start_check.Check}
    handed: dict | None = None  # (UI10: `result_handed`'s best, with its state)
    from_seed = False  # (UI10: with_seed loaded the request's code)
    regrow_seconds = 0.0  # (plan: finalize's final tree regrow time)
    complement_seconds = 0.0  # (plan: finalize's complement step time, SYNERGY6)
    pool: Any = None  # (SEARCHB46: the search's engines, ended before a partial build is scored: partial_build.finish)
    screened_build: dict | None = None  # (SEARCHB46: the best setup the skill screen built, partial_build.note_screened)

    def __init__(self, request: BuildRequest, prices: Any = None, workers: int | None = None,
                 seconds: float | None = None, on_event: Callable[[dict], None] | None = None,
                 should_cancel: Callable[[], bool] | None = None, cpu_clock: bool = False,
                 seed_base: int = 0) -> None:
        # (GGG2; AUDIT75 A67-121) every search entry (the web, the CLI's optimize, the queue's and gate scripts' runs) comes
        # through here: a tree the switch names that PoB can't build on refuses plainly, before any engine starts
        from builder.data import search_tree_refusal

        if (why := search_tree_refusal()) is not None:
            raise SearchTreeRefused(why)
        self.request = request
        self.price_table = prices
        self.payload = make_payload(request, prices)
        # A gate that compares code, not PC load (SEARCH19; gate4 --cpu): each worker's task time is its own processor
        # time (inner.use_cpu_clock), and the run's own clock is the task time it has handed out (each wave adds its
        # longest task's seconds), so the plan's shares and the phases are the same on a busy PC as on a quiet one; the
        # wall time grows instead. The result says so (cpu_clock, wall_seconds).
        self.cpu_clock = cpu_clock
        self.handed_out = 0.0
        # Which draws the run's tasks take (SEARCH20; gate4 --seed-base): every task seed moves by SEED_STRIDE x seed_base,
        # so a gate repeated on seed bases 0, 1, 2 takes three independent sets of draws, and the same bases on two commits
        # take the same ones (0: the seeds the search has always used)
        self.seed_base = seed_base
        if cpu_clock:
            self.payload["cpu_clock"] = True  # (inner.CPU_CLOCK)
        self.ctx = Context(self.payload)
        from builder.request.constraints import fold_skill_parts  # (MAINRULE3: a named skill part is its gem, as in ctx)

        folded, part_notes = fold_skill_parts(request, self.ctx.data)
        if part_notes:
            self.request = folded
        self.workers = workers or default_workers()
        self.seconds = seconds if seconds is not None else request.effort_minutes * 60.0
        self.on_event = on_event or (lambda event: None)
        self.should_cancel = should_cancel or (lambda: False)
        self.started, self.paused_before = clock.now(), clock.paused()
        self.notes: list[str] = []
        self.not_central: dict[str, str] = {}  # (MAINRULE3: required skills the screen never tries as the central skill, why)
        self.notes += [issue.message for issue in part_notes]  # (MAINRULE3: a named skill part folded onto its gem, said)
        if note := preview_tree_note():  # (GGG1, the manager 11 Dec 00:20: a 1.0-tree result says so plainly)
            self.notes.append(note)
        # (the manager, 18 Nov 14:50) which league's prices the result rests on, and what's wrong with them, said in it
        league = getattr(prices, "league", None)
        self.notes.append(f"Priced on: {league} (uniques: poe.ninja; exchange goods: "
                          f"{((getattr(prices, 'origin', None) or {}).get('exchange') or {}).get('source', 'poe.ninja')})"
                          if league else "Priced on: no price data (uniques, gems and currency unpriced)")
        self.notes += [f"Prices: {warning}." for warning in getattr(prices, "warnings", None) or []]
        self.notes += afford.required_notes(self.ctx)  # (ITEMS30, D45: said before the search, not only in its Budget row)
        self.notes += afford.unlisted_notes(self.ctx)  # (MISSING10: a support nobody lists in the league)
        extra = getattr(self.request, "extra_passive_points", 0)  # (SEARCH38, R54-7; the manager's ruling 28 Nov: default 1)
        if extra:
            self.notes.append("+1 passive point from the Martyr of the First Edict (free once your league has a Martyr; "
                              "set 0 if it hasn't)" + (f"; {extra} extra passive points counted in all" if extra != 1 else ""))
        else:
            self.notes.append("Passive points: no Martyr of the First Edict point counted (set 1 once your league has a "
                              "Martyr and you have opened the Fortress)")
        from builder.request.schema import weapon_set_points

        if weapon := weapon_set_points(self.request):  # (SEARCH39, RESEARCH56 R56-13; GGG5: the 1.0 rules' default)
            asked = getattr(self.request, "extra_weapon_set_points", None) is not None
            self.notes.append(f"Weapon-set passive points: {weapon} extra counted in each weapon set's allowance, "
                              + ("as you asked" if asked else "Olroth's Boon's, taken by default under the 1.0 rules like "
                                 "the other endgame Expedition Boons (set 0 for a character without it)")
                              + " (Olroth's Boon grants one Weapon Set Passive Skill Point: HIGH; a new character has "
                              "none).")
        self.probes: dict[str, dict] = {}  # skeleton label -> latest result
        self.live: dict[int, dict] = {}  # task index -> latest progress
        self.evals_done = 0
        self.unloadable_gems: dict[str, int] = {}  # (SEARCH73, A67-105: every task's skipped gems, for the result's row)
        self.seed_start: dict | None = None  # the PoB code's own numbers under this request
        self.best: dict | None = None
        self.seen: list[dict] = []  # (SEARCH64, FINAL_LINES: every result with a state, for final_candidates)
        self.final_lines: list[dict] | None = None  # (SEARCH64: each finalist finished, and which one was delivered)
        # (SEARCHD1, the user 24 Nov: partial beats empty, and say what wasn't finished) the run's own stages the deadline
        # cut (builder/search/unfinished.py); the rounds' rows come in the best line's state and finalize's result
        self.unfinished: list[dict] = []

    def task_seed(self, seed: int) -> int:
        """A task's seed in this run's draw set (seed_base)."""
        return seed + SEED_STRIDE * getattr(self, "seed_base", 0)

    # Events ------------------------------------------------------------------------------------

    def emit(self, kind: str, **data: Any) -> None:
        self.on_event({"kind": kind, "t": round(clock.now() - self.started, 2), **data})
        if kind != "progress":  # (U330: the stage log; OFF)
            stage_log.event(kind, **data)

    def elapsed(self) -> float:
        return self.handed_out if getattr(self, "cpu_clock", False) else clock.now() - self.started

    def hand_out(self, tasks: list[tuple[str, dict]], key: str = "seconds") -> None:
        """(cpu_clock) The run's clock moves by a wave's longest task time once the wave is done."""
        if getattr(self, "cpu_clock", False):
            self.handed_out += max((number(t[1].get(key)) for t in tasks), default=0.0)

    def remaining(self) -> float:
        return self.seconds - self.elapsed()

    def paused(self) -> float:
        """Seconds since the search began that its clock left out, because this process stood still."""
        return max(0.0, clock.paused() - getattr(self, "paused_before", 0.0))

    def _progress(self) -> Callable[[int, Any], None]:
        last = [0.0]

        def on_progress(index: int, payload: dict) -> None:
            self.live[index] = payload
            now = clock.now()
            if now - last[0] >= 1.0:
                last[0] = now
                rate = sum(p.get("evals_per_second", 0.0) for p in self.live.values())
                # Searches may run on different goals: the leader is the best on the request's
                top = max(self.live.values(), key=lambda p: (not p["deficits"], self.goal_of(p)))
                self.emit("progress", evals_per_second=round(rate), tasks=len(self.live), leader=top["skeleton"],
                          leader_dps=top["dps"], leader_value=self.goal_of(top), phase=top["phase"],
                          deficits=top["deficits"],
                          evals=self.evals_done + sum(p.get("evals", 0) for p in self.live.values()))
        return on_progress

    refused: list[str] = []  # (SEARCHB48: the setups whose own main skill never appeared, skeletons.NoMainSkill)

    def _record(self, results: list[Any]) -> list[dict]:
        good = []
        for result in results:
            if isinstance(result, WorkerError) and NoMainSkill.__name__ in (said := error_text(result, 300)):
                note = f"A setup was left out: {said.split(f'{NoMainSkill.__name__}: ', 1)[-1]}."  # (SEARCHB48: no fault)
                self.refused = list(dict.fromkeys([*self.refused, note]))
                self.notes += [note] if note not in self.notes else []
                continue
            if isinstance(result, WorkerError):
                self.notes.append(f"a search task failed: {error_text(result, 300)}")
                self.log_failure("a search task failed", result)
                continue
            if result is None:
                continue
            self.pool_alt(result)  # (ADVICE1)
            self.evals_done += result.get("evals", 0)
            merge_unloadable(self.__dict__.setdefault("unloadable_gems", {}), result.get("unloadable_gems"))  # (a stub Run too)
            merge_unloadable(self.__dict__.setdefault("recalc_failed", {}), result.get("recalc_failed"))  # (PARSE2)
            # Every search's result, for comparing a run's lines: where it ended, its main group, the steps that ran
            # past the task's deadline (the hard stop caps them), its wall time, the time its clock left out, each
            # phase's seconds, evaluations and gain, its requirement raises and its reverts; the requirements
            # its build still misses (empty: it met every floor) and their weighted shortfall
            self.emit("task", skeleton=result["label"], dps=result["dps"], value=result.get("value"),
                      deficits=[d["label"] for d in result["deficits"]],
                      shortfall=round(shortfall(result["deficits"]), 6),
                      main=result.get("main_gems"), phases=result.get("overrun", {}),
                      wall=result.get("wall"), left_out=result.get("left_out"), ran=result.get("ran"),
                      timing=result.get("timing"), escalations=result.get("escalations"),
                      reverts=result.get("reverts"), supports=result.get("support_census"),
                      # Block passes started and finished (all blocks before the deadline), and kicks by kind: whether
                      # a task's local search got past its first pass (SEARCH_PLAN.md §2: on 2b75b none did)
                      passes=result.get("passes"), passes_done=result.get("passes_done"), kicks=result.get("kicks"),
                      kicks_kept=result.get("kicks_kept"), kick_kinds=result.get("kick_kinds"),
                      # restores and how far their scores came back from the snapshots' (inner.restore_drift)
                      restore_drift=result.get("restore_drift"), line=result.get("line"),
                      over_budget=result.get("over_budget"),  # (SEARCH8: where the tree first went over its points)
                      gear=result.get("gear"))  # (SEARCH20: empty gear slots, where the gear round resumes, spent)
            if result.get("state") is not None:  # (SEARCH64: the finalists' pool; SEARCHB47: every run's)
                self.seen.append(result)
            if (start := result.get("seed_start")) and (self.seed_start is None or number(start["dps"]) > number(self.seed_start["dps"])):
                self.seed_start = start  # (SEARCHB49: the best of the code's starts, not the first one back)
            # Ranked on the request's goal, whichever the search had; its own goal picks the state
            # its line of searches continues from
            result["search_value"] = result.get("value", result["dps"])
            result["value"] = self.goal_of(result)
            label = result["label"]
            if label not in self.probes or trial_pick.trial_key(result) < trial_pick.trial_key(self.probes[label]):
                self.probes[label] = result
            if self.best is None or trial_pick.trial_key(result) < trial_pick.trial_key(self.best):  # (SEARCHB47)
                self.best = result
                self.emit("best", skeleton=label, dps=result["dps"], clear=result.get("clear"),
                          value=result.get("value"), score=result["score"],
                          deficits=[d["label"] for d in result["deficits"]])
            good.append(result)
        self.live.clear()
        return good

    def pool_alt(self, result: Any) -> None:
        """(ADVICE1) The run's best named-main rule-breaking reading over every task (advice.better), each result once."""
        if not isinstance(result, dict) or not result.get("alt_advice"):
            return
        seen = self.__dict__.setdefault("alt_pooled", set())
        if id(result) in seen:
            return
        seen.add(id(result))
        self.alt_pool = advice_mod.better(getattr(self, "alt_pool", None), result["alt_advice"])

    @staticmethod
    def boss_share(goals: list[str | None]) -> str:
        boss = goals.count("boss")
        return f" ({boss} of them on boss DPS)" if boss else ""

    def lineage(self, result: dict) -> tuple[str, str]:
        return result["label"], result.get("goal") or self.request.objective

    def coarse_round(self, pool: EnginePool, alive: list, replicas: int, goals: list, lines: dict, states: dict,
                     end: float) -> bool:
        """(SEARCHB38, THE USER 18 Dec: "we need a coarse pass that goes thru each part of the build and fills in
        everything ... after that's done, then the fine pass starts ... everything that the fine pass doesn't finish by
        the end of the time limit should still get a note on the results page") The coarse ROUND, before focus round 0:
        one coarse-only task (inner.optimize_task coarse_only) per alive skeleton and distinct goal, from the state its
        replica 0 would start from, running the coarse pass until the line is whole. Its seconds: everything up to the
        focus stage's `end` (the pass ends early once whole; the time limit cuts the FINE pass, never this one, except
        that it can't outrun the focus stage itself: what it leaves open is finalize's coarse fill's and the results
        page's notes, coarse_fill.safety_net_notes). The focus rounds then share what is left. Its result becomes every
        replica's line on that skeleton and goal (replicas would only repeat a deterministic fill). True when it ran."""
        seconds = end - self.elapsed()
        if not alive or seconds <= 5 or self.should_cancel():
            return False
        tasks, owners = [], []
        for i, s in enumerate(alive):
            seen: dict[str, int] = {}
            for r in range(replicas):
                goal = goals[r]
                if (goal or "") in seen:
                    owners[seen[goal or ""]][1].append(r)
                    continue
                state = self.line_state(lines, states, s.label, r, goal)
                if state is None:
                    continue
                seen[goal or ""] = len(tasks)
                owners.append((s.label, [r], goal))
                tasks.append(("builder.search.inner:optimize_task", {
                    "payload": self.payload, "skeleton": s.as_dict(), "seconds": seconds,
                    "seed": self.task_seed(7907 * (r + 1) + i), "state": state, "goal": goal, "full": FOCUS_FULL_DPS,
                    "coarse_only": True}))
        if not tasks:
            return False
        self.emit("status", message=f"Filling every part of the best {len(alive)} skeleton(s) first (the coarse pass, "
                                    f"up to {seconds:.0f}s)")
        started, close = self.elapsed(), getattr(self, "task_close", None)
        raw = self._tasks(pool, tasks)
        if close is not None:  # (a coarse task ends early once whole: its close-out isn't a fine-pass task's, PERF186)
            self.task_close = close
        for (label, reps, goal), result in zip(owners, raw):
            if isinstance(result, dict) and result.get("state") is not None:
                for r in reps:
                    lines[(label, r, goal or "")] = result["state"]
        self.coarse_rows = [*getattr(self, "coarse_rows", []), *(
            {**r["coarse"], "line": r.get("label"), "round": "coarse"}
            for r in raw if isinstance(r, dict) and r.get("coarse"))]
        self.coarse_round_seconds = round(self.elapsed() - started, 2)
        self.keep_states(states, self._record(raw))
        return True

    def keep_states(self, states: dict, results: list[dict]) -> None:
        """Where each (skeleton, goal) line of searches continues: the request's goal from the best
        result on it, any other goal from its own searches' best on that goal."""
        best: dict[tuple[str, str], tuple[tuple[float, float], dict]] = {}
        for result in results:
            short = round(shortfall(result["deficits"]), 6)
            for key, value in {self.lineage(result): result["search_value"],
                               (result["label"], self.request.objective): result["value"]}.items():
                if key not in best or (short, -value) < best[key][0]:
                    best[key] = ((short, -value), result)
        for key, (_, result) in best.items():
            states[key] = result["state"]
        if os.environ.get("POE2_SEARCH_COARSE_DEBUG") == "1":  # (SEARCHB41 row 2: the line ranking)
            picked = {id(r) for _, r in best.values()}
            for result in results:
                line_debug("keep_states", [result], result if id(result) in picked else None)

    def restart_behind(self, lines: dict, tasks: list[tuple[str, dict]], raw: list[Any]) -> int:
        """Lines far behind the best line on their skeleton and goal (infeasible while it isn't, or under RESTART_BELOW
        of its value) continue from that line's state; the best line goes on as it is. Returns how many restarted."""
        ended: dict[tuple[str, str], list[tuple[tuple[float, float], int, dict]]] = {}
        count: dict[str, int] = {}
        for (_, args), result in zip(tasks, raw):
            label = Skeleton(**args["skeleton"]).label
            replica = count.get(label, 0)
            count[label] = replica + 1
            if isinstance(result, dict) and result.get("state") is not None:
                value = result.get("search_value", result.get("value", result["dps"]))
                key = (round(shortfall(result["deficits"]), 6), -value)
                ended.setdefault((label, args.get("goal") or ""), []).append((key, replica, result))
        restarted = 0
        for (label, goal), entries in ended.items():
            entries.sort(key=lambda e: e[0])
            (top_short, top_value), _, top = entries[0]
            for (short, value), replica, _ in entries[1:]:
                if short > top_short or -value < RESTART_BELOW * -top_value:
                    lines[(label, replica, goal)] = share_finds.restarted(top["state"], lines.get((label, replica, goal)))
                    restarted += 1
                    if os.environ.get("POE2_SEARCH_COARSE_DEBUG") == "1":  # (SEARCHB41 row 2)
                        print("COARSE_DEBUG lines restart", label, "replica", replica, "goal", goal, "from the top line",
                              "value", -top_value, "short", top_short, flush=True)
        if restarted:
            self.emit("status", message=f"{restarted} search(es) far behind the best continue from it")
        return restarted

    @staticmethod
    def diverge(tasks: list[tuple[str, dict]]) -> int:
        """A focus task starting from the same state as an earlier one on its skeleton and goal is marked to kick first
        (optimize_task): the search is deterministic from a state until its first kick, which a 235 s round seldom
        reaches, so such tasks repeated each other whatever their seeds (2b75b POE2T656: five round-2 tasks, two
        outcomes; POE2T649: one). Returns how many were marked. (U330 G: engines that begin apart do different things.)"""
        seen: set = set()
        marked = 0
        for _, args in tasks:
            state = args.get("state")
            if not state:
                continue
            key = (Skeleton(**args["skeleton"]).label, args.get("goal") or "", same_state_text(state.get("xml")))
            if key in seen and not state.get("restarted") and not args.get("apart"):
                args["state"] = {**state, "restarted": True}
                marked += 1
            seen.add(key)
        return marked

    @staticmethod
    def keep_lines(lines: dict, tasks: list[tuple[str, dict]], raw: list[Any]) -> None:
        """Each finished task's state, as where its (skeleton, replica, goal) line continues (results come in task
        order; replicas count from 0 within a skeleton, in the order the tasks list them)."""
        count: dict[str, int] = {}
        for (_, args), result in zip(tasks, raw):
            label = Skeleton(**args["skeleton"]).label
            replica = count.get(label, 0)
            count[label] = replica + 1
            if isinstance(result, dict) and result.get("state") is not None:
                lines[(label, replica, args.get("goal") or "")] = result["state"]

    def line_state(self, lines: dict, states: dict, label: str, replica: int, goal: str | None) -> dict | None:
        """Where a replica's search continues: its own line, if it has one on this goal, else the skeleton's best."""
        return lines.get((label, replica, goal or "")) or self.state_for(states, label, goal)

    def state_for(self, states: dict, label: str, goal: str | None) -> dict | None:
        return states.get((label, goal or self.request.objective)) or states.get((label, self.request.objective))

    def goal_of(self, result: dict) -> float:
        """A result's (or progress report's) value on the request's goal (a finished one's at the DPS the page shows)."""
        return goal_value(self.request.objective, shown_dps(result), result.get("clear") or 0.0)

    def _tasks(self, pool: EnginePool, tasks: list[tuple[str, dict]]) -> list[Any]:
        raw = pool.run_tasks(tasks, on_progress=self._progress(), should_cancel=self.should_cancel, **self.memory_retry(
            pool, lambda results: self.best is None and not any(isinstance(r, dict) for r in results)
            or self.remaining() - getattr(self, "probe_finalize", 0.0) > max(number(t[1].get("seconds")) for t in tasks)))
        self.fewer_engines(pool)
        self.hand_out(tasks)
        self.task_close = task_close(tasks, raw, getattr(self, "task_close", 0.0))
        return raw

    def memory_retry(self, pool: Any, wanted: Callable[[list], bool]) -> dict:
        """(SEARCHB47 row 2) run_tasks' `retry` for a search round: a task that ran out of memory gets its second try, on fewer
        engines, while the run has no build at all, or has the time for it (`wanted`). (A test's stand-in pool: none.)"""
        return {"retry": wanted} if MEMORY_RETRY and hasattr(pool, "memory_short") else {}

    def fewer_engines(self, pool: Any) -> None:
        """(SEARCHB47 row 2) After a round: engines ended because this PC ran out of memory leave the search with fewer."""
        left = getattr(pool, "size", self.workers)
        if not getattr(pool, "memory_short", 0) or left >= self.workers or left < 1:
            return
        self.notes.append(f"* Not enough memory for {self.workers} PoB engines at once on this PC: the search went on with "
                          f"{left}, so it did less work in its time. Closing other programs before the next search helps.")
        self.emit("status", message=f"Not enough memory for {self.workers} engines: going on with {left}")
        self.workers = left

    def no_memory(self) -> bool:
        """(SEARCHB47 row 2) Did the run's engines run out of memory?"""
        return bool(getattr(getattr(self, "pool", None), "memory_short", 0))

    def result_no_memory(self, problems: list[str]) -> dict:
        """(SEARCHB47 row 2) The PC ran out of memory before the run had any build: said so, the request not judged."""
        result = self._base("unfinished")
        result["feasible"], result["out_of_memory"] = None, True
        result["reasons"] = [NO_MEMORY_REASON]
        result["stop_context"] = list(problems or [])
        result["unfinished"] = unfinished.rows(self)
        return result

    # Stages ------------------------------------------------------------------------------------

    def skeletons(self, pool: EnginePool) -> tuple[list[Skeleton], list[str]]:
        # (MAINRULE2; THE USER 19 Dec: no main-skill category) the request names no central skill: the screen tries every
        # candidate (the required skills among them) as the central skill, and the required ones are kept and placed as
        # required skills whichever wins. Only a Continue run starts from its result's own central skill (central_of),
        # or a stand-in request object that still sets main_skill (the schema folds a real one into require.skills)
        central = self.request.main_skill or central_of(self.request)
        if central:
            from builder.search.skeletons import NAMED_MAIN_WARNINGS  # (RECHECK7: Hotfix 4's Shroud, TEMPORARY)

            if (warning := NAMED_MAIN_WARNINGS.get(central)) and f"WARNING: {warning}." not in self.notes:
                self.notes.insert(0, f"WARNING: {warning}.")
            return enumerate_skeletons(self.ctx, [central])
        if self.ctx.ascendancy_conflict:  # (MECHR61: nothing to screen: no ascendancy can have all that's required)
            return [], [self.ctx.ascendancy_conflict]
        skills = candidate_skills(self.ctx)
        minion_main = screen_rank.minion_main_wanted(self.request)  # (SEARCHD12; THE USER 9 Dec: a minion-damage main)
        if minion_main:
            skills = [s for s in skills if screen_rank.minion_carrier(self.ctx, s)]
            self.notes.append("Minions are required: the central skill (the one the build is set up around) is chosen "
                              "among minion skills, by the damage their minions deal (THE USER's ruling: a minion-damage build).")
        kinds = screen_rank.main_kinds_wanted(self.request)  # (SEARCHD13, COV80's bt5: Spell / Attack required, no main)
        if kinds:
            kept = screen_rank.kind_filter(self.ctx, skills, kinds)
            if len(kept) < len(skills):
                self.notes.append(f"{' and '.join(k.title() for k in kinds)} required: the central skill (the one the "
                                  f"build is set up around) is chosen among {len(kept)} skills carrying it, so the requirement holds "
                                  "from the first setup.")
            skills = kept
        # (SEARCHB31; BUILDTEST10 F28) a required martial weapon: the free main among the attacks that use it
        wielded = (screen_rank.required_weapon_kinds(self.ctx)
                   if screen_rank.REQUIRED_WEAPON_MAIN and not minion_main and "spell" not in [k.lower() for k in kinds]
                   else [])
        if wielded:
            kept = screen_rank.weapon_filter(self.ctx, skills, wielded)
            if len(kept) < len(skills):
                self.notes.append(f"A required {' and '.join(wielded)}: the central skill (the one the build is set up around) "
                                  f"is chosen among the {len(kept)} attacks that use it, so the weapon's lines pay it off "
                                  "(a spell beside it would leave them unused).")
            skills = kept
        self.emit("status", message=f"Screening {len(skills)} skills as the central skill")
        # (MECHR61: the first that can have every required passive and granted skill, Context.ascendancies)
        ascendancy = self.ctx.ascendancies[0] if self.ctx.ascendancies else None
        screen = []
        required = required_items.required_hand_items(self.ctx)
        for skill in skills:
            archetypes = fit_order.apart(weapon_archetypes(self.ctx, skill)[0])  # (U330 J; off: as they are)
            if ascendancy and required:  # (SEARCHD3) the screen's two setups hold the required hand items where one can
                archetypes = sorted(archetypes, key=lambda a: bool(required_items.unheld(
                    self.ctx, Skeleton(self.ctx.class_of[ascendancy], ascendancy, skill, *a), required)))
            for weapon, sub, offhand in archetypes[:2]:
                if ascendancy:
                    home = fit_order.screen_ascendancy(self.ctx, skill, (weapon, offhand), ascendancy)  # (off: the first one)
                    screen.append(Skeleton(self.ctx.class_of[home], home, skill, weapon, sub, offhand))
        # (SEARCHD7, AUDIT49 A49-7) skills an item base, a unique or a passive grants: their source's setups (two, as a
        # gem's), so the screen sets up the source with the skill
        granted = granted_candidates(self.ctx) if ascendancy else []
        if minion_main:
            granted = [s for s in granted if screen_rank.minion_carrier(self.ctx, s)]
        if kinds:
            granted = [s for s in granted if all(screen_rank.carries(self.ctx, s, k) for k in kinds)]
        elsewhere = []
        for skill in granted:
            found, _ = enumerate_skeletons(self.ctx, [skill])
            mine = fit_order.order(self.ctx, found)[:2] if fit_order.on() else [s for s in found if s.ascendancy == ascendancy][:2]
            screen += mine
            # (SEARCHB50, FRESH1's D94) a skill that only another allowed ascendancy can have (66 of the 182 in a request that
            # ticks none, Shaman's own in an "Acolyte of Chayula or Shaman" one) was never screened: one setup there, after the rest
            elsewhere += [] if mine else found[:1]
        screen += elsewhere
        if granted:
            self.emit("status", message=f"Also screening {len(granted)} skills an item base, a unique or a passive "
                                        "grants")
        # (MAINRULE3, the manager's Q1 decision) each required skill the screen won't try as the central skill, and why:
        # its flag's variant line says so (required_skills_view) instead of a bare "No variant"
        tried = set(skills) | set(granted)
        for name in request_mains(self.request):
            if djinn_main.centre(name) not in tried:
                self.not_central[name] = central_hold(self.ctx, name) or (
                    "your request's other choices (minion damage, Spell / Attack, a required weapon) keep the screen to "
                    "other skills" if (minion_main or kinds or wielded) else "it isn't a skill the screen can set up")
        if required and screen:  # (SLOTS1; THE USER 11 Dec: a required item is part of THE BUILD, not parked in swap)
            screen = self.set_one_screen(screen, required)
        for skill, why in SCREEN_HELD.items():  # (SEARCHD7: a known overcount as a main skill, said in the result)
            if self.ctx.allowed_gem(skill):
                self.notes.append(f"{skill} {why}.")
        if held := triggered_held_names(self.ctx, ascendancy):  # (SEARCHD7: their trigger rate would be a flat guess)
            self.notes.append(f"Not screened as the main skill: {len(held)} triggered skills an item or passive grants "
                              f"({', '.join(held[:6])}{', ...' if len(held) > 6 else ''}): nothing models what triggers "
                              "them yet, so their rate would be a guess; require one to keep it in the build.")
        if dear := dear_candidates(self.ctx):  # (ITEMS30, D45: over the budget, or no price: never set up as if free)
            self.notes.append(afford.screen_note(dear))
        # (SEARCHD8; THE USER 26 Nov, the adaptive-search rule) a time-capped screen screens only its first share: with
        # POE2_SCREEN_RELEVANCE on, setups are drawn by their relevance to the request and the damage the game's tables
        # give their skill (screen_order, screen_prior: game data, a floor share, no repeats); off, the seeded shuffle
        # (SEARCHD12) the draw follows the run's draw set (seed_base: 0 for every run but a gate's --seed-base N, so
        # nothing moves there); before, every gate seed drew the same screen and its 3 seeds were one draw
        # (U330 J: a request that leaves the ascendancy open doesn't ask for the first one's lines, nor for its class's)
        asked = None if fit_order.on() and len(self.ctx.ascendancies) > 1 else ascendancy
        screen, relevance = screen_order.order(screen, lambda s: s.main_skill, self.ctx, asked,
                                               seed=self.task_seed(0),
                                               code=(self.payload.get("request") or {}).get("seed_code"),
                                               weapon_of=lambda s: s.weapon, mixed=not self.cpu_clock)  # (SEARCHB47 row 3)
        if relevance and any(relevance.values()):
            lead = [n for n, v in sorted(relevance.items(), key=lambda x: -x[1])[:5] if v > 0]
            self.notes.append(("The skill screen drew its setups" if screen_order.enabled() else
                               "The skill screen drew every other setup") +
                              " by how much damage the game's data gives their skill and by "
                              "their relevance to your request (its ascendancy, its class's passives, required items and "
                              f"passives, your PoB code; most relevant: {', '.join(lead)}); every skill keeps a share of "
                              "the draw.")
        # (MAINRULE3; POE2T35273, bt03: 9 of 683 setups screened in 480 s, and the required Skeletal Warrior never tried as
        # the central skill: 90 DPS delivered around Lunar Assault) the required skills' setups go first, in the draw's
        # order: a short run still tries every required skill as the central skill before the rest of the draw
        centres = djinn_main.centres(request_mains(self.request))  # (SEARCHB49: a djinn's Command is tried by its djinn)
        mains_wanted = {n.lower() for n in centres}
        # (MISSING11, U208) and a skill that a required passive or unique grants: asked for as much as one required by name
        sourced = {n: of for n, of in granted_by_request(self.ctx).items() if n in granted and n.lower() not in mains_wanted}
        mains_wanted |= {n.lower() for n in sourced}
        screen = ([s for s in screen if s.main_skill.lower() in mains_wanted]
                  + screen_order.damage_first([s for s in screen if s.main_skill.lower() not in mains_wanted],
                                              lambda s: s.main_skill, getattr(self.ctx, "any_gems", None) or self.ctx.gems))
        named = sum(1 for s in screen if s.main_skill.lower() in mains_wanted)
        # (SEARCHB46 row 2) in real time each worker's first setups come back one by one, and their builds are kept
        # (screen_first); the gates' clock keeps its chunks
        live = not self.cpu_clock
        chunks = (screen_first.chunks(screen, named, self.workers, turn_plan.screen_chunk(SCREEN_CHUNK)) if live
                  else [screen[i:i + SCREEN_CHUNK] for i in range(0, len(screen), SCREEN_CHUNK)])
        self.warm_workers(pool)  # (FINALIZE3: the workers' first-task cost before the share starts)
        share = turn_plan.screen_seconds(self, SCREEN_SHARE, bool(mains_wanted))  # (U330 A; off: SCREEN_SHARE of the time)
        deadline = self.elapsed() + share
        work_cut = SCREEN_WORK_CUT and self.cpu_clock  # (SEARCH59: the gates' clock cuts the screen by its own work)
        done: list = [None] * len(chunks)
        budget = self.workers * share
        cut = screen_first.Cut(self, len(chunks), deadline, named=named)

        def finished(index: int, result: Any) -> None:
            done[index] = result

        def screened_live(cut: Any) -> Any:  # (SEARCHB46: the stop's count, and the best setup's build so far)
            def heard(index: int, result: Any) -> None:
                cut.heard(index, result)
                partial_build.note_screened(self, result)
            return heard

        results = pool.run_tasks([("builder.search.inner:screen_task",
                                   {"payload": self.payload, "skeletons": [s.as_dict() for s in chunk],
                                    **({"keep_build": True} if live else {})})
                                  for chunk in chunks],
                                 **({"on_result": finished} if work_cut else
                                    {"on_result": screened_live(cut)} if live else {}),  # (OFF: the call as before)
                                 **self.memory_retry(pool, lambda _: self.elapsed() < deadline),
                                 should_cancel=lambda: self.should_cancel() or (
                                     screen_cut(done, budget)[1] if work_cut else
                                     cut.due() if live and SCREEN_TIMEOUT else self.elapsed() > deadline))
        self.fewer_engines(pool)
        if live and self.elapsed() > deadline + SCREEN_MORE_MIN:  # (the probe round is fitted to the time left)
            self.screen_extended = True
        if work_cut:
            results, _ = screen_cut(results, budget)
        if self.cpu_clock:  # (each chunk's screen takes its seconds_each per setup; the share is what the plan gave it)
            self.handed_out += share

        def rank_all(chunks_done: list) -> dict[str, float]:
            ranked: dict[str, float] = {}
            for chunk in chunks_done:
                if isinstance(chunk, list):
                    for entry in chunk:
                        name = entry["skeleton"]["main_skill"]
                        # (SEARCHD12) by what the main skill adds (screen_rank: "rank"), else the setup's whole value
                        rank = (screen_rank.minion_rank(entry) if minion_main
                                else entry.get("rank", entry.get("value", entry["dps"])))
                        ranked[name] = max(ranked.get(name, 0.0), rank)
            return ranked

        def count(chunks_done: list) -> int:
            return sum(len(chunk) for chunk in chunks_done if isinstance(chunk, list))

        # (FINALIZE2; UIBREAK3's F39 via the manager 11 Dec 07:28) a screen whose share ran out before ANY setup screened
        # dealt damage keeps screening the setups it never reached, in the time the rest of the run can spare
        # (screen_more_until), instead of ending the run at its share with "no allowed skill deals damage"
        if (SCREEN_TIMEOUT and not self.cpu_clock and count(results) < len(screen) and not self.should_cancel()
                and not any(v > 0 for v in rank_all(results).values())):
            until = self.screen_more_until()
            seen_setups = {json.dumps(e["skeleton"], sort_keys=True) for chunk in results if isinstance(chunk, list)
                           for e in chunk}
            rest = [s for s in screen if json.dumps(s.as_dict(), sort_keys=True) not in seen_setups]
            # (SEARCHB46 row 2; THE USER: a partial build beats an empty one) past `until` it goes on for the first
            # damaging setup only (a PoB code's seed gives the run a build without it)
            spare = until - self.elapsed()
            seeded = bool(self.payload["request"].get("seed_code"))
            if rest and (spare > SCREEN_MORE_MIN or not seeded):
                self.emit("status", message=f"No screened skill dealt damage yet: screening the other {len(rest)} "
                                            + (f"setups for up to {spare:.0f}s more" if spare > SCREEN_MORE_MIN else
                                               "setups until one does"))
                rest, own = screen_first.likely_first(self.ctx, rest, mains_wanted)
                wait = until if seeded else min(self.seconds, max(until, self.elapsed()) + screen_first.FIRST_SECONDS)
                more_cut = screen_first.Cut(self, len(rest), until, wait, named=own)
                more = pool.run_tasks([("builder.search.inner:screen_task",
                                        {"payload": self.payload, "skeletons": [s.as_dict()], "keep_build": True})
                                       for s in rest],
                                      on_result=screened_live(more_cut), **self.memory_retry(pool, lambda _: True),
                                      should_cancel=lambda: self.should_cancel() or more_cut.due())
                self.fewer_engines(pool)
                results = list(results) + list(more)
                self.screen_extended = True  # (its time left room for two probes only: fit_probes fits the round to it)
        screened = count(results)
        self.setup_seconds = probe_drop.screened(results)  # (U330 E; {} with it off)
        ranked = rank_all(results)
        shortlist = [name for name, value in sorted(ranked.items(), key=lambda x: -x[1]) if value > 0][:SHORTLIST_SKILLS]
        # (SEARCHB46 row 2) no damaging setup in time, and a skill the request names wasn't reached: the search goes on with it
        # (AUDIT112, 25 Dec: after those, one that a required passive or unique grants)
        unscreened = ([n for n in [*centres, *sourced] if n in tried and n not in ranked][:SHORTLIST_SKILLS]
                      if live and SCREEN_TIMEOUT and not shortlist and not self.should_cancel()
                      and not self.payload["request"].get("seed_code") else [])
        if unscreened:
            shortlist = list(unscreened)
            self.screen_extended = True  # (the probe round is fitted to the time left)
        # (MAINRULE3) the best-screened required skill is searched as the central skill too when none made the shortlist,
        # so the variant watch (advice.py) has readings built around one (THE USER's "flag + variant"); a required skill
        # the screen never reached says so in its flag (Run.not_central), not "tried as the central skill"
        required_ranked = [n for n, v in sorted(ranked.items(), key=lambda x: -x[1])
                           if v > 0 and n.lower() in mains_wanted and n not in sourced]
        # (MISSING11, U208) the best of the granted ones that deal damage of their own (a buff's setup reads what the rest of it deals)
        own = {e["skeleton"]["main_skill"] for chunk in results if isinstance(chunk, list) for e in chunk if (e.get("dps") or 0) > 0}
        brought = [n for n, v in sorted(ranked.items(), key=lambda x: -x[1]) if v > 0 and n in sourced and n in own]
        if shortlist and brought and not any(n in sourced for n in shortlist):
            shortlist.append(brought[0])
            self.notes.append(f"{brought[0]} ({granted_words(brought[0], sourced[brought[0]])}) is also searched as the central skill (the one "
                              "the build is set up around), beside the screen's best.")
        if shortlist and required_ranked and not any(n.lower() in mains_wanted and n not in sourced for n in shortlist):
            shortlist.append(required_ranked[0])
            self.notes.append(f"{required_ranked[0]} (required) is also searched as the central skill (the one the build "
                              "is set up around), beside the screen's best, for its variant.")
        seen_mains = {n.lower() for n in ranked}
        for name in centres:
            if name in tried and name.lower() not in seen_mains and name not in self.not_central and name not in unscreened:
                self.not_central[name] = (f"the skill screen's time ran out before it reached {name} ({screened} of "
                                          f"{len(screen)} setups screened); a longer search time tries it")
        named_ones = [n for n in unscreened if n not in sourced]
        if screened < len(screen):
            self.notes.append(f"The skill screen covered {screened} of {len(screen)} skill setups in its time share; "
                              "a longer search time screens them all.")
            unfinished.note(self, "skill screen", "main skill choice", screened, len(screen), "skill setups",
                            "no setup screened in time dealt damage: the search went on with "
                            + "; ".join([f"{', '.join(named_ones)}, which your request names"] * bool(named_ones)
                                        + [f"{n}, {granted_words(n, sourced[n])}" for n in unscreened if n in sourced]) if unscreened else
                            "the main skill was chosen from the setups screened in time" if shortlist or not SCREEN_TIMEOUT
                            else "time ran out before any setup screened dealt damage, so no main skill was chosen")
        self.payload["screen_shortlist"] = shortlist  # (SEARCHD4: an import's free main skill starts from these too)
        # (MAINRULE5; the manager's 21 Dec 06:26 decision) the required skills the screen read dealing damage: an import
        # gives each its own seeded start (skeletons.free_main_skills' `required`)
        self.payload["screen_required"] = list(required_ranked)
        self.emit("status", message="Shortlisted main skills: " + (", ".join(shortlist) or "none"))
        if not shortlist:
            if SCREEN_TIMEOUT and screened < len(screen) and not self.should_cancel():
                # (FINALIZE2, F39) the request's feasibility isn't judged: result_infeasible gives a "not finished" result
                self.screen_unfinished = {"screened": screened, "of": len(screen)}
            return [], ["no allowed skill deals damage in PoB with the allowed weapons"]
        wanted = self.required_setups()  # (SEARCHB47: first, so a probe round short of time never leaves theirs out)
        return enumerate_skeletons(self.ctx, sorted(shortlist, key=lambda n: n.lower() not in wanted))

    def lazy_twins(self, alive: list[Skeleton], skeletons: list[Skeleton], round_index: int) -> list[Skeleton]:
        """(FIXUP9; the manager 17 Dec 07:46: Arcane Archery's open Bow + Wand row doubled every Bow search, Lightning Arrow
        27 -> 54 setups) After the first probe round only: the lazy pairs' twins (skeletons.lazy_twins: a Bow + Wand with
        the keystone) of the setups that survived it, so each twin is tried beside a Bow setup that earned its place; a
        request naming the pair has them from the start (enumerate_skeletons)."""
        if round_index != 0:
            return []
        twins = lazy_twins(self.ctx, alive, {s.label for s in skeletons})
        if twins:
            self.notes.append(f"Bow + Wand setups (the Arcane Archery keystone) were tried for the {len(twins)} Bow "
                              "setup(s) that survived the first probe round; name a Bow with a weapon off hand, a Wand or "
                              "Arcane Archery in the request to have them from the start.")
        return twins

    def warm_workers(self, pool: Any, purpose: str = "the skill screen") -> None:
        """(FINALIZE3; the slow screen cut) Each worker pays its first-task cost (imports, the payload's Context:
        inner.warm_task) before the skill screen's share is counted: POE2T20718's fresh worker sent its first progress
        16.8 s into its first screen task, a stretch with no cancel check, so a short run's share went on that and a cut
        landed late (POE2T20716: 31 s past the share). The run's total time is the same (the cost was paid inside the
        first chunk before). POE2_SEARCH_SCREEN_WARM=0: no warm-up (before); off under the gates' CPU clock (their share
        is cut by work, SCREEN_WORK_CUT), and for a pool that isn't EnginePool (no `size`: the tests' stubs)."""
        size = getattr(pool, "size", 0)
        if (os.environ.get("POE2_SEARCH_SCREEN_WARM", "1") == "0" or self.cpu_clock or not size
                or self.should_cancel()):
            return
        started = clock.now()
        took = pool.run_tasks([("builder.search.inner:warm_task", {"payload": self.payload})] * size,
                              should_cancel=self.should_cancel)
        self.warmed = True
        # (FINALIZE5: the wall the parent waited, which holds the imports too: warm_task's own seconds start after them)
        self.warm_seconds = clock.now() - started
        seconds = [t for t in took if isinstance(t, (int, float))]
        if seconds:
            self.emit("status", message=f"Workers warmed for {purpose} in {self.warm_seconds:.1f}s")

    def warm_before_plan(self, pool: Any) -> None:
        """(FINALIZE5; POE2T20723, the manager 11 Dec 23:25 (2)) A run that skips the skill screen (a named main skill, a
        seed's) warmed no worker, so each worker's first-task cost (the search modules' imports and the payload's
        Context) landed inside the first probe round, AFTER the plan: POE2T20723 (bt3, 120 s, 1 loaded worker) planned 2
        x 18 s probes at 2.9 s, but the first probe task started 80 s later (its 'ran' stamps: the two tasks walled 25.2
        and 25.9 s, back to back, 51 s; the round ended at 133.7 s), so finalize started with 16 s to its hard end. The
        cost is mostly compiling builder/search/models.py (4.8 MB): 43.5 s of `python -X importtime` here, every
        process, while PYTHONDONTWRITEBYTECODE=1 (the Claude sessions' environment, inherited by the probe server) keeps
        any .pyc from being written. Warmed here, the plan reads the time that is really left, so the probe fit cuts the
        round to fit and finalize keeps its share. Same switch and limits as warm_workers (POE2_SEARCH_SCREEN_WARM=0: no
        warm-up; off under the gates' CPU clock); POE2_SEARCH_WARM_BEFORE_PLAN=0: only the screen warms (before)."""
        if getattr(self, "warmed", False) or os.environ.get("POE2_SEARCH_WARM_BEFORE_PLAN", "1") == "0":
            return
        self.warm_workers(pool, "the probes")
        if getattr(self, "warm_seconds", 0.0) >= WARM_NOTE_SECONDS:
            self.notes.append(f"Starting the PoB workers' search code took {self.warm_seconds:.0f} s of the time asked "
                              "(loading the search modules on a busy PC); the probes and finalize were planned on the "
                              "time left after it.")

    def seeded_past_screen(self, skeletons: list) -> None:
        """(FINALIZE3; AUDIT79 A67-146) A screen that ran out of time with no damaging setup sets screen_unfinished, so the
        early exit says "Not finished" (F39). But a PoB code's seed can still give the run skeletons, and the run goes on:
        a later failure ("every search task failed", "finalizing failed") must then read as itself, not as "the time ran
        out while it was still screening". So the flag goes once skeletons exist, and the screen's row says the main skill
        came from the code (its "screened N of M" count stays true)."""
        if not (skeletons and getattr(self, "screen_unfinished", None)):
            return
        cut = self.screen_unfinished
        self.screen_unfinished = None
        unfinished.note(self, "skill screen", "main skill choice", cut.get("screened", 0), cut.get("of", 0), "skill setups",
                        "time ran out before any setup screened dealt damage; the search went on from your PoB code's "
                        "main skill")

    def screen_more_until(self) -> float:
        """(FINALIZE2, F39) The run time the screen may keep going to when nothing it screened dealt damage: the run's time
        less finalize's planned time and two of the shortest probes (the least the run needs after it to deliver a build;
        plan() reads only the time, so its attributes are set again when the search plans for real)."""
        _, finalize = self.plan(1)
        # (FINALIZE9; AUDIT90 pass 390c, the manager 12 Dec 11:51 (A67-211 wider): 8b7b77b78's probe_finalize here let
        # the extension run into the required tail's reserve before any improvement time exists to absorb it) the
        # extension stops on the FULL finalize, as the halving rounds do (halving_stop); only the improvement rounds give
        # up the reserve
        return self.seconds - finalize - 2 * MIN_PROBE

    def set_one_screen(self, screen: list[Skeleton], required: list) -> list[Skeleton]:
        """(SLOTS1; THE USER 11 Dec 2026: a required Benevolence went to weapon swap "instead of the primary") With no
        main skill named, only setups whose hands hold every required hand item (set 1, or set 2 only where
        required_items.swap_ok allows it) are screened, when any is; the rest go, and the result says how many. None:
        all stay, and the run's problems say which game rule stops them (required_items.choose / no_arrangement)."""
        # (SLOTS2, AUDIT82 A67-170) only the items that must sit in set 1: screen setups have no weapon set 2, so a
        # swap_ok item (ticked, a swap-slot pick, a required skill's source unique) would always read as unheld
        one = [i for i in required if not required_items.swap_ok(self.ctx, i[0], i[1])]
        if not one:
            return screen
        holding = [s for s in screen if not required_items.unheld(self.ctx, s, one)]
        what = ", ".join(f"{name} ({kind})" for name, kind, _ in one)
        if not holding:
            self.notes.append(f"No main skill setup the screen tried holds the required {what} in weapon set 1; the "
                              "closest are screened and the problems below say which rule stops it.")
            return screen
        if len(holding) < len(screen):
            skills = len({s.main_skill for s in holding})
            self.notes.append(f"Required {what}: the screen tried only the {len(holding)} setups ({skills} skills) that hold "
                              f"it in weapon set 1, where the central skill uses it.")
        return holding

    def resolve_seed(self) -> None:
        """The request's PoB code, or the code behind a pasted share link; dropped with a note if
        it's neither."""
        code = self.request.seed_code.strip()
        try:
            codes.decode(code)
        except Exception:
            try:
                from builder.web.app import resolve_code

                code = resolve_code(code)
                codes.decode(code)
            except Exception as error:
                self.notes.append(f"Your PoB code couldn't be read ({str(error)[:120]}); the search started from scratch.")
                code = None
        self.payload["request"]["seed_code"] = code

    def with_seed(self, pool: EnginePool, skeletons: list[Skeleton]) -> list[Skeleton]:
        """Add the PoB code's skeleton (PLAN.md §5.1): its search starts from the code and never
        ends below it."""
        found = pool.run_tasks([("builder.search.inner:seed_task", {"payload": self.payload})])[0]
        if isinstance(found, WorkerError):
            self.notes.append(f"Your PoB code couldn't be loaded ({error_text(found, 200)}); "
                              "the search started from scratch.")
            return skeletons
        if found["skeleton"] is None:
            self.notes.append("The search didn't start from your PoB code: " + "; ".join(found["notes"]) + ".")
            return skeletons
        self.from_seed = True
        seed = Skeleton(**found["skeleton"])
        others = [Skeleton(**s) for s in found.get("others") or []]  # (SEARCHD4: the re-plan's other seeded start)
        self.notes += [f"Your PoB code: {note}." for note in found["notes"]]
        lines = "one line" if not others else f"{1 + len(others)} lines"
        self.emit("status", message=f"Starting {lines} of searches from your PoB code "
                                    f"({', '.join(s.label for s in [seed] + others)})")
        labels = {s.label for s in [seed] + others}
        return [seed] + others + [s for s in skeletons if s.label not in labels]

    def plan(self, count: int) -> tuple[float, float]:
        """(probe seconds, finalize seconds) for `count` skeletons in the time left."""
        if turn_plan.on():  # (U330 A)
            probe, finalize = turn_plan.plan(self, count, MIN_PROBE, MAX_PROBE, PROBE_FIT_SHARE)
            stage_log.event("plan", setups=count, workers=self.workers, left=round(self.remaining(), 1), probe=round(probe, 1),
                            finish=round(finalize, 1))
            return probe, finalize
        finalize = min(FINALIZE_MAX, max(FINALIZE_SHARE * self.seconds, FINALIZE_WRAP + 5.0))
        steps = int(FINAL_REGROW) + int(joint_regrow_on()) + int(final_round_on(getattr(self, "request", None)))  # (SEARCH36: the joint move's time, as the final regrow's; JEWEL7 / JEWEL9: the finishing jewel round's)
        regrow = min(FINAL_REGROW_MAX, FINAL_REGROW_SHARE * self.seconds)
        self.regrow_seconds = steps * regrow if regrow >= FINAL_REGROW_MIN else 0.0  # (a short run: no regrow)
        finalize += self.regrow_seconds  # (finalize's polish, then the final tree regrow: finalize_task's `regrow`)
        self.complement_seconds = complement_finish_seconds(self.seconds)  # (SYNERGY6: finalize_task's `complement`)
        finalize += self.complement_seconds
        # (SEARCH71: SEARCHT1's finalize tree pass, its own share, and the later steps' growth on its bigger tree, which
        # joins the untimed tail below: the polish's window leaves it out)
        self.tree_pass_seconds, tree_later = finalize_tree_reserve(self.seconds)
        finalize += self.tree_pass_seconds
        # (FINALIZE1: finalize's spend of unspent passive points when the tree pass reserves none; its unused part goes
        # to the polish in finalize_task, so the polish's window leaves it out too)
        self.spend_seconds = spend_points_seconds(self.seconds)
        finalize += self.spend_seconds
        self.fill_extra_seconds = main_fill_extra_seconds(self.seconds)  # (FINALIZE9: bt14's main fill, scaled)
        finalize += self.fill_extra_seconds
        # (FINALIZE5; the manager 11 Dec 23:58 (2)) finalize's required tail (one finish pass, the filler fill, the press
        # rates), as tail_costs' shipped seconds (SEARCHB50: never an earlier search's, THE USER 22 Dec), kept out
        # of the search's time for EVERY run, and out of the polish's window below (like the tail's)
        # (FINALIZE6; the manager 12 Dec 00:51: each step's LIGHT form, and never more than half the asked time; a run
        # asked for less than the shortest workable time says so under "Not finished": its required steps beyond the
        # reserve run past the hard end, each in its light form)
        measured = not getattr(self, "cpu_clock", False)
        self.required_tail_seconds = (tail_costs.required_tail_seconds(
            getattr(self, "workers", 1) or 1, measured=measured, run_seconds=self.seconds) if tail_costs.on() else 0.0)
        finalize += self.required_tail_seconds
        if tail_costs.on() and (short := tail_costs.short_note(self.seconds, getattr(self, "workers", 1) or 1,
                                                                measured)):
            unfinished.note(self, "run time", "finalize's required steps", detail=short)
        # (SEARCH69) finalize's untimed tail, kept back from the search's stops (every stop reads `finalize`); the polish's
        # own window leaves it out (finalize_wrap_up's `base`)
        late = (late_steps_seconds(min(FINALIZE_MAX, max(FINALIZE_SHARE * self.seconds, FINALIZE_WRAP + 5.0)))
                if late_reserve_on() else 0.0)  # (SEARCH72: arm A, POE2_SEARCH_LATE_RESERVE=0)
        self.tail_seconds = finalize_tail_seconds(self.seconds) + late + tree_later
        finalize += self.tail_seconds
        # (SEARCH72: arm B, POE2_SEARCH_FINALIZE_FRACTION) the tail and the tree pass scaled together into the fraction
        self.tail_seconds, self.tree_pass_seconds, finalize = fit_finalize_fraction(
            self.seconds, finalize, self.tail_seconds, self.tree_pass_seconds)
        # (FINALIZE8, the manager 12 Dec 09:43: the skeleton tries first) the probe round is sized without the required
        # tail's reserve (probe_finalize); the reserve comes out of the later improvement time
        self.probe_finalize = probe_finalize(finalize, self.required_tail_seconds)
        search = max(self.remaining() - self.probe_finalize, 10.0)
        waves = math.ceil(count / self.workers)
        probe = min(MAX_PROBE, max(MIN_PROBE, 0.4 * search / waves))
        stage_log.event("plan", setups=count, workers=self.workers, left=round(self.remaining(), 1), probe=round(probe, 1),
                        finish=round(finalize, 1), finish_required=round(self.required_tail_seconds, 1),
                        finish_tail=round(self.tail_seconds, 1))  # (U330; OFF)
        return probe, finalize

    def pool_started(self, pool) -> None:
        """The search runs on the engines the pool started: inside the PC queue the pool gets only the PoB slots still free
        (builder/pob/slots.py: 6 at most, shared by every PoE2 run on the PC), so it can start short of the count asked.
        A short pool does less work in the same time; the result says so in a plain note and carries both counts
        (workers_asked, workers), so a gate can void the run (SEARCHB26; the manager 10 Dec 20:07: 17053 / 17055 each ran
        on 1 of 3 engines beside another gate run and lost their A/B silently)."""
        self.pool = pool
        self.workers_asked = self.workers
        self.workers = pool.size
        if pool.size < self.workers_asked:
            why = getattr(pool, "start_error", "")  # (SEARCHB46: an engine that failed to start no longer ends the run)
            self.notes.append(f"* Only {pool.size} of the {self.workers_asked} PoB engines asked for could start: "
                              + (f"the rest failed ({error_text(why, 200)})" if why else "other PoB work on this PC held the rest")
                              + ". This search did less work in its time than a full one, "
                              "so running it again when the PC is less busy may find a better build.")
            self.emit("status", message=f"Short of engines: {pool.size} of {self.workers_asked} started")

    def fit_probes(self, skeletons: list, probe: float, finalize: float) -> tuple[list, float, float]:
        """(FINALIZE2, F41) The skeletons the probe round has time for (probes_that_fit), the plan made again for them;
        those left out are named in the notes and the "Not finished" rows. Unchanged under the CPU clock or the switch off."""
        # (F39 + F41: a screen that went on past its share kept back only two MIN_PROBE for the probes, so the round is
        # fitted after it whatever PROBE_FIT says: POE2T20715, a 300 s free-main run on 1 worker, shortlisted at 208 s
        # and then planned 19 skeletons of at least 15 s each)
        if not (PROBE_FIT or getattr(self, "screen_extended", False)) or getattr(self, "cpu_clock", False):
            return skeletons, probe, finalize
        # (AUDIT79 A67-151 / A67-145: fitted at the MINIMUM probe, not the planned one: a probe round that fits at
        # MIN_PROBE is planned shorter, never cut; the planned probe (longer when time is plenty) cut a 600 s, 6-worker
        # run's 12 skeletons to 6)
        fit = probes_that_fit(self.remaining() - getattr(self, "probe_finalize", finalize), MIN_PROBE, self.workers,
                              len(skeletons))  # (FINALIZE8: without the required tail's reserve)
        if fit >= len(skeletons):
            return skeletons, probe, finalize
        spread = probe_drop.slow_last(spread_by_skill(skeletons), getattr(self, "setup_seconds", {}), MIN_PROBE, self.named_mains())
        kept, left = (lambda ordered: (ordered[:fit], ordered[fit:]))(spread)  # (U330 E; off: the spread as it is)
        self.notes.append(f"The search had time to probe {fit} of {len(skeletons)} skeletons on {self.workers} worker(s) "
                          f"in the time asked; not probed: {', '.join(s.label for s in left)}. A longer search time or "
                          "more workers probes them all.")
        unfinished.note(self, "probes", "skeleton choice", fit, len(skeletons), "skeletons probed",
                        "the build was chosen among the skeletons probed in time")
        self.emit("status", message=f"Time for {fit} of {len(skeletons)} skeletons: probing "
                                    + ", ".join(s.label for s in kept))
        probe, finalize = self.plan(fit)
        self.notes.append(f"Probe round: {fit} of {len(skeletons)} skeletons probed for {probe:.0f} s each.")
        return kept, probe, finalize

    @data10.held()  # (REL11: one patch's data from its first engine to its last)
    @partial_build.never_empty
    def execute(self) -> dict:
        if self.ctx.compiled.errors:
            return self.result_invalid()
        if self.request.seed_code:
            self.resolve_seed()
        if getattr(self.request, "focus", None) is not None:  # (SEARCHD1: optimize one part of the seed build)
            return self.execute_focus()
        if self.request.objective != "boss":
            goal = ("clear speed" if self.request.objective == "mapping"
                    else "the geometric mean of boss DPS and clear speed")
            self.notes.append(f"* This result maximizes {goal}. PoB doesn't model clear speed, so it is an estimate "
                              "(PLAN.md §5.5): monster life cleared per second in a typical map pack, from the main "
                              "skill's damage, area, projectiles, chain, pierce and fork, its use speed and movement "
                              "speed. Treat clear numbers as approximate (confidence: low).")
        self.emit("status", message=f"Starting {self.workers} PoB workers")
        with EnginePool(self.workers) as pool:
            self.emit("status", message=f"{pool.size} workers ready in {pool.startup_seconds:.1f}s")
            self.pool_started(pool)
            # The plan is on the workers the pool has: inside the PC queue it gets only the LuaJIT slots still free (gate
            # 4 boots an engine of its own first, so 5 of 6), and 6 searches on 5 workers ran in two waves, which doubled
            # every stage: a 600 s gate run took about 966 s (8 Nov). (pool_started sets self.workers to pool.size)
            skeletons, problems = self.skeletons(pool)
            if self.payload["request"].get("seed_code"):
                skeletons = self.with_seed(pool, skeletons)
                self.seeded_past_screen(skeletons)  # (FINALIZE3, AUDIT79 A67-146)
            self.emit("skeletons", count=len(skeletons), labels=[s.label for s in skeletons], problems=problems)
            if not skeletons:
                return self.result_infeasible(problems)
            self.warm_before_plan(pool)  # (FINALIZE5: the workers' first-task cost before the plan reads the time)
            probe, finalize = self.plan(len(skeletons))
            waves = quick_waves.on()  # (U330 I: more setups than one quick turn each has room for, and no probes)
            skeletons = fit_order.order(self.ctx, skeletons)  # (U330 J; off: as they are)
            if not waves:
                skeletons, probe, finalize = self.fit_probes(skeletons, probe, finalize)  # (FINALIZE2, F41)
            coarse_on = coarse.on()  # (SEARCHB18)
            closing = coarse.final_seconds(probe) if coarse_on else 0.0

            # Probes, then successive halving while there are more survivors than workers
            states: dict[tuple[str, str], dict] = {}  # (skeleton, goal) -> the state its searches continue from
            # (skeleton, replica, goal) -> where that replica's own line of searches is. Each replica continues its own
            # line, so a run keeps several independent searches to the end: gate 4 showed every replica restarting from
            # the one best probe state, which was nearly unset (2b75b: 218 DPS after the probe), so the whole run took
            # that one state's basin, and the result swung run to run (x0.21-x13.03 on the same code)
            lines: dict[tuple[str, int, str], dict] = {}
            alive = skeletons
            round_index = 0
            # (U330 B: as many setups as get a quick turn anyway need no probe to choose among them; it, if that turn fails)
            unprobed = waves or quick_turn.on() and len(skeletons) <= quick_turn.lines(self.workers)
            turned = (quick_waves if waves else quick_turn).turn(self, pool, alive, states, lines, finalize) if unprobed else None
            if waves and not turned:
                skeletons, probe, finalize = self.fit_probes(skeletons, probe, finalize)
                alive = skeletons
            alive = turned or alive
            while alive and not turned and not self.should_cancel():
                self.more_engines(pool)
                # With fewer skeletons than workers, each gets several searches (different seeds)
                replicas = max(1, self.workers // len(alive))
                goals = replica_goals(self.request.objective, replicas)
                self.emit("status", message=f"Probing {len(alive)} skeleton(s) for {probe:.0f}s"
                                            + (f", {replicas} searches each" if replicas > 1 else "")
                                            + self.boss_share(goals))
                tasks = [("builder.search.inner:optimize_task", {
                    "payload": self.payload, "skeleton": s.as_dict(), "seconds": probe,
                    "seed": self.task_seed(round_index * 1000 + 31 * r + i),
                    "state": self.line_state(lines, states, s.label, r, goals[r % replicas]),
                    "goal": goals[r % replicas],
                    **({"drop": True} if s.label not in {label for label, _ in states}
                       and probe_drop.may_drop(s, alive, self.named_mains()) else {})})  # (U330 E: a setup's first probe)
                    for i, s in enumerate(alive) for r in range(replicas + (i < self.idle_places(len(alive), replicas)))]
                if coarse_fill.probes_on():  # (SEARCHB34: each probe coarse-fills its line at its end)
                    reserve = coarse_fill.probe_reserve(probe, getattr(self, "probe_coarse_seconds", None))
                    for _, args in tasks:
                        args["coarse_probe"] = reserve
                if coarse_on:  # (SEARCHB18: the coarse probes hold no floor)
                    tasks = [coarse.wrap(t, []) for t in tasks]
                best_of: dict[str, dict] = {}
                raw = self._tasks(pool, tasks)
                self.keep_lines(lines, tasks, raw)
                if coarse_fill.probes_on():  # (SEARCHB34: this round's coarse seconds size the next round's reserve)
                    probe_rows = [r["coarse"] for r in raw if isinstance(r, dict) and r.get("coarse")]
                    self.probe_coarse_seconds = [float(r["seconds"]) for r in probe_rows] or None
                    self.coarse_rows = [*getattr(self, "coarse_rows", []), *(
                        {**r["coarse"], "line": r.get("label"), "round": f"probe {round_index}"}
                        for r in raw if isinstance(r, dict) and r.get("coarse"))]
                results = self._record(raw)
                for result in results:
                    if (result["label"] not in best_of
                            or trial_pick.trial_key(result) < trial_pick.trial_key(best_of[result["label"]])):
                        best_of[result["label"]] = result
                self.keep_states(states, results)
                if coarse_on:  # (SEARCHB18: each skeleton's best, its gaps closed where that pays, stands for it)
                    coarse.note_results(self, raw)
                    if len(best_of) > 1:
                        coarse.coarse_close(self, pool, best_of, states, probe)
                ranked = sorted(best_of.values(), key=trial_pick.trial_key)  # (SEARCHB47: not as finished builds)
                ranked = probe_drop.ready_first(ranked, self.named_mains())  # (U330 E)
                for r in ranked:
                    self.emit("probe", skeleton=r["label"], dps=r["dps"], clear=r.get("clear"), value=r.get("value"),
                              score=r["score"], deficits=[d["label"] for d in r["deficits"]])
                keep = max(1, min(len(ranked), quick_turn.lines(self.workers) if quick_turn.on() else max(self.workers // 3, 1)))
                half = math.ceil(len(ranked) / 2)  # (SEARCHB18: coarse: the best of each kind kept too)
                survivors = coarse.guard(ranked, half) if coarse_on else ranked[:half]
                survivors = self.with_required(survivors, ranked)  # (SEARCHB47)
                if (len(ranked) <= max(keep, self.workers)  # (FINALIZE8: the halving rounds are skeleton tries too)
                        or turn_plan.choosing_over(self, probe, len(survivors))  # (U330 A)
                        or self.remaining() < halving_stop(finalize, getattr(self, "probe_finalize", finalize), probe,
                                                           len(survivors), self.workers, coarse_on)):
                    alive = [Skeleton(**r["skeleton"]) for r in self.with_required(ranked[:keep], ranked)]
                    alive += self.lazy_twins(alive, skeletons, round_index)
                    break
                alive = [Skeleton(**r["skeleton"]) for r in survivors]
                alive += self.lazy_twins(alive, skeletons, round_index)
                round_index += 1

            if quick_turn.on() and not unprobed and alive and not self.should_cancel():  # (U330 B: every part of each once,
                # then the choice)
                self.more_engines(pool)
                turned = quick_turn.turn(self, pool, alive, states, lines, finalize)
                alive = turned or alive

            # Focus: the best K skeletons share every worker until it's time to finalize
            improved = False  # (SEARCHB47: whether an improving round ran)
            focus_seconds = self.remaining() - finalize - closing
            if alive and focus_seconds > 5 and not self.should_cancel():
                self.more_engines(pool)
                replicas = max(1, self.workers // len(alive))
                goals = replica_goals(self.request.objective, replicas)
                self.emit("status", message=f"Improving the best {len(alive)} skeleton(s) with {replicas} search(es) each "
                                            f"for {focus_seconds:.0f}s" + self.boss_share(goals))
                rounds = share_finds.rounds(FOCUS_ROUNDS, focus_seconds, replicas)  # (U330 G; OFF: FOCUS_ROUNDS and 0 s)
                exchange = share_finds.last_seconds(focus_seconds, replicas)
                end, tasks = self.elapsed() + focus_seconds - exchange, []
                coarse_round = bool(turned) or (coarse_fill.round_on() and self.coarse_round(
                    pool, alive, replicas, goals, lines, states, end))
                for focus_round in range(rounds):
                    seconds = (end - self.elapsed()) / (rounds - focus_round)
                    # (PERF186 row 3) the round ends on its own deadline: its tasks' close-out, measured last round, comes
                    # off the seconds each is asked to search (POE2T32786: 43.9 s asked, 69 s taken; 18.8 s, 33.7 s)
                    # (PERF188 row 1: at most TASK_CLOSE_SHARE of them, so one slow task can't cancel the fine pass)
                    seconds -= close_cut(getattr(self, "task_close", 0.0), seconds) if TASK_CLOSE else 0.0
                    if seconds <= 5 or self.should_cancel():
                        unfinished.note(self, "search rounds", "the best skeletons", focus_round, rounds, "rounds",
                                        "the last improvement round" + ("s" if rounds - focus_round > 1 else "")
                                        + " didn't run")
                        break
                    if self.more_engines(pool):  # (UI10: a new replica starts from its setup's best state)
                        replicas = max(1, self.workers // len(alive))
                        goals = replica_goals(self.request.objective, replicas)
                    tasks = [("builder.search.inner:optimize_task", {
                        "payload": self.payload, "skeleton": s.as_dict(), "seconds": seconds,
                        "seed": self.task_seed(7919 * (r + 1) + i + 104729 * focus_round),
                        "state": self.line_state(lines, states, s.label, r, goals[r % replicas]), "goal": goals[r % replicas],
                        "full": FOCUS_FULL_DPS or (FULL_LAST and focus_round == rounds - 1),
                        # (SEARCH29: the seeded curse trial, gems.CURSE_SEEDS, once per run: the first focus task only)
                        "curses": focus_round == 0 and i == 0 and r == 0,
                        "last": focus_round == rounds - 1})  # (SEARCH35: inner.LINE_REGROW in the line's last task)
                        for i, s in enumerate(alive)
                        for r in range(replicas + (i < self.idle_places(len(alive), replicas)))]
                    if both_halves.on(self.request):  # (MISSING6, U104: which side each balanced line starts on)
                        # (SEARCHB51: a setup with one more search, on an idle engine, has more of them than `replicas`)
                        sides = both_halves.line_sides(goals, focus_round)
                        for (_, args), r in zip(tasks, (r for i in range(len(alive))
                                                        for r in range(replicas + (i < self.idle_places(len(alive), replicas))))):
                            args["half"] = sides[r % replicas]
                    if coarse_fill.on():  # (SEARCHB34: every line filled whole first; later rounds top up what opened)
                        window = (coarse_fill.planned_seconds(self.seconds, seconds)
                                  if focus_round == 0 and not coarse_round  # (SEARCHB38: the round filled them first)
                                  else coarse_fill.TOPUP_SHARE * seconds)
                        for _, args in tasks:
                            args["coarse"] = window
                    if focus_round == 0:
                        quick_waves.rest(self, tasks, seconds)  # (U330 I; OFF)
                    share_finds.give(tasks)  # (U330 G; OFF)
                    self.diverge(tasks)
                    if coarse_on:  # (SEARCHB18: each line holds the floors its state meets)
                        tasks = [coarse.wrap(t) for t in tasks]
                    raw, improved = self._tasks(pool, tasks), True
                    self.keep_lines(lines, tasks, raw)
                    if coarse_fill.on():  # (SEARCHB34: each line's coarse row, for the result)
                        self.coarse_rows = [*getattr(self, "coarse_rows", []), *(
                            {**r["coarse"], "line": r.get("label"), "round": focus_round}
                            for r in raw if isinstance(r, dict) and r.get("coarse"))]
                    results = self._record(raw)
                    if coarse_on:
                        coarse.note_results(self, raw)
                    self.keep_states(states, results)
                    if focus_round < rounds - 1:
                        self.restart_behind(lines, tasks, raw)
                        if (going := quick_waves.narrowed(self, alive, results)) is not alive:  # (U330 I; OFF)
                            alive, replicas = going, max(1, self.workers // len(going))
                            goals = replica_goals(self.request.objective, replicas)
                share_finds.exchange(self, pool, tasks, lines, states, exchange)  # (U330 G; OFF)

            if coarse_on and self.best is not None and alive and not self.should_cancel():
                # (SEARCHB18: "look harder first": the final lines' floors closed, the delivered line picked among them)
                coarse.final_close(self, pool, tasks, raw,
                                   max(0.0, self.remaining() - finalize))
            if self.best is None:
                return self.result_infeasible(problems + (self.refused or ["every search task failed"]))
            if self.edited():
                return self.result_handed()
            best = self.best
            self.emit("status", message=f"Finalizing {best['label']} on Full DPS")
            final = seed_final = None
            # (SEARCHD1) a seeded run's seed (a pasted code, Continue), finalized beside the best on another worker: the floor
            # it never falls below (the manager, 24 Nov 13:48: "The user should never get back a build worse than the one
            # they gave")
            # (UI10, 21 Dec: and WebRun's more_floors; the result never waits long for either: `finish`)
            floor = self.floor_task() if attempt_floor(self) else None
            floors = {**self.more_floors(), **({"seed": floor} if floor else {})}
            finalize_started = clock.now()
            for attempt in range(2):  # a worker the watchdog replaced gets one retry
                tree_planned = getattr(self, "tree_pass_seconds", 0.0)  # (SEARCH71 / SEARCHT1: the tree pass's reserve)
                spend_planned = getattr(self, "spend_seconds", 0.0)  # (FINALIZE1: the point spend's reserve)
                base = (finalize - self.regrow_seconds - self.complement_seconds - getattr(self, "tail_seconds", 0.0)
                        - tree_planned - spend_planned - getattr(self, "required_tail_seconds", 0.0)  # (FINALIZE5)
                        - getattr(self, "fill_extra_seconds", 0.0))  # (FINALIZE9: the main fill's extra)  # (the polish's own share: plan; SEARCH69: not the tail's; SEARCH71: nor the tree pass's)
                quick = attempt or self.should_cancel()
                regrow = 0.0 if quick else min(self.regrow_seconds, max(0.0, self.remaining() - base))
                complement = (0.0 if quick else  # (SYNERGY6: after the regrow's, from what is left)
                              min(self.complement_seconds, max(0.0, self.remaining() - base - regrow)))
                tree_pass = (0.0 if quick else  # (SEARCH71 / SEARCHT1: after the complement's, from what is left)
                             min(tree_planned, max(0.0, self.remaining() - base - regrow - complement)))
                if not quick and finalize_fraction() is not None and tree_planned > 0:
                    # (SEARCH72, arm B: the tree pass also takes the time the search left unspent, past the tail's)
                    tree_pass = max(tree_pass, self.remaining() - base - regrow - complement
                                    - getattr(self, "tail_seconds", 0.0))
                # (FINALIZE1: after the tree pass's, from what is left: `spend_fit`, the part the polish may take when no
                # point is unspent. The points themselves always get the whole planned window (`spend`): POE2T20704's
                # search overran its 300 s to 755 s, the spend got 0 s and 114 points stayed unspent)
                spend_fit = (0.0 if quick else
                             min(spend_planned, max(0.0, self.remaining() - base - regrow - complement - tree_pass)))
                spend = 0.0 if quick else spend_planned
                polish = 5.0 if quick else max(5.0, min(base, self.remaining() - regrow - complement - tree_pass - spend_fit)
                                               - FINALIZE_WRAP)
                # (SEARCH64, FINAL_LINES: the next best distinct states too, on the workers finalize leaves idle; on the
                # first attempt only: a retry finalizes the best alone, as before)
                spare = max(0, self.workers - 1 - len(floors))
                finalists = (self.finalists(best, min(final_lines(self.cpu_clock), 1 + spare)) if attempt == 0 else [best])
                hard_end = finalize_hard_seconds(self.seconds, self.elapsed(), self.cpu_clock)  # (FINALIZE3, F41)
                hard_end = turn_plan.finish_seconds(self, hard_end)  # (U330 A)
                # (SEARCHB47 row 1, finish_search: the engines the finish leaves idle search on first, then finish)
                further = finish_search.seconds_for(hard_end, self.cpu_clock, quick or coarse_on or spare < 1
                                                    or turn_plan.on())  # (U330 A: the rounds had their time)
                if further:
                    finalists = [finalists[0], *finish_search.targets(finalists, self.required_setups(), spare)]
                    self.emit("status", message=f"{spare} more engine(s) search on for {further:.0f} s, then finish what they find")
                with_floors = floors if attempt == 0 else {}
                # (SEARCH72; SEARCHT1's idea B, run_tree_pass_scatter.patch, the manager 9 Dec 21:23) the workers the
                # finalists and the floor leave idle run finalize's tree-pass helpers (scatter_helpers)
                spec, helpers = scatter_helpers(self, len(finalists) + len(with_floors), quick, tree_pass, best)
                # (PERF192 row 4, POE2_SEARCH_SIDE_ENGINES, off by default) the workers all of them leave idle weigh the
                # part-time effects beside the best finalist's finish
                side = side_engines.spec(self.workers - len(finalists) - len(with_floors) - len(helpers))
                final_tasks = []
                if self.hands_over and self.should_cancel() and hard_end is not None:
                    # (UI10, 22 Dec) a Stop ends the time asked now: the finish gets its grace from here, not the run's rest
                    hard_end = min(hard_end, finalize_hard_seconds(self.elapsed(), self.elapsed()))
                for line, chosen in enumerate(finalists):
                    final_task = ("builder.search.inner:finalize_task", {
                        "payload": self.payload, "skeleton": chosen["skeleton"], "state": chosen["state"],
                        "seconds": polish, "regrow": regrow, **({"complement": complement} if complement > 0 else {}),
                        **({"tree_pass": tree_pass} if tree_pass > 0 else {}),
                        **({"spend": spend, "spend_fit": spend_fit} if spend > 0 else {}),
                        **({"fill": self.fill_extra_seconds}  # (FINALIZE9: the main fill's planned extra)
                           if not quick and getattr(self, "fill_extra_seconds", 0.0) > 0 else {}),
                        **({"hard_end": hard_end} if hard_end is not None else {}),
                        **finalize_costs_args(self, quick),  # (FINALIZE5, A67-180: the measured costs)
                        **({"scatter": spec} if spec and chosen is best else {})})
                    if chosen is best:
                        final_task = side_engines.wrap(final_task, side)
                    if further and line:
                        final_task = self.search_then_finish(final_task[1], chosen, further, line, base, first=not improved)
                    if coarse_on:  # (SEARCHB18: finalize holds the floors the delivered line meets; the seed's floor none)
                        final_task = coarse.wrap(final_task)
                    final_tasks.append(final_task)
                helpers = [*helpers, *side_engines.tasks(self.payload, side)]
                if coarse_on and helpers:  # (SEARCHT1: the helpers hold the floors the delivered line holds)
                    held = list((best["state"] or {}).get("coarse_held") or []) if isinstance(best["state"], dict) else []
                    helpers = [coarse.wrap(h, held) for h in helpers]
                floor_runs = {name: coarse.wrap(task, []) if coarse_on else task for name, task in with_floors.items()}
                finals = self.finish(pool, final_tasks, floor_runs, helpers, hard_end, last=bool(attempt))
                if with_floors:
                    seed_final = self.floor_finals.get("seed")
                finals = self.finish_again(pool, finalists, finals, coarse_on)
                if self.edited() and all(f is None or isinstance(f, WorkerError) for f in finals):
                    return self.result_handed()
                for f in finals:  # (ADVICE1: every finalist's readings, the delivered one's too)
                    self.pool_alt(f)
                chosen_index = pick_final(finals, self.finished_key) if len(finals) > 1 else 0
                final = finals[max(0, chosen_index)]
                if len(finals) > 1:
                    best = self.note_final_lines(finalists, finals, max(0, chosen_index))
                if self.cpu_clock:
                    self.handed_out += polish + regrow + complement + tree_pass + spend_fit
                if not isinstance(final, WorkerError):
                    break
                self.notes.append(f"finalizing failed once: {error_text(final, 200)}")
                if attempt == 0 and not partial_build.fresh_engine(pool):  # (SEARCHB46: the second try on a fresh engine)
                    break
            if pool.replaced:
                self.notes.append(f"{pool.replaced} PoB worker(s) ran away and were replaced; their "
                                  "searches were lost, the rest continued.")
            self.finalize_wall = round(clock.now() - finalize_started, 1)  # (SEARCHD1: the floor's cost, measured)
            if (note := busy_note(final)):
                self.notes.append(note)
            if (note := paused_note(Run.paused(self))):
                self.notes.append(note)
            if not self.cpu_clock and isinstance(final, dict):  # (FINALIZE5: this PC's required-tail costs, for the plan)
                tail_costs.record(self.workers, final.get("tail_costs"), getattr(self, "warm_seconds", None))
            final = self.at_least_seed(final, seed_final)
            if isinstance(final, WorkerError):
                return self.result_infeasible(problems + [f"finalizing failed: {error_text(final)}"])
            self.evals_done += final.get("evals", 0)
            # The last "best" line is the delivered build: finalize measures PoB's Full DPS and polishes,
            # while searching measured the main skill, so the two can differ
            self.emit("best", skeleton=final["label"], dps=final["dps"], clear=final.get("clear"),
                      value=self.goal_of(final), score=final["score"],
                      deficits=[d["label"] for d in final["deficits"]], final=True,
                      trace=final.get("finalize_trace"), searched=best.get("score"),
                      drift=final.get("finalize_drift"), over_budget=final.get("over_budget"),
                      reapply=final.get("reapply_drift"))
            unsettled = final.get("reapply_drift") or {}
            if unsettled.get("flagged"):  # (SEARCH32: a model feeding on its own last output; inner.reapply_drift)
                self.notes.append(
                    f"UNSETTLED: the delivered DPS ({unsettled['delivered']:,.0f}) moves when the same build is settled "
                    f"again ({', '.join(f'{d:,.0f}' for d in unsettled['after'])})"
                    + (f" or when its code is scored from scratch ({unsettled['fresh']:,.0f})"
                       if unsettled.get("fresh") is not None else
                       # (FINALIZE11; BUILDTEST6's bt16: a fresh score that never ran printed as "(0)")
                       " (its code's fresh score not run: cut by the time limit, or switched off)" if not _finalize_clock() else
                       " (its code not scored from scratch: POE2_SEARCH_FINALIZE_CLOCK, the fresh score only when asked)")
                    + ": a model reads its own last output or state the search "
                    "carried, so this number depends on how the build was reached; treat it as uncertain"
                    + (lambda h: f". The headline shows the LOWER reading, {h[0]:,.0f} (FINALIZE12, the manager's Q5)"
                       if h[1] is not None else "")(unsettled_headline(final)))
            return self.delivered(final, problems)

    # Continue and optimize one part (SEARCHD1; the user, 24 Nov: "options to continue working on the overall build, or to
    # optimize a single item or skill or the tree") ---------------------------------------------------------------------

    def finished_key(self, final: dict) -> tuple:
        """(SEARCHB47) The finished builds' order: as floor_key, but one that never uses a required damage skill comes
        last, and two still a whole requirement short (their finish was cut) are weighed as trials are."""
        return trial_pick.trial_key({"dps": shown_dps(final), "value": self.goal_of(final), "deficits": final["deficits"]})

    def idle_places(self, setups: int, replicas: int) -> int:
        """(SEARCHB47) How many setups get one more search in a round, on engines its last wave would leave idle (5 setups
        on 3 engines: one). None on the gates' CPU clock, which charges by the round."""
        if self.cpu_clock or setups < 1:
            return 0
        tasks = setups * replicas
        return min(setups, -tasks % self.workers)

    def required_setups(self) -> set[str]:
        """(SEARCHB47) The required skills the screen read dealing damage that must be used (required_use.must), in lower
        case: a setup built around one uses it."""
        found = [str(n) for n in (getattr(self, "payload", None) or {}).get("screen_required") or ()]
        gems = trial_pick.known_gems(getattr(self, "ctx", None))
        if found and gems:
            from builder.search.skeletons import is_button

            # (SEARCHB49: a djinn whose Command the request names is the setup that uses it)
            of = {djinn_main.centre(n) for n in request_mains(self.request) if djinn_main.command(n)}
            found = trial_pick.required_use.must(found, gems, is_button) | {n for n in found if n in of}
        return {n.lower() for n in found}

    def named_mains(self) -> set[str]:
        """(U330 E) The skills the request names, in lower case, as the setups are called (a djinn's Command by its djinn);
        none with the switch off."""
        return self.named_centres() if probe_drop.on() else set()

    def named_centres(self) -> set[str]:
        """named_mains, whatever the switch."""
        return self.required_setups() | {str(n).lower() for n in djinn_main.centres(request_mains(self.request))}

    def with_required(self, kept: list[dict], ranked: list[dict]) -> list[dict]:
        """(SEARCHB47 row 1) The setups a round keeps, and the best one built around a required damage skill when none of
        them is: a request that names a skill never drops its own line on a trial's reading."""
        wanted = self.required_setups() if trial_pick.REQUIRED_USED else set()
        around = [r for r in ranked if str((r.get("skeleton") or {}).get("main_skill")).lower() in wanted]
        return kept if not around or any(r in kept for r in around) else [*kept, around[0]]

    def finalists(self, best: dict, count: int) -> list[dict]:
        """(SEARCHB47) The builds to finish side by side: final_candidates, with the best line built around a required
        damage skill among them (in place of the last one; with room for one build, that line: a trial's reading counts
        no side skill, so only that line is sure to use it)."""
        taken = final_candidates(self.seen, best, count)
        full = self.with_required(taken, sorted((r for r in self.seen if r.get("state") is not None), key=trial_pick.trial_key))
        return full if len(full) <= count else [*taken[:-1], full[-1]]

    def search_then_finish(self, args: dict, searched: dict, seconds: float, line: int, base: float, first: bool) -> tuple[str, dict]:
        """(SEARCHB47 row 1; finish_search) `args`, finalize_task's, after `seconds` more of searching: as an improving round's
        last task searches (Run.execute), with what its first one does once when no improving round ran (`first`)."""
        search = {"seed": self.task_seed(7919 * line + 104729 * FOCUS_ROUNDS), "full": FOCUS_FULL_DPS or FULL_LAST,
                  "curses": first and line == 1, "last": True}  # (on the request's own goal, as the finished builds are compared)
        if coarse_fill.on():
            search["coarse"] = (coarse_fill.planned_seconds(self.seconds, seconds) if first else coarse_fill.TOPUP_SHARE * seconds)
        args = finish_search.windows(args, seconds, self.remaining(), base, FINALIZE_WRAP)
        return finish_search.task(args, searched, seconds, search)

    def note_final_lines(self, finalists: list[dict], finals: list[Any], chosen: int) -> dict:
        """(SEARCH64, FINAL_LINES) Each finalist's searched and finished readings in self.final_lines (the result's
        "final_lines"), and a note when the build delivered is not the run's best line finished. Returns the finalist
        delivered (its searched result: the "best" event's searched score)."""
        rows = []
        for rank, (searched, final) in enumerate(zip(finalists, finals)):
            row = {"searched_rank": rank, "searched_dps": searched.get("dps"), "searched_score": searched.get("score"),
                   "searched_short": [d["label"] for d in searched.get("deficits") or []], "delivered": rank == chosen}
            if final is None or isinstance(final, WorkerError):
                row["error"] = error_text(final, 200) if final is not None else "no result"
            else:
                row.update({"dps": shown_dps(final), "score": final["score"],
                            "short": [d["label"] for d in final["deficits"]], "key": list(self.floor_key(final))})
                if final.get("searched_on"):  # (SEARCHB47: finish_search)
                    row["searched_on"] = final["searched_on"]
            rows.append(row)
        self.final_lines = rows
        if note := put_aside_note(finals, chosen):
            self.notes.append(note)
        # (SEARCHB49; POE2T37298: 173 DPS two requirements short was delivered, 2,282 DPS eight short only sat in the record)
        # the build delivered is the one nearest the request; a finished one with far more damage is named beside it
        more = max((r for r in rows if "dps" in r), key=lambda r: number(r["dps"]), default=None)
        if more is not None and "dps" in rows[chosen] and number(more["dps"]) > FAR_MORE * max(number(rows[chosen]["dps"]), 1.0):
            self.notes.append(f"Another build this run finished deals {more['dps']:,.0f} DPS against this one's "
                              f"{rows[chosen]['dps']:,.0f}, but is further from your request: short on {', '.join(more['short']) or 'nothing'}. "
                              "Lowering what you ask for there would let the search take it.")
        if chosen != 0 and "dps" in rows[chosen]:
            top, row = rows[0], rows[chosen]
            top_text = (f"{top['dps']:,.0f} DPS" + (f", short on {', '.join(top['short'])}" if top["short"] else "")
                        if "dps" in top else f"it failed to finish ({top.get('error')})")
            if on := row.get("searched_on"):  # (SEARCHB47: its state is the later one, when that was better)
                self.notes.append(
                    f"While one engine finished the best build of the search ({top_text}), {len(rows) - 1} other(s) searched on for "
                    f"about {on['seconds']:.0f} s and then finished theirs. The build delivered came from one of those: "
                    f"{row['dps']:,.0f} DPS" + (f", short on {', '.join(row['short'])}" if row["short"] else ", every requirement met") + ".")
                return {**finalists[chosen], "score": on["score"]} if on["kept"] else finalists[chosen]
            self.notes.append(
                f"Finalized the {len(rows)} best distinct builds the search held: the one delivered was ranked "
                f"#{chosen + 1} while searching ({row['dps']:,.0f} DPS finished"
                + (f", short on {', '.join(row['short'])}" if row["short"] else ", every requirement met")
                + f"); the search's #1, finished the same way, read {top_text}.")
        return finalists[chosen]

    def floor_task(self) -> tuple[str, dict] | None:
        """The seed build finalized with no polish (focus.seed_finalize_task), for a run with an origin (Continue)."""
        skeleton = next((r["skeleton"] for r in self.probes.values() if r["skeleton"].get("seeded")), None)
        if skeleton is None:
            return None
        return ("builder.search.focus:seed_finalize_task", {"payload": self.payload, "skeleton": skeleton})

    def more_floors(self) -> dict[str, tuple[str, dict]]:
        """(UI10) Other builds this run must not fall below, finished beside its own: {name: engine task} (runs.WebRun)."""
        return {}

    def more_engines(self, pool: Any) -> bool:
        """(UI10, 22 Dec) Whether engines joined the search's since the last wave (runs.WebRun: the starting build's score is
        done, so the one that made it is free)."""
        return False

    def edited(self) -> bool:
        """(UI10, 22 Dec) An edit ended this search: the run goes on from its best build with the new settings."""
        return self.hands_over and self.should_cancel() == EDIT

    def log_failure(self, what: str, error: Any) -> None:
        """(SEARCH46; the manager 28 Nov 15:40: gate4 tasks died with "ZeroDivisionError" and no one had the traceback) A
        worker's whole traceback in the run log (stderr) and the event stream; the result's note keeps its last line."""
        print(f"{what}:", str(error).strip(), sep="\n", file=sys.stderr, flush=True)
        self.emit("task_failed", traceback=str(error).strip())

    def finish(self, pool: Any, tasks: list[tuple[str, dict]], floors: dict[str, tuple[str, dict]],
               helpers: list[tuple[str, dict]] = (), hard_end: float | None = None, last: bool = True) -> list[Any]:
        """(UI10; the manager, 21 Dec 23:09) Finalize's tasks with the floors beside them: the finals of `tasks`; each floor's
        in self.floor_finals. The floors are never waited for past known_build.wait_seconds once every other task is
        done, nor at all after a Stop or an edit: such a floor is a GaveUp (at_least_seed says so in the result). With
        no build of the run's own finished they are waited for: partial beats empty. (The gates' CPU clock: no bound, as
        before, so a gate's result doesn't hang on how busy the PC was.)

        (22 Dec) `self.waiting`'s floors are scored on an engine of their own since the search began, so they are only waited
        for here, under the same rule (`last` False: a failed finish is tried once more first). On the page an edit stops
        the finish at once (its best build is in hand: result_handed), and a Stop during it ends its time (pool.HURRY)."""
        wait, told = known_build.wait_seconds(self.seconds), []

        def give_up(waited: float, results: list[Any]) -> bool:
            if self.edited():
                return True
            if all(r is None or isinstance(r, WorkerError) for r in results[:len(tasks)]):
                return False
            if self.should_cancel():
                return True
            if self.cpu_clock:
                return False
            if not told:
                told.append(True)
                self.emit("status", message=f"Comparing the result with {self.floor_name} (at most {wait:.0f} s more)")
            return waited >= wait

        if hard_end is not None:  # (with no worker of its own a floor starts only once the others are done)
            alone = self.workers >= len(tasks) + len(floors) + len(helpers)
            floors = {name: (task, {**args, "hard_end": hard_end if alone else wait / 2})
                      for name, (task, args) in floors.items()}
        spares = range(len(tasks), len(tasks) + len(floors))
        stopped = bool(self.should_cancel())  # (then the hard end was set for it)
        found = pool.run_tasks([*tasks, *floors.values(), *helpers], on_progress=self._progress(),
                               **({"spare": spares, "give_up": give_up} if floors else turn_plan.other_lines(self, len(tasks))),
                               **({"should_cancel": self.edited, "hurry": lambda: not stopped and bool(self.should_cancel())}
                                  if self.hands_over else {}))
        self.floor_finals = {**self.floor_finals, **{name: found[i] for i, name in zip(spares, floors)}}  # (a retry has none)
        for (name, _), got in zip([*tasks, *floors.values(), *helpers], found):
            if isinstance(got, WorkerError) and not isinstance(got, GaveUp):
                # (SEARCHB50, FRESH1's D2: a finish died of "ZeroDivisionError: division by zero" 291 s in, and that line was all
                # anybody had: every crash of the finish's engines is written down whole, as a search task's is)
                self.log_failure(f"finishing failed ({name.split(':')[-1]})", got)
        if last or not all(r is None or isinstance(r, WorkerError) for r in found[:len(tasks)]):
            ready = clock.now()
            for name, check in self.waiting.items():
                while not check.over and not give_up(clock.now() - ready, found):
                    time.sleep(0.2)
                self.floor_finals[name] = check.final if check.over else GaveUp("its score wasn't ready")
                self.unscored = 0.0 if check.over else check.running_for
        return found[:len(tasks)]

    def finish_again(self, pool: Any, finalists: list[dict], finals: list[Any], coarse_on: bool = False) -> list[Any]:
        """(SEARCHB48; AUDIT109's A67-560) The search's best build gets its second finish when its engine ran out of memory (or
        died) while another line finished: the quick one a lone failed finish gets, on one fresh engine with the others'
        memory free. Left out when the finished line already ranks ahead of what the best read while searching, and after a
        Stop or an edit. Without it the run delivered the lesser build."""
        lost, others = finals[0], [f for f in finals[1:] if isinstance(f, dict)]
        if not (isinstance(lost, WorkerError) and (out_of_memory(lost) or str(lost) == DIED)) or not others or self.should_cancel():
            return finals
        best = finalists[0]
        if min(self.finished_key(f) for f in others) <= self.finished_key(best) or not partial_build.fresh_engine(pool):
            return finals
        self.emit("status", message=f"The engine finishing {best['label']} ran out of memory: finishing it again on its own")
        hard_end = finalize_hard_seconds(self.seconds, self.elapsed(), self.cpu_clock)
        task = ("builder.search.inner:finalize_task", {
            "payload": self.payload, "skeleton": best["skeleton"], "state": best["state"], "seconds": 5.0, "regrow": 0.0,
            **({"hard_end": hard_end} if hard_end is not None else {})})
        again, = self.finish(pool, [coarse.wrap(task) if coarse_on else task], {}, (), hard_end)
        self.notes.append(f"The engine finishing the best build of the search stopped ({error_text(lost, 120)}), so it was "
                          + ("finished again, more briefly, on an engine of its own." if isinstance(again, dict) else
                             f"tried once more, which failed too ({error_text(again, 120)})."))
        return [again if isinstance(again, dict) else lost, *finals[1:]]

    unscored = 0.0  # (UI10: how long an early score had been under way when `finish` gave it up)

    def not_compared(self, what: str, why: str | None = None, kept: bool = False) -> dict:
        """(UI10) The result's first note, and what its `floor` says: delivered without the never-worse check. `why`: None
        when nothing waited for that build's score any longer. `kept`: that build itself is what is delivered."""
        why = why or ("the search was stopped before that build was scored again" if self.should_cancel() else
                      f"that build still wasn't scored {known_build.wait_seconds(self.seconds):.0f} s after this result was "
                      "ready, and a ready result isn't held back for it" + (
                          f". Scoring it had taken {known_build.span(self.unscored)} by then; a longer search leaves it more time"
                          if self.unscored else ""))
        self.notes.insert(0, f"NOT COMPARED with {what}: {why}." + ("" if kept else " So this result may be worse than that build."))
        return {"compared": False, "why": why, **({"kept": True} if kept else {})}

    worse_note: str | None = None  # (SEARCHB49: `against_start`'s, the result's first line)

    def against_start(self, final: Any) -> dict:
        """(SEARCHB49; THE USER's own build, POE2T37322: about half its damage delivered, said only as "not compared")
        The starting build has no finished score, but every search from a code reads that build once before it changes anything
        (`seed_start`). That reading stands against the result: where it ranks higher, the result's first line says so. What it says
        goes in the result's `floor` too."""
        start = self.seed_start
        if not start or not isinstance(final, dict) or getattr(self.request, "focus", None) is not None:
            return {}
        short = start.get("short") or []
        read = {"start_dps": start["dps"]}
        if self.floor_key({**start, "deficits": short}) >= self.floor_key(final):
            self.notes[0] += f" Read once when the search began, it did {start['dps']:,.0f} boss DPS; this result does {shown_dps(final):,.0f}."
            return read
        misses = lambda rows: ", ".join(str(d["label"]).removeprefix("Required skill used: ") + (" (unused)" if trial_pick.is_unused_row(d) else "")
                                        for d in rows) or "nothing"
        read["worse"] = (f"when this search began, your own build read {start['dps']:,.0f} boss DPS"
                         f"{'' if start.get('full', True) else ' from its main skill alone'}, short on {misses(short)}. This result reads "
                         f"{shown_dps(final):,.0f}, short on {misses(final['deficits'])}. Keep your own build, or search for longer")
        self.worse_note = f"WORSE THAN YOUR OWN BUILD: {read['worse']}."
        return read

    def missed_before(self, failing: list[dict]) -> str | None:
        """(SEARCHB49; the manager, 23 Dec 04:22) The floors the result misses that the starting build misses as well, with that build's
        own figures: its gear never met them, so the search didn't lose them."""
        has = (self.seed_start or {}).get("has") or {}
        if not has:
            return None
        floors = {p.label: p.floor for p in [*self.ctx.compiled.penalties, *getattr(self.ctx.compiled, "soft_penalties", [])]}
        same = [f"{c['label']}: yours has {has[c['label']]:,.0f}, {floors[c['label']]:,.0f} is asked" for c in failing
                if c["label"] in has and c["label"] in floors]
        return (f"Your own build misses {'this' if len(same) == 1 else 'these'} too, as it came: {'; '.join(same)}. A floor you never set is "
                "the tool's default: lower it to your build's figure to keep that gear.") if same else None

    floor_name = "your starting build"
    floor_finals: dict = {}  # `finish`'s answer for each floor

    def floor_key(self, final: dict) -> tuple:
        return trial_pick.floor_order({"dps": shown_dps(final), "value": self.goal_of(final), "deficits": final["deficits"]})

    def at_least_seed(self, final: Any, seed_final: Any) -> Any:
        """(SEARCHD1: the seed is the floor) The seed build as delivered if it ranks above the search's (fewer requirements
        short, then the goal): a Continue or focus run never returns less than the build it started from, scored now."""
        if isinstance(final, WorkerError):  # (SEARCHB46: the search's own build as it stands, before any comparison)
            final = partial_build.finish(self, final)
        if seed_final is None:
            return final
        if isinstance(seed_final, WorkerError):
            # (AUDIT107's A67-533: a crashed score was a note at the end, and the result read as compared)
            why = None if isinstance(seed_final, GaveUp) else f"that build couldn't be scored ({error_text(seed_final, 200)})"
            self.floor_check = {**self.not_compared(self.floor_name, why), "finalize_wall": getattr(self, "finalize_wall", None)}
            self.floor_check.update(self.against_start(final))
            return final
        self.seed_final = seed_final
        kept = isinstance(final, WorkerError) or self.floor_key(seed_final) < self.floor_key(final)
        chosen = seed_final if kept else final
        self.floor_check = {"finalize_wall": getattr(self, "finalize_wall", None),
                            "seed_finalize_seconds": round(number(seed_final.get("seconds")), 1),
                            "seed_dps": shown_dps(seed_final), "searched_dps": None if isinstance(final, WorkerError)
                            else shown_dps(final), "kept_seed": kept, "seed_key": list(self.floor_key(seed_final)),
                            "delivered_key": list(self.floor_key(chosen))}
        if not kept and seed_final.get("score_cut"):
            self.floor_check.update(self.not_compared(self.floor_name, known_build.cut_short(seed_final)))
            self.floor_check.update(self.against_start(final))
            return final
        if kept:
            self.notes.append(f"The search found nothing better than the build it started from in this time "
                              f"({shown_dps(seed_final):,.0f} DPS, scored here under this request; a run never returns a build "
                              "worse than the one it was given). More time, or Optimize one part, may still improve it. That "
                              f"build is delivered {self.start_as_delivered(seed_final)}.")
            if seed_final.get("score_cut"):
                self.floor_check.update(self.not_compared(self.floor_name, known_build.cut_short(seed_final, True), True))
            seed_final["floor_kept"] = True
            return seed_final
        focus = getattr(self.request, "focus", None) is not None
        if not isinstance(final, WorkerError) and (note := main_change_note(self.request, seed_final, final)):
            self.notes.append(note)  # (SEARCHD4: a free main-skill choice says when the main changed)
        if not isinstance(final, WorkerError) and (not focus or number(shown_dps(final)) < number(shown_dps(seed_final))):
            # (SEARCHD2; the manager, 24 Nov 20:06, after POE2T8212 delivered a 15,086-DPS build over a 501,578-DPS seed
            # that missed more requirements: the result says plainly why another build than the one given comes back. A
            # focus run shows its own before / after, so it gets the note only when its DPS fell: TRAIN 143's POE2T5753,
            # a Gloves focus delivered 481,942 against the seed's 501,578, ranked higher by the requirements.)
            self.notes.append(replaced_seed_note(seed_final, final))
        return final

    def start_as_delivered(self, final: dict) -> str:
        """(SEARCHB50, D7) "as it was", or what the finish changed in the build this run (or, edited, its first one) started from."""
        from builder.search import outside_part

        begun = ((getattr(self, "start_build", None) or {}).get("request") or {}).get("seed_code")
        nodes = (getattr(getattr(getattr(self, "ctx", None), "data", None), "tree", None) or {}).get("nodes", [])
        return outside_part.as_delivered(begun or (getattr(self, "payload", None) or {}).get("request", {}).get("seed_code"),
                                         final.get("code"), {n["id"]: n.get("name") for n in nodes})

    def part_floor(self, best: dict) -> dict[str, tuple[str, dict]]:
        """A one-part run's own floor: the build it holds, from the state its search began with ({} when it isn't needed)."""
        return {"seed": ("builder.search.focus:seed_finalize_task", {
            "payload": self.payload, "skeleton": best["skeleton"], "state": best["seed_state"]})}

    def execute_focus(self) -> dict:
        """Optimize one part of the seed build (focus.focus_task), everything else held; the seed finalized beside it is
        the floor; the result says the part's before / after and the whole build's DPS before / after."""
        from builder.search.focus import part_label

        focus = self.request.focus.model_dump(mode="json")
        if not self.payload["request"].get("seed_code"):
            return self.result_infeasible(["optimizing one part needs a build to start from, and its PoB code couldn't "
                                           "be read"])
        self.emit("status", message=f"Optimizing {part_label(focus)} only; everything else is held as it is")
        with EnginePool(self.workers) as pool:
            self.pool_started(pool)
            skeletons = self.with_seed(pool, [])
            if not skeletons:
                return self.result_infeasible(["the build couldn't be loaded to start from: " + "; ".join(self.notes[-1:])])
            seed = skeletons[0]
            wrap = turn_plan.part_wrap(self, min(FINALIZE_MAX, max(FOCUS_WRAP, FINALIZE_SHARE * self.seconds)))  # (U330 A)
            seconds = max(5.0, self.remaining() - wrap)
            self.more_engines(pool)
            replicas = self.workers if focus["kind"] == "tree" else 1  # (the tree's rounds draw: several draws, the best)
            tasks = [("builder.search.focus:focus_task", {"payload": self.payload, "skeleton": seed.as_dict(),
                                                          "seconds": seconds, "focus": focus, "seed": self.task_seed(r)})
                     for r in range(replicas)]
            results = self._record(self._tasks(pool, tasks))
            if not results or self.best is None:
                return self.result_infeasible(["the one-part search failed: " + "; ".join(self.notes[-1:])])
            if self.edited():
                return self.result_handed()
            best = self.best
            self.emit("status", message=f"Finalizing {best['label']}")
            hard_end = turn_plan.part_end(self)  # (U330 A; None as it was: no end)
            finals = self.finish(pool, [
                ("builder.search.inner:finalize_task", {"payload": self.payload, "skeleton": best["skeleton"],
                                                         "state": best["state"], "seconds": 0.0,
                                                         **({"hard_end": hard_end, **finalize_costs_args(self, False)}
                                                            if hard_end is not None else {})})],
                {**self.more_floors(), **self.part_floor(best)}, hard_end=hard_end)
            if self.edited() and isinstance(finals[0], WorkerError):
                return self.result_handed()
            final = self.at_least_seed(finals[0], self.floor_finals.get("seed"))
            if isinstance(final, WorkerError):
                return self.result_infeasible([f"finalizing failed: {error_text(final)}"])
            self.evals_done += final.get("evals", 0)
            self.emit("best", skeleton=final["label"], dps=final["dps"], clear=final.get("clear"),
                      value=self.goal_of(final), score=final["score"],
                      deficits=[d["label"] for d in final["deficits"]], final=True)
            report = best.get("focus") or {}
            final["unfinished"] = (final.get("unfinished") or []) + (best.get("unfinished") or [])
            left_out = whole_build_steps(focus, final)
            if report.get("problem"):
                self.notes.insert(0, f"Nothing was optimized: {report['problem']}.")
            if report.get("overtime"):
                self.notes.append(f"Loading the build took {report['setup_seconds']:g} s of the time, so the part still got "
                                  f"its minimum time: the run went {report['overtime']:g} s past the minutes asked.")
            result = self.result(final, [])
            result["focus"] = focus_report(focus, report, getattr(self, "seed_final", None), final, self.ctx)
            result["focus"].update(left_out=left_out, **self.outside_the_part(result["focus"], final))
            if result["focus"]["held_changed"]:
                result["notes"].insert(0, "WARNING: a part this run should have held changed in the finished build: "
                                       + ", ".join(result["focus"]["held_changed"]))
            return result

    def outside_the_part(self, focus: dict, final: dict) -> dict:
        """(UI10, 22 Dec; the manager 03:25: a one-part run "must NAME every change outside the part on the page")
        "also_changed": what differs outside the part between the code the run began with and the one it delivers (None:
        they couldn't be read); "also_why": the reasons on record: what loading that build took out or switched off, and the
        finish's legality steps. "held_changed": the parts those steps don't account for (focus_report's check)."""
        from builder.search import outside_part

        begun = ((getattr(self, "start_build", None) or {}).get("request") or {}).get("seed_code")  # (an edited run's)
        start, end = outside_part.read(begun or self.payload["request"]["seed_code"]), outside_part.read(final.get("code"))
        nodes = (getattr(getattr(self.ctx, "data", None), "tree", None) or {}).get("nodes", [])
        changed = (None if start is None or end is None else
                   outside_part.changes(start, end, focus, {n["id"]: n.get("name") for n in nodes}))
        log = [row for side in (final, getattr(self, "seed_final", None) or {}) for row in side.get("held_log") or []]
        loaded = [n for n in (getattr(self, "seed_start", None) or {}).get("notes") or [] if not n.startswith("started from the play")]
        # (a gem lowered to a level the build can use: SEARCHB46's rows in the result's gem levels)
        levels = [row for row in final.get("gem_levels") or [] if any(f"{row.split(' at level ')[0]} level " in c for c in changed or [])]
        why = [*loaded, *levels, *(row["why"] for row in log)]
        known = {part for row in log for part in row["changed"]}
        out = {"also_changed": changed, "also_why": list(dict.fromkeys(w for w in why if w)) if changed else [],
               "held_changed": [part for part in focus.get("held_changed") or [] if part not in known]}
        if focus.get("before") is None and start is not None:  # (NOT COMPARED: the part as the code has it, no DPS)
            out["before"] = outside_part.part_of(start, focus)
        return out

    # Results -----------------------------------------------------------------------------------

    def named_warning_first(self) -> None:
        """(TRAIN179, the manager 12 Dec 04:33, at the recheck-7 x finalize-1 merge) RECHECK7's named-main WARNING
        (skeletons.NAMED_MAIN_WARNINGS: Hotfix 4's Shroud, TEMPORARY) is ALWAYS the first note: skeletons() puts it
        first, but later first-place notes (finalize-1's named-main failure, the infeasible line, the swap tick's,
        the involvement read error) are inserted in front of it. Every result passes through _base, so it is moved back
        to the top here, once."""
        request = getattr(self, "request", None)
        main = getattr(request, "main_skill", None) or central_of(request)  # (MAINRULE2: the central skill it started on)
        if not main:
            return
        from builder.search.skeletons import NAMED_MAIN_WARNINGS

        warning = NAMED_MAIN_WARNINGS.get(main)
        note = f"WARNING: {warning}." if warning else None
        if note and note in self.notes and self.notes[0] != note:
            self.notes.remove(note)
            self.notes.insert(0, note)

    def _base(self, status: str) -> dict:
        self.named_warning_first()
        elapsed = self.elapsed()
        return {
            "status": status, "request": self.request.model_dump(mode="json"), "notes": self.notes,
            "priced_on": getattr(self.price_table, "league", None),
            "price_warnings": list(getattr(self.price_table, "warnings", None) or []),
            "prices_from": dict(getattr(self.price_table, "origin", None) or {}),  # (PRICE1: each price's source and time)
            "seconds": round(elapsed, 1), "evaluations": self.evals_done,
            "wall_seconds": round(clock.now() - self.started, 1), "cpu_clock": getattr(self, "cpu_clock", False),
            "paused_seconds": round(Run.paused(self), 1),  # (not in wall_seconds: builder.clock)
            "evals_per_second": round(self.evals_done / elapsed) if elapsed > 0 else 0,
            "workers": self.workers,
            "workers_asked": getattr(self, "workers_asked", self.workers),  # (SEARCHB26: below "workers" = a short pool)
            "probes": sorted(({"skeleton": label, "dps": r["dps"], "clear": r.get("clear"),
                               "value": r.get("value", r["dps"]), "score": r["score"],
                               "deficits": [d["label"] for d in r["deficits"]]}
                              for label, r in self.probes.items()), key=lambda p: (len(p["deficits"]) > 0, -p["value"])),
        }

    def result_invalid(self) -> dict:
        result = self._base("invalid")
        result["feasible"] = False
        result["reasons"] = [f"{i.field}: {i.message}" for i in self.ctx.compiled.errors]
        return result

    def result_handed(self) -> dict:
        """(UI10; the manager 22 Dec 02:14 (5)) An edit ended this search: its best build as the search left it, for the next
        search to go on from (runs.RunManager). Finishing it first held THE USER's Monk up for 270 s (POE2T18954), for
        numbers the edit had made old, and the next search finishes its own. `self.handed` keeps what `finish_handed` needs
        should no later search of the run find a build."""
        best, state = self.best, self.best["state"]
        result = self._base(HANDED)
        result.update(feasible=None, label=best["label"], skeleton=best["skeleton"], code=play_state.code_of_state(state),
                      dps={"full": best["dps"], "main": best.get("main_dps")},
                      gear={slot: option.describe() for slot, option in state["equipped"].items() if option is not None},
                      # (what a delivered result names of its play: play_state.code_of puts it into the code)
                      press_choices=dict(state.get("press_choices") or {}),
                      conditions=[{"var": var, **info} for var, info in sorted((state.get("active") or {}).items())])
        if self.from_seed:
            result["floor"] = {"compared": False, "why": "an edit ended the search before that build was compared"}
        self.handed = best
        return result

    def finish_handed(self, best: dict) -> dict:
        """(UI10) The finish `result_handed` left out, in its least form: no later search of the run gave a build."""
        self.best = best
        self.probes = {best["label"]: best}
        self.emit("status", message=f"Finishing {best['label']}")
        with EnginePool(self.workers) as pool:
            task = ("builder.search.inner:finalize_task", {
                "payload": self.payload, "skeleton": best["skeleton"], "state": best["state"], "seconds": 5.0,
                "hard_end": finalize_hard_seconds(0.0, 0.0)})
            for attempt in range(2):  # (as execute's: a worker the watchdog replaced gets one retry)
                final, = self.finish(pool, [coarse.wrap(task) if coarse.on() else task],
                                     {} if attempt else self.more_floors(), last=bool(attempt))
                if not isinstance(final, WorkerError):
                    break
        final = self.at_least_seed(final, None)
        if isinstance(final, WorkerError):
            return self.result_infeasible([f"finalizing failed: {error_text(final)}"])
        self.evals_done += final.get("evals", 0)
        return self.result(final, [])

    def result_infeasible(self, problems: list[str]) -> dict:
        if (partial := partial_build.deliver(self, problems)) is not None:  # (SEARCHB46: partial beats empty)
            return partial
        if self.should_cancel():
            return self.result_stopped(problems)
        if getattr(self, "best", None) is None and self.no_memory():
            return self.result_no_memory(problems)
        if SCREEN_TIMEOUT and getattr(self, "screen_unfinished", None):
            return self.result_not_finished(problems)
        result = self._base("infeasible")
        result["feasible"] = False
        result["reasons"] = problems or ["no legal build found"]
        return result

    def result_stopped(self, problems: list[str]) -> dict:
        """(SEARCH73; UIBREAK2's F26 via the manager 10 Dec 22:06) A run stopped before it had any build: Stop during the
        skill screen left an empty shortlist, which read as "no allowed skill deals damage in PoB with the allowed
        weapons" under "Infeasible". The request's feasibility is not judged (feasible None, status "stopped"); what the
        early exit would have said is kept apart (stop_context), not shown as a reason."""
        result = self._base("stopped")
        result["feasible"] = None
        result["reasons"] = [STOPPED_REASON]
        result["stop_context"] = list(problems or [])
        return result

    def result_not_finished(self, problems: list[str]) -> dict:
        """(FINALIZE2; UIBREAK3's F39 via the manager 11 Dec 07:28) the run's time ran out while the skill screen was still
        going and no setup it screened dealt damage: the run has no build, but the request isn't shown to be infeasible
        either (feasible None, status "unfinished"); the reason says how far the screen got. The early exit's own reason
        is kept apart (stop_context), as result_stopped keeps it."""
        cut = getattr(self, "screen_unfinished", None) or {}
        result = self._base("unfinished")
        result["feasible"] = None
        result["reasons"] = [NOT_FINISHED_REASON.format(screened=cut.get("screened", 0), of=cut.get("of", 0))]
        result["stop_context"] = list(problems or [])
        result["unfinished"] = unfinished.rows(self)
        return result

    def delivered(self, final: dict, problems: list[str]) -> dict:
        """The finished build's result, with a late finish said ("late_finish"; not after a Stop, nor on the gates' clock)."""
        result = self.result(final, problems)
        if not self.cpu_clock and not self.should_cancel():
            result["late_finish"] = late_finish(-self.remaining(), final.get("finalize_trace"), final.get("busy_seconds"))
        return result

    def result(self, final: dict, problems: list[str]) -> dict:
        facts = final["facts"]
        # (MISSING13, U270; AUDIT113's A67-683: 5 of 493 results held one) the last check, whatever put a skill there: each one
        # comes from a gem, or from something the build really has. A build that fails it isn't delivered: nobody could make it
        if lone := granted_sources.sourceless(facts.get("skillGroups") or [], facts.get("items") or [], self.ctx.all_gems):
            result = self._base("infeasible")
            result.update(feasible=False, reasons=[granted_sources.refusal(self.ctx, lone)], sourceless=lone)
            return result
        checks = [c.__dict__ for c in self.ctx.compiled.check(facts)]
        spent = final["spent"]
        budget = self.ctx.budget
        owned = []  # (SEARCHB3, the user 22 Nov) the user's own items: listed apart, never in the budget (gear.OWNED)
        beyond = missing9.in_build(self.ctx.beyond_budget, final)  # (MISSING9 O10; THE USER 24 Dec)
        dear = {row["name"] for row in beyond}
        for slot, gear in final["gear"].items():
            if gear.get("confidence") == OWNED:
                entry = self.ctx.unique_prices.get(gear["name"]) if gear.get("unique") else None
                gear["owned"], gear["market_price"] = True, (round(entry[0], 2) if entry else None)
                owned.append({"slot": slot, "name": gear["name"], "base": gear["base"], "market_price": gear["market_price"],
                              "note": ("dearer than your whole budget, so counted as already yours; " if gear["name"] in dear
                                       else "owned, not counted in the budget; ") + (
                                  f"market price {gear['market_price']} divine (poe.ninja, for information)" if entry
                                  else "not priced" if not gear.get("unique") else "no market price found")})
                continue
            if (gear.get("rare") and gear.get("price") is not None and gear["type"] not in ("Flask", "Charm")
                    and not str(gear.get("confidence") or "").startswith(SEED_LABELS)):  # (FINALIZE12: origin kept)
                gear["confidence"] = self.ctx.rare_model.confidence(slot)  # labels follow the price model
        for check in checks:
            if check["label"] == "Budget":
                # (ITEMS22, AUDIT99 A67-379) every low-confidence label, "estimate (LOW)" / "low (...)" included
                from builder.report.budget_verdict import low_names

                low = low_names(final["gear"])
                own = [o["name"] for o in owned if o["name"] not in dear]
                check.update(delivered=f"{spent:.2f} divine", ok=spent <= budget + 1e-9,
                             note="poe.ninja prices" + (f"; low-confidence: {', '.join(low)}" if low else "")
                             + (f"; your own items not counted: {', '.join(own)}" if own else "")
                             + (f"; {missing9.budget_words(beyond)}" if beyond else ""))
                if beyond:
                    check["on_top"] = round(missing9.on_top(beyond), 2)
        # The sustain and recovery rows read the worse of the build as it is and the build with its part-time effects
        # off (floor_deltas, as the search's deficits and floors_at_full_uptime do; SEARCH22): with a part-time Enduring
        # Elixirs Life flask (or Melting Maelstrom) the stats as they are hold PoB's whole flask recovery plus ours
        # (flasks.pob_counts_whole's note, MECHC25), counted twice; with the slot off ours alone is its time-weighted share
        cases = [facts["stats"], *({**facts["stats"], **{k: number(facts["stats"].get(k)) + d for k, d in deltas.items()}}
                                   for deltas in final.get("floor_deltas") or [])]
        share, pool = min((sustain(case) for case in cases), key=lambda found: found[0])
        checks.append({"label": "Skill costs sustained", "requested": f"≥ {SUSTAIN_FLOOR:.0%} by recovery",
                       "delivered": "no costs to pay" if pool is None and share >= 1 else f"{min(share, 9.99):.0%}"
                       + (f" of {pool}" if pool else ""), "ok": share >= SUSTAIN_FLOOR,
                       "note": "regeneration, leech, on-hit recovery, flasks (at the rate charge generation "
                               "refills them in a boss fight), Recoup of the boss's hits and gains on Block, Life / Mana from "
                               "kills, Remnants, charms and events at the build's own rates, less what the boss's "
                               "damage takes from the paying pool as the Mana cost cap reads it (Mind over Matter's "
                               "hits on Mana; a Life-cost main's Life), against the per-second "
                               "cost. Not counted yet (so the share may be low): " + SUSTAIN_LEFT_OUT})
        if self.request.floors.recovery is None:  # always reported; a requirement only when the request sets one
            recovery = min((boss_recovery(case) for case in cases), key=lambda found: found["share"])
            checks.append({"label": "Recovery vs boss damage %", "requested": "not required",
                           "delivered": recovery_text(recovery), "ok": None, "note": RECOVERY_NOTE})
        else:
            for check in checks:
                if check["label"] == "Recovery vs boss damage %":
                    check.update(delivered=recovery_text(min((boss_recovery(case) for case in cases),
                                                             key=lambda found: found["share"])), note=RECOVERY_NOTE)
        floors_at_full_uptime(checks, self.ctx.compiled.penalties, facts["stats"], final.get("floor_deltas") or [])
        dps_gate_on_headline(checks, self.request.dps_gate, unsettled_headline(final)[0], final.get("pob_full_dps"))
        inv = final.get("involvement")
        mains = request_mains(self.request)  # (MAINRULE2: the REQUIRED skills, the request's one list)
        floor = involvement_mod.floor_on()  # (MAINRULE2: an older share floor only under POE2_SEARCH_MAIN_RULE, A/B)
        setup = setup_main(self.request, final) if floor else None
        if floor and mains and inv and inv.get("share") is not None and final.get("dps", 0) > 0:
            # (SEARCH71; MAINRULE1; A/B only since MAINRULE2) the older rule's requirement row
            checks.append(involvement_mod.check_row(mains, inv))
        elif mains and final.get("involvement_error"):
            self.notes.append(f"The share of the damage each required skill deals couldn't be read "
                              f"({final['involvement_error']}), so the share table and its flags are missing")
        self.pool_alt(final)  # (ADVICE1: the delivered task's own readings, where no earlier pass took them)
        # (MAINRULE2; THE USER 19 Dec, card "One list, flag + variant") the share table, the flags and the variants
        required_view = required_skills_view(mains, inv, getattr(self, "alt_pool", None), final,
                                             getattr(self, "not_central", None))
        for line in required_view.get("lines") or []:
            self.notes.append(line)
        from builder.request.constraints import meta_socketed
        from builder.search.skeletons import is_button

        # (SEARCHB48) read by the worker from its live build (Search.required_reading); a stand-in's or an older result: the
        # same reading from the delivered groups and time ledger, with no trigger rates
        gems = trial_pick.known_gems(getattr(self, "ctx", None)) if mains else {}
        use = final.get("required_use") or trial_pick.reading(mains, final, gems, is_button, meta_socketed(list(mains), gems),
                                                              {"groups": facts.get("skillGroups") or []})
        unused = {**trial_pick.unpaid(mains, final, gems, is_button), **use["unused"]}
        idle = use["idle"] if trial_pick.REQUIRED_USED else {**use["idle"], **use["unused"]}
        for skill, why in unused.items() if trial_pick.REQUIRED_USED else ():  # (SEARCHB47: never a green line)
            checks.append(trial_pick.check_row(skill, why))
        if gone := final.get("main_missing"):  # (SEARCHB48)
            checks.append(trial_pick.main_row((final.get("skeleton") or {}).get("main_skill"), gone))
        for line in required_time_flags(idle):  # (MAINRULE5: the manager's 06:46 decision 1)
            self.notes.append(line)
        for skill, how in (use.get("unread") or {}).items():  # (SEARCHB49, A67-564)
            self.notes.append(f"Whether the boss fight uses {skill}, which you required, isn't known ({how}). "
                              + ("Part of that may be its own." if "goes by a name" in how else "None of the DPS above is counted from it."))
        alternative = None  # (ADVICE1's 25% advice is retired: the variants replace it)
        unpaid_row, named_unpaid = named_main_unpaid(setup, final)  # (FINALIZE7: can't be cast)
        if unpaid_row is not None:
            checks.append(unpaid_row)
        failing = [c for c in checks if c["ok"] is False]
        reasons = [trial_pick.reason(c) or f"{c['label']}: requested {c['requested']}, delivered {c['delivered']}" for c in failing]
        if note := sustain_only_note([c["label"] for c in failing]):
            reasons.append(note)
        # (SEARCHB50, FRESH1's D96) the search's own lines: a reason only while the check of the delivered build fails too
        unmet, worth = verdict.split(final.get("problems") or [], checks)
        reasons += unmet
        self.notes += [f"Worth knowing: {line}." for line in worth]
        if final["dps"] <= 0:
            # Nothing to maximize: PoB doesn't model this skill's damage (PLAN.md §10)
            reasons.append(f"PoB calculates no damage for {facts.get('mainSkill') or 'the main skill'} with any setup "
                           "tried, so its damage isn't modeled yet; it needs a ledger entry (Phase 4)")
        if not final["verified"]:
            values = final.get("verify_values") or {}  # (FINALIZE9: both numbers, bt44 F22)
            reasons.append("the exported PoB code didn't reload to the same numbers: " + ", ".join(
                f"{k} ({values[k][0]} delivered, {values[k][1]} reloaded)" if k in values else k
                for k in final["verify_mismatch"]))
        broken = (final.get("tree_check") or {}).get("broken") or []
        if broken:
            # Never expected: the search only allocates what PoB can path to; said loudly if it happens
            reasons.append("the passive tree breaks the game's allocation rules: "
                           + ", ".join(f"{b['name']} ({b['id']})" for b in broken[:8])
                           + (f" and {len(broken) - 8} more" if len(broken) > 8 else "")
                           + " can't be reached from the class start or through a socketed jewel")
        for jewel in final.get("radius_jewels") or []:
            if jewel.get("unconnected"):
                self.notes.append(f"{jewel['name']} (Jewel {jewel['socket']}) lets the tree take "
                                  f"{len(jewel['unconnected'])} passive{'s' if len(jewel['unconnected']) > 1 else ''} "
                                  "without a connection; taking the jewel out drops them")
        for slot, why in (final.get("empty_slots") or {}).items():  # (SEARCH71: never a silent empty gear slot)
            self.notes.append(f"WARNING: {slot} is left empty: {why}.")
        for o in final.get("open_sockets") or []:  # (SEARCH34: an open support socket is a red flag, said with its reason)
            self.notes.append(f"WARNING: {o['skill']}'s group ({o['kind']}) has {o['open']} empty support socket"
                              f"{'s' if o['open'] > 1 else ''}: " + "; ".join(o["reasons"]))
        left_out = final.get("left_out") or {}
        for reason in dict.fromkeys(left_out.values()):
            names = sorted(name for name, why in left_out.items() if why == reason)
            self.notes.append(f"Not proposed: {', '.join(names)}. {reason[0].upper()}{reason[1:]}.")
        for row in final.get("gem_levels") or []:  # (GEM65: what held a gem under its usable level / a curse off the boss)
            self.notes.append(f"Gem level: {row}.")
        if final.get("excluded_dps"):
            self.notes.append(f"PoB's Full DPS ({final['pob_full_dps']:,.0f}) also counts {final['excluded_dps']:,.0f} from "
                              f"effects that need enemies to die ({', '.join(final['excluded_from'])}); a single boss "
                              "never triggers them, so they're left out of the boss DPS above (the clear estimate "
                              "counts them).")
        if self.seed_start:
            start = self.seed_start
            taken = "; ".join(start["notes"])
            self.notes.append(f"Your PoB code measured {start['dps']:,.0f} boss DPS here, with only the conditions "
                              "the build sustains and the request applied" + (f" ({taken})" if taken else "")
                              + f". Its line of searches never ends below that; this result: {final['dps']:,.0f}.")
        for flask in final.get("flasks") or []:
            if flask.get("part_time"):  # (Search.weigh_uptimes: MECHC5's flask share-of-fight spec)
                self.notes.append(f"{flask['slot']} ({flask['name']}): its effect is up {flask['uptime']:.0%} of a boss "
                                  "fight, and the DPS above counts it at that share; the code leaves its slot switched "
                                  "on, so PoB itself counts it whole")
            if not flask["counted"]:
                why = (flask.get("full_pool") or "")  # (MECHC4: Life / Mana filling up ends it, not only its charges)
                why = (f"{why[0].upper()}{why[1:]}" if why else
                       f"Charge generation keeps its effect up {flask['uptime']:.0%} of a boss fight (no kills refill it)")
                self.notes.append(f"{flask['slot']} ({flask['name']}): {why}, so its effect isn't "
                                  "counted and its slot is left switched off in the code"
                                  + (f"; its {flask['pool']} recovery counts at {flask['recovery']:,.0f}/s"
                                     if flask["pool"] and flask["recovery"] > 0 else ""))
        named_zero = named_main_zero(setup, final)
        # (FINALIZE7) a named main its costs hold at x0: its WARNING in named_zero's place (it says why it deals none)
        named_zero = named_unpaid or named_zero
        if named_zero is None and (own_zero := named_main_own_zero(setup, final)):
            self.notes.append(own_zero)
        # (FINALIZE1) a named main the involvement check fails: its own WARNING, said first (below)
        named_short = None if named_zero else named_main_short(mains or None, failing, final)
        if named_zero and not NAMED_MAIN_FIRST:
            self.notes.insert(0, named_zero)
        source_note, label = damage_source(final.get("label") or "", facts.get("mainSkill"), final, named_zero)
        if source_note and not named_short:  # (FINALIZE1: the involvement WARNING already names the real sources)
            self.notes.insert(0, source_note)
        self.notes += final.get("budget_notes") or []  # (SEARCH71: Gems.budget_guard)
        self.notes += final.get("free_supports") or []  # (SEARCH36: plain notes, no asterisk: the game's own rule)
        self.notes += final.get("role_notes") or []  # (ROLES1: Gems.role_notes)
        skipped_gems = merge_unloadable(dict(getattr(self, "unloadable_gems", None) or {}), final.get("unloadable_gems"))
        final["skipped_gems"] = skipped_gems  # (SEARCH73, AUDIT74's A67-105: the gems PoB couldn't load, named)
        if unloadable_row(skipped_gems):
            self.notes.append(unloadable_row(skipped_gems))
        # (PARSE2, the manager 13 Dec 16:37) the changes PoB's calculation failed on: scored invalid, counted, named
        failed = merge_unloadable(dict(getattr(self, "recalc_failed", None) or {}), final.get("recalc_failed"))
        final["recalc_failed"] = failed
        if recalc_failed_row(failed):
            self.notes.append(recalc_failed_row(failed))
        self.notes += assumption_notes(final.get("assumptions") or [])
        from builder.data import quest_nodes  # (QUEST1; THE USER 14 Dec, "Offer them, labelled")

        if (quest_note := quest_nodes.note(final.get("ascendancy_nodes") or [])) and quest_note not in self.notes:
            self.notes.append(quest_note)
        self.notes += final.get("quest_notes") or []  # (SEARCHB48: quest_choices.notes, the campaign rewards' choices)
        if reasons:
            # Said plainly, before anything else: no build met every requirement
            self.notes.insert(0, f"No build that meets every requirement was found in this search; this is the closest "
                                 f"one ({len(reasons)} requirement{'s' if len(reasons) > 1 else ''} not met, listed below). The cheapest "
                                 "relaxations say what to change; more search time can also help.")
        for note in reversed(final.get("swap_first") or []):  # (SLOTS1: a ticked item in weapon swap, the first line)
            self.notes.insert(0, note[0].upper() + note[1:] + ".")
        if NAMED_MAIN_FIRST and (named_zero or named_short):  # (FINALIZE1: the named main's failure is the FIRST note)
            self.notes.insert(0, named_zero or named_short)
        partial_build.label(self, final)
        if missed := self.missed_before(failing):
            self.notes.append(missed)
        if self.worse_note:  # (SEARCHB49: before everything else)
            self.notes.insert(0, self.worse_note)
        unfinished_rows = self.unfinished_rows(final)  # (the "Not finished" rows; relaxations reads them too)
        result = self._base("ok" if not reasons else "infeasible")
        result.update({
            "feasible": not reasons,
            "reasons": reasons,
            "relaxations": relaxations(failing, unfinished_rows),
            "skeleton": final["skeleton"], "label": label, "skeleton_label": final["label"],
            "dps_sources": final.get("dps_sources") or [],  # (SEARCH70: the boss DPS by source, largest first)
            "main_involvement": final.get("involvement"),  # (SEARCH71: the named main's share, each source's part)
            # (ADVICE1's advice, retired by MAINRULE2: always None; kept so an old reader finds the key)
            "alternative_advice": alternative,
            # (MAINRULE2) {"table": the share table by skill, "flagged": [...], "variants": {skill: ...}}
            "required_skills": required_view.get("view"),
            # (SEARCHB47) required skills only flagged for no time in the fight (travel, curses): the green line names them
            "required_idle": list(idle),
            "alternative_watch": advice_mod.watch(getattr(self, "alt_pool", None), final),  # (ADVICE1: its cost; GEMR35: why a variant showed or not)
            "summary": {**{k: facts[k] for k in ("className", "ascendClassName", "level", "mainSkill", "allocated",
                                                  "ascendancyAllocated")},
                        # (FIXUP2 row 3, BUILDTEST11 F41) a main skill the game data leaves unnamed shows the bridge's label
                        "mainSkill": facts.get("mainSkill") or facts.get("mainSkillLabel") or ""},
            "ascendancy_nodes": final.get("ascendancy_nodes") or [],  # (UI7; BUILDTEST4: the result view lists them)
            "dps": {**(lambda h: {"full": h[0], "delivered": h[1], "unsettled": True} if h[1] is not None
                       else {"full": h[0]})(unsettled_headline(final)),  # (FINALIZE12, Q5: the lower headline)
                    "main": final["main_dps"], "pob_full": final.get("pob_full_dps"),
                    "excluded": final.get("excluded_dps"), "excluded_from": final.get("excluded_from"),
                    "added": final.get("added_dps") or {}},  # (damage computed outside PoB, by source: SEARCH14)
            # What was maximized, and the clear estimate beside boss DPS (PLAN.md §5.5)
            "objective": {"goal": self.request.objective, "value": final.get("value", final["dps"])},
            "clear": {**(final.get("clear_estimate") or {}), "approximate": True,
                      "basis": f"monster life cleared per second in a map pack of {PACK_SIZE} (PLAN.md §5.5); "
                               "PoB doesn't model clear speed"
                               + ("; read on a map (its monsters, packs and kills), the DPS beside the boss"
                                  if final.get("halves") else "")},
            **({"halves": final["halves"]} if final.get("halves") else {}),  # (MISSING6, U104: both sides' numbers, the cost)
            "stats": facts["stats"], "checks": checks, "code": final["code"], "verified": final["verified"],
            # (FINALIZE12: the reload check's readings: what differed, the config inputs it restored first, and what
            # differed before they came back)
            "verify_values": final.get("verify_values") or {}, "reload_restored_config": final.get("reload_restored_config"),
            "verify_before_restore": final.get("verify_before_restore"),
            # (PBEXPORT10) the code for the user's PoB (no tool-only item lines) and what it left out; `code` is the tool's
            "pob_code": final.get("pob_code") or final["code"], "pob_code_removed": final.get("pob_code_removed") or [],
            # (THE USER 14 Dec) every item's lines, also for entries the finish / the user's code made without them
            # (PBEXPORT10: read from the user's code, so a tool-only line is never shown as an affix)
            "gear": fill_item_lines(final["gear"], final.get("pob_code") or final["code"]), "spent": spent, "owned": owned,
            # (MISSING9 O10) required things dearer than the whole budget, counted as owned: what they cost on top
            "beyond_budget": {"items": beyond, "total": round(missing9.on_top(beyond), 2)} if beyond else None,
            "squire_gear": final.get("squire_gear") or {},  # (ITEMS22: the Squire's own items, its assumptions row)
            "squire": final.get("squire"),  # (SQUIRE2: his skills, where his items go, what is missing; None without him)
            "groups": final["groups"], "conditions": final["conditions"],
            "play_guide": final.get("play_guide") or [],
            "quests": final["quests"], "warnings": facts["warnings"], "skeleton_problems": problems,
            "main_skill_warning": named_zero,
            "assumptions": final.get("assumptions") or [], "flasks": final.get("flasks") or [],
            "skipped_gems": final.get("skipped_gems") or {},  # (SEARCH73, A67-105: {gem: trials left out}, PoB lacks it)
            "seed": self.seed_start,
            "blind_spots": annotate_blind_spots(final.get("blind_spots") or []),
            "timing": final.get("timing"), "escalations": final.get("escalations"),
            "requirement_weights": final.get("multipliers"),
            "radius_jewels": final.get("radius_jewels") or [], "tree_check": final.get("tree_check"),
            "reapply_drift": final.get("reapply_drift"),  # (SEARCH32: inner.reapply_drift)
            "press_choices": final.get("press_choices") or {},  # (FINALIZE5: the delivered press split, FRESH_PRESS)
            "virtual": final.get("virtual") or {},  # (SEARCHB32, UI13: the 1.0 virtual ascendancy, for rescore_saved)
            "open_sockets": final.get("open_sockets") or [],  # (SEARCH34: Gems.open_sockets)
            "why_items": final.get("why_items") or {},  # (SEARCHC1: Gear.why_items, the per-slot "why this item")
            "line_worth": final.get("line_worth") or {},  # (WIN1: Gear.line_worths, for the price check)
            "corpse_pairs": final.get("corpse_pairs") or [],  # (SEARCH72: Sacrifice + undead minion trials)
            # (SEARCHB30: code version, rules, tree, game data, PoB data, so a reload can say "made by an older version")
            "made_with": final.get("made_with") or made_with_now(),
            "final_regrow": final.get("final_regrow") or [],  # (SEARCH35: Tree.final_regrow's tries, what it kept)
            "unfinished": unfinished_rows,  # (SEARCHD1: the "Not finished" section, unfinished.py)
            "floor": getattr(self, "floor_check", None),  # (SEARCHD1: a Continue / focus run against its seed)
            "final_lines": getattr(self, "final_lines", None),  # (SEARCH64: the FINAL_LINES finalists, finished)
            # (SEARCHB34: the coarse pass's rows per line and finalize's, and the safety net when it fired)
            "coarse_fill": ({"lines": getattr(self, "coarse_rows", []), **(final.get("coarse_fill") or {})}
                            if coarse_fill.on() else None),
        })
        for line in (final.get("coarse_fill") or {}).get("safety_net") or []:  # (SEARCHB34: said loudly)
            result["warnings"] = [*(result.get("warnings") or []), line]
        result["shopping"] = shopping_list(result, self.ctx.data, self.report_prices(), TradeClient().stats(offline=True),
                                           self.variant)
        if final.get("timeless_seeds"):  # (SEEDS1 part D: the best seeds of each Timeless jewel for this build)
            from builder.data.trade_links import with_links
            result["timeless_seeds"] = with_links(final["timeless_seeds"], result["shopping"].get("league"))
        from builder.report.rare_flags import flag_extrapolated
        flag_extrapolated(result)  # (R10 REL6, A67-360: extrapolated rares labelled on the card and in the Budget check)
        from builder.report import budget_verdict
        budget_verdict.settle(result)  # (ITEMS22, AUDIT99 A67-360: within budget only on guessed prices = a warning)
        result["checklist"] = checklist(result)
        return partial_build.head(result, final)

    def unfinished_rows(self, final: dict) -> list[dict]:
        """(SEARCHD1) What the time budget cut off in the delivered build, each row with its plain line (`text`): the run's
        own stages, the delivered line's state and finalize's rows (the rounds' unfinished.note), where the line's last
        pass and its gear round stopped, and support sockets finalize's fill ran out of time on."""
        best = self.best or {}
        state = best.get("state") or {}
        found = [r for r in self.unfinished]
        if self.should_cancel():
            found.append({"step": "search", "part": "the whole build", "done": None, "of": None, "unit": "",
                          "detail": "the search was stopped before its time was up; this is its best build so far"})
        resume = (final.get("line") or {}).get("resume") or (best.get("line") or {}).get("resume")
        if resume:
            found.append({"step": "search pass", "part": "the whole build", "done": None, "of": None, "unit": "",
                          "detail": f"the last pass over the build stopped at its '{resume}' step when time ran out, so "
                                    "the steps after it didn't run again on this build"})
        gear_resume = (best.get("gear") or {}).get("resume") if isinstance(best.get("gear"), dict) else None
        if gear_resume:
            # (FINALIZE1: the flask and charm slots come after the belt in the gear round, so a cut round never reaches
            # them; with none equipped (finalize's flask_report rows: one per equipped flask / charm) the row says so)
            from builder.search.inner import spend_points_on

            flasks = ("; the flask and charm slots come after them and are empty"
                      if spend_points_on() and not final.get("flasks") else "")
            found.append({"step": "gear round", "part": f"{gear_resume} and the slots after it", "done": None, "of": None,
                          "unit": "", "detail": "the last full gear round ran out of time before these slots; each kept "
                                                "the item it had" + flasks})
        focus = getattr(self.request, "focus", None)
        for o in final.get("open_sockets") or []:
            if focus is not None and (focus.kind != "group" or focus.skill != o.get("skill")):
                continue  # (a focus run's finalize has no fill time: only the focused group's sockets are its business)
            if any("ran out" in reason for reason in o.get("reasons") or []):
                # (FINALIZE12: a group the light fill reached says what it found, not "before it tried everything")
                light = next((r for r in o.get("reasons") or [] if "the light fill" in r), None)
                found.append({"step": "supports", "part": f"{o['skill']}'s group", "done": None, "of": None, "unit": "",
                              "detail": f"{o['open']} support socket{'s' if o['open'] > 1 else ''} left open: " + (
                                  light if light else "the fill's time ran out before it tried everything")})
        # (the manager, 24 Nov 13:48: bridge JEWEL3's short-jewel notes, Jewels.unfinished_notes in 54427fd1, which reach
        # the result as assumptions labelled "Not finished: the <base> jewel in <slot> fills N of its M affix slots")
        for note in final.get("assumptions") or []:
            found_jewel = re.match(r"Not finished: the (.+) jewel in (.+) fills (\d+) of its (\d+) affix slots",
                                   str(note.get("label") or ""))
            if found_jewel:
                base, slot, filled, slots = found_jewel.groups()
                found.append({"step": "jewels", "part": slot, "done": int(filled), "of": int(slots), "unit": "affix slots",
                              "detail": f"the {base} jewel is kept as it is; " + str(note.get("basis") or "").split(
                                  ". A part-filled")[0].replace("It stopped because ", "it stopped because ")})
        rows = unfinished.merge(found, state.get("unfinished"), final.get("unfinished"))
        return [{**row, "text": unfinished.describe(row)} for row in rows]

    def report_prices(self) -> dict:
        # (UI5) market prices, owned augments too: the shopping list frees one copy per owned entry (request.owned_*)
        beside = getattr(self.price_table, "beside", None) or {}  # (PRICE1: one set of prices, the table's)
        return {"augments": getattr(self.ctx, "augment_market", self.ctx.augment_prices), "gems": self.ctx.gem_prices,
                "league": self.payload["league"],
                "emotions": self.ctx.emotion_prices,
                "rare_model": self.payload["rare_model"], "materials": self.payload.get("craft_prices"),
                "exchange_from": self.price_table.exchange_from() if hasattr(self.price_table, "exchange_from") else None,
                "exchange_quiet": self.price_table.exchange_quiet() if hasattr(self.price_table, "exchange_quiet") else None,
                "unique_versions": beside["unique_versions"] if "unique_versions" in beside
                else unique_versions.load(self.payload["league"])}

    def variant(self, name: str) -> str | None:
        price = self.price_table.unique(name) if self.price_table is not None else None
        return price.variant if price else None


MODEL_NAMES = {"archon": "Elemental Archon", "energy": "meta-skill Energy", "darkness": "Darkness",
               "traveller": "Traveller's Wisdom", "elemental_expression": "Elemental Expression",
               "leylines": "larger Time-Lost radius", "harmony": "Harmony Within",
               "resist_rings": "resistances per equipped item", "maelstrom": "Melting Maelstrom's pulses",
               "guided_hand": "Guided Hand's Ancestral Boost", "sanguine": "Sanguine Tides",
               "deadly_resolve": "Deadly Resolve's slashes"}
# Display names only, for the models the ledger names that MODEL_NAMES doesn't list (COVB4's three, passive_models.py,
# and others). MODEL_NAMES is also the list tests/test_engine_whatif.py checks for what-if coverage; these haven't been
# checked there yet (SEARCH4 routes it), so they stay out of it rather than claim a coverage nobody verified
MODEL_LABELS = {"no_mercy": "No Mercy's Hit share", "rhythm_of_ice": "Rhythm of Ice's echoed casts",
               "different_skills": "different skills used recently", "arcane_surge": "Arcane Surge's uptime",
               "charges": "charge generation", "debuff_uptimes": "debuff uptimes", "gem_stat": "gem stats PoB never reads",
               "glory": "Glory", "infusion_supply": "Infusion supply", "iron_ward": "Iron Ward",
               "marks": "Mark limit", "parry": "Parry", "rage": "Rage", "remnant_supply": "Remnant supply",
               "shocked_ground": "Shocked Ground", "usage": "skill usage", "wither": "Wither stacks"}


def model_name(model: str) -> str:
    """A custom model's name in the result (a model MODEL_NAMES doesn't name yet: its id with spaces)."""
    return MODEL_NAMES.get(model) or MODEL_LABELS.get(model) or model.replace("_", " ")


def annotate_blind_spots(lines: list[dict]) -> list[dict]:
    """Mark the ignored lines a ledger entry stands in for, and those a custom model reads."""
    from builder.ledger import model_entry, readable, translate

    annotated = []
    for line in lines:
        # (TREADM1, AUDIT77 A67-129: a passive line skips items_only entries, as the bridge does: Entry.on_tree)
        translated = translate(line["line"], tree=str(line.get("source") or "").startswith("passive:"))
        if entry := model_entry(line["line"]):
            # builder/search/models.py: its effect is in the result's assumptions
            model = model_name(entry.raw["model"])
            line = {**line, "modeled_by": entry.raw["model"], "corrected_by": entry.id,
                    "as": [f"part of the {model} model (see the assumptions)"], "confidence": entry.confidence}
        # (a line off the passive tree shows its translation only where the ledger applies it on items: unconditional
        # lines and, since COV17, share: lines; flag:, if: and mult: lines apply on passives only. Before, share: lines
        # on items were shown as not applied: SEARCH13)
        elif translated and (translated[0].on_items or line["source"].startswith("passive:")):
            entry, replacement = translated
            line = {**line, "corrected_by": entry.id, "as": [readable(r) for r in replacement],
                    "confidence": entry.confidence}
            if not replacement and entry.raw.get("absorbed_by"):  # counted through an assumption already at its maximum
                line["as"] = [f"already counted at its maximum by an assumption: {entry.raw['absorbed_by']}"]
        annotated.append(line)
    return annotated


FOCUS_WRAP = 25.0  # (SEARCHD1) a focus run's finalize time: export, reload check, facts, the seed's floor beside it


# (SEARCHD1; the manager, 24 Nov 13:48: the floor for every seeded run) POE2_SEARCH_SEED_FLOOR=0 turns it off, for measuring
# its cost only
SEED_FLOOR = os.environ.get("POE2_SEARCH_SEED_FLOOR", "1") != "0"


def attempt_floor(run: Run) -> bool:
    """(SEARCHD1) Every run with a readable seed code (a pasted build, Continue) finalizes its seed beside the best: the
    floor it never falls below."""
    return SEED_FLOOR and bool(run.payload["request"].get("seed_code"))


def short_text(deficits: list[dict]) -> str:
    """(SEARCHD2) The requirements a build misses, in plain words: each by its label, a request floor with how far short
    (a share of the floor), a game limit and the default survive floor (soft, ranked after the rest) said as such."""
    parts = []
    for d in deficits:
        if d.get("hard"):
            parts.append(f"{d['label']} (a game limit)")
        elif d.get("hard") is None:
            parts.append(f"{d['label']} (the default survive floor, {number(d.get('amount')):.0%} short)")
        else:
            parts.append(f"{d['label']} ({number(d.get('amount')):.0%} short)")
    return "; ".join(parts) if parts else "none"


def main_change_note(request: Any, seed: dict, final: dict) -> str | None:
    """(SEARCHD4; THE USER 28 Nov: an import gets a free choice of its damage skills) When the delivered build's central
    skill (the one the build is set up around: its Skeleton.main_skill) isn't the one the run started from: both, with
    both numbers (the build it started from, scored here, and the result). None when it didn't change.
    (MAINRULE2 / MAINRULE3, THE USER 19 Dec: no main-skill category, one list of required skills) The start is the pasted
    code's saved skill, or on a Continue run the continued result's central skill (request.origin.central_skill; the
    manager's Q3 decision, 19 Dec: a Continue run may change it, and says so). A required skill stays in the build either
    way: the note says so when the one left is required."""
    origin = getattr(request, "origin", None)
    continued = getattr(origin, "central_skill", None)
    saved = continued or (seed.get("skeleton") or {}).get("main_skill")
    chosen = (final.get("skeleton") or {}).get("main_skill")
    if not saved or not chosen or saved == chosen:
        return None
    before, after = number(shown_dps(seed)), number(shown_dps(final))
    change = f", {(after / before - 1) * 100:+,.0f}%" if before > 0 else ""
    what = "the continued build's" if continued else "the saved"
    on = "the continued build" if continued else "your code"
    head = (f"Central skill (the one the build is set up around): {chosen} instead of {what} {saved} ({after:,.0f} DPS "
            f"against {before:,.0f} for {on} on {saved}, scored here{change}).")
    required = [n.lower() for n in getattr(getattr(request, "require", None), "skills", None) or []]
    kept = (f" {saved} is a required skill, so it stays in the build beside {chosen}." if saved.lower() in required
            else f" Require {saved} to keep it in the build.")
    if after >= before:
        start = (f"A Continue run starts from {saved} but may change the central skill when another" if continued
                 else "The search chose the central skill that")
        return f"{head} {start} does the most damage within the request.{kept}"
    # (SEARCHD6; SEARCHD5's b15, POE2T6145: "-99%" beside "the one that does the most damage") lower DPS: the start
    # missed the request's requirements, which rank first (replaced_seed_note says how)
    missed = short_text(seed.get("deficits") or [])
    why = (f"{on} on {saved} misses the request's requirements ({missed}), and a build that misses less ranks first, "
           "even at lower DPS" if missed != "none" else
           f"{on} on {saved} ranks lower on the request's requirements and goal together")
    return f"{head} {why[0].upper()}{why[1:]}, so {chosen} is delivered.{kept}"


def replaced_seed_note(seed: dict, final: dict) -> str:
    """(SEARCHD2) Why the search's build was delivered instead of the pasted one: builds rank by how far they are short of
    the request's requirements first (game limits count ten times a floor; the soft survive floor not at all), then the
    request's goal (objective.rank_key), so a build that misses less wins even at lower DPS."""
    seed_short, final_short = shortfall(seed["deficits"]), shortfall(final["deficits"])
    seed_dps, final_dps = number(shown_dps(seed)), number(shown_dps(final))
    head = (f"The build you gave was {seed_short:.3g} short of the requirements; this one is {final_short:.3g} short, "
            f"at {final_dps:,.0f} DPS instead of {seed_dps:,.0f}.")
    if round(final_short, 6) < round(seed_short, 6):
        why = ("It is delivered instead because builds rank by how far they miss the requirements first (a game limit "
               "counts ten times a request floor) and on the request's goal (DPS, for a boss run) only after that")
        if final_dps < seed_dps:
            why += ", even at lower DPS"
        why += "."
    else:
        why = ("It is delivered instead because it misses the requirements no more and ranks higher on the default survive "
               "floor and the request's goal together.")
    return (f"{head} {why} Short in the build you gave: {short_text(seed['deficits'])}. Short in this one: "
            f"{short_text(final['deficits'])}.")


def tree_nodes(code: str | None) -> set[int]:
    """The allocated passives in a PoB code (its Spec's nodes)."""
    if not code:
        return set()
    match = re.search(r'<Spec\b[^>]*\bnodes="([^"]*)"', codes.decode(code))
    return {int(n) for n in match.group(1).split(",") if n.strip().isdigit()} if match else set()


_ITEM_TAG = re.compile(r"^(?:\{[^}]*\})+")
_ITEM_TAIL = ("Corrupted", "Sanctified", "Mirrored", "Sockets:", "Rune:", "Catalyst:", "CatalystQuality:", "<ModRange",
              "Unidentified", "Split", "Fractured Item", "Synthesised Item")


def fill_item_lines(gear: dict, code: str | None) -> dict:
    """(THE USER 14 Dec: "there are no details for each item on the gear result page") A gear entry whose affixes list is
    empty (the finish's quick rares, items kept from the user's code, magic charms) shows only its name and base. Fill
    each such non-unique entry's affixes with its item's explicit lines from the delivered code (the lines after
    'Implicits: N' and its N implicit lines, tags stripped; sockets / runes / corruption left to their own fields), and
    its implicits with those N lines. An entry that already lists affixes is left as it is. Read-only: nothing scored."""
    if not code or not gear:
        return gear
    try:
        xml = codes.decode(code)
    except Exception:  # noqa: BLE001 (an unreadable code: the entries stay as they are)
        return gear
    texts = {m.group(1): m.group(2) for m in re.finditer(r'<Item id="(\d+)"[^>]*>(.*?)</Item>', xml, re.S)}
    slots = {}
    for tag in re.findall(r"<Slot\b[^>]*>", xml):  # (attributes in any order: PoB writes itemId before name)
        name, item_id = re.search(r'\bname="([^"]+)"', tag), re.search(r'\bitemId="(\d+)"', tag)
        if name and item_id and item_id.group(1) != "0":
            slots[name.group(1)] = item_id.group(1)
    for slot, entry in gear.items():
        if not isinstance(entry, dict) or entry.get("affixes") or entry.get("unique") or slot not in slots:
            continue
        text = texts.get(slots[slot])
        if not text:
            continue
        lines = [_ITEM_TAG.sub("", line.strip()) for line in text.strip().splitlines()]
        at = next((i for i, line in enumerate(lines) if line.startswith("Implicits:")), None)
        if at is None:
            continue
        try:
            count = int(lines[at].split(":", 1)[1])
        except ValueError:
            continue
        implicits = [line for line in lines[at + 1:at + 1 + count] if line]
        explicit = [line for line in lines[at + 1 + count:] if line and not line.startswith(_ITEM_TAIL)]
        entry["affixes"] = explicit
        if implicits and not entry.get("implicits"):
            entry["implicits"] = implicits
    return gear


def _gear_view(gear: dict | None) -> dict | None:
    if not gear:
        return None
    return {"name": gear.get("name"), "base": gear.get("base"), "affixes": gear.get("affixes") or [],
            "runes": gear.get("runes") or [], "price": gear.get("price")}


def _group_view(groups: list[dict] | None, index: int | None, skill: str | None) -> list[str] | None:
    group = next((g for g in groups or [] if g.get("index") == index), None) or next(
        (g for g in groups or [] if g.get("gems") and g["gems"][0].get("name") == skill), None)
    return [g.get("name") for g in group["gems"]] if group else None


def _gem_lists(groups: list[dict] | None, skip: int | None = None) -> list:
    """The player's own groups' gems, in order (an item- or passive-granted group comes with its item or passive)."""
    return [[x.get("name") for x in g.get("gems") or []] for g in groups or [] if not g.get("fromItem")
            and g.get("index") != skip]


def whole_build_steps(focus: dict, final: dict) -> list[str]:
    """(UI10, 22 Dec; the manager 03:25: "when whole-build improvements were left out, say so once") What a one-part run
    left open outside its part, in a few words each: "3 passive points unspent". The rows and warnings that would say the
    same one by one ("Not finished", empty slots, open sockets) are taken out of `final`; the part's own stay."""
    kind, left = focus["kind"], []
    rows = {("passive tree", "the main tree"): "tree", ("spirit", "persistent skills"): "", ("jewels", "empty jewel sockets"): "jewels"}
    kept = []
    for row in final.get("unfinished") or []:
        own = rows.get((row.get("step"), row.get("part")))
        if own is None or own == kind:
            kept.append(row)
        else:
            left.append((row.get("detail") or "").split(":")[0])
    final["unfinished"] = kept
    sockets = final.get("open_sockets") or []
    mine = [o for o in sockets if kind == "group" and o.get("skill") == focus.get("skill")]
    if count := sum(int(o.get("open") or 0) for o in sockets if o not in mine):
        left.append(f"{count} support socket{'s' if count > 1 else ''} open")
    final["open_sockets"] = mine
    empty = final.get("empty_slots") or {}
    final["empty_slots"] = {slot: why for slot, why in empty.items() if kind == "slot" and slot == focus.get("slot")}
    if others := [slot for slot in empty if slot not in final["empty_slots"]]:
        left.append("nothing in " + ", ".join(others))
    return [text for text in left if text]


def focus_report(focus: dict, report: dict, seed_final: dict | None, final: dict, ctx: Any) -> dict:
    """(SEARCHD1) The part's before / after, the whole build's DPS before / after, and any held part that differs between
    the seed as finalized and the delivered build (expected: none)."""
    before = seed_final or {}
    out = {**focus, **{k: report.get(k) for k in ("part", "passes", "converged", "undone", "rebuild", "kept_start", "broke",
                                                   "problem", "setup_seconds", "overtime")},
           "dps_before": before.get("dps"), "dps_after": final.get("dps"), "held_changed": []}
    kind = focus["kind"]
    index = (report.get("group_index") or focus.get("group")) if kind == "group" else None
    if kind == "slot":  # (SEARCHB33: both through fill_item_lines, as the held parts below)
        out["before"] = _gear_view(fill_item_lines(copy.deepcopy(before.get("gear") or {}),
                                                   before.get("code")).get(focus["slot"]))
        out["after"] = _gear_view(fill_item_lines(copy.deepcopy(final.get("gear") or {}),
                                                  final.get("code")).get(focus["slot"]))
    elif kind == "group":
        out["before"] = _group_view(before.get("groups"), index, focus.get("skill"))
        out["after"] = _group_view(final.get("groups"), index, focus.get("skill"))
    old, new = tree_nodes(before.get("code")), tree_nodes(final.get("code"))
    if kind == "jewels":  # (JEWEL9, on loan) one more jewel round: its own view (jewels.focus_view)
        from builder.search.jewels import focus_view
        groups = _gem_lists(before.get("groups")) != _gem_lists(final.get("groups"))
        return focus_view(out, before, final, old, new, ctx, groups)
    if kind == "tree":
        names = {n["id"]: n.get("name") for n in (getattr(getattr(ctx, "data", None), "tree", None) or {}).get("nodes", [])}
        out["before"], out["after"] = {"passives": len(old)}, {"passives": len(new)}
        out["added"] = sorted(names.get(i) or str(i) for i in new - old)
        out["removed"] = sorted(names.get(i) or str(i) for i in old - new)
    if not before:
        return out
    if kind != "tree" and old != new:
        out["held_changed"].append("passive tree")
    # (SEARCHB33; TRAIN185C's POE2T32578 / 32582: a Gloves-only run "changed" 9 held items, DPS before = after) the
    # result's fill_item_lines (5819b5358) fills an entry's empty affixes IN PLACE on the delivered gear from its code,
    # while the seed's entries (items kept from the user's code: affixes []) stay empty: the same item read as two. Both
    # sides are compared through the same filled view, on copies (each from its own build code)
    gear_a = fill_item_lines(copy.deepcopy(before.get("gear") or {}), before.get("code"))
    gear_b = fill_item_lines(copy.deepcopy(final.get("gear") or {}), final.get("code"))
    for slot in sorted(set(gear_a) | set(gear_b)):
        if not (kind == "slot" and slot == focus["slot"]) and _gear_view(gear_a.get(slot)) != _gear_view(gear_b.get(slot)):
            out["held_changed"].append(f"item in {slot}")
    if _gem_lists(before.get("groups"), index) != _gem_lists(final.get("groups"), index):
        out["held_changed"].append("skill groups")
    return out


def named_main_zero(named: str | None, final: dict) -> str | None:
    """(SEARCH69; COV76's bt2 via the manager 9 Dec 05:37) A main skill the request NAMES that deals none of the boss DPS
    while other skills deal it all is said as a WARNING at the top of the notes (and in the result's
    main_skill_warning), never a silent FEASIBLE: bt2 asked for Ancestral Warrior Totem, its group held no Attack for
    the spirits to use, and the build read FEASIBLE 35,629 with the totem's own DPS 0 (Ancestral Spirits 93%). None
    when no main is named (the search chose it), when the main deals damage, or when nothing does (that is a reason
    already).

    (BUILDTEST9 bt30, POE2T16266: a Warbringer Shockwave Totem read "deals none of the boss DPS above (635)" while the
    result's own main_involvement gave the totem's Shockwave Slam, in Shockwave Totem's own group, 393 DPS = 62% (the
    Slam 296 + its Poison 97). PoB's main entry for a totem / meta is the placing skill, main_dps 0; the damage of a
    skill the main's group grants or triggers, or one the main triggers as a meta (involvement.weights' whole-weight
    "own" reasons), IS the main's.) So the warning reads final["involvement"] too: any such source with damage, no
    warning. A payoff the main only primes doesn't count here: the main deals none of that itself."""
    if not named or final.get("dps", 0) <= 0 or (final.get("main_dps") or 0) > 0:
        return None
    own = ("the main skill's own damage", f"in {named}'s own group", "triggered by ")
    for source in ((final.get("involvement") or {}).get("sources") or []):
        why = str(source.get("why") or "")
        if (source.get("dps") or 0) > 0 and (source.get("involved") or 0) >= 1.0 and why.startswith(own) \
                and (not why.startswith("triggered by ") or why.endswith("the main skill")):
            return None
    return (f"WARNING: you asked for {named} as the main skill, but it deals none of the boss DPS above "
            f"({final['dps']:,.0f}): all of it comes from other skills in the build. The setup {named} needs to deal "
            "damage itself may be missing (a socketed skill it uses, a charge it costs, a condition it needs).")


# (FINALIZE1; BUILDTEST5's bt28, 11 Dec: Invoker, Tempest Bell named; The Covenant's Life cost priced the Bell to 0.7 of
# 2,189 boss DPS, the headline Quarterstaff Strike's, delivered with no warning on f7e09f73f, which predates SEARCH71's
# involvement check and SEARCH73's cost guard) THE USER, 9 Dec: a named main must be involved in the majority of the
# damage. On main the check fails such a build (a failing requirement row), but its WARNING (damage_source's, only when
# one other source passes half) came below the "No build ... was found" note, or not at all (several sources, none over
# half). So a failed involvement check, or a named main dealing nothing (named_main_zero), is the result's FIRST note.
# POE2_SEARCH_NAMED_MAIN_FIRST=0: the old order
NAMED_MAIN_FIRST = os.environ.get("POE2_SEARCH_NAMED_MAIN_FIRST", "1") != "0"


def request_mains(request: Any) -> list[str]:
    """(MAINRULE2) The request's REQUIRED skills (involvement.required_of: require.skills, an old main folded in first),
    [] with none."""
    return involvement_mod.required_of(request)


# (MAINRULE5; the manager's 21 Dec 06:46 decision 1, THE USER may overrule) a press rate that gives a required skill no
# time isn't refused by default (a required movement skill, Leap Slam, isn't forced into the boss rotation at a DPS cost:
# FINALIZE4's guard stays an A/B under POE2_SEARCH_MAIN_RULE); the results FLAG it instead, beside the out-damaged flag.
# Judged only for skills that take the player's time, from the delivered build's time ledger (models.player_time_ledger's
# note in final["assumptions"]) and press choices (final["press_choices"]): the central skill with no share of the fight
# (and not one that keeps its whole rate), or a required skill whose pressed group(s) were granted no time / uses or
# whose chosen press rate is 0. A required skill that takes no presses (a persistent buff, a triggered or granted skill)
# isn't judged by time. NO_TIME_MIN: a share of the fight, "none" within float noise (inner.NAMED_MAIN_TIME_MIN's)
NO_TIME_MIN = trial_pick.NO_TIME_MIN
TIME_LEDGER_LABEL = trial_pick.TIME_LEDGER_LABEL


def required_time_flags(idle: dict[str, str]) -> list[str]:
    """(MAINRULE5) One FLAG line for each required skill nothing uses in the boss fight that isn't a failure (see
    NO_TIME_MIN's note): {skill: why} (trial_pick.reading's "idle")."""
    return [f"FLAG: required {skill} gets no time in the boss fight: {why}. It is kept in the build as you asked (for use "
            "outside the boss rotation, such as movement); its boss DPS counts none of it."
            for skill, why in idle.items()]


def required_skills_view(required: list[str], inv: dict | None, pooled: dict | None, final: dict,
                         not_central: dict[str, str] | None = None) -> dict:
    """(MAINRULE2; THE USER 19 Dec: "One list, flag + variant") {"view": {"table", "flagged", "variants"} or None,
    "lines": the notes}: the share table by skill (the worker's involvement report's "skills", else rebuilt from its
    sources), a FLAG line for each required skill a skill the search added out-damages (never a failure), and for each
    flagged skill the best variant the search saw where it carries the damage (advice.variants), or "none found".
    (MAINRULE3, the manager's Q1 decision) a flagged skill the screen never tried as the central skill (`not_central`:
    Run.not_central, {skill: why}) gets "Not tried as the central skill: <why>" in place of a bare "No variant"; (Q2) a
    flag with no damage lists what the skill enables (involvement.enables)."""
    if not required or not inv or not inv.get("sources"):
        return {"view": None, "lines": []}
    table = inv.get("skills")
    if not isinstance(table, dict):
        table = involvement_mod.skill_table(involvement_mod._source_rows(inv), required)
    flagged = list(table.get("flagged") or [])
    found = advice_mod.variants(flagged, pooled, final)
    for skill, why in (not_central or {}).items():
        if skill in found and not found[skill].get("found"):
            found[skill] = {"skill": skill, "found": False, "tried": False, "why": why,
                            "text": f"Not tried as the central skill: {why}."}
    lines = []
    rows = {r["skill"]: r for r in table.get("rows") or []}
    for skill in flagged:
        line = (involvement_mod.flag_text(rows[skill], table, involvement_mod.enables(inv, skill)) if skill in rows
                else f"{skill} (required) is flagged.")
        lines.append(f"{line} {found[skill]['text']}")
    return {"view": {"table": table, "flagged": flagged, "variants": found}, "lines": lines}


def setup_main(request: Any, final: dict) -> str | None:
    """(MAINRULE1) The named main the delivered setup's main group holds (its skeleton's main, when it is one of the
    named mains; else the first named main), None with none named. The own-damage / cost warnings read the main
    group's numbers (final's main_dps, main_cost_cut), so they name that main."""
    mains = request_mains(request)
    sk = (final.get("skeleton") or {}).get("main_skill") if isinstance(final.get("skeleton"), dict) else None
    return sk if sk in mains else (mains[0] if mains else None)


def named_main_short(named: str | list[str] | None, failing: list[dict], final: dict) -> str | None:
    """(FINALIZE1; MAINRULE1) The WARNING for named mains the involvement check fails (`failing`: the result's failing
    check rows; final["involvement"]: involvement.report's sources and "rule"), naming the sources that make the
    headline. None when no main is named or the check passes."""
    if not named or not any(c.get("label") == involvement_mod.LABEL for c in failing):
        return None
    inv = final.get("involvement") or {}
    if not involvement_mod.half_rule():
        mains = [named] if isinstance(named, str) else list(named)
        row = next(c for c in failing if c.get("label") == involvement_mod.LABEL)
        rule = row.get("rule") or {}
        short = [m for m in rule.get("mains") or [] if not number(m.get("involved")) > number(rule.get("bar"))]
        who = ", ".join(f"{m['name']} ({number(m['involved']):,.0f})" for m in short) or ", ".join(mains)
        bar = (f"{rule['bar_skill']}, a skill you didn't name, deals {number(rule.get('bar')):,.0f} of it"
               if rule.get("bar_skill") else "no skill outside the named ones deals any of it")
        return (f"WARNING: you asked for {', '.join(mains)} as the main skill{'s' if len(mains) > 1 else ''}, but "
                f"{who} {'does' if len(short) == 1 else 'do'} not out-damage every skill you didn't name in the boss "
                f"DPS above ({number(final.get('dps')):,.0f}): {bar}. Each named main (counting what it triggers or "
                f"primes) must deal more than any skill not named, so this build fails the request; this search found "
                f"none where they do. The sources table and the skill cost rows below say what holds "
                f"{'it' if len(short) == 1 else 'them'} back (a cost it can't keep up is cut to what the build pays).")
    named = named if isinstance(named, str) else ", ".join(named)
    s = inv.get("share")
    others = [x for x in inv.get("sources") or [] if number(x.get("involved")) < 1.0][:3]
    where = ("; most of it comes from " + ", ".join(f"{x['name']} {number(x['dps']):,.0f} ({number(x['share']):.0%})"
                                                     for x in others)) if others else ""
    return (f"WARNING: you asked for {named} as the main skill, but it is involved in only "
            f"{'none' if s is None else f'{s:.1%}'} of the boss DPS above ({number(final.get('dps')):,.0f}){where}. "
            f"A named main must be involved in over half of the damage, so this build fails the request; this search "
            f"found none where {named} carries the damage. The sources table and the skill cost rows below say what "
            f"holds it back (a cost it can't keep up is cut to what the build pays)."
            )


# (FINALIZE7; POE2T20736, the manager 12 Dec 02:01 (2): "a named main that does 0 itself cannot be right if Living
# Lightning is something Arc triggers (no Arc cast, no trigger) ... the headline must FLAG a named main at 0 own DPS
# regardless of its involvement share") Arc read 0 own DPS because the cost cap (Assumptions.mana_cap) held it at
# x0.000: its Mana income read -4,556/s (regeneration 48.4 less 4,585.7/s of the boss's landed damage Mind over Matter
# takes from Mana), so it can't be cast. Living Lightning, made by Arc's own Lightning hits, was still credited 187.6
# DPS (assumptions.living_lightning reads the source skill's PoB Speed, which the cap's DPS line doesn't slow), and that
# carried the involvement share to 51%. A named main its costs hold at or below CAST_CUT of its pace can't be used, so
# nothing it triggers or grants happens either: a FAILING row ("Named main skill can be used") and the first note, as
# the involvement check's. CAST_CUT 0.01 (LOW: x0.01 is one cast in a hundred; the fired case is x0.000).
# POE2_SEARCH_MAIN_UNPAID=0: as before (no row, no note).
MAIN_UNPAID = os.environ.get("POE2_SEARCH_MAIN_UNPAID", "1") != "0"
CAST_CUT = 0.01
UNPAID_LABEL = "Named main skill can be used"


def named_main_unpaid(named: str | None, final: dict) -> tuple[dict | None, str | None]:
    """(FINALIZE7) (failing check row, WARNING) for a named main the cost cap holds at or below CAST_CUT of its pace
    (final["main_cost_cut"], inner.main_cost_cut); (None, None) otherwise, or with the switch off."""
    cut = final.get("main_cost_cut")
    if not MAIN_UNPAID or not named or cut is None or number(cut) > CAST_CUT:
        return None, None
    inv = final.get("involvement") or {}
    credited = [x for x in inv.get("sources") or [] if number(x.get("involved")) > 0 and number(x.get("dps")) > 0]
    via = ("; the damage counted as its own (" + ", ".join(f"{x['name']} {number(x['dps']):,.0f}" for x in credited[:3])
           + f") needs {named} to be used, so it doesn't happen either") if credited else ""
    row = {"label": UNPAID_LABEL, "requested": f"its costs paid (above x{CAST_CUT:g} of its pace)",
           "delivered": f"x{number(cut):.3f}", "ok": False,
           "note": "the cost cap ('Mana paid a second: the use rate the build can sustain' and the other pools' rows) "
                   "slows the main to what its pools pay; at this share it is almost never cast"}
    return row, (f"WARNING: you asked for {named} as the main skill, but the build can't pay its costs: it is used at "
                 f"x{number(cut):.3f} of its pace, so it deals none of the boss DPS above ({number(final.get('dps')):,.0f}) "
                 f"itself{via}. This build fails the request; the skill cost rows below say which pool runs dry and why.")


def named_main_own_zero(named: str | None, final: dict) -> str | None:
    """(FINALIZE7; the manager 12 Dec 02:01 (2): flag a named main at 0 own DPS regardless of its share) A plain note
    (not a WARNING: THE USER's 9 Dec rule counts what its group triggers or grants as its own) when a named main's own
    entry reads 0 and named_main_zero / named_main_unpaid haven't said so (a totem's placing skill, BUILDTEST9's bt30)."""
    if not MAIN_UNPAID or not named or number(final.get("dps")) <= 0 or number(final.get("main_dps")) > 0:
        return None
    inv = final.get("involvement") or {}
    credited = [x for x in inv.get("sources") or [] if number(x.get("involved")) > 0 and number(x.get("dps")) > 0]
    if not credited:
        return None
    return (f"{named}'s own entry reads 0 DPS: the damage counted as {named}'s is "
            + ", ".join(f"{x['name']} {number(x['dps']):,.0f} ({x.get('why') or 'involved'})" for x in credited[:3]) + ".")


MAIN_SOURCE_SHARE = 0.5  # (SEARCH70) a main skill under this share of the boss DPS, another source the largest: re-labelled
# (FINALIZE4; BUILDTEST6's bt10, POE2T20613: Lich, Essence Drain, labelled "damage mostly from Full DoT DPS (100%)" with a
# WARNING that the main dealt 0%) PoB's combined Full DPS rows name no skill (involvement.POOLED: Calcs.lua puts every
# skill's plain damage over time in one "Full DoT DPS" row, and "Full Impale DPS" / "Full Decay DPS" likewise), so the
# name match gave a DoT main none of its own DoT. A pooled row is now split as the named rows are (the main's part of the
# named rows; all of it when no named row deals damage), as the involvement check splits it (LOW), and is never named as
# the build's "real source". POE2_SEARCH_POOLED_SPLIT=0: as before.
POOLED_SPLIT = os.environ.get("POE2_SEARCH_POOLED_SPLIT", "1") != "0"


def damage_source(label: str, main: str | None, final: dict, named_zero: str | None = None) -> tuple[str | None, str]:
    """(SEARCH70; COV80's bt3 (k) via the manager 9 Dec 08:56: 4,036 of 4,136 DPS from the Shrine Sceptre's meteors while
    Detonate Dead, used 0 times, was the label and the play guide's main) When the build's main skill deals under
    MAIN_SOURCE_SHARE of the boss DPS and another source deals the most (final["dps_sources"]), the label says the real
    source and a note says plainly where the damage comes from. Returns (note or None, label). A named main dealing 0
    keeps SEARCH69's WARNING (`named_zero`) as its note."""
    sources = final.get("dps_sources") or []
    if not sources or not main or final.get("dps", 0) <= 0:
        return None, label
    top = sources[0]
    # (a row is the main skill's when its name holds the main's: PoB's Full DPS rows name a minion's damage by the
    # summoning skill (Calcs.lua 373-380) and an ailment's "Best Bleed DPS (<source skill>)")
    # (U221: an added source's name has no apostrophe: Queen's Procession's own swarm, 95% of the damage, read as "not from
    # the main skill Queen's Procession (0%)")
    ours = lambda name: involvement_mod.plain(main) in involvement_mod.plain(name)  # noqa: E731
    mine = sum(s["share"] for s in sources if ours(s["name"]))
    if POOLED_SPLIT:  # (FINALIZE4: a pooled row split as the named rows are, never the "real source")
        named = [s for s in sources if s["name"] not in involvement_mod.POOLED]
        pooled = sum(s["share"] for s in sources if s["name"] in involvement_mod.POOLED)
        named_total = sum(s["share"] for s in named)
        split = mine / named_total if named_total > 0 else 1.0
        mine += split * pooled
        if not named:
            return None, label
        top = dict(named[0], share=named[0]["share"] * (1.0 + (pooled / named_total if named_total > 0 else 0.0)))
    if mine >= MAIN_SOURCE_SHARE or ours(top["name"]) or top["share"] < MAIN_SOURCE_SHARE:
        return None, label
    source = top["name"].replace(" (computed outside PoB)", "")
    # (GEMR35, POE2T34617: Spark named + The Watcher in the Dark, Spark involved in 68% by the named-main check (the Foul
    # Eyes its Hits start, its group's Bleed), yet labelled "damage mostly from Foul Eye Beam" with a WARNING "not from
    # the main skill Spark (6%)": the name match counts only rows that carry the main's name. THE USER's rule (memory
    # named-main-involvement, 9 Dec: "it's fine if the main skill actually triggers other skills to go off") counts what
    # the main triggers or primes, so when the involvement check (final["involvement"], the same check the score's
    # floor reads) credits the named main with over half, the label stays and the note is plain, not a WARNING.)
    inv = final.get("involvement") or {}
    if (not named_zero and str(inv.get("main") or "").lower() == main.lower()
            and number(inv.get("share")) > involvement_mod.INVOLVED_SHARE):
        why = next((s.get("why") for s in inv.get("sources") or [] if s.get("name") == top["name"] and s.get("why")), "")
        return (f"Most of the boss DPS above ({top['share']:.0%}) comes from {source}" + (f" ({why})" if why else "")
                + f"; {main} deals {mine:.0%} itself, and counting what it sets off it is involved in "
                f"{number(inv.get('share')):.0%} of the damage, so it stays the build's main skill."), label
    new = f"{label} · damage mostly from {source} ({top['share']:.0%})"
    if named_zero:
        return None, new
    return (f"WARNING: most of the boss DPS above ({top['share']:.0%}) comes from {source}, not from the main skill "
            f"{main} ({mine:.0%}): the build is labelled by its real damage source. Sources: "
            + ", ".join(f"{s['name']} {s['dps']:,.0f}" for s in sources[:4]) + "."), new


def relaxations(failing: list[dict], unfinished_rows: list[dict] | None = None) -> list[str]:
    """The smallest change to the request that the delivered build would satisfy.

    (COV80 build test bt2, 09 Dec: the old text said rare gear "arrives in Phase 3", stale since rares joined the search;
    a run whose gear round the deadline cut kept filler items in the slots after the cut, so its "most found" is a
    time limit, not the best the request allows: the hint says so when an unfinished row is a gear step.)"""
    gear_cut = any(str(row.get("step") or "").lower().startswith("gear") for row in unfinished_rows or [])
    more = ("; the gear round didn't finish (see Not finished), so Continue or a longer search can raise it"
            if gear_cut else "")
    # (FINALIZE1; BUILDTEST7 F2: bt3's "lower the energy shield floor to 820, the most found" with ~110 passive points
    # unspent) unspent points come first: the floor is short of what the build's own points can buy
    points = next((row for row in unfinished_rows or [] if row.get("step") == "passive tree"), None)
    if points is not None:
        unspent = str(points.get("detail") or "").split(":")[0]
        more = (f"; but {unspent} (see Not finished), so Continue or a longer search can raise it first"
                + (", and the gear round didn't finish either" if gear_cut else ""))
    hints = []
    for check in failing:
        label, delivered = check["label"], check["delivered"]
        if label == "DPS gate":
            hints.append(f"lower the DPS gate to {whole_below(delivered, check.get('have'))}{more}")
        elif check["requested"].startswith("≥"):
            hints.append(f"lower the {label.lower()} floor to {whole_below(delivered, check.get('have'))}, the most found in "
                         f"this search while meeting the other requirements{more}")
        elif label == "Buttons":
            hints.append(f"allow {delivered.split()[0]} buttons")
        elif label == involvement_mod.LABEL:  # (SEARCH71)
            hints.append(f"name no main skill (let the search choose it): {delivered} of the damage involves the one "
                         "named")
        elif label == "Budget":
            hints.append(f"raise the budget to {delivered}")
        elif label.startswith(trial_pick.USED_LABEL):  # (SEARCHB47)
            hints.append(f"search longer, or take {label.split(': ', 1)[-1]} off the required skills: this search found no "
                         "build that uses it and meets the rest as well")
        elif label.startswith(trial_pick.MAIN_LABEL):  # (SEARCHB48)
            hints.append(f"allow the item or passive that grants {label.split(': ', 1)[-1]}, or another skill")
        else:
            hints.append(f"relax '{label}' (delivered: {delivered})")
    return hints


def whole_below(delivered: str, have: float | None = None) -> str:
    """(UI10; FRESH_AUDIT A10) A delivered figure as a floor the user can type and this build meets: the floors are whole
    numbers, so 24.6 (shown with its decimal because 25 was asked for) becomes 24, never the 25 it just missed. `have`:
    the figure itself (AUDIT107 A67-522: 30.6 against 75 is shown as 31, and a floor of 31 isn't met either)."""
    if have is not None and math.isfinite(have):
        return re.sub(r"^(just under )?-?[\d,]+(\.\d+)?", lambda _: f"{math.floor(have):,}", delivered, count=1)
    if near := re.fullmatch(r"just under (-?[\d,]+)", delivered):  # (constraints.fmt_against's words for 24.99999)
        return f"{int(near.group(1).replace(',', '')) - 1:,}"
    m = re.match(r"-?[\d,]+\.\d+", delivered)
    return f"{math.floor(float(m.group().replace(',', ''))):,}{delivered[m.end():]}" if m else delivered


def optimize(request: BuildRequest, **kwargs: Any) -> dict:
    """Run the optimizer on a request; see Run for the keyword arguments."""
    return Run(request, **kwargs).execute()


def short_pool(result: dict) -> str | None:
    """(SEARCHB26) Why a gate's reading of this result is VOID: its pool started fewer PoB engines than asked (Run.
    pool_started; inside the PC queue another PoE2 run can hold the slots), so it did less work than the arm it's
    compared with. None when the pool was full, or for a result from before the count was kept (no workers_asked).
    (SEARCHB46) A build delivered unfinished (its finish failed) is no reading of the search either."""
    if partial := result.get("partial"):
        return f"an unfinished build: {partial.get('why')}"
    asked, started = result.get("workers_asked"), result.get("workers")
    if asked is None or started is None or started >= asked:
        return None
    return f"short pool: {started} of {asked} PoB engines started"
