"""Optimize one part of a build (SEARCHD1): one item slot, one skill group's supports, or the passive tree, with everything
else held exactly as the seed build has it; and the seed's own finalized result, the floor a Continue or focus run never
falls below.

THE USER, 24 Nov 2026 ~04:55: "there should also be options to continue working on the overall build, or to optimize a
single item or skill or the tree".

How a part is held: every step this module runs is checked against a fingerprint of the held parts (each item slot's
item, each skill group's gems, the allocated passives) taken before it; a step that changed a held part is undone
whole (`undone` in the result counts them). So "held" is checked, not assumed from what each round promises.

The rounds are the search's own (gear_round with its `only` slots, Jewels.fill, Gems' one-group support rounds, the tree's
grow / swap / ascendancy / attribute rounds), called here in a loop of passes until a pass gains nothing (the part is
done) or the time is up (the part isn't: an unfinished row says so). No kicks and no requirement raises: both reach
outside the part (a kick moves the tree or the gear, the second raise clears the tree).
"""

from __future__ import annotations

from typing import Any

from builder import clock
from builder.search import both_halves, unfinished
from builder.search.jewels import jewel_slot, round_change
from builder.search.state import EPSILON, OutOfTime, held_passive_ids, quiet_build

SLOT, GROUP, TREE = "slot", "group", "tree"
JEWELS = "jewels"  # (JEWEL9, on loan from SEARCH-D) one more full jewel round (jewels.FOCUS_JEWELS)
STOP_GRACE_MIN = 2.0  # (as inner.STOP_GRACE_MIN: the hard stop's grace past the deadline)
STOP_GRACE_SHARE = 0.01
MAX_PASSES = 50  # (a guard only: a pass that gains nothing ends the loop first)
# The part's own time at least, whatever loading and settling the seed took (POE2T8200: 2b75c's setup took all of a 25 s
# task on a loaded PC, so the part got no pass); a run that goes this far past its time says so (report "overtime")
MIN_PART_SECONDS = 20.0
TREE_REBUILD_SHARE = 0.4  # of the tree focus's time: one clear-and-regrow try, kept only if it scores higher


def fingerprint(search: Any) -> dict:
    """What a focus run holds: each slot's item text, each skill group's gems (name, level, quality, on), the passives."""
    build = search.build
    items = {slot: getattr(option, "raw", None) for slot, option in build.equipped.items() if option is not None}
    # (the player's own groups: one an item or passive grants comes and goes with that item or passive, the focused part)
    groups = {g["index"]: (tuple((x.get("name"), x.get("level"), x.get("quality")) for x in g["gems"]), g["enabled"])
              for g in build.groups() if not g.get("fromItem")}
    tree = frozenset(held_passive_ids(build))  # (FIXUP10: with the ascendancy passives, which allocatedNodes leaves out)
    # (UI10, 22 Dec) the skill the build is set up around, by name: gloves that grant it (Thunderfist's Crackling Palm)
    # were swapped for better resistances by a gloves-only run, and the main skill with its supports was gone (POE2T18968)
    main = next((g["gems"][0].get("name") for g in build.groups() if g.get("main") and g["gems"]), None)
    return {"items": items, "groups": groups, "tree": tree, "main": main}


def granted_skills(search: Any, focus: dict) -> dict:
    """The skills other items and passives grant, and whether each is on (the optimized part's own left out)."""
    own = lambda g: (g.get("slot") == focus.get("slot") if focus["kind"] == SLOT else
                     focus["kind"] in (TREE, JEWELS) and str(g.get("source") or "").startswith("Tree"))
    return {(g.get("slot") or g.get("source"), g["gems"][0].get("name")): g["enabled"] for g in search.build.groups()
            if g.get("fromItem") and g["gems"] and not own(g)}


