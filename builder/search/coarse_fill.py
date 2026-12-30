"""(SEARCHB34) The COARSE pass: every part of the build filled first, the fine pass after it.

THE USER, 18 Dec 2026 (memory search-coarse-then-fine; first raised 3 Dec): "we need a coarse pass that goes thru each
part of the build and fills in everything, whatever it can find that provides a reasonable DPS increase while
maintaining the requirements set by the user. after that's done, then the fine pass starts, checking for the larger
gains across the build. giving everything a "basic fill" at the end because it ran out of time is going to end up with
obviously bad results. everything that the fine pass doesn't finish by the end of the time limit should still get a
note on the results page though". (POE2T33382, run1 1800 s: 20 support sockets of 4 side groups delivered EMPTY because
the only fill they got was finalize's, and its time ran out.)

What it does (the switch POE2_SEARCH_COARSE_FILL=1; OFF by default until its A/B is read):
- `coarse_pass(search, end)` runs on a line's state at the START of each fine-pass task (run.py's focus rounds; the
  first round's task gets the planned window, later ones a top-up) and at the start of finalize, BEFORE the polish.
  It fills each open part with the search's own adaptive pickers, never brute force, each kept on its own checks (score
  no lower, no shortfall grown, the budget, the bans and the button cap: the pickers' candidate lists hold them):
    supports  every open support socket of every fillable group (main, meta, granted meta, side, free):
              Gems.light_fill (one what-if ranking of the legal supports, up to LIGHT_SUPPORT_TRIES real trials, the
              first no lower kept; LIGHT_FULL_SET: the best fitting one otherwise), an empty granted meta first gets
              its spell (granted_meta_round, as finalize's light_supports);
    gear      each empty or white gear slot: Gear.gear_round on those slots (the search's own gear step);
    flasks    each empty flask / charm slot the belt allows: Gear.flask_fill;
    passives  unspent passive points: Tree.grow (the search's tree step; NOT the quick fill: POE2T33861);
    ascendancy unspent ascendancy points: Search.spend_ascendancy;
    jewels    each allocated jewel socket left empty: spend_jewels_round (Jewels.fill);
    spirit    unreserved Spirit over the spare floor: spend_spirit_round;
    gem levels every gem at its highest payable level: relevel_all.
  Each step runs under kept_stop (a hard stop at its window that keeps what it found). A step with nothing to do costs
  a census read and nothing else, so the top-ups are cheap once the build is whole.
- The time limit then cuts only the fine pass: the probe / focus rounds and finalize's polish and refinements. Their
  own fills (finalize's full support fill, the fillers, the light forms) still run, now on a whole build: what they
  can't reach keeps the coarse pick.
- `coarse_parts` (carried in the line's state) names every coarse pick; `unreached_notes` at the end turns each pick
  the fine pass never judged into a "Not finished" row: which part, what it holds, what the fine pass would have tried.
- `safety_net_notes`: finalize's end-of-run bare fills (the fillers' short bare fill, the light support fill) are a
  safety net that should never fire with the coarse pass on; when one does, it is said loudly.
"""

from __future__ import annotations

import os
from typing import Any

from builder import clock
from builder.search import quick_turn, stage_log, unfinished

# The step order: the biggest DPS levers first (supports, then gear), the cheap completions after.
# (POE2T33860, the first real run: supports first starved the rest. Its lines reached the focus stage with 79 passive
# points unspent and 6 gear slots empty, deep in penalties (score -35.8), so every support trial grew a shortfall and none
# was kept, while the support step took the whole ~60 s window. The cheap steps that give the build its resources go
# first: the quick point fill took 0.7 s for 40 evaluations there, the coarse gear 4.5 s.)
STEPS = ("sweep", "passives", "gear", "supports", "ascendancy", "flasks", "jewels", "spirit", "gem levels")
# Each step's share of what is left of the window when it starts (a step that ends early gives its time to the next).
# LOW: set from finalize_costs.json's readings of the same steps' finalize forms on 3 workers (light supports ~45 s
# default, fillers 34 s, quick fill 10 s, flask fill (light) ~20 s, gem levels 6 s) and from POE2T33382's finalize
# (open sockets 232 s for 868 evaluations): the weights only order the window, the census decides what runs.
# (SEARCHB37, POE2T35017 on run1fixed: the sweep, the step that fills the sockets, had ~3 s of a 40 s window, less than
# one ranked read of the main group (2-15 s) plus one commit (~3-5 s), so it committed nothing; the upgrade (supports)
# is fine-pass work. Sweep 1 -> 8, supports 4 -> 1: the sweep now gets ~47% of the window. LOW, set from that probe)
WEIGHTS = {"sweep": 8.0, "supports": 1.0, "gear": 3.0, "passives": 2.0, "ascendancy": 0.3, "flasks": 1.0, "jewels": 1.0,
           "spirit": 0.5, "gem levels": 0.3}
def upgrade_on() -> bool:
    """POE2_SEARCH_COARSE_UPGRADE (ON with the coarse pass; "0" off): the supports step upgrades the swept picks with
    real trials (optimize_supports) when no socket is open."""
    return os.environ.get("POE2_SEARCH_COARSE_UPGRADE", "1") != "0"


# The first fine-pass task's coarse window, as a share of the run's asked seconds: at least MIN_SHARE, at most
# MAX_SHARE, and never more than MAX_TASK_SHARE of the task itself (LOW; the measured coarse seconds are in the result,
# "coarse_fill", so the next readings set it on data).
MIN_SHARE = 0.05
MAX_SHARE = 0.25
MAX_TASK_SHARE = 0.6
# A later fine-pass task's top-up: at most this share of the task (only what is still open runs).
TOPUP_SHARE = 0.3
# Finalize's top-up before the polish: at most this share of the polish window (only what is still open runs).
FINAL_SHARE = 0.6
STATE_KEY = "coarse_parts"
NOTE_STEP = "fine pass"
SAFETY_STEP = "safety net"

WOULD = {  # (plain words: the results page's "Not finished" rows read them, SEARCHB34 item 3)
    "supports": "every legal support in each socket, each scored for real on the full DPS, and swapping out supports "
                "that add nothing",
    "gear": "every base, rare and unique the budget allows in this slot, each scored for real",
    "flasks": "every flask or charm this slot can take, each scored for real",
    "passives": "regrowing the passive tree point by point under your requirements",
    "ascendancy": "every full ascendancy allocation, each scored",
    "jewels": "a rare jewel built for this socket and every unique jewel, each scored for real",
}


def on() -> bool:
    """POE2_SEARCH_COARSE_FILL=1 (read at call time, so a test or a run sets it per process), or the quick turn that is
    built on it (U330 B, quick_turn)."""
    return os.environ.get("POE2_SEARCH_COARSE_FILL", "0") == "1" or quick_turn.on()


def round_on() -> bool:
    """POE2_SEARCH_COARSE_ROUND (ON with the coarse pass; "0" off: the coarse pass inside the first focus round's tasks,
    as before). THE USER, 18 Dec: "we need a coarse pass that goes thru each part of the build and fills in everything
    ... after that's done, then the fine pass starts": the coarse pass runs as its OWN round, after the halving and
    before focus round 0, until each line is whole; the focus rounds get what is left of the total."""
    return on() and os.environ.get("POE2_SEARCH_COARSE_ROUND", "1") != "0"


# (SEARCHB38) The coarse round's passes per task: a pass runs every step once (each in its share of the window), so a
# step a pass cut, or a part a later step opened, gets another pass. It stops when the build is whole, when a pass
# filled nothing and no step was cut (nothing left that a repeat would reach: coarse_tried bars a repeat at the same
# state), or at the window's end. LOW: a guard against a loop that fills one part a pass forever.
ROUND_PASSES = 6


def until_whole(search: Any, end: float, where: str = "round") -> dict:
    """coarse_pass repeated until the build is whole, a pass makes no progress, or `end`. One row like coarse_pass's:
    `seconds` the total, `before` the first pass's counts, `after` / `whole` / `cut` the last pass's, `filled` merged,
    `steps` summed, `passes` the count, `rows` the passes' rows (first 20)."""
    started = clock.now()
    rows: list[dict] = []
    while clock.now() < end and len(rows) < ROUND_PASSES:
        row = coarse_pass(search, end, where, later=bool(rows))
        rows.append(row)
        if row.get("whole") or (not row.get("filled") and not row.get("cut")):
            break
    if not rows:
        found = census(search)
        return {"where": where, "seconds": 0.0, "before": _counts(found), "after": _counts(found), "filled": {},
                "whole": whole(found), "cut": list(STEPS), "steps": {}, "rows": [], "passes": 0}
    filled: dict[str, Any] = {}
    steps: dict[str, float] = {}
    for row in rows:
        for step, got in (row.get("filled") or {}).items():
            if isinstance(got, dict) and isinstance(filled.get(step), dict):
                merged = dict(filled[step])
                for key, picks in got.items():
                    merged[key] = list(dict.fromkeys([*(merged.get(key) or []), *(picks or [])]))
                filled[step] = merged
            elif isinstance(got, list) and isinstance(filled.get(step), list):
                filled[step] = list(dict.fromkeys([*filled[step], *got]))
            else:
                filled[step] = got
        for step, sec in (row.get("steps") or {}).items():
            steps[step] = round(steps.get(step, 0.0) + float(sec or 0.0), 2)
    last = rows[-1]
    return {"where": where, "seconds": round(clock.now() - started, 2), "before": rows[0].get("before"),
            "after": last.get("after"), "filled": filled, "whole": bool(last.get("whole")), "cut": last.get("cut") or [],
            "steps": steps, "passes": len(rows),
            "rows": [r for row in rows for r in (row.get("rows") or [])][:20]}


def probes_on() -> bool:
    """POE2_SEARCH_COARSE_PROBES=1 (with the coarse pass on): each probe task coarse-fills its line at its end, so the
    halving cut compares whole builds (a support-hungry skeleton no longer loses the cut for want of supports)."""
    return on() and os.environ.get("POE2_SEARCH_COARSE_PROBES", "0") == "1"


# A probe's coarse reserve, as a share of its seconds: the first round's (no reading yet), and the bounds a measured
# reading is held in (LOW: a probe's line is short-lived, so its coarse fill gets at most PROBE_MAX_SHARE of it).
PROBE_FIRST_SHARE = 0.3
PROBE_MIN_SHARE = 0.1
PROBE_MAX_SHARE = 0.45
PROBE_MARGIN = 1.2


def probe_reserve(probe: float, measured: list[float] | None = None) -> float:
    """A probe task's coarse reserve: the slowest coarse fill the last probe round measured (times PROBE_MARGIN),
    held within PROBE_MIN_SHARE..PROBE_MAX_SHARE of the probe's seconds; PROBE_FIRST_SHARE before any reading."""
    if not measured:
        return PROBE_FIRST_SHARE * probe
    return min(PROBE_MAX_SHARE * probe, max(PROBE_MIN_SHARE * probe, PROBE_MARGIN * max(measured)))


def planned_seconds(asked: float, task_seconds: float) -> float:
    """The first fine-pass task's coarse window: MAX_SHARE of the run's asked seconds, at most MAX_TASK_SHARE of the
    task, at least MIN_SHARE of the asked seconds (when the task has it). The pass ends early when the build is whole,
    and what it didn't reach is topped up at the start of the next task, so this is a ceiling, not a spend."""
    window = min(MAX_SHARE * asked, MAX_TASK_SHARE * task_seconds)
    return max(0.0, min(task_seconds, max(window, MIN_SHARE * asked)))


# The census: what is open --------------------------------------------------------------------------------------------

def open_sockets(search: Any) -> list[dict]:
    """Every fillable group with an open support socket: {index, skill, open, kind}. The groups Gems.fill_targets names
    with the side groups (main, meta, granted meta, side, free), enabled ones only."""
    gems = getattr(search, "gems", None)  # (a stand-in Search with no Gems: nothing to fill, test_searchb36_arm_first)
    out = []
    try:
        targets = gems.fill_targets(side=True)
        groups = search.build.groups()
    except Exception:  # (a stand-in search without gems: nothing to fill)
        return out
    seen: set[int] = set()
    for meta, index, kind in targets:
        group = gems.supports_group(groups, meta, index)
        if group is None or not group.get("enabled", True) or group["index"] in seen:
            continue
        seen.add(group["index"])
        names, first, open_ = gems.socket_use(group, meta)
        if open_ > 0 and names:
            out.append({"index": group["index"], "skill": names[0], "open": open_, "kind": kind,
                        "gems": tuple(names), "meta": meta})
    return out


def open_gear(search: Any) -> list[str]:
    """The gear slots (no flask / charm) empty or holding a white (Normal) item."""
    empty = list(search.gear_census()["empty"])
    try:
        white = [s for s in search.gear.white_slots() if s not in empty]
    except Exception:
        white = []
    return empty + white


def census(search: Any) -> dict:
    """What is open now, per step (the counts the coarse pass works through; a cheap read)."""
    from builder.search import inner

    out: dict[str, Any] = {"supports": open_sockets(search), "gear": open_gear(search)}
    try:
        out["passives"] = int(search.tree.points_left())
    except Exception:
        out["passives"] = 0
    try:
        out["jewels"] = list(inner.empty_jewel_sockets(search))
    except Exception:
        out["jewels"] = []
    return out


def _spent(search: Any) -> float:
    try:
        return round(float(search.build.spent()), 1)
    except Exception:
        return 0.0