def held_changes(before: dict, after: dict, focus: dict, group_index: int | None = None) -> list[str]:
    """The held parts that differ between two fingerprints (the focused part's own changes are allowed)."""
    kind, slot = focus["kind"], focus.get("slot")
    changed = []
    for name in sorted(set(before["items"]) | set(after["items"])):
        if kind == SLOT and name == slot:
            continue
        if kind == JEWELS and (jewel_slot(name) or round_change(before["items"].get(name), after["items"].get(name))):
            continue  # (JEWEL9: every jewel, and the items the jewel round's own trials change)
        if before["items"].get(name) != after["items"].get(name):
            changed.append(f"item in {name}")
    others = lambda groups: [v for i, v in sorted(groups.items()) if not (kind == GROUP and i == group_index)]
    if others(before["groups"]) != others(after["groups"]):  # (by order: a granted group in between may move indices)
        changed.append("skill groups")
    if kind not in (TREE, JEWELS) and before["tree"] != after["tree"]:
        changed.append("passive tree")
    if before.get("main") != after.get("main"):
        changed.append(f"main skill ({before.get('main')})")
    return changed


class HeldParts:
    """(UI10, 22 Dec; the manager 03:25: a one-part run "must NAME every change outside the part") The parts a one-part
    run's finish holds: `look(why)` after each step that keeps the build legal; what changed since the last look goes in
    `rows` with that reason."""

    def __init__(self, search: Any, focus: dict) -> None:
        self.search, self.focus, self.rows = search, focus, []
        self.index = group_index(search, focus.get("skill"), focus.get("group")) if focus["kind"] == GROUP else None
        self.last, self.granted = fingerprint(search), granted_skills(search, focus)

    def look(self, why: str) -> None:
        now, granted = fingerprint(self.search), granted_skills(self.search, self.focus)
        changed = held_changes(self.last, now, self.focus, self.index)
        if granted != self.granted:
            changed.append("skills other items grant")
        if changed:
            self.rows.append({"changed": changed, "why": why})
        self.last, self.granted = now, granted


def game_limits_short(search: Any) -> set[str]:
    """The game's own limits (attribute requirements, Spirit, ...) the build breaks now."""
    objective = getattr(search.build, "objective", None)
    return {label for label, _, hard in objective.deficits(search.build.stats) if hard is True} if objective else set()


def group_index(search: Any, skill: str | None, index: int | None = None) -> int | None:
    """The focused group: by PoB's index if it still holds the skill, else the first group whose first gem is it."""
    groups = search.build.groups()
    if index is not None and any(g["index"] == index and g["gems"] and g["gems"][0]["name"] == skill for g in groups):
        return index
    return next((g["index"] for g in groups if g["gems"] and g["gems"][0]["name"] == skill), index if skill is None else None)


def part_label(focus: dict) -> str:
    if focus["kind"] == SLOT:
        return focus.get("slot") or "an item slot"
    if focus["kind"] == GROUP:
        return f"{focus.get('skill') or 'a skill'}'s group"
    if focus["kind"] == JEWELS:
        return "the jewels (one more full jewel round)"
    return "the passive tree"


def focus_steps(search: Any, focus: dict, index: int | None) -> list[tuple[str, Any, tuple]]:
    """The rounds of one part, as (phase, function, arguments); `None` in the arguments is the deadline."""
    kind = focus["kind"]
    if kind == SLOT:
        slot = focus["slot"]
        if slot.startswith("Jewel "):
            return [("jewels", search.jewels.fill, (int(slot.split()[1]), None, True))]
        if " Jewel Socket " in slot:  # (an item's jewel socket: Jewels.item_sockets gives its bases)
            bases = dict(search.jewels.item_sockets()).get(slot)
            return [("jewels", search.jewels.fill_item_socket, (slot, bases, None))] if bases else []
        return [("gear", search.gear.gear_round, (None, True, [slot]))]
    if kind == GROUP:
        if index is None:
            return []
        main = search.build.main_group()
        # (UI10: its gems at the highest level the build can pay for, here: the finish of a one-part run raises none)
        levels = ("gem levels", lambda: search.gems.relevel_added(every=True, only=index), ())
        if main is not None and main["index"] == index:
            search.gems.hold_main = True  # (SEARCHB51: this group's supports, whatever deals the damage)
            return [("supports", search.gems.refill_main_supports, (None, 12)),
                    ("open sockets", search.gems.fill_open, (None, ("main",))), levels]
        return [("supports", search.gems.fill_granted_supports, (index, None, 12)), levels]
    if kind == JEWELS:  # (JEWEL9) the full round: every socket refilled, a new socket, the full-round-only trials
        return [("jewels", search.jewels.jewel_round, (None, True))]
    return [("ascendancy", search.tree.ascendancy_round, (None,)), ("tree", search.tree.grow, (None,)),
            ("attributes", lambda: search.tree.attributes_round(), ()),
            ("prune and regrow", search.tree.swap_round, (None,))]