def part_keys(search: Any, found: dict) -> dict[str, list[tuple[str, Any]]]:
    """Each open part as (key, item) per step: a key changes when the part's own state does (a group's gems; a slot's or
    a jewel socket's budget spent so far; the points left and the budget), so a part the coarse pass tried and left open
    is tried again only after something it depends on moved."""
    spent = _spent(search)
    return {"supports": [(f"s:{x['index']}:{'|'.join(x['gems'])}", x) for x in found["supports"]],
            "gear": [(f"g:{slot}:{spent}", slot) for slot in found["gear"]],
            "jewels": [(f"j:{socket}:{spent}", socket) for socket in found["jewels"]],
            "passives": [(f"p:{found['passives']}:{spent}", found["passives"])] if found["passives"] > 0 else []}


def untried(search: Any, found: dict) -> dict:
    """`found` less the parts the coarse pass already tried and left open at the same state (search.coarse_tried):
    THE USER's 26 Nov rule, no repeated tries at an unchanged build state (POE2T33863: each later top-up spent 33-37 s
    re-trying the same sockets and the same unfillable jewel socket, all of it taken from the fine pass)."""
    tried = getattr(search, "coarse_tried", None) or set()
    if not tried:
        return found
    keys = part_keys(search, found)
    out = dict(found)
    for step in ("supports", "gear", "jewels"):
        out[step] = [item for key, item in keys[step] if key not in tried]
    if keys["passives"] and keys["passives"][0][0] in tried:
        out["passives"] = 0
    return out


def whole(found: dict) -> bool:
    """No socket, gear slot, passive point or jewel socket open."""
    return not (found["supports"] or found["gear"] or found["passives"] or found["jewels"])


# The pass ------------------------------------------------------------------------------------------------------------

def _supports(search: Any, end: float, rows: list, open_parts: bool = True) -> dict:
    """Gems.light_fill on every open socket under kept_stop: a HARD stop at `end` that keeps what it found (POE2T33860:
    finalize's light form, with the build's stop disarmed, checks its deadline only between sockets and overran each
    task's window by up to 25 s). An empty granted meta gets its spell first (granted_meta_round, as finalize's light
    supports does), in ROLE_SEED_SHARE of the window. Returns {group index: picks} for the groups that got one."""
    from builder.search import gems as gems_module
    from builder.search import inner

    gems = search.gems
    before = {g["index"]: [x["name"] for x in g["gems"]] for g in search.build.groups()}

    def fill() -> bool:
        if not open_parts:  # (every open socket already tried at this state (no-repeat): upgrades only)
            if clock.now() < end and hasattr(gems, "optimize_supports"):
                gems.optimize_supports(end, 12, False)
            return True
        start = clock.now()
        if gems_module.ROLE_SEED_SPELL and getattr(gems, "granted_meta_groups", lambda: [])():
            gems.granted_meta_round(start + (end - start) * gems_module.ROLE_SEED_SHARE, fill=False)
            sweep(search, end)  # (a granted meta that just got its spell)
        if open_sockets(search):
            gems.light_fill(end)  # (real trials, a socket at a time, for what the sweep couldn't fit)
        # (the manager 19 Dec 04:58: "THEN spend the coarse window upgrading those picks with real trials") the
        # search's own supports step (main / meta / granted groups, the highest-value ones) in what is left
        if clock.now() < end and hasattr(gems, "optimize_supports"):
            gems.optimize_supports(end, 12, False)
        return True

    # (SEARCHB37, POE2T35021: Sandblast's resolved set (+0.016) was kept by the sweep inside this step, then the step's
    # window stop fired and kept_stop compared with the score the step began on, read on another settle (ROLES16's
    # gap), and put the set back. The sweep watches its own window and moves the boundary after each set it keeps:
    # it runs first, outside the kept_stop)
    if open_parts:
        sweep(search, end)  # (anything still open: the cheap sweep first)
    inner.kept_stop(search, end, "supports (coarse)", fill)
    # (POE2T33861: the hard stop usually cuts light_fill before it returns its picks, while kept_stop keeps the picks it
    # made (17 -> 9 open sockets reported as "0 filled"): the picks are read from each group's gems, before and after)
    picked: dict[int, list[str]] = {}
    for g in search.build.groups():
        old = before.get(g["index"])
        if old is None or not g["gems"] or not old or g["gems"][0]["name"] != old[0]:
            continue
        added = [x["name"] for x in g["gems"] if x.get("support") and x["name"] not in old]
        if added:
            picked[g["index"]] = added
    filled = sum(len(v) for v in picked.values())
    rows.append([f"supports (coarse): {len(picked)} group(s), {filled} socket(s) filled", round(search.build.score, 4)])
    return picked


# A side group's set may cost the build's score at most this much (ln units, ~1%) and still go in (LOW: its picks read
# ~+0.0% on their real trials in POE2T33861's finalize, so the set is a fill, not a gain; the fine pass judges it).
BATCH_SLACK = 0.01


def _budget(search: Any) -> tuple[float | None, float]:
    """(the request's budget in divines or None when it can't be read, the build's spend now)"""
    try:
        spent = float(search.build.spent())
    except Exception:
        return None, 0.0
    budget = getattr(getattr(search.gems, "ctx", None), "budget", None)
    return (float(budget) if budget is not None else None), spent


def _price(search: Any, name: str) -> float:
    try:
        priced = search.gems.ctx.gem_price(name)
    except Exception:
        return 0.0
    return float((priced or (0.0,))[0] or 0.0)


# (the manager 19 Dec 04:58, THE USER's directive: the coarse pass fills EVERY part first, an empty support socket is a
# red flag) A group's sweep commits at most SWEEP_TRIES sets before it settles for a shorter one (LOW: a search-effort
# cap; POE2T33864-33871's batches kept their set on the 1st-3rd commit).
SWEEP_TRIES = 3  # (misses in a row for one socket before the group settles)
# (ROLES16 for SEARCHB37) POE2_COARSE_BASELINE_COMMIT=0: the group's baseline is build.score as its turn begins (before);
# POE2_COARSE_PACE_ONLY_WHEN_LOWER=0: the main's paid pace vetoes a pick whatever its score (before)
BASELINE_COMMIT = os.environ.get("POE2_COARSE_BASELINE_COMMIT", "1") != "0"
PACE_ONLY_WHEN_LOWER = os.environ.get("POE2_COARSE_PACE_ONLY_WHEN_LOWER", "1") != "0"
# (SEARCHB37) POE2_COARSE_CHEAP_PICKS=0: every pick committed with the condition resolve (before)
CHEAP_PICKS = os.environ.get("POE2_COARSE_CHEAP_PICKS", "1") != "0"


def _dbg(*parts: Any) -> None:
    """POE2_SEARCH_COARSE_DEBUG=1: the sweep's per-group reading on stdout (a probe's diagnosis; off by default)."""
    if os.environ.get("POE2_SEARCH_COARSE_DEBUG") == "1":
        print("COARSE_DEBUG", *parts, flush=True)


def _short_kinds(search: Any) -> dict[str, bool]:
    """{shortfall label: True for a game limit (objective.deficits' hard), False for a request floor}; {} when the build
    can't say (a stand-in: every shortfall then counts as a game limit)."""
    try:
        return {label: bool(hard) for label, _, hard in search.build.objective.deficits(search.build.stats)}
    except (AttributeError, TypeError):
        return {}


def _blocking(search: Any, shorts: dict[str, float]) -> list[str]:
    """(POE2T33893: Eternal Flame II, +0.30 score, refused because the 'Survives the boss's hit' floors, already short, grew
    a little) The shortfalls a pick may not grow: a game limit, or a request floor that wasn't short before it (a floor
    already short may grow while the score, which weighs it, doesn't fall)."""
    kinds = _short_kinds(search)
    return sorted(k for k, v in search.gems._shorts().items() if v > shorts.get(k, 0.0) + 1e-9
                  and (kinds.get(k, True) or shorts.get(k, 0.0) <= 0.0))


def _ranked(search: Any, group: dict, kind: str, names: list[str], options: list[str]) -> list[str]:
    """A group's legal supports best first, from ONE what-if read at most (no real trial):
    - main / meta / granted: one build.gem_deltas batch for the next socket (light_fill's ranking for these groups);
    - side / free: the group's role ranking (Gems.role_ranked: one what-if batch for a damage / defence role, the game
      text's relevance for a buff), else light_fill's side order (free first, no added reservation first)."""
    gems, build = search.gems, search.build
    if kind in ("side", "free"):
        role = gems.light_role(group) if hasattr(gems, "light_role") else None
        if role is not None:
            order = list(gems.role_ranked(group, role, len(names) + 1, options))
            return order + [c for c in options if c not in set(order)]
        return list(gems._side_ranked(options, [(0.0, {})] * len(options), len(options)))
    # (ROLES16: build.gem_deltas ends its real trials on Search.settle, so it can leave the build, its conditions and
    # assumptions on another settle than a commit's; roles-1 83fe72679 made Gems.role_ranked a pure read with
    # rank_state / put_incumbent: the same here when the Gems has them)
    from builder.pob.pool import Cancelled
    from builder.search.state import OutOfTime

    # (SEARCHB37, POE2T35018: a group the window cut was ranked again by every later sweep, 2-16 s each on run1fixed's
    # main group, and the window ended before its first commit each time: a group's order is read once per gem state)
    cache = getattr(search, "coarse_orders", None)
    if cache is None:
        cache = search.coarse_orders = {}
    key = (group["index"], tuple(names), tuple(options))
    if key in cache:
        return list(cache[key])
    saved = gems.rank_state() if callable(getattr(gems, "rank_state", None)) else None
    try:
        scored = build.gem_deltas([{"group": group["index"], "slot": len(names) + 1, "gem": c} for c in options])
        order = [c for _, c in sorted(zip((sc for sc, _ in scored), options), key=lambda x: -x[0])]
        cache[key] = order
        return list(order)
    except (OutOfTime, Cancelled):  # (POE2T35018: the hard stop is the caller's (kept_stop), never a ranking failure)
        raise
    except Exception:  # noqa: BLE001 (a stand-in build or an older bridge: the legal order)
        return list(options)
    finally:
        if saved is not None and callable(getattr(gems, "put_incumbent", None)):
            gems.put_incumbent(saved)


def _choose(search: Any, order: list[str], open_: int, taken: set, banned: set, budget: float | None,
            spent0: float) -> list[str]:
    """The top of `order` up to `open_` picks: no family clash among themselves or with `taken`, not `banned`, within a
    RUNNING budget (AUDIT106 A67-465: a priced pick the rest can't afford gives way to the next one; a free pick always
    fits)."""
    gems = search.gems
    left = None if budget is None else budget - spent0
    picks: list[str] = []
    taken = set(taken)
    for c in order:
        if c in banned or c in picks:
            continue
        fam = gems.families(c)
        if fam & taken:
            continue
        price = _price(search, c)
        if left is not None and price > 0 and price > left + 1e-9:
            continue
        picks.append(c)
        taken |= fam
        if left is not None:
            left -= price
        if len(picks) >= open_:
            break
    return picks