def _call(fn: Any, args: tuple, deadline: float) -> Any:
    return fn(*(deadline if a is None else a for a in args))


def run_focus(search: Any, focus: dict, deadline: float) -> dict:
    """Passes of the part's rounds until one gains nothing or the time is up; each step that changed a held part undone.
    The build never ends below where it started (score), nor further from its requirements, nor breaking a limit of the
    game (an attribute requirement, Spirit) it met: a pass that does is undone, so nothing outside the part has to be
    changed to repair it.

    (UI10, 22 Dec) A Stop or an edit ends it as the time does, with the best it reached: its Cancelled went through here
    uncaught, so stopping a one-part run threw away all it had found."""
    from builder.pob.pool import Cancelled

    build = search.build
    index = group_index(search, focus.get("skill"), focus.get("group")) if focus["kind"] == GROUP else None
    steps = focus_steps(search, focus, index)
    start = build.snapshot()
    start_short = search.shortfall(build.stats)
    report = {"kind": focus["kind"], "part": part_label(focus), "passes": 0, "converged": False, "undone": [],
              "group_index": index, "steps": [s[0] for s in steps]}
    if not steps:
        report["problem"] = f"{part_label(focus)} isn't in this build (nothing to optimize)"
        return report
    cancelled, begun, met = False, start, game_limits_short(search)
    halves = getattr(search, "halves", None)  # (MISSING6, U104: the passes take turns beside the boss and on the map)
    if focus["kind"] == TREE and deadline - clock.now() > 30.0:
        try:
            _tree_rebuild(search, focus, deadline, report)
        except Cancelled:
            cancelled = True
        if halves is not None and report.get("rebuild", {}).get("kept"):  # (another tree: the last reading isn't its)
            halves.changed()
    search.deadline, search.boundary = deadline, None
    search.stop_at = deadline + max(STOP_GRACE_MIN, STOP_GRACE_SHARE * max(0.0, deadline - clock.now()))
    try:
        while not cancelled and clock.now() < deadline and report["passes"] < MAX_PASSES:
            report["passes"] += 1
            gained = False
            begun, met = build.snapshot(), game_limits_short(search)
            if halves is not None:
                halves.before_pass()
            for phase, fn, args in steps:
                if clock.now() >= deadline:
                    break
                before, held = build.snapshot(), fingerprint(search)
                search.current_step = phase
                kept = search.step(phase, lambda: _call(fn, args, deadline))
                if changed := held_changes(held, fingerprint(search), focus, index):
                    build.restore(before)
                    search.boundary = build.snapshot()
                    report["undone"].append({"step": phase, "changed": changed})
                    continue
                gained = kept or gained
            if halves is not None:
                gained = halves.after_pass(gained)
            if game_limits_short(search) - met:
                break
            if not gained and clock.now() < deadline:
                report["converged"] = True
                break
    except (OutOfTime, Cancelled) as stopped:
        cancelled = isinstance(stopped, Cancelled)
        whole = search.boundary or (start if cancelled else None)
        if whole is not None:
            quiet_build(build, lambda: build.restore(whole))
    finally:
        build.stop_at = search.stop_at = None
        search.deadline, search.boundary, search.current_step = None, None, None
    if cancelled:  # (its report raises Cancelled again at every evaluation: held off for the readings below)
        build.report = None
    if halves is not None:  # (beside the boss, both sides read)
        halves.home()
    if broke := game_limits_short(search) - met:  # (the pass that did it, whole or cut)
        build.restore(begun)
        report["broke"] = sorted(broke)
    # (PARSE19, TRAIN185's test_searchd1_engine [slot] / [group]) the found build at ITS OWN part-time weighing before it
    # is compared with the start (weighed by focus_task before the passes): the moves were scored with the factor of the
    # last conditions round, and PARSE4's split boxes (a mean count weighed ceil / floor) make that factor depend on the
    # build, so a build above the start on the stale factor could end below it once weighed. A restore brings back the
    # start's own weighing (its snapshot carries the scoring state)
    search.weigh_uptimes()
    short = search.shortfall(build.stats)
    if short > start_short + 1e-6 or (short >= start_short - 1e-6 and build.score < start["score"] - EPSILON):
        build.restore(start)  # (the seed is the floor: never further from the request, never lower)
        report["kept_start"] = True
    if not report["converged"] and not broke:
        unfinished.note(search, "optimize one part", report["part"], report["passes"], None, "passes",
                        ("it was stopped" if cancelled else "time ran out")
                        + " while it was still improving; it keeps the best it reached")
    return report