def sweep(search: Any, end: float, kinds: tuple[str, ...] | None = None) -> dict[int, list[str]]:
    """(the manager 19 Dec 04:58) The coarse pass's cheap FIRST sweep: every open support group the build holds (main,
    meta, granted, side, free: Gems.fill_targets with the side groups) gets its whole set at once, ranked by ONE
    what-if read a group (_ranked): the legal supports best first, with no family clash, within a running budget. Each
    pick is committed on its own (POE2T33892) and kept when it took a socket, no shortfall grows, the spend stays within
    max(budget, spent before), the main's paid pace (build.main_cost_cut, POE2T33868) holds and the score is at most
    BATCH_SLACK under the group's start; else it is barred and the next one tried, until SWEEP_TRIES misses in a row.
    A group state already swept (search.coarse_swept) isn't swept again. `kinds`: only these groups.
    Returns {group index: picks}; each group still open gets search.sweep_open[index] = why."""
    gems, build = search.gems, search.build
    done: dict[int, list[str]] = {}
    why = getattr(search, "sweep_open", None)
    if why is None:
        why = search.sweep_open = {}
    for target in open_sockets(search):
        if kinds is not None and target["kind"] not in kinds:
            continue
        if clock.now() > end:
            why[target["index"]] = "the sweep's time window ended first"
            continue
        groups = build.groups()
        group = next((g for g in groups if g["index"] == target["index"]), None)
        if group is None:
            continue
        index, meta = group["index"], target.get("meta", True)
        names, first, open_ = gems.socket_use(group, meta)
        if open_ <= 0:
            continue
        key = (index, tuple(names))
        swept = getattr(search, "coarse_swept", None)
        if swept is None:
            swept = search.coarse_swept = set()
        if key in swept:  # (this group as it stands was swept already: a refill doesn't redo it)
            continue
        swept.add(key)
        options = gems._fill_options(index, names, first, groups)
        if not options:
            why[index] = "no legal support left (offered, allowed, usable, affordable, no family clash)"
            continue
        t_rank = clock.now()
        order = _ranked(search, group, target["kind"], names, options)
        _dbg("group", index, target["kind"], names[0], "open", open_, "options", len(options),
             "rank_s", round(clock.now() - t_rank, 2), "top", order[:open_ + 2])
        taken = set().union(*(gems.families(n) for n in names[first:])) if names[first:] else set()
        budget, spent0 = _budget(search)
        # (ROLES16 for SEARCHB37, real PoB POE2T34859 / 34860 on f9: build.score as the group's turn began was read on a
        # different settle than a pick's commit: a NO-CHANGE commit of Sword Slash's group read -0.5499, the figure every
        # side pick was refused at; Sandblast -0.49, Raise Shield -3.43. THE USER: "why is mana cost lowering the overall
        # score?": it wasn't, the baseline was off. So the baseline is the group's own gems put back the way a pick goes
        # in (the same commit and resolve), and every pick compares with that)
        if BASELINE_COMMIT:
            gems.commit(index, list(names), group)
        # (SEARCHB37, POE2T35017 / 35018 / 35020 on run1fixed: a commit's condition resolve costs ~10-25 s there, so even
        # 41 s of sweep got no pick in. CHEAP_PICKS: the resolved baseline above, then each pick goes in WITHOUT the
        # resolve (Gems.commit's resolve=False, SEARCH34's greedy-fill route) against a no-change commit on that same
        # route; the set is resolved ONCE at the group's end and kept only if it holds against the resolved baseline)
        cheap = CHEAP_PICKS and BASELINE_COMMIT
        resolved = (build.score, build.snapshot(), gems._shorts(), _main_cut(search))
        if cheap:
            gems.commit(index, list(names), group, resolve=False)
        before, snap, shorts = build.score, build.snapshot(), gems._shorts()
        cut0 = _main_cut(search)
        banned: set[str] = set((getattr(search, "coarse_barred", None) or {}).get(index, ()))  # (a culprit a resolve found: SEARCHB37)
        # (POE2T33892, the probe on 33882's skeleton: the what-if ranks on DPS without the costs, so its top picks
        # (Atziri's Impatience, Eternal Flame II) made the main's Mana unpayable; a whole-set commit that then shrank
        # from its END never took the culprit out, and the window ended with nothing in. So each pick goes in on its
        # own commit, best first: kept when it holds, else barred and the next legal one tried for that socket)
        good: list[str] = []
        tries, reason, misses = 0, None, 0
        snap_good = snap
        while len(good) < open_ and clock.now() <= end and misses < SWEEP_TRIES:
            nxt = _choose(search, good + [c for c in order if c not in good], len(good) + 1, taken, banned, budget,
                          spent0)
            if len(nxt) <= len(good):
                if os.environ.get("POE2_SEARCH_COARSE_DEBUG") == "1":  # (SEARCHB38: why a group gets no pick at all)
                    rest = [c for c in order if c not in good]
                    _dbg("  no pick", index, "budget", budget, "spent0", spent0, "barred", sorted(banned)[:6],
                         "clash", [c for c in rest if gems.families(c) & taken][:6],
                         "price", [(c, _price(search, c)) for c in rest[:6]])
                break
            c = nxt[-1]
            if cheap:
                gems.commit(index, names + good + [c], group, resolve=False)
            else:
                gems.commit(index, names + good + [c], group)
            tries += 1
            now = next((g for g in build.groups() if g["index"] == index), None)
            took = now is not None and gems.socket_use(now, meta)[2] == open_ - len(good) - 1
            grown = _blocking(search, shorts)
            within = budget is None or _budget(search)[1] <= max(budget, spent0) + 1e-9
            # (ROLES16, POE2T34859: Chaos Attunement +1.0529 was refused for slowing the main's paid pace while
            # Heightened Accuracy I at +1.0216 was kept. The score already holds the cut (the main's DPS x the share of
            # its uses its pools pay; an unpayable main reads ~-1e6, Atziri's Impatience's commit), so a veto where the
            # score RISES charges the cost twice, THE USER's 19 Dec complaint: "there's no way a support that adds 20%
            # damage ... but increases the skill cost 120% is a net loss for DPS". The pace check holds only for a pick
            # the slack lets in at a lower score)
            paced = _main_cut(search) >= cut0 - 1e-6 or (PACE_ONLY_WHEN_LOWER and build.score > before + 1e-9)
            _dbg("  commit", index, good + [c], "took", took, "grown", grown, "within", within, "paced", paced,
                 "score", round(build.score - before, 4))
            if took and not grown and within and paced and build.score >= before - BATCH_SLACK:
                good.append(c)
                snap_good = build.snapshot()
                misses = 0
                if not cheap and callable(getattr(search, "checkpoint", None)):  # (POE2T33894: a stop keeps them)
                    search.checkpoint()
                continue
            reason = ("a pick took no socket" if not took else f"it grew {', '.join(grown)}" if grown
                      else "over the budget" if not within else "it slowed the main's paid pace" if not paced
                      else "the score fell")
            build.restore(snap_good)
            banned.add(c)
            misses += 1
        # (SEARCHB37, POE2T35015 on a loaded PC: the probe task's refill tried Atziri's Impatience in the main group, its
        # window ended, and the group stayed marked swept, so no later pass ever came back to its 5 open sockets: a
        # group the window cut, with sockets still open and misses to spare, is NOT swept as it stands)
        window_cut = len(good) < open_ and misses < SWEEP_TRIES and clock.now() > end
        culprits = 0
        if cheap:
            barred_before = len((getattr(search, "coarse_barred", None) or {}).get(index, ()))
            good = _resolve_set(search, index, names, good, group, meta, resolved, budget, spent0)
            culprits = len((getattr(search, "coarse_barred", None) or {}).get(index, ())) - barred_before
            if not good:
                reason = reason or "the set read lower once its conditions were resolved"
        if good:
            done[index] = list(good)
            # (SEARCHB38, POE2T35033: the main group kept 4 picks once Atziri's Impatience was dropped, and its freed
            # socket was never tried again: the group's new state was marked swept. A group a culprit left open is swept
            # again by the next pass, the culprit barred)
            if not window_cut and not (culprits and len(good) < open_):
                swept.add((index, tuple(names + good)))
        if window_cut:
            swept.discard(key)
        if index in done:
            if getattr(gems, "checkpoint", None) is not None:
                gems.checkpoint()
            if len(done[index]) < open_:
                why[index] = f"{open_ - len(done[index])} socket(s): no further pick fit ({reason})"
            else:
                why.pop(index, None)
        else:
            why[index] = f"no set fit ({reason or 'the window ended'})"
    return done


# THE QUICK COARSE PASS (SEARCHB39) -----------------------------------------------------------------------------------
# THE USER, 19 Dec 2026 (memory search-coarse-then-fine, verbatim): "the fine pass is what really matters, so figure out
# a way to shorten the coarse pass to just slot something beneficial in. use the skill tags to filter what supports might
# net high damage, fill equipment slots with rares that aren't likely to be expensive, whatever you can do to shrink that
# time down so the fine pass has more time to go over each choice". SEARCHB38's 900 s pair on run1: the full-trial coarse
# pass took ~450 s (sweep ~85, tree ~30, gear 87-122, supports upgrade 31-60, ascendancy 19-48, flasks 21-87, jewels
# 23-25, spirit 20-43), so the fine pass never ran (x0.4 of OFF's DPS).
# So, with QUICK on, the coarse pass is a cheap FILL, not a search:
#   supports  each open group: its legal supports (Gems._fill_options: offered, allowed, usable, affordable) pre-ranked
#             from the game data with no PoB call (quick_prior: the group's skill-type keywords the support's text names,
#             roles.relevance, then its text's damage words), then ONE what-if batch over the QUICK_WHATIF best of those
#             for a group whose damage the score reads (main / meta / granted, or a side group of the damage role); a
#             buff / defence side group takes the static order. The set goes in with ONE commit (no resolve, no per-pick
#             trial); a pick whose what-if read lower than the group as it stands is not taken;
#   gear      each empty or white gear slot: one rare built in QUICK_RARE_SECONDS with at most an even share of the
#             money left (Gear.left_caps: the rares that aren't likely to be expensive), put on when its what-if scores no
#             lower and adds no game-limit shortfall; no white bare base (a slot with no cheap rare is the fine pass's);
#   skipped   passives (the fine pass's tree step runs in every pass: SEARCHB34 c160506ba's reason for Tree.grow over the
#             quick point fill holds, so the points are left to it), ascendancy, flasks, jewels, spirit and gem levels
#             (gained nothing on run1 in SEARCHB38's three probes; finalize's own steps still run them);
#   legal     ONE settle after each of the two steps; when the build then doesn't fit (a game limit (attributes, costs,
#             Spirit ...) or a floor that wasn't short has grown, or the score fell more than QUICK_SLACK), the step's
#             fills go back one at a time (_add_back: main group first, a group's picks one by one when its set doesn't
#             fit, the unfit pick barred; a settle each). POE2T35038: Atziri's Impatience on the main.
# POE2_COARSE_QUICK=0: the full-trial coarse pass as before (SEARCHB34-38).
QUICK_WHATIF = 24  # (LOW, a search-effort setting: one what-if case costs ~0.1 s on run1fixed: 227 cases, 22.6 s)
# (SEARCHB49 row 2; THE USER's Ice Shot request replayed, POE2T37384) The finish's gear step had 20 s for ten bare slots, gave each up to
# 4 s in the skeleton's order, armour first, and ended before the bow, the quiver and the belt: a bow build on a white bow. Now the
# weapon slots go first (the main skill's damage stands on them), the step's time is shared over the slots still to do, and the slots
# that got nothing (an item needing an attribute another slot brings) are tried once more after the others.
# POE2_SEARCH_QUICK_GEAR_SHARED=0: as before
QUICK_GEAR_SHARED = os.environ.get("POE2_SEARCH_QUICK_GEAR_SHARED", "1") != "0"
QUICK_RARE_LEAST = 1.5  # (LOW, a time bound: about a slot's two rankings, bases and affixes; Gear.ranked_fill does the rest in one call)
QUICK_RARE_SECONDS = 4.0  # (LOW: half of finalize's LIGHT_RARE_SECONDS; build_rare keeps the affixes it has when cut)
QUICK_SLACK = 0.01  # (the score may fall this much (ln units, ~1%) and the fill stays: a fill, judged by the fine pass)
QUICK_STEPS = ("supports", "gear")
SIDE_SPARE_TRIES = 1  # (LOW, a search-effort setting: a side group's freed socket gets one more legal pick)
# The support text's damage words (LOW: an ORDER for the what-if batch only, never a reason to leave a support out; a
# support past the batch is still taken in its static order when the batch's picks run out)
DAMAGE_WORDS = ("more damage", "deal more", "much more", "massively more", "extra", "gains damage", "added",
                "critical", "penetrat", "exposure", "speed", "additional projectile", "more potent", "more powerful",
                "more effective", "magnitude", "damage")


def quick_on() -> bool:
    """POE2_COARSE_QUICK (ON with the coarse pass; "0": the full-trial coarse pass)."""
    return os.environ.get("POE2_COARSE_QUICK", "1") != "0"


def quick_prior(group: dict, gems_data: dict, support: str) -> tuple[int, int]:
    """(the group's keywords the support's text names, its damage words): no PoB call."""
    from builder.search import roles as roles_mod

    text = ((gems_data.get(support) or {}).get("description") or "").lower()
    try:
        rel = roles_mod.relevance(group, gems_data, support)
    except Exception:  # noqa: BLE001 (a stand-in group)
        rel = 0
    return rel, sum(1 for w in DAMAGE_WORDS if w in text)


def _role_gems(search: Any) -> dict:
    gems = search.gems
    if callable(getattr(gems, "_role_gems", None)):
        try:
            return gems._role_gems()
        except Exception:  # noqa: BLE001
            return {}
    return {}


def quick_order(search: Any, group: dict, kind: str, names: list[str], options: list[str]) -> tuple[list[str], set]:
    """`options` best first: the static prior, then ONE what-if batch over its QUICK_WHATIF best when the score reads the
    group's damage. Returns (order, the options whose what-if read lower than the group as it stands)."""
    from builder.pob.pool import Cancelled
    from builder.search.state import OutOfTime

    gems, build = search.gems, search.build
    data = _role_gems(search)
    pos = {c: n for n, c in enumerate(options)}
    # (POE2T35044 on THE USER's build: 68 settles at 5.75 s, most of them picks left out for "Spirit" or a "Dex
    # requirement" on the aura / Herald / Remnant groups. Gems._reservation_adders reads those walls in ONE PoB call a
    # group, no settle: a flat Spirit cost on a group that reserves Spirit (or more than is unreserved) and an attribute
    # requirement past the build's. They go LAST, taken only when nothing else is left)
    walls: set = set()
    if callable(getattr(gems, "_reservation_adders", None)):
        try:
            walls = set(gems._reservation_adders(group, list(options)))
        except Exception:  # noqa: BLE001 (a stand-in)
            walls = set()
    static = sorted(options, key=lambda c: (c in walls, tuple(-x for x in quick_prior(group, data, c)), pos[c]))
    damage = kind not in ("side", "free")
    if not damage:
        role = gems.light_role(group) if hasattr(gems, "light_role") else None
        try:
            from builder.search import roles as roles_mod
            damage = role == roles_mod.DAMAGE
        except Exception:  # noqa: BLE001
            damage = False
    if not damage:
        return static, set()
    batch = static[:QUICK_WHATIF]
    saved = gems.rank_state() if callable(getattr(gems, "rank_state", None)) else None
    try:
        base = build.score
        scored = build.gem_deltas([{"group": group["index"], "slot": len(names) + 1, "gem": c} for c in batch])
    except (OutOfTime, Cancelled):
        raise
    except Exception:  # noqa: BLE001 (a stand-in build or an older bridge: the static order)
        return static, set()
    finally:
        if saved is not None and callable(getattr(gems, "put_incumbent", None)):
            gems.put_incumbent(saved)
    value = {c: sc for (sc, _), c in zip(scored, batch)}
    # (SEARCHB42: a batch that tells no candidate apart from the group as it stands doesn't read the group's damage)
    search.quick_unread = bool(value) and all(abs(v - base) <= EPSILON_WHATIF for v in value.values())
    lower = {c for c, v in value.items() if v < base - EPSILON_WHATIF}
    order = sorted(batch, key=lambda c: (c in walls, -value[c], pos[c])) + static[len(batch):]
    return order, lower


EPSILON_WHATIF = 1e-9


# (SEARCHB41 row 3; POE2T35499 on THE USER's build: the quick pass used its whole 450 s window and filled 9 of 31
# sockets; 65 settles at ~6 s, most of them the add-back finding, one at a time, a flat-Spirit support that didn't fit:
# Atmospheric Mana, Direstrike II, Thornskin II, Cannibalism I / II, Cool Headed, Strong Hearted, Warm Blooded, each
# within the Spirit left on its own (Gems._reservation_adders reads one support against the build as it stands), but
# together, over several groups, past it. The quick pass keeps a RUNNING Spirit total instead: the build's unreserved
# Spirit (less the request's spare floor) at the pass's start, less each pick's predicted added reservation, and a pick
# predicted past what is left is not taken by the quick fill (the fine pass still tries every support by real trials).
# Which supports add reservation (checked 20 Dec: the 1.0 data, data/pob-data-1_0/game-27434897 Skills/sup_*.lua: 28 of
# ~697 support entries carry a flat spiritReservationFlat (10-40), 8 a reservationMultiplier (+10..+40; Dialla's
# Desire -10); PoB's CalcDefence 201 applies only ReservationMultiplier and the flat ExtraSpirit to a skill's Spirit,
# never the Cost Multiplier (manaMultiplier) that most supports carry; poe2db 20 Dec: Durability I "Reservation
# Multiplier: 110%", Mysticism I "Additional Reservation: 15 Spirit", Concentrated Area no reservation line). So NOT
# every support raises a Spirit skill's reservation: only those. The prediction: a flat cost in full, a multiplier as
# its share of the group's reservation now (PoB's SpiritReservedBase); reservation efficiency on the skill is not
# modelled (an assumption: it can only make the prediction too high, so a pick may be left to the fine pass that would
# have fitted; the add-back still checks every pick the quick fill takes). POE2_COARSE_SPIRIT_RUNNING=0: before.
def spirit_running_on() -> bool:
    return os.environ.get("POE2_COARSE_SPIRIT_RUNNING", "1") != "0"


def _spirit_left(search: Any) -> float | None:
    """The build's unreserved Spirit less the request's spare Spirit floor, or None when it can't be read."""
    try:
        have = float(search.build.call("stats", fields=["SpiritUnreserved"]).get("SpiritUnreserved") or 0.0)
    except Exception:  # noqa: BLE001 (a stand-in: no running total)
        return None
    floors = getattr(getattr(getattr(search.gems, "ctx", None), "request", None), "floors", None)
    try:
        floor = max(0.0, float(getattr(floors, "spare_spirit", 0) or 0))
    except (TypeError, ValueError):
        floor = 0.0
    return have - floor


def _spirit_adds(search: Any, group: dict, options: list[str]) -> dict[str, float]:
    """{support: the Spirit it is predicted to add to this group's reservation} for those predicted to add any (one PoB
    call, bridge.supportReservation; {} when it can't say). Also sets search.quick_attr_walls: {support: (attribute,
    PoB's "Support Gems" requirement with it added, the build's attribute)} (SEARCHB41, POE2T35571: Clarity I,
    Harmonic Remnants I / II left out of one group for "Int requirement": each within the build's Int on its own, 5 more
    a same-colour support, together past it)."""
    search.quick_attr_walls = {}
    try:
        costs = search.build.call("supportReservation", names=list(options)).get("supports") or {}
        have = search.build.call("stats", fields=["Str", "Dex", "Int"])
    except Exception:  # noqa: BLE001
        return {}
    reserved = sum(float(x.get("spiritReserved") or 0) for x in group.get("skills") or ())
    out = {}
    for c, v in costs.items():
        add = float(v.get("spiritFlat") or 0) + reserved * float(v.get("reservation") or 0) / 100.0
        if add > 0:
            out[c] = add
        for a in ("Str", "Dex", "Int"):
            if float(v.get("req" + a) or 0) > 0:
                search.quick_attr_walls[c] = (a, float(v.get("req" + a)), float(have.get(a) or 0))
    return out


def _spirit_choose(search: Any, order: list[str], open_: int, taken: set, banned: set, budget: float | None,
                   spent0: float, adds: dict[str, float], left: float) -> tuple[list[str], set]:
    """_choose under the running Spirit total: a pick whose predicted reservation, with the picks before it, passes
    `left`, or whose colour's "Support Gems" attribute requirement, with the group's same-colour picks before it, passes
    the build's attribute (search.quick_attr_walls), is banned and the choice made again. Returns (picks, the supports
    banned)."""
    over: set = set()
    walls = getattr(search, "quick_attr_walls", None) or {}
    while True:
        picks = _choose(search, order, open_, taken, banned | over, budget, spent0)
        total, bust = 0.0, None
        colour: dict[str, int] = {}  # (same-colour picks before this one in the group: PoB counts 5 each, set_group
        for c in picks:              # already counts other groups' picks)
            total += adds.get(c, 0.0)
            wall = walls.get(c)
            if wall is not None:
                a, need, have = wall
                if need + 5.0 * colour.get(a, 0) > have + 1e-9:
                    bust = c
                    break
                colour[a] = colour.get(a, 0) + 1
            if total > left + 1e-9:
                bust = c
                break
        if bust is None:
            return picks, over
        over.add(bust)


# (SEARCHB42 rows 1 and 2; SEARCHB41's POE2T35576, run1fixed seed 3, quick coarse ON a fifth of OFF's DPS) Two kinds
# of open sockets are the FINE pass's, and the quick fill leaves them to it:
#  - the main's, once the fine pass's re-choice of the main has started (fine_supports' reopen: its coarse_parts row has
#    a "reopen" entry). 35576's balanced line re-chose 3 of the main's 5 sockets by real trials before its supports step
#    ended; the 2 left open were then topped up with tag picks (Blazing Critical, Supercritical), and those were
#    delivered, where OFF's real trials gave Eternal Flame II and Concussive Runes. The next supports step (a focus
#    task's, finalize's Full DPS sweep and polish, then finalize's open-sockets fill: all real trials) fills them.
#  - a side / free group, or a meta / granted group, that DEALS DAMAGE (roles: damage or trigger) while the score can't
#    read that damage (light_role not "damage": the focus tasks score the main skill, not Full DPS; a meta / granted
#    group whose what-if batch read every candidate the same). 35576's Cast on Charm Use got the static tag order there
#    (Direstrike I, Thornskin I, Cannibalism I, Cool Headed, Healing Runes: defensive picks), where OFF's finalize,
#    reading Full DPS, gave it Precision II, Wasting Hex, Elemental Discharge, Living Lightning I. Finalize scores Full
#    DPS, so its own coarse fill (a what-if batch on that damage) and its fills reach them there.
# POE2_COARSE_FINE_OWNED=0: before (the quick fill takes every open socket).
def fine_owned_on() -> bool:
    return os.environ.get("POE2_COARSE_FINE_OWNED", "1") != "0"


def _main_reopened(search: Any, index: int, skill: str) -> bool:
    """The main group's coarse_parts row records a re-choice by the fine pass (fine_supports' "reopen" entry)."""
    for row in getattr(search, "coarse_parts", None) or []:
        if row.get("kind") == "supports" and "reopen" in row and (
                row.get("index") == index or row.get("part") == f"{skill}'s group"):
            return True
    return False


def _deals_damage(search: Any, group: dict) -> bool:
    """The group's active gems read the damage or trigger role (roles.group_roles)."""
    try:
        from builder.search import roles as roles_mod
        found = roles_mod.group_roles(group, _role_gems(search))
    except Exception:  # noqa: BLE001 (a stand-in)
        return False
    return roles_mod.DAMAGE in found or roles_mod.TRIGGER in found


def fine_owned(search: Any, group: dict, kind: str, names: list[str]) -> str | None:
    """Why this group's open sockets are left to the fine pass (the note above), or None."""
    if not (fine_owned_on() and quick_on()):
        return None
    if kind == "main":
        if _main_reopened(search, group["index"], names[0] if names else ""):
            return "the fine pass's re-choice of the main is under way: its open sockets get real trials"
        return None
    if kind in ("side", "free") and not quick_turn.on():  # (U330 B: no socket stays empty after the quick turn)
        gems = search.gems
        role = gems.light_role(group) if hasattr(gems, "light_role") else None
        try:
            from builder.search import roles as roles_mod
            reads = role == roles_mod.DAMAGE
        except Exception:  # noqa: BLE001
            reads = False
        if not reads and _deals_damage(search, group):
            return ("it deals damage the score can't read yet (scored on the main skill, not Full DPS): a tag pick "
                    "there would be a guess; finalize, scored on Full DPS, fills it")
    return None


def _flat_batch(search: Any, group: dict, kind: str) -> str | None:
    """(the note above) A meta / granted group that deals damage whose what-if batch read every candidate the same."""
    if not (fine_owned_on() and quick_on()) or quick_turn.on() or kind not in ("meta", "granted"):
        return None
    if getattr(search, "quick_unread", False) and _deals_damage(search, group):
        return ("it deals damage the score can't read yet (every candidate's what-if read the same): the fine pass's "
                "real trials fill it")
    return None


def quick_supports(search: Any, end: float) -> dict[int, list[str]]:
    """Every open support group filled in ONE commit each (quick_order's picks: no family clash, not barred, within a
    running budget; a pick the what-if read lower is skipped). No resolve, no settle: the pass settles once at its end.
    Sockets the fine pass owns (fine_owned) are left open."""
    gems, build = search.gems, search.build
    done: dict[int, list[str]] = {}
    why = getattr(search, "sweep_open", None)
    if why is None:
        why = search.sweep_open = {}
    left_open = search.quick_fine_owned = {}  # (SEARCHB42: {group index: why}, for the trace and the tests)
    spirit = _spirit_left(search) if spirit_running_on() else None  # (SEARCHB41 row 3: the running Spirit total)
    for target in open_sockets(search):
        if clock.now() > end:
            why[target["index"]] = "the quick fill's time window ended first"
            continue
        groups = build.groups()
        group = next((g for g in groups if g["index"] == target["index"]), None)
        if group is None:
            continue
        index, meta = group["index"], target.get("meta", True)
        names, first, open_ = gems.socket_use(group, meta)
        if open_ <= 0:
            continue
        owned = fine_owned(search, group, target["kind"], names)
        if owned:
            why[index] = left_open[index] = owned
            _dbg("quick group", index, target["kind"], names[0], "left to the fine pass:", owned)
            continue
        options = gems._fill_options(index, names, first, groups)
        if not options:
            why[index] = "no legal support left (offered, allowed, usable, affordable, no family clash)"
            continue
        search.quick_unread = False
        order, lower = quick_order(search, group, target["kind"], names, options)
        owned = _flat_batch(search, group, target["kind"])
        if owned:
            why[index] = left_open[index] = owned
            _dbg("quick group", index, target["kind"], names[0], "left to the fine pass:", owned)
            continue
        taken = set().union(*(gems.families(n) for n in names[first:])) if names[first:] else set()
        banned = set((getattr(search, "coarse_barred", None) or {}).get(index, ())) | lower
        budget, spent0 = _budget(search)
        over: set = set()
        if spirit is not None:
            adds = _spirit_adds(search, group, order)
            picks, over = _spirit_choose(search, order, open_, taken, banned, budget, spent0, adds, spirit)
            spirit -= sum(adds.get(c, 0.0) for c in picks)
            banned = banned | over  # (the spare tries keep to it too: _next_pick)
            if over:
                _dbg("quick group", index, "predicted over Spirit / an attribute", sorted(over), "Spirit left", round(spirit, 1))
        else:
            picks = _choose(search, order, open_, taken, banned, budget, spent0)
        # (a pick the add-back leaves out frees its socket: the next legal one in this order is tried there, _next_pick)
        spares = getattr(search, "quick_spares", None)
        if spares is None:
            spares = search.quick_spares = {}
        spares[index] = (order, taken, banned, budget, spent0)
        _dbg("quick group", index, target["kind"], names[0], "open", open_, "options", len(options), "picks", picks,
             "lower", len(lower))
        if not picks:
            why[index] = ("no pick: every legal support read lower on its what-if, clashed, was over the budget"
                          + (" or was predicted past the Spirit left" if over else ""))
            continue
        gems.commit(index, names + picks, group, resolve=False)
        now = next((g for g in build.groups() if g["index"] == index), None)
        if now is None or gems.socket_use(now, meta)[2] > open_ - len(picks):  # (a pick took no socket: back out)
            gems.commit(index, list(names), group, resolve=False)
            why[index] = "the set took fewer sockets than it holds"
            continue
        done[index] = picks
        if len(picks) < open_:
            why[index] = f"{open_ - len(picks)} socket(s): no further legal pick (clash, budget or a lower what-if)"
        else:
            why.pop(index, None)
    return done