def _tree_rebuild(search: Any, focus: dict, deadline: float, report: dict) -> None:
    """The tree focus's one clear-and-regrow (inner.tree_rebuild's move), on TREE_REBUILD_SHARE of its time; kept only if
    the build scores higher, no further from its requirements and with every held part (items, jewels, groups) as it was."""
    from builder.pob.pool import Cancelled

    build = search.build
    snap, held, short = build.snapshot(), fingerprint(search), search.shortfall(build.stats)
    try:
        search.tree.reset()
        search.tree.grow(clock.now() + TREE_REBUILD_SHARE * max(0.0, deadline - clock.now()))
        search.tree.attributes_round()
        search.resolve()
    except OutOfTime:
        pass
    except Cancelled:  # (UI10: half regrown)
        quiet_build(build, lambda: build.restore(snap))
        search.tree.candidates.clear()
        raise
    kept = (build.score > snap["score"] + EPSILON and search.shortfall(build.stats) <= short + 1e-6
            and not held_changes(held, fingerprint(search), focus))
    report["rebuild"] = {"kept": kept, "score": round(build.score, 4), "before": round(snap["score"], 4)}
    if not kept:
        build.restore(snap)
        search.tree.candidates.clear()


def lock_all(state: dict, search: Any) -> dict:
    """The state with every slot locked, for finalize (its empty-slot filler and anything else that respects locks).
    (FINALIZE12; the manager's brief (1b)) but a gear slot holding a WHITE item (not a flask or charm slot): nobody chose
    it (gear.SEED_ORIGIN's note), so finalize fills it like an empty slot (late_fill / light_gear / trade_down, which
    respect the other locks). POE2_SEARCH_SEED_ORIGIN=0: every slot locked (before)."""
    from builder.search import gear as gear_module

    held = set(search.gear.slots) | set(search.build.equipped)
    if gear_module.SEED_ORIGIN:  # (a slot the state itself locked, a user's pick, stays locked)
        held -= set(white_slots(search.build.equipped))
    return {**state, "locked": sorted(set(state.get("locked") or []) | held)}


def white_slots(equipped: dict) -> list[str]:
    """(FINALIZE12) The gear slots holding a white (Normal) item; with gear.LIGHT_FLASKS (the manager's ruling (2)) the
    flask / charm slots too."""
    from builder.search import gear as gear_module

    return sorted(s for s, o in equipped.items()
                  if o is not None and gear_module.is_normal(o)
                  and (gear_module.LIGHT_FLASKS or (not gear_module.is_flask_slot(s) and s not in gear_module.CHARM_SLOTS)))