def _quick_visit(search: Any, end: float, todo: list[str]) -> list[str]:
    """One quick rare for each of `todo` in turn until `end` (quick_gear); the slots reached that got nothing."""
    nothing = []
    for n, slot in enumerate(todo):
        now = clock.now()
        if now > end:
            break
        share = max(QUICK_RARE_LEAST, (end - now) / (len(todo) - n)) if QUICK_GEAR_SHARED else QUICK_RARE_SECONDS
        if not _quick_rare(search, slot, min(end, now + min(QUICK_RARE_SECONDS, share))):
            nothing.append(slot)
    return nothing


def _quick_rare(search: Any, slot: str, end: float) -> bool:
    """The slot's best rare by `end`, put on when its what-if scores no lower and adds no game-limit shortfall. Was it?"""
    from builder.search.gear import hard_count

    gear, build = search.gear, search.build
    objective = build.objective
    option = gear.build_rare(slot, end)
    if option is None:
        return False
    hard = hard_count(objective.deficits(build.stats))
    ends, build.item_trial_deadline = getattr(build, "item_trial_deadline", None), end
    try:  # (SEARCHB49, state.TRIAL_PRICED: a real trial of it, where one fits the slot's time)
        score, stats = gear.deltas(slot, [option.raw])[0]
    finally:
        build.item_trial_deadline = ends
    if gear.adjusted(score, option) < build.score - EPSILON_WHATIF or hard_count(objective.deficits(stats)) > hard:
        return False
    gear.put(slot, option)
    if hasattr(gear, "rares"):
        try:
            gear.rares[slot] = option
        except Exception:  # noqa: BLE001
            pass
    return True


def quick_gear(search: Any, end: float, slots: list[str]) -> list[str]:
    """Each open gear slot: one cheap rare (QUICK_RARE_SECONDS, at most an even share of the money left), put on when its
    what-if scores no lower and adds no game-limit shortfall. The slots changed."""
    gear, build = search.gear, search.build
    before_items = {s: _item_key(build.equipped.get(s)) for s in slots}
    budget, spent = _budget(search)
    caps_before = getattr(gear, "left_caps", None)
    caps = dict(caps_before or {})
    if budget is not None:
        share = max(0.0, budget - spent) / max(1, len(slots))
        for s in slots:  # (the slot's own item's price comes back to it: left_for adds it before the cap)
            held = build.equipped.get(s)
            caps[s] = share + float(getattr(held, "price", 0.0) or 0.0)
    gear.left_caps = caps
    todo = sorted(slots, key=lambda s: not s.startswith("Weapon")) if QUICK_GEAR_SHARED else list(slots)
    try:
        nothing = _quick_visit(search, end, todo)
        if QUICK_GEAR_SHARED and 0 < len(nothing) < len(todo):
            _quick_visit(search, end, nothing)
    finally:
        gear.left_caps = caps_before
    # (SEARCHB39, POE2T35038 on run1fixed: Gear.bare_fill took 31 s of the 61 s gear step and puts a WHITE base in, which
    # THE USER rules out as a fill ("it's still using white items as legitimate options", 14 Dec): a slot with no cheap
    # rare stays as it is for the fine pass's gear step and finalize's light gear)
    return [s for s in slots if _item_key(build.equipped.get(s)) != before_items[s]]


def _settled(search: Any) -> float:
    """One settle; the build's score read again (the quick commits have no resolve)."""
    build = search.build
    search.settle()
    build.score = build.objective.score(build.stats)
    return build.score


def _fits(search: Any, shorts: dict, floor: float) -> list[str]:
    """Why the build as it stands can't keep a fill: the game limits / new floor shortfalls grown since `shorts`, or
    "the score fell" more than QUICK_SLACK under `floor`; [] when it fits."""
    grown = _blocking(search, shorts)
    if grown:
        return grown
    return [] if search.build.score >= floor - QUICK_SLACK else ["the score fell"]


def _add_back(search: Any, end: float, shorts: dict, fills: list, rows: list) -> list:
    """(POE2T35038 on run1fixed: one settle after the whole fill read the main's costs unpayable, ~-1e6, and taking the
    fills off last-first removed all 13 before reaching the culprit) The fills go back so the culprit is found in few
    settles: all of them at once, and only when the build, settled, doesn't fit (_fits), each half on its own, down to a
    single fill; a fill with parts (a group's picks) that doesn't fit is halved the same way, the part that doesn't fit
    alone left out (barred for the group) and its place tried with nxt(good) (the group's next legal pick).
    (POE2T35043 on THE USER's build: a settle there costs ~11 s, and one settle per fill and per pick took the whole 450 s
    window; and the floors were compared with a reading taken BEFORE any settle, so every fill read as growing "Survives
    the boss's Fire hit": the baseline is now the build as the caller left it, every fill off and settled.)
    `fills`: (label, parts, put(parts), off()[, nxt]); all are off (and settled) when called. Returns
    [(label, parts kept)]."""
    if getattr(search, "gems", None) is not None and callable(getattr(search.gems, "_shorts", None)):
        shorts = search.gems._shorts()  # (the settled, all-off build's own reading)
    kept: list = []
    _add_set(search, end, shorts, list(fills), rows, kept)
    return kept


def _add_set(search: Any, end: float, shorts: dict, fills: list, rows: list, kept: list) -> None:
    if not fills:
        return
    if clock.now() > end:
        for label, *_ in fills:
            rows.append([f"quick fill: {label} not put back (the window ended)", round(search.build.score, 4)])
        return
    if len(fills) == 1:
        _add_one(search, end, shorts, fills[0], rows, kept)
        return
    base = search.build.score
    for _, parts, put, _off, *_ in fills:
        put(parts)
    _settled(search)
    if not _fits(search, shorts, base):
        kept.extend((label, list(parts)) for label, parts, *_ in fills)
        return
    for _, _, _, off, *_ in fills:
        off()
    _settled(search)
    mid = len(fills) // 2
    _add_set(search, end, shorts, fills[:mid], rows, kept)
    _add_set(search, end, shorts, fills[mid:], rows, kept)


def _add_parts(search: Any, end: float, shorts: dict, label: str, put: Any, good: list, parts: list,
               rows: list) -> list:
    """`parts` added to `good` (already in, settled): all at once, halved when they don't fit; a single part that doesn't
    fit is left out and barred. Returns the parts kept."""
    if not parts or clock.now() > end:
        return []
    base = search.build.score
    put(good + parts)
    _settled(search)
    why = _fits(search, shorts, base)
    if not why:
        return list(parts)
    put(good)
    _settled(search)
    if len(parts) == 1:
        rows.append([f"quick fill: {label}: {parts[0]} left out ({', '.join(why)})", round(search.build.score, 4)])
        _bar(search, label, parts[0])
        return []
    mid = len(parts) // 2
    first = _add_parts(search, end, shorts, label, put, good, parts[:mid], rows)
    return first + _add_parts(search, end, shorts, label, put, good + first, parts[mid:], rows)


def _add_one(search: Any, end: float, shorts: dict, fill: tuple, rows: list, kept: list) -> None:
    label, parts, put, off, *more = fill
    nxt = more[0] if more else None
    base = search.build.score
    put(parts)
    _settled(search)
    why = _fits(search, shorts, base)
    if not why:
        kept.append((label, list(parts)))
        return
    off()
    _settled(search)
    if len(parts) <= 1:
        rows.append([f"quick fill: {label} left out ({', '.join(why)})", round(search.build.score, 4)])
        return
    mid = len(parts) // 2
    good = _add_parts(search, end, shorts, label, put, [], list(parts[:mid]), rows)
    good += _add_parts(search, end, shorts, label, put, good, list(parts[mid:]), rows)
    # (POE2T35039 on run1fixed: Atziri's Impatience left out of the main's set and Arbiter's Reach out of Cast on Charm
    # Use's left a socket open in each: an empty socket is a red flag (THE USER, 20 Nov). The next legal support in the
    # group's quick order is tried there, at most SWEEP_TRIES misses)
    misses = 0
    # (POE2T35044: on THE USER's build a settle costs ~6-11 s, and SWEEP_TRIES spare tries for each side group's socket
    # took most of the window: a side / free group gets SIDE_SPARE_TRIES; the main / meta / granted ones SWEEP_TRIES)
    tries = SWEEP_TRIES if more[1:2] == [True] else SIDE_SPARE_TRIES
    while nxt is not None and len(good) < len(parts) and misses < tries and clock.now() <= end:
        c = nxt(good)
        if c is None:
            break
        got = _add_parts(search, end, shorts, label, put, good, [c], rows)
        if got:
            good += got
            rows.append([f"quick fill: {label}: {c} took the freed socket", round(search.build.score, 4)])
        else:
            misses += 1
    if good:
        kept.append((label, good))
    else:
        off()
        _settled(search)


def _full_with(search: Any, index: int, planned: dict[int, list[str]]) -> set[str]:
    """What group `index` may not take because the others hold as many copies as the game allows, `planned` ({group: its
    picks}, in the build or still to be put back) counted with them."""
    used = getattr(search.gems, "used_supports", None)
    if used is None:  # (a stand-in)
        return set()
    groups = []
    for group in search.build.groups():
        held = {g["name"] for g in group["gems"]}
        more = [{"name": n, "support": True} for n in planned.get(group["index"], ()) if n not in held]
        groups.append({**group, "gems": [*group["gems"], *more]})
    return used(groups, index)


def _next_pick(search: Any, index: int, good: list, planned: dict[int, list[str]] | None = None) -> str | None:
    """The group's next legal support after `good` in its quick order (quick_supports' record), barring what the
    add-back barred: no family clash with the group's gems or `good`, within the running budget (_choose). The order was
    made before the later groups had their picks (`planned`): Breachlord's Rift, a Lineage support, was group 5's pick and
    then took group 3's freed socket too, and PoB refused the build (Ice Shot, 30 Dec 2026)."""
    saved = (getattr(search, "quick_spares", None) or {}).get(index)
    if saved is None:
        return None
    order, taken, banned, budget, spent0 = saved
    barred = set(banned) | set((getattr(search, "coarse_barred", None) or {}).get(index, ()))
    barred |= _full_with(search, index, planned or {}) - set(good)
    picks = _choose(search, list(good) + [c for c in order if c not in good], len(good) + 1, taken, barred, budget, spent0)
    return picks[-1] if len(picks) > len(good) else None


def _bar(search: Any, label: str, part: Any) -> None:
    """A support a group's quick fill found unfit is barred for that group (coarse_barred, the sweep's record)."""
    if not label.startswith("group "):
        return
    index = int(label.split()[1].split("'")[0])
    barred = getattr(search, "coarse_barred", None)
    if barred is None:
        barred = search.coarse_barred = {}
    barred.setdefault(index, set()).add(part)


def _quick_pass(search: Any, end: float, where: str, started: float, rows: list) -> dict:
    """The QUICK coarse pass (QUICK's note above): supports (one settle; the add-back only when it doesn't fit), gear
    (the same), no other step."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled

    found = census(search)
    before = _counts(found)
    found = untried(search, found)  # (no repeated tries at an unchanged state: THE USER's 26 Nov rule)
    parts = getattr(search, "coarse_parts", None)
    if parts is None:
        parts = search.coarse_parts = []
    supports_before = {s["index"]: s["gems"] for s in found["supports"]}
    gear_before = list(found["gear"])
    filled: dict[str, Any] = {}
    steps: dict[str, float] = {}
    cut: list[str] = []
    build = search.build
    shorts = search.gems._shorts() if getattr(search, "gems", None) is not None else {}
    snap = build.snapshot()
    try:
        if found["supports"]:
            t0 = clock.now()
            kinds = {x["index"]: x["kind"] for x in found["supports"]}
            groups0 = {g["index"]: ([x["name"] for x in g["gems"]], g) for g in build.groups()}
            start = build.score
            got = quick_supports(search, end)
            if got:
                _settled(search)
                if _fits(search, shorts, start):
                    order = sorted(got, key=lambda i: (kinds.get(i) != "main", kinds.get(i) not in ("meta", "granted"), i))
                    fills = []
                    for index in order:
                        names, group = groups0[index]

                        def put(picks, i=index, n=names, g=group):
                            search.gems.commit(i, n + list(picks), g, resolve=False)

                        def off(i=index, n=names, g=group):
                            search.gems.commit(i, list(n), g, resolve=False)

                        fills.append((f"group {index}'s supports", got[index], put, off,
                                      lambda good, i=index, p=got: _next_pick(search, i, good, p),
                                      kinds.get(index) not in ("side", "free")))
                    for _, _, _, off, *_ in fills:
                        off()
                    _settled(search)
                    got = {int(label.split()[1].split("'")[0]): picks
                           for label, picks in _add_back(search, end, shorts, fills, rows)}
            steps["supports"] = round(clock.now() - t0, 2)
            if got:
                filled["supports"] = got
            rows.append([f"supports (quick): {len(got)} group(s), {sum(len(v) for v in got.values())} socket(s) filled",
                         round(build.score, 4)])
        if found["gear"]:
            if clock.now() >= end:
                cut.append("gear")
            else:
                t0 = clock.now()
                was = {s: build.equipped.get(s) for s in found["gear"]}
                start = build.score
                got_gear = quick_gear(search, end, found["gear"])
                if got_gear:
                    now = {s: build.equipped.get(s) for s in got_gear}
                    _settled(search)
                    if _fits(search, shorts, start):
                        fills = [(f"the {s}", [now[s]], lambda parts, s=s: search.gear.put(s, parts[0]),
                                  lambda s=s: search.gear.put(s, was[s])) for s in got_gear]
                        for _, _, _, off in fills:  # (gear: no next pick)
                            off()
                        _settled(search)
                        got_gear = [label[4:] for label, _ in _add_back(search, end, shorts, fills, rows)]
                steps["gear"] = round(clock.now() - t0, 2)
                if got_gear:
                    filled["gear"] = got_gear
                rows.append([f"gear (quick): {len(got_gear)} slot(s) filled", round(build.score, 4)])
    except (PobError, Cancelled) as error:
        build.restore(snap)
        rows.append([f"quick fill stopped: {type(error).__name__}; the build as it was", round(build.score, 4)])
        filled = {}
        if isinstance(error, Cancelled):
            raise
    if filled and callable(getattr(search, "checkpoint", None)):
        search.checkpoint()
    after_found = census(search)
    tried = getattr(search, "coarse_tried", None)
    if tried is None:
        tried = search.coarse_tried = set()
    for step, keyed in part_keys(search, after_found).items():  # (what the quick fill reached and left open)
        if step in ("supports", "gear") and step not in cut:
            tried.update(key for key, _ in keyed)
    _record_parts(search, parts, filled, supports_before, gear_before)
    row = {"where": where, "quick": True, "seconds": round(clock.now() - started, 2), "before": before,
           "after": _counts(after_found), "filled": _plain(filled), "whole": whole(after_found), "cut": cut,
           "steps": steps, "rows": [r for r in rows if isinstance(r, list)][:20]}
    search.coarse_rows = [*(getattr(search, "coarse_rows", None) or []), row]
    return row


# (the manager 19 Dec 04:58: "a fine-pass move that opens a socket refills it the same cheap way at once") A refill
# after a step gets at most REFILL_SECONDS (LOW: POE2T33893 read ~3 s for a group's ranked read and ~3 s a commit, so a
# 5-socket group needs ~20 s; it runs only when a step really opened a socket: coarse_swept).
REFILL_SECONDS = 30.0


def quick_refill_on() -> bool:
    """POE2_COARSE_QUICK_REFILL ("1": with the quick pass, refill runs after every fine-pass step as before; OFF by
    default). (SEARCHB40, run1fixed 900 s, perf-186r, POE2T35480-35497: with the quick pass on, refill ran after EVERY
    fine-pass step, from the probe round's first: it filled the main with tag picks before the fine supports step could
    fill it by real trials (35496 delivered the quick main set, x0.3 of OFF's DPS); it has no add-back, so it filled
    Spirit metas past the limit (35495 delivered -55 unreserved Spirit); it records no coarse_parts row, so neither
    fine_supports' reopen nor prune_picks ever found its picks (no "reopen main" / "prune" line in 35487 / 35494-35496);
    and its ~30 extra supports in side groups halved the evaluations a second (14-15 against OFF's 27-35). The quick
    pass's own round fills the line once, checked and recorded; the fine pass's supports step fills the sockets its
    steps open, as today's search does; finalize's coarse top-up covers what is still open at the end.)"""
    return os.environ.get("POE2_COARSE_QUICK_REFILL", "0") == "1"


def refill(search: Any, phase: str) -> dict[int, list[str]]:
    """After a fine-pass step (Search.step): any support socket it opened (a gem moved, a group added, a meta that got its
    spell) gets the sweep at once, within REFILL_SECONDS and the search's deadline. Not inside the coarse pass itself."""
    if not on() or getattr(search, "_coarse_busy", False) or "coarse" in phase:
        return {}
    if quick_on() and not quick_refill_on():  # (SEARCHB40: the fine pass fills what its own steps open)
        return {}
    if not open_sockets(search):
        return {}
    end = clock.now() + REFILL_SECONDS
    deadline = getattr(search, "deadline", None)
    if deadline is not None:
        end = min(end, deadline)
    from builder.pob.engine import PobError

    search._coarse_busy = True
    snap = search.build.snapshot()
    try:
        got = quick_supports(search, end) if quick_on() else sweep(search, end)
        if got and quick_on():  # (SEARCHB39: the quick commit has no resolve: one settle here)
            search.settle()
    except PobError:  # (PoB refused a set: the build as the step left it)
        search.build.restore(snap)
        got = {}
    finally:
        search._coarse_busy = False
    if got:
        search.coarse_refills = int(getattr(search, "coarse_refills", 0) or 0) + sum(len(v) for v in got.values())
    return got


RESOLVE_DROPS = 2  # (the culprits a resolved set may lose, one at a time, before the group keeps none; LOW)


def _holds(search: Any, index: int, names: list[str], picks: list[str], group: dict, meta: Any, resolved: tuple,
           budget: float | None, spent0: float) -> bool:
    """`picks` committed WITH the resolve hold against the resolved baseline `resolved` = (score, snapshot, shortfalls,
    main's cut): every pick took a socket, no game limit or new floor grows, the spend stays within max(budget, spent0),
    the main's pace holds where the score falls, and the score is at most BATCH_SLACK under the baseline."""
    gems, build = search.gems, search.build
    before, _snap, shorts, cut0 = resolved
    gems.commit(index, names + picks, group)
    now = next((g for g in build.groups() if g["index"] == index), None)
    open_now = gems.socket_use(now, meta)[2] if now is not None else -1
    took = now is not None and open_now == gems.socket_use(group, meta)[2] - len(picks)
    grown = _blocking(search, shorts)
    within = budget is None or _budget(search)[1] <= max(budget, spent0) + 1e-9
    paced = _main_cut(search) >= cut0 - 1e-6 or (PACE_ONLY_WHEN_LOWER and build.score > before + 1e-9)
    _dbg("  resolved", index, picks, "took", took, "grown", grown, "within", within, "paced", paced,
         "score", round(build.score - before, 4))
    return bool(took and not grown and within and paced and build.score >= before - BATCH_SLACK)


def _resolve_set(search: Any, index: int, names: list[str], good: list[str], group: dict, meta: Any,
                 resolved: tuple, budget: float | None, spent0: float) -> list[str]:
    """(SEARCHB37: CHEAP_PICKS) The cheap picks `good`, committed WITH the resolve, kept when they hold (_holds). When
    they don't, the culprit is found by bisecting the set's prefixes (the shortest prefix that fails ends with it: about
    log2(picks) resolves), dropped ALONE and barred for the group (search.coarse_barred), and the rest is tried again (at
    most RESOLVE_DROPS culprits); else the resolved baseline comes back. Returns the picks kept.
    (the manager 19 Dec 18:50, SEARCHB37's own finding POE2T35023: on the cheap route Atziri's Impatience read +0.54
    with nothing grown, the cost failure shows only on the resolve, and the old rule shed picks from the END, so a
    culprit at the front sank the whole set: POE2T33892's pattern again)"""
    build = search.build
    snap = resolved[1]
    barred = getattr(search, "coarse_barred", None)
    if barred is None:
        barred = search.coarse_barred = {}
    picks = list(good)
    for _ in range(RESOLVE_DROPS + 1):
        if not picks:
            break
        if _holds(search, index, names, picks, group, meta, resolved, budget, spent0):
            if callable(getattr(search, "checkpoint", None)):
                search.checkpoint()
            return picks
        lo, hi = 0, len(picks)  # (prefix[:lo] holds: the baseline; prefix[:hi] fails)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if _holds(search, index, names, picks[:mid], group, meta, resolved, budget, spent0):
                lo = mid
            else:
                hi = mid
        culprit = picks[hi - 1]
        _dbg("  culprit", index, culprit)
        barred.setdefault(index, set()).add(culprit)
        picks = picks[:hi - 1] + picks[hi:]
    build.restore(snap)
    return []


def batch_side(search: Any, end: float) -> dict[int, list[str]]:
    """(e7eeafd45) The side / free groups' sweep (kept for its callers and tests)."""
    return sweep(search, end, ("side", "free"))


def _main_cut(search: Any) -> float:
    """The cost cap's cut on the main as PoB holds it now (build.main_cost_cut, Assumptions.publish_cost_cut /
    held_cost_cut: x1 = paid in full, x0 = its costs can't be paid); 1.0 when the build publishes none."""
    v = getattr(search.build, "main_cost_cut", None)
    try:
        return 1.0 if v is None else float(v)
    except (TypeError, ValueError):
        return 1.0


# (POE2T33868, coarse ON seed 2: 317 DPS) batch_side gave the side skills Sandblast and Sword Slash 5 supports each; with
# them Sandblast cost 104 Mana a use, its presses took 34.4 Mana/s, the build's Mana income read -3.1/s and the named main
# (Tear Through Reality) ran at x0.000 of its pace. The batch's keep rule read the score at its commit; later steps moved
# the Mana sources and nothing tried the side supports again. So, when the main is cost-cut (_main_cut < 1), each side /
# free group's supports are tried OFF, one group at a time, and kept off when the score doesn't fall and the main's cut
# doesn't fall (no shortfall grows). The sockets freed stay open and the safety net names them: an open socket
# beats a main that can't be cast.
def shed_side(search: Any, end: float) -> list[dict]:
    """Side / free groups whose supports came off because they slowed a cost-cut main; [{index, skill, removed}]."""
    from builder.pob.engine import PobError

    gems, build = search.gems, search.build
    out: list[dict] = []
    if _main_cut(search) >= 1.0 - 1e-6:
        return out
    for meta, index, kind in list(gems.fill_targets(side=True)):
        if kind not in ("side", "free") or clock.now() > end or _main_cut(search) >= 1.0 - 1e-6:
            continue
        group = next((g for g in build.groups() if g["index"] == index), None)
        if group is None:
            continue
        names, first, _open = gems.socket_use(group, meta)
        removed = list(names[first:])
        if not removed:
            continue
        snap = build.snapshot()
        try:
            if BASELINE_COMMIT:  # (ROLES16: the baseline on the same commit and settle as the trial, as in sweep)
                gems.commit(index, list(names), group)
            before, cut0, shorts = build.score, _main_cut(search), gems._shorts()
            gems.commit(index, list(names[:first]), group)
        except PobError:
            build.restore(snap)
            continue
        grown = any(v > shorts.get(k, 0.0) + 1e-9 for k, v in gems._shorts().items())
        if build.score >= before - 1e-9 and _main_cut(search) >= cut0 - 1e-9 and not grown:
            out.append({"index": index, "skill": group.get("skill") or group.get("label") or f"group {index}",
                        "removed": removed})
            if getattr(gems, "checkpoint", None) is not None:
                gems.checkpoint()
        else:
            build.restore(snap)
    search.coarse_shed = list(getattr(search, "coarse_shed", None) or []) + out
    return out


def _gear(search: Any, end: float, slots: list[str]) -> list[str]:
    """The search's own gear step on the open slots under kept_stop; the slots whose item changed."""
    from builder.search import inner

    gear = search.gear
    before = {s: _item_key(search.build.equipped.get(s)) for s in slots}
    inner.kept_stop(search, end, "gear (coarse)", gear.gear_round, end, True, list(slots))
    search.empty_gear_done = True
    # (POE2T33860: the request's budget was spent, so no rare could be built for 6 slots and they stayed empty until the
    # end-of-run bare fill) a slot the gear step left empty gets the best item it can afford that adds no game-limit
    # shortfall NOW (Gear.bare_fill's rule: a bare base beats an empty slot), its short list and no per-slot uptime
    # reweigh (~70 s a slot in POE2T20719); the fine pass upgrades it. Not the end-of-run net: bare_short is cleared
    if any(search.build.equipped.get(s) is None for s in slots) and clock.now() < end:
        inner.kept_stop(search, end, "gear bare (coarse)", gear.bare_fill, None, True)
        gear.bare_short = []
    return [s for s in slots if _item_key(search.build.equipped.get(s)) != before[s]]


def _item_key(item: Any) -> str | None:
    if item is None:
        return None
    return str(getattr(item, "raw", None) or getattr(item, "name", None) or item)


def _run_step(search: Any, name: str, end: float, found: dict, rows: list) -> Any:
    """One step under kept_stop at `end`; returns what it filled (a step's own shape), None when nothing was open."""
    from builder.search import inner

    if name == "sweep":
        if not found["supports"]:
            return None
        got = sweep(search, end)
        rows.append([f"sweep (coarse): {len(got)} group(s), {sum(len(v) for v in got.values())} socket(s) filled",
                     round(search.build.score, 4)])
        return got or None
    if name == "supports":
        if not found["supports"] and not upgrade_on():
            return None
        return _supports(search, end, rows, bool(found["supports"]))
    if name == "gear":
        if not found["gear"]:
            return None
        return _gear(search, end, found["gear"])
    if name == "passives":
        if found["passives"] <= 0:
            return None
        # (POE2T33861 vs 33862: the quick fill spent all 79 points on cheap picks in the probes, so the fine pass's tree
        # steps and finalize's tree pass (OFF arm: +17.6 score from the points left) had nothing to spend: 47,621 vs
        # 172,249 DPS. The points go through the search's own Tree.grow (real trials, the best value per point) under
        # the hard stop; what it doesn't reach stays for the fine pass's tree step, which runs in every pass)
        inner.kept_stop(search, end, "tree (coarse)", search.tree.grow, end)
        try:
            return max(0, found["passives"] - int(search.tree.points_left())) or None
        except Exception:
            return None
    if name == "ascendancy":
        gained, _ = inner.kept_stop(search, end, "ascendancy (coarse)", search.spend_ascendancy)
        return bool(gained) or None
    if name == "flasks":
        empty = [s for s in search.gear.slots if (_is_flask_slot(s)) and search.build.equipped.get(s) is None
                 and s not in search.build.locked_slots]
        if not empty:
            return None
        before = {s: _item_key(search.build.equipped.get(s)) for s in empty}
        if FLASK_WEIGH_FIRST:
            # (SEARCHB38, POE2T35032 on run1fixed: the step began at an UN-weighed 5.414; its trials re-weigh, which read
            # the same build at 5.318, so kept_stop's "no worse than the start" put the stale build back: the line kept
            # an overstated score and the spirit step paid the weigh again. Weighed first, the start and the end are read
            # the same way; inside the coarse pass the memo makes this free on a build already weighed)
            search.weigh_uptimes()
        inner.kept_stop(search, end, "flasks (coarse)", search.gear.flask_fill, search.weigh_uptimes, end)
        return [s for s in empty if _item_key(search.build.equipped.get(s)) != before[s]]
    if name == "jewels":
        if not found["jewels"]:
            return None
        inner.spend_jewels_round(search, max(0.0, end - clock.now()), rows)
        return [s for s in found["jewels"] if s not in inner.empty_jewel_sockets(search)]
    if name == "spirit":
        unreserved, floor = inner._spare_spirit(search)
        if unreserved <= floor:
            return None
        inner.spend_spirit_round(search, max(0.0, end - clock.now()), rows)
        return getattr(search, "spirit_stop", None)
    if name == "gem levels":
        return inner.relevel_all(search, "coarse") or None
    raise KeyError(name)


def _is_flask_slot(slot: str) -> bool:
    from builder.search.gear import CHARM_SLOTS, is_flask_slot

    return is_flask_slot(slot) or slot in CHARM_SLOTS


def coarse_pass(search: Any, end: float, where: str = "task", later: bool = False) -> dict:
    """Fill every open part of the build until `end` (each step under its own window, kept_stop's rule). Returns the
    pass's row: {where, seconds, before (counts), after (counts), filled {step: what}, whole, cut [steps not reached],
    rows (the steps' own trace rows)}. Records each pick in search.coarse_parts. Never raises a step's PobError /
    cancel: the build goes back to how that step found it (kept_stop / the step's own guard)."""
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled

    started = clock.now()
    rows: list = []
    busy, search._coarse_busy = getattr(search, "_coarse_busy", False), True
    weigh = _memo_weigh(search) if WEIGH_MEMO and not busy else None
    try:
        if quick_on():  # (SEARCHB39: THE USER's quick coarse pass)
            return _quick_pass(search, end, where, started, rows)
        return _coarse_pass(search, end, where, started, rows, later)
    finally:
        search._coarse_busy = busy
        if weigh is not None:
            _unmemo_weigh(search, weigh)


# (SEARCHB38, POE2T35026 on run1fixed, the probe server: Search.weigh_uptimes cost 15-30 s a call (n + 1 recalculations
# for n part-time effects) and the coarse pass called it 5 times for nothing new: the spirit step's opening weigh came
# right after the flask step's last one with the build unchanged, and took most of its window, so not one persistent
# skill was tried in either pass. Inside the coarse pass a weigh is skipped when the build is EXACTLY as the last weigh
# left it: the same exported XML, config (the conditions) and score. POE2_COARSE_WEIGH_MEMO=0: off (before))
WEIGH_MEMO = os.environ.get("POE2_COARSE_WEIGH_MEMO", "1") != "0"


def fingerprint(search: Any) -> Any:
    """The build as a weigh or a step reads it: (exported XML, config, score), or None when the build can't say (a
    stand-in: then nothing is skipped)."""
    build = search.build
    try:
        xml = build.call("exportXml")["xml"]
        config = build.call("getConfig")["input"]
        return hash((xml, repr(sorted(config.items())), round(float(build.score), 9)))
    except Exception:  # noqa: BLE001 (a stand-in build)
        return None


def _memo_weigh(search: Any) -> Any:
    real = getattr(search, "weigh_uptimes", None)
    if not callable(real) or "weigh_uptimes" in vars(search):
        return None
    seen = {"after": None}

    def weigh(*args: Any, **kwargs: Any) -> Any:
        now = fingerprint(search)
        if now is not None and now == seen["after"]:
            search.coarse_weighs_skipped = int(getattr(search, "coarse_weighs_skipped", 0) or 0) + 1
            return None
        out = real(*args, **kwargs)
        seen["after"] = fingerprint(search)
        return out

    search.weigh_uptimes = weigh
    return real


def _unmemo_weigh(search: Any, real: Any) -> None:
    try:
        del search.weigh_uptimes
    except AttributeError:
        pass


# (SEARCHB38, POE2T35026: the second pass re-ran the supports upgrade (14 s), ascendancy (2 s), flasks (5 s) and spirit
# (28 s) on a build no step had changed, gaining nothing: THE USER's 26 Nov rule, no repeated tries at an unchanged
# build state) A step outside the census that ran to its end inside its window is not run again while the build is
# exactly as it left it (fingerprint).
STATE_STEPS = ("supports", "ascendancy", "flasks", "spirit")
FLASK_WEIGH_FIRST = os.environ.get("POE2_COARSE_FLASK_WEIGH_FIRST", "1") != "0"
LATER_SKIP = ("ascendancy", "flasks", "spirit")


def _coarse_pass(search: Any, end: float, where: str, started: float, rows: list, later: bool = False) -> dict:
    from builder.pob.engine import PobError
    from builder.pob.pool import Cancelled

    found = census(search)
    before = _counts(found)
    found = untried(search, found)
    ran: list[str] = []  # (the steps that ended inside their window: what they left open was really tried)
    filled: dict[str, Any] = {}
    cut: list[str] = []
    parts = getattr(search, "coarse_parts", None)
    if parts is None:
        parts = search.coarse_parts = []
    supports_before = {s["index"]: s["gems"] for s in found["supports"]}
    gear_before = list(found["gear"])
    steps: dict[str, float] = {}  # (the manager 19 Dec 04:58 (2): where a line's coarse seconds go)
    for i, name in enumerate(STEPS):
        now = clock.now()
        if now >= end:
            cut += [s for s in STEPS[i:] if _open_for(s, found)]
            break
        left = sum(WEIGHTS[s] for s in STEPS[i:])
        step_end = now + (end - now) * WEIGHTS[name] / left if i < len(STEPS) - 1 else end
        # (a step with work and no time left behind it gets the rest: the weights order, they don't starve)
        if _open_for(name, found) and not any(_open_for(s, found) for s in STEPS[i + 1:]):
            step_end = end
        tried = getattr(search, "coarse_tried", None)
        if tried is None:
            tried = search.coarse_tried = set()
        state_key = None
        if later and name in LATER_SKIP and not filled:
            # (SEARCHB38, POE2T35032: pass 2 re-ran ascendancy, flasks and spirit for 42 s on a build that only an uptime
            # re-weigh had moved since pass 1, gaining nothing) in a LATER pass of until_whole these run only after an
            # earlier step of the same pass filled something (a new group, slot, point or socket they could use)
            continue
        if name in STATE_STEPS:
            mark = fingerprint(search)
            state_key = None if mark is None else f"{name}@{mark}"
            if state_key is not None and state_key in tried:
                continue
        snap = search.build.snapshot()
        try:
            had_work = _open_for(name, found)
            t0 = clock.now()
            try:
                with stage_log.stage(search.build, f"{name} (coarse)", step_end):  # (U330; OFF)
                    got = _run_step(search, name, step_end, found, rows)
            finally:
                steps[name] = round(steps.get(name, 0.0) + clock.now() - t0, 2)
            if had_work and clock.now() < step_end:
                ran.append(name)
            if state_key is not None and clock.now() < step_end and not got and not _cut_inside(search, name):
                tried.add(state_key)
        except (PobError, Cancelled) as error:
            search.build.restore(snap)
            rows.append([f"{name} (coarse) stopped: {type(error).__name__}; the build as it was",
                         round(search.build.score, 4)])
            if isinstance(error, Cancelled):
                raise
            continue
        if got and callable(getattr(search, "checkpoint", None)):
            # (POE2T33894: the sweep's picks (+1.06 score) were lost when the next step's hard stop fired: the build
            # went back to the boundary from BEFORE the sweep, which commits outside Search.step. A step that filled
            # something leaves the build whole: the boundary moves here)
            search.checkpoint()
        if got:
            if name in ("sweep", "supports") and isinstance(got, dict):  # (one "supports" record: the sweep's picks too)
                merged = dict(filled.get("supports") or {})
                for index, picks in got.items():
                    merged[index] = list(dict.fromkeys([*merged.get(index, []), *picks]))
                filled["supports"] = merged
            else:
                filled[name] = got
        found = untried(search, census(search))
    after_found = census(search)
    tried = getattr(search, "coarse_tried", None)
    if tried is None:
        tried = search.coarse_tried = set()
    for step, keyed in part_keys(search, after_found).items():
        if step in ran:
            tried.update(key for key, _ in keyed)
    _record_parts(search, parts, filled, supports_before, gear_before)
    row = {"where": where, "seconds": round(clock.now() - started, 2), "before": before,
           "after": _counts(after_found), "filled": _plain(filled), "whole": whole(after_found), "cut": cut, "steps": steps,
           "rows": [r for r in rows if isinstance(r, list)][:20]}
    search.coarse_rows = [*(getattr(search, "coarse_rows", None) or []), row]
    return row


def _cut_inside(search: Any, name: str) -> bool:
    """A step that says it was cut short (the spirit step's spirit_stop "time") though it returned inside its window."""
    return name == "spirit" and getattr(search, "spirit_stop", None) == "time"


def _open_for(step: str, found: dict) -> bool:
    if step == "sweep":
        return bool(found["supports"])
    if step in ("supports", "gear", "jewels"):
        return bool(found[step])
    if step == "passives":
        return found["passives"] > 0
    return False  # (ascendancy, flasks, spirit, gem levels: no census; each checks for itself, cheaply)


def _counts(found: dict) -> dict:
    return {"sockets": sum(s["open"] for s in found["supports"]), "groups": len(found["supports"]),
            "gear": len(found["gear"]), "passives": found["passives"], "jewels": len(found["jewels"])}


def _plain(filled: dict) -> dict:
    out = {}
    for k, v in filled.items():
        out[k] = {str(i): list(p) for i, p in v.items()} if isinstance(v, dict) else v
    return out


def _record_parts(search: Any, parts: list, filled: dict, supports_before: dict, gear_before: list) -> None:
    """Each coarse pick as a part row: {kind, part, key, pick, passes}. `key` finds the part again at the end
    (a group's gem names as the pick left them; a slot's item); `passes`: the fine pass's finished passes since."""
    groups = {g["index"]: g for g in search.build.groups()}
    for index, picks in (filled.get("supports") or {}).items():
        group = groups.get(index)
        if group is None or not picks:
            continue
        names = [g["name"] for g in group["gems"]]
        _put(parts, {"kind": "supports", "part": f"{names[0]}'s group", "index": index, "key": names,
                     "pick": list(picks), "passes": 0})
    for slot in filled.get("gear") or []:
        item = search.build.equipped.get(slot)
        _put(parts, {"kind": "gear", "part": slot, "key": _item_key(item), "pick": [getattr(item, "name", None) or ""],
                     "passes": 0})
    for slot in filled.get("flasks") or []:
        if not slot:
            continue
        item = search.build.equipped.get(slot)
        _put(parts, {"kind": "flasks", "part": slot, "key": _item_key(item),
                     "pick": [getattr(item, "name", None) or ""], "passes": 0})
    if filled.get("passives"):
        _put(parts, {"kind": "passives", "part": "the passive tree", "key": None,
                     "pick": [f"{filled['passives']} passive point(s) grown"], "passes": 0})
    for socket in filled.get("jewels") or []:
        _put(parts, {"kind": "jewels", "part": f"jewel socket {socket}", "key": None,
                     "pick": ["the jewel placed there"], "passes": 0})


def _put(parts: list, row: dict) -> None:
    parts[:] = [p for p in parts if (p["kind"], p["part"]) != (row["kind"], row["part"])]
    parts.append(row)


def count_passes(search: Any, passes: int) -> None:
    """A fine-pass task (or finalize's polish) has finished `passes` passes over every block (its running count): the
    passes since the last call are credited to the coarse picks made before them (idempotent: a second call with the
    same count credits nothing, so a probe's own coarse picks, made after its passes, get none of them)."""
    new = int(passes or 0) - int(getattr(search, "coarse_counted", 0) or 0)
    search.coarse_counted = int(passes or 0)
    if new <= 0:
        return
    for part in getattr(search, "coarse_parts", None) or []:
        part["passes"] = int(part.get("passes", 0)) + new


def mark_gear_round(search: Any, slots: list[str], before: str | None, after: str | None, cut: bool,
                    exact: Any = None) -> list[str]:
    """(the gear visit record) The slots a whole full gear round worked on, from the gear's resume slot before and after
    it: a round that ended uncut with no resume slot visited every slot; one that stopped at `after` visited the
    rotation from `before` up to it. With the adaptive slot order (gear.slot_order_on) or a cut inside a slot the order
    isn't readable from the resume slot, so only an uncut whole round counts, unless `exact` (Gear.last_round_visited,
    ITEMS29 on items-17) gives the round's own visited set. Marks the coarse gear / flask picks there "visited";
    returns the visited slots."""
    from builder.search import gear as gear_module

    if not slots:
        return []
    if exact is not None:  # (ITEMS29: Gear.last_round_visited, the round's own visited set: exact under SLOT_ORDER and a
        # cut too; a slot a stop cut inside counts as visited, its trials begun)
        visited = [s for s in slots if s in exact]
    elif after is None and not cut:
        visited = list(slots)
    elif after is not None and not cut and not gear_module.slot_order_on():
        start = slots.index(before) if before in slots else 0
        rotation = slots[start:] + slots[:start]
        visited = rotation[:rotation.index(after)] if after in rotation else []
    else:
        visited = []
    seen = set(visited)
    for part in getattr(search, "coarse_parts", None) or []:
        if part["kind"] in ("gear", "flasks") and part["part"] in seen:
            part["visited"] = True
    return visited


def state(search: Any) -> list[dict]:
    """The coarse picks, and (one row of kind "_tried") the parts tried and left open, for the line's next task."""
    tried = sorted(getattr(search, "coarse_tried", None) or ())
    # (POE2T33895: the line's next task re-swept a side group whose every pick had cost it ~0.55 score, 44 s of its 90
    # for nothing: the groups swept as they stand travel with the line too)
    swept = sorted(f"{i}:" + "|".join(names) for i, names in getattr(search, "coarse_swept", None) or ())
    return [dict(p) for p in getattr(search, "coarse_parts", None) or []] + (
        [{"kind": "_tried", "keys": tried}] if tried else []) + ([{"kind": "_swept", "keys": swept}] if swept else [])


def load(search: Any, saved: Any) -> None:
    rows = [dict(p) for p in saved or []]
    search.coarse_parts = [p for p in rows if p.get("kind") not in ("_tried", "_swept")]
    search.coarse_tried = {k for p in rows if p.get("kind") == "_tried" for k in p.get("keys") or []}
    search.coarse_swept = set()
    for p in rows:
        if p.get("kind") == "_swept":
            for k in p.get("keys") or []:
                i, _, names = str(k).partition(":")
                try:
                    search.coarse_swept.add((int(i), tuple(names.split("|")) if names else ()))
                except ValueError:
                    continue


# The end: what the fine pass didn't reach, and the safety net --------------------------------------------------------

def reached(search: Any, part: dict) -> bool:
    """Whether the fine pass judged a coarse pick: it changed the part, or (supports) the full fill judged the group as
    it stands, uncut and not in its light form, or (gear, flasks) a full gear round worked on the slot after the pick
    (mark_gear_round), or (passives, jewels) a whole pass over every block, tree and jewel steps included, ran after."""
    build = search.build
    if part["kind"] == "supports":
        group = next((g for g in build.groups() if g["index"] == part.get("index")), None)
        if group is None:
            return True  # (the group went: the fine pass changed the build there)
        names = [g["name"] for g in group["gems"]]
        if names != list(part["key"]):
            return True
        entry = (getattr(search.gems, "fill_log", None) or {}).get((group["index"], tuple(names)))
        return bool(entry) and not entry.get("cut") and not entry.get("light")
    if part["kind"] in ("gear", "flasks"):  # (the gear visit record: a full gear round worked on the slot since)
        return _item_key(build.equipped.get(part["part"])) != part.get("key") or bool(part.get("visited"))
    return int(part.get("passes", 0)) > 0  # (passives, jewels: a whole pass, whose tree / jewel steps ran, since)


def unreached_notes(search: Any) -> list[dict]:
    """A "Not finished" row (step "fine pass") for each coarse pick the fine pass never judged; a judged part's row goes.
    Returns the rows written."""
    out = []
    for part in getattr(search, "coarse_parts", None) or []:
        if reached(search, part):
            unfinished.done(search.build, NOTE_STEP, part["part"])
            continue
        pick = ", ".join(p for p in part.get("pick") or [] if p) or "its coarse pick"
        out.append(unfinished.note(search.build, NOTE_STEP, part["part"], detail=(
            f"it keeps the coarse pass's pick ({pick}): the time limit ended the fine pass before it got to this part. "
            f"The fine pass would have tried {WOULD.get(part['kind'], 'the full search step for it')}")))
    return out


def safety_net_notes(search: Any, final_open: list[dict] | None = None) -> list[str]:
    """(THE USER: the end-of-run bare fill only as a never-expected safety net, said loudly if it fires) The fills that
    ran at the very end on parts the coarse pass should have filled: the fillers' short bare fill (gear.bare_short), the
    fillers' cut trials (gear.fillers_cut), and support sockets still open at delivery (`final_open`: open_sockets(...)
    as delivered). Each becomes a "safety net" row and a plain warning line; returns the lines."""
    lines = []
    gear = getattr(search, "gear", None)
    short = list(getattr(gear, "bare_short", None) or [])
    if short:
        lines.append(f"SAFETY NET FIRED: {', '.join(short)} got the end-of-run short bare fill though the coarse pass "
                     "runs first (a coarse window too short, or a later step emptied the slot)")
        unfinished.note(search.build, SAFETY_STEP, "gear: " + ", ".join(short), detail=lines[-1])
    if final_open:
        sockets = sum(s["open"] for s in final_open)
        why = getattr(search, "sweep_open", None) or {}
        lines.append(f"SAFETY NET: {sockets} support socket(s) delivered open in "
                     + ", ".join(f"{s['skill']}'s group ({s['open']}"
                                 + (f": {why[s['index']]}" if s.get("index") in why else "") + ")" for s in final_open)
                     + " though the coarse pass runs first")
        unfinished.note(search.build, SAFETY_STEP, "support sockets", detail=lines[-1])
    shed = list(getattr(search, "coarse_shed", None) or [])
    if shed:  # (POE2T33868)
        lines.append("Side supports taken off because their costs slowed the main skill (its pools couldn't pay "
                     "for both): " + "; ".join(f"{x['skill']}'s group: {', '.join(x['removed'])}" for x in shed)
                     + ". Those sockets are open on purpose")
        unfinished.note(search.build, SAFETY_STEP, "side supports off", detail=lines[-1])
    return lines


# The fine pass re-chooses the main's quick picks (SEARCHB40) ---------------------------------------------------------
# (SEARCHB40, POE2T35480 / 35481, run1fixed 900 s seed 1 on perf-186r: ON a quarter of OFF's DPS. ON delivered the quick
# pass's tag-picked main set (Cooldown Recovery II, Blazing Critical, Supercritical, Biting Frost I, Charge Inhibitor)
# unchanged; OFF's fine pass filled the empty main with real trials one socket at a time and found the fire set (Eternal
# Flame II, Scouring Flame, Fire Attunement, Magnified Area II). With the main full, optimize_supports only swaps the
# weakest slot, then sweeps every candidate in every slot (~207 x 5 trials) before rebuild_main may leave the set, and
# the focus rounds ran out first. THE USER 19 Dec: "the fine pass is what really matters ... so the fine pass has more
# time to go over each choice". So the line's first fine supports step takes the main's quick picks out and fills those
# sockets as today's search does; the quick set is the floor: put back when the re-fill ends lower, and the hard stop
# never goes back to a state under it.

def reopen_main_on() -> bool:
    """POE2_COARSE_REOPEN_MAIN (ON with the quick coarse pass; "0" off)."""
    return os.environ.get("POE2_COARSE_REOPEN_MAIN", "1") != "0"


def _main_quick_row(search: Any) -> tuple[dict, dict, list[str]] | None:
    """(the main group, its coarse_parts row, its names) when the main still holds the quick pass's picks exactly as the
    pass left them and the fine pass hasn't re-chosen them yet; else None."""
    gems = getattr(search, "gems", None)
    if gems is None:
        return None
    try:
        group = gems.supports_group(search.build.groups(), False)
    except Exception:  # noqa: BLE001 (a stand-in)
        return None
    if group is None:
        return None
    names = [g["name"] for g in group["gems"]]
    for row in getattr(search, "coarse_parts", None) or []:
        if (row.get("kind") == "supports" and row.get("index") == group["index"] and list(row.get("key") or []) == names
                and row.get("pick") and not row.get("reopened")):
            return group, row, names
    return None


def fine_supports(search: Any, deadline: float, rounds: int = 12, allow_sweep: bool = True) -> bool:
    """Gems.optimize_supports, with (once per line, the quick pass on) the main's quick picks taken out first so the
    fine pass fills those sockets with real trials. Never ends below the quick set: restored when lower."""
    from builder.search.state import EPSILON

    gems, build = search.gems, search.build
    pruned = prune_picks(search, deadline)
    found = _main_quick_row(search) if on() and quick_on() and reopen_main_on() else None
    if found is None:
        return gems.optimize_supports(deadline, rounds, allow_sweep) or pruned
    group, row, names = found
    row["reopened"] = True  # (travels with the line's state: once per line)
    required = set(getattr(gems, "required_supports", None) or ())
    picks = {n for n in row["pick"] if n not in required}
    keep = [n for n in names if n not in picks]
    score0, snap = build.score, build.snapshot()
    hook = getattr(gems, "checkpoint", None)
    if hook is not None:  # (a kept move under the quick set's score is no place for the hard stop to go back to)
        gems.checkpoint = lambda: hook() if build.score >= score0 - EPSILON else None
    try:
        gems.commit(group["index"], keep, group)
        gems._set_shortlist(False, None, None)  # (the next round fills the open sockets from every candidate)
        improved = gems.optimize_supports(deadline, rounds, allow_sweep)
    except BaseException:  # (a hard stop / cancel mid-fill: the quick set back if lower, best effort; the stop goes on)
        gems.checkpoint = hook
        row["reopen"] = "cut by the stop"
        # (SEARCHB41 row 2, POE2T35504 seed 3: every focus task's supports step ran 142-153 s, so a reopen the stop cut
        # left the line marked re-chosen while the quick set came back: the line, and every line restarted from it,
        # never re-chose again. A cut reopen isn't a re-choice: the line's next supports step tries again, if the main
        # still holds the quick set then (a kept partial fill changes the set, which ends the reopen anyway))
        row.pop("reopened", None)
        try:
            if build.score < score0 - EPSILON:
                build.restore(snap)
        except Exception:  # noqa: BLE001 (the stop's own restore follows)
            pass
        raise
    gems.checkpoint = hook
    if build.score < score0 - EPSILON:
        lower = build.score
        build.restore(snap)
        row["reopen"] = f"kept the quick picks: the re-fill read {lower:.4f} < {score0:.4f}"
        improved = False
    else:
        now = next((g for g in build.groups() if g["index"] == group["index"]), None)
        row["reopen"] = "re-chosen: " + ", ".join(g["name"] for g in (now or {}).get("gems", [])[1:])
        improved = improved or build.score > score0 + EPSILON
    _dbg("reopen main", names[0], row["reopen"])
    return improved or pruned


# (SEARCHB40, POE2T35487 run1fixed seed 2 + probe POE2T35493 on its finalize input: the quick pass's five supports on
# Cast on Charm Use (Direstrike I, Thornskin I, Cannibalism I, Cool Headed, Healing Runes) reserved 80 Spirit for no
# Full DPS (the same with and without), and once Into the Breach's later quick fill reserved more, the build sat at -55
# unreserved Spirit, a game limit, score -12.29; without those five it read +3.21. The fine pass's supports step only
# swaps and fills, never takes a support out, so the line carried it to the end (OFF never put them in). A quick pick is
# provisional: while the build is over a game limit, each side group's quick picks still in place are taken out, one
# group a settle, and left out when the score rises.

def prune_on() -> bool:
    """POE2_COARSE_PRUNE (ON with the quick coarse pass; "0" off)."""
    return os.environ.get("POE2_COARSE_PRUNE", "1") != "0"


def _over_limit(search: Any) -> bool:
    """A game limit (a hard deficit: Spirit over-reserved, an unmet attribute requirement ...) is short."""
    try:
        return any(hard for _, _, hard in search.build.objective.deficits(search.build.stats))
    except (AttributeError, TypeError):
        return False


def prune_picks(search: Any, deadline: float) -> bool:
    """While the build is over a game limit, each non-main group's quick picks (coarse_parts rows the group still holds
    exactly, not yet tried) are taken out, one group a settle, and left out only when the settled score rises. True when
    one was left out."""
    from builder.search.state import EPSILON

    if not (on() and quick_on() and prune_on()) or not _over_limit(search):
        return False
    gems, build = search.gems, search.build
    try:
        main = gems.supports_group(build.groups(), False)
    except Exception:  # noqa: BLE001 (a stand-in)
        main = None
    rows = [r for r in getattr(search, "coarse_parts", None) or []
            if r.get("kind") == "supports" and r.get("pick") and not r.get("prune")
            and (main is None or r.get("index") != main["index"])]
    if not rows:
        return False
    required = set(getattr(gems, "required_supports", None) or ())
    before = _settled(search)  # (the baseline on the same settle as each trial's reading)
    pruned = False
    for row in rows:
        if clock.now() > deadline or not _over_limit(search):
            break
        group = next((g for g in build.groups() if g["index"] == row.get("index")), None)
        names = [g["name"] for g in group["gems"]] if group is not None else []
        if not names or names != list(row.get("key") or []):
            continue
        picks = {n for n in row["pick"] if n not in required}
        keep = [n for n in names if n not in picks]
        if keep == names:
            continue
        snap = build.snapshot()
        gems.commit(group["index"], keep, group, resolve=False)
        after = _settled(search)
        if after > before + EPSILON:
            row["prune"] = f"taken out over a game limit: score {before:.4f} -> {after:.4f}"
            before, pruned = after, True
            if getattr(gems, "checkpoint", None) is not None:
                gems.checkpoint()
        else:
            build.restore(snap)
            row["prune"] = f"kept: taking them out read {after:.4f}, not above {before:.4f}"
        _dbg("prune", names[0], row["prune"])
    return pruned