def focus_task(engine: Any, report: Any, payload: dict, skeleton: dict, seconds: float, focus: dict, seed: int = 0) -> dict:
    """The seed build (the request's PoB code) with one part optimized for `seconds`: the search's summary, its state
    (every slot locked, for finalize), the seed's own state (the floor's finalize) and the focus report."""
    from builder.search.inner import Search, use_cpu_clock

    use_cpu_clock(payload, engine)
    deadline = clock.now() + seconds
    search = Search(engine, report, payload, skeleton, seed, full=True)
    from builder.search import quick_turn

    search.weigh_plain = "floors" if quick_turn.plain_on() else False  # (U330: the finish weighs at rest)
    halves = both_halves.begin(search, both_halves.BOSS)  # (MISSING6, U104)
    search.setup_seed()
    search.settle_still()
    search.weigh_uptimes()
    if halves is not None:
        halves.start()
    seed_state = lock_all(search.state(), search)
    start_stats = dict(search.build.stats)
    # (PARSE19) the seed's numbers at the SEED's own weighing (uptime_factor, life_factor ...), read now: read after the
    # passes they took the found build's factors onto the seed's stats (TRAIN185 [slot]: seed 3.6617 that way, the
    # found build 3.6592 at its own), and run.py shows them as "Your PoB code measured ..."
    objective = search.build.objective
    seed_start = {"dps": objective.dps(start_stats), "value": objective.value(start_stats),
                  "score": objective.score(start_stats),
                  "deficits": [label for label, _, _ in objective.deficits(start_stats)]}
    setup = clock.now() - (deadline - seconds)
    overtime = max(0.0, clock.now() + MIN_PART_SECONDS - deadline)
    found = run_focus(search, focus, deadline + overtime)  # (weighs the found build itself: run_focus's PARSE19 note)
    found["setup_seconds"], found["overtime"] = round(setup, 1), round(overtime, 1)
    if halves is not None:
        halves.finish()
    summary = search.summary()
    summary["seed_start"] = {**seed_start, "notes": search.seed_notes}
    state = lock_all(search.state(), search)
    if halves is not None:
        state["halves"] = halves.carried()
        halves.close()
    return {**summary, "state": state, "seed_state": seed_state, "focus": found, "unfinished": unfinished.rows(search)}


def seed_finalize_task(engine: Any, report: Any, payload: dict, skeleton: dict, state: dict | None = None,
                       hard_end: float | None = None, score_only: bool = False) -> dict:
    """The seed build finalized with no polish (finalize_task at 0 s: export, reload check, facts), the floor a Continue
    or focus run is compared with. `state`: a seed state a focus task made; None: made here from the request's code.
    `hard_end` (UI10, 21 Dec): the seconds it has, loading included; past them finalize runs its least forms
    (inner.FinalizeClock) and names the steps it cut ("score_cut"): that score may be too low, so it never says that the
    result beat this build (Run.at_least_seed). None: no end, which it had until then, whatever the run's own.
    `score_only` (UI10, 22 Dec): inner.finalize_task's."""
    from builder.search.inner import Search, finalize_task, finish_clock

    with finish_clock(payload):  # (PERF192: its seconds are the ones this worker got the processor, the setup's too)
        started = clock.now()
        if state is None:
            search = Search(engine, report, payload, skeleton, 0, full=True)
            search.setup_seed()
            search.settle_still()
            state = lock_all(search.state(), search)
        left = None if hard_end is None else max(0.0, hard_end - (clock.now() - started))
        return finalize_task(engine, report, payload, skeleton, state, 0.0, hard_end=left,
                             **({"score_only": True} if score_only else {}))


def code_finalize_task(engine: Any, report: Any, payload: dict, hard_end: float | None = None,
                       score_only: bool = False) -> dict:
    """(UI10, A1) seed_finalize_task for the build of the payload's PoB code when the run itself starts from another one (an
    edited Continue run's starting build): loaded first, as a run loads its own. {"ruled_out": why} when the request
    rules it out."""
    from builder.search.inner import finish_clock, seed_task

    with finish_clock(payload):
        started = clock.now()
        found = seed_task(engine, report, payload)
        if found["skeleton"] is None:
            return {"ruled_out": list(found["notes"])}
        left = None if hard_end is None else max(0.0, hard_end - (clock.now() - started))
        return seed_finalize_task(engine, report, payload, found["skeleton"], hard_end=left,
                                  **({"score_only": True} if score_only else {}))
