"""(U330, part C) The improving rounds' steps take turns, by what they gain a second (POE2_SEARCH_FINE_TURNS=1, OFF).

As it was, a pass (Search.blocks) ran its steps in one fixed order: the gear might take two fifths of what was left, and
every step behind it had the WHOLE rest as its deadline. Whichever took long starved all behind it: a counted search
stopped at the supports (POE2T39842), one of 30 minutes on ten engines too (14 Dec 2026), and none of them came to the
tree or the jewels.

Here the steps stand in seven parts (PARTS), and a pass is a lap of turns:

- **A turn** is SHARE of what is left (more when fewer than 1 / SHARE parts are awake), TURN seconds at least, and its end is by the
  clock: inner.kept_stop, the hard stop that keeps what a step had found. A part of several steps begins next time with
  the step after the one it ended at.
- **Whose turn:** a part that a kick touched; then the parts that had no turn yet, in the order of what they gained most
  in measured searches; then every second turn, near the end every one, a part with steps that never had one (undone); else
  whoever gained most a second lately, and every WAITED-th turn whoever has waited longest. (Ice Shot, 10 minutes, 30 Dec
  2026: "other skills", last of seven parts, had turns of 10, 8, 3 and 0.5 s; the last three of its twelve steps never began.)
- **A part rests** when a whole turn of it found nothing, until the build has moved by MOVED since: its trials would only
  be made again. None is out for good. When all of them rest the pass is over and the search kicks, as it did.
- **The trials remember, too:** the tree's prune and regrow goes on to the branches it hasn't tried on this build
  (untried), and the supports step begins with the skill that has waited longest (waiting_first, main_rests).
- **The quick turn's points** (quick_turn) are the first thing the tree's turn looks at again: grown anew with real
  trials when the turn is long enough, else branch by branch, the weakest first. Kept only if better.

What each part had goes on with the line (saved, loaded). LOW, search-effort settings: SHARE, TURN, WORK, WAITED, MOVED, ORDER.
"""

from __future__ import annotations

import copy
import functools
import math
import os
from typing import Any

from builder import clock

SWITCH = "POE2_SEARCH_FINE_TURNS"
SHARE = 0.25  # of what is left, for one turn
WORK = 0.75  # of a turn, until it begins no further trial; the rest is for ending the one it is in
LEAST = 2.0  # seconds under which no turn begins
TURN = 4.0  # seconds that a turn has at least, where so many are left: in a search of 3 minutes 17 turns of 0.6 to 3.7 s gained
# 0.015 of score together, for one step takes 3 to 8 s on a busy PC (Essence Drain, 30 Dec 2026)
WAITED = 3  # every so many turns the part that has waited longest
MOVED = math.log1p(0.05)  # how far the score has moved when a resting part's trials are worth making again
FULL_EVERY = 3  # a part's turns between two whole sweeps of it (as inner.SWEEP_EVERY passes)
REGROW_LEAST = 24.0  # seconds a tree's turn must have to grow the tree anew (inner's TREE_REBUILD_MIN * TREE_REBUILD_SHARE)
MORE = 1.25  # a part that can't go on where it was stopped goes again only with this much more time
WEIGHED = 0.05  # (ln, ~5%; LOW) a turn that gained this much has the part-time effects' shares read again (weighed)
FALLS = 0.05  # (ln, ~5%; LOW) how far below its start a cut step's state reads after one settling before the second is spared

PARTS: dict[str, tuple[str, ...]] = {
    "gear": ("mana first", "gear"),
    "supports": ("paid supports", "starved makers", "supports", "socket fill", "weapon sets"),
    "tree": ("tree rebuild", "tree", "attributes", "prune and regrow"),
    "jewels": ("jewels",),
    "ascendancy": ("ascendancy",),
    "play": ("conditions", "press rates", "condition sources", "low life bundle", "side presses"),
    "other skills": ("persistent", "curses", "granted metas", "meta gems", "meta spells", "meta main spell", "totems", "weaver", "marks",
                     "mirages", "roar", "eclipse"),
}
# Whose first turn comes first. After a quick turn: what gained most in POE2T39842's and 39913's finishes (gear x8 and x2.5,
# the passives with the gear on x2, supports x2). A build that had none gets its ascendancy before its supports, as before:
# an ascendancy can grant what the supports are judged by
ORDER = ("gear", "supports", "tree", "jewels", "ascendancy", "play", "other skills")
ORDER_FRESH = ("gear", "ascendancy", "supports", "tree", "jewels", "play", "other skills")
STARTS_ANEW = ("ascendancy",)  # (the parts that make the same trials again when they were stopped)
WHOLE = ("jewels", "ascendancy", "play", "other skills")  # (share_finds: parts that engines on one setup can't split among them)
SWEEPS = ("ascendancy", "condition sources", "low life bundle", "meta gems", "meta spells", "totems", "marks", "mirages", "roar",
          "eclipse", "side presses")  # (Search.blocks: the steps that a sweep alone runs)
KICKS = {"tree": "tree", "supports": "supports", "gear": "gear", "meta": "other skills"}  # what a kick touched (Search.kick)


def on() -> bool:
    return os.environ.get(SWITCH, "0") == "1"


def over(deadline: float) -> bool:
    """Whether no turn fits before `deadline` any more: the search ends there instead of kicking until it."""
    return on() and deadline - clock.now() <= LEAST


def part_of(phase: str) -> str:
    """The part a step stands in; one this table doesn't know goes with the other skills, so none is lost."""
    return next((part for part, phases in PARTS.items() if phase in phases), "other skills")


def memory(search: Any) -> dict:
    """The line's turns: {"n": turns so far, "parts": {part: {last, rate, given, cut, rest, turns, full, next, had, undone}},
    "quick": the quick turn's steps}."""
    kept = search.__dict__.setdefault("fine", {})
    kept.setdefault("n", 0)
    kept.setdefault("parts", {})
    return kept


def quick_steps(search: Any, steps: dict) -> None:
    """(quick_turn) What the quick turn filled, for the first fine turns; one that only fills the rest of a short one adds to it."""
    if on():
        memory(search)["quick"] = {**(memory(search).get("quick") or {}), **steps}


def undone(search: Any, part: str) -> list[str]:
    """The steps of a part that never had a turn: none that ran to its end, none of LEAST seconds."""
    return list(((getattr(search, "fine", None) or {}).get("parts", {}).get(part) or {}).get("undone") or ())


def rests(entry: dict | None, score: float) -> bool:
    """A whole turn found nothing, and the build hasn't moved since."""
    return bool(entry) and entry.get("rest") is not None and abs(score - entry["rest"]) <= MOVED


def length(left: float, awake: int) -> float:
    """The seconds of the next turn, `awake` parts sharing what is left."""
    return max(left * max(SHARE, 1.0 / max(1, awake)), min(TURN, left))


def choose(kept: dict, parts: list[str], score: float, kicked: set[str], left: float) -> str | None:
    """Whose turn it is; None when every part rests."""
    had = kept["parts"]
    touched = [KICKS[k] for k in sorted(kicked) if KICKS.get(k) in parts]
    if touched:
        return touched[0]
    awake = [p for p in parts if not rests(had.get(p), score)]
    given = length(left, len(awake))
    awake = [p for p in awake if not (p in STARTS_ANEW and had.get(p, {}).get("cut") and given < MORE * had[p]["given"])]
    if not awake:
        return None
    order = apart_order(kept, ORDER if kept.get("quick") else ORDER_FRESH)
    if new := [p for p in order if p in awake and p not in had]:
        return new[0]
    if behind := [p for p in awake if had[p].get("undone")]:
        need = TURN * sum(math.ceil(len(had[p]["undone"]) / 2) for p in behind)  # (most steps have nothing to do in a build)
        if kept["n"] % 2 or left <= need + TURN:
            return min(behind, key=lambda p: had[p]["last"])
    waited = min(awake, key=lambda p: had[p]["last"])
    return waited if kept["n"] % WAITED == WAITED - 1 else max(awake, key=lambda p: (had[p]["rate"], -had[p]["last"]))


def apart_order(kept: dict, order: tuple[str, ...]) -> tuple[str, ...]:
    """(U330 G, share_finds) The order of the first turns for this one of the engines on a setup: the parts that they can't split
    among them (WHOLE) begin with another one in each. An engine by itself: as given."""
    at, engines = kept.get("apart") or (0, 1)
    whole = [p for p in order if p in WHOLE]
    if not at or engines < 2:
        return order
    turned = iter(whole[at % len(whole):] + whole[:at % len(whole)])
    return tuple(next(turned) if p in WHOLE else p for p in order)


def _call(search: Any, phase: str, fn: Any, args: tuple, until: float, full: bool) -> tuple[Any, tuple]:
    """A step of Search.blocks for one turn: its deadlines moved to the turn's, its sweep flag to the turn's."""
    args = tuple(full if isinstance(a, bool) else until if isinstance(a, float) else a for a in args)
    if phase == "tree rebuild" and memory(search).get("quick", {}).get("passives"):
        return functools.partial(regrow, search), (until,)
    if phase == "prune and regrow":
        return functools.partial(prune, search), (until,)
    return fn, args


def shares_old(search: Any) -> bool:
    """Whether the build has effects up for part of the fight and has changed since what each of them gives was read."""
    from builder.search import inner

    return (on() and getattr(search, "conditions", None) is not None and bool(inner._part_time(search))
            and not inner._ratios_known(search))


def weighed(search: Any, begin: dict) -> None:
    """A turn's large gain, read with the effects' shares as they are now; where the build is no better so, the turn's start comes
    back. Between two weighings an effect keeps what it gave at the last one: nothing, while nothing in the build used it. So
    a passive that takes 40% more skill speed from an effect that is up 30% of the fight counted as if it were always up:
    +0.187 for the ascendancy where the finish found 0.03, and the line was chosen by it (POE2T39960: 189,864, delivered 164,051)."""
    from builder.search.state import EPSILON

    if not shares_old(search):
        return
    build = search.build
    search.weigh_uptimes()
    if build.score <= begin["score"] + EPSILON:
        better_weighed(search, begin)


def better_weighed(search: Any, other: dict) -> None:
    """The better of the build as it stands and `other` (a snapshot), both read with their shares as they are. Off: `other`."""
    build = search.build
    here = build.snapshot() if on() else None
    build.restore(other)
    if here is None or not shares_old(search):
        return
    search.weigh_uptimes()
    if build.score < here["score"]:
        build.restore(here)


def nothing_yet(search: Any, before: float) -> bool:
    """A turn's step was cut and stands where it began: its start comes back at once, with nothing to settle. A cut step's state was
    settled twice whatever it had found: 145 of 652 s of turns went by after the cuts (six searches, 30 Dec 2026)."""
    from builder.search import inner

    return bool(getattr(search, "in_turn", False)) and search.build.score <= before + inner.EPSILON


def falls_back(search: Any, before: float) -> bool:
    """The state a turn's cut step reached reads below its start by more than FALLS, settled once: a trial cut in the middle, and a
    second settling won't bring it back."""
    build = search.build
    return bool(getattr(search, "in_turn", False)) and build.objective.score(build.stats) < before - FALLS


def turn(search: Any, part: str, steps: list[tuple], end: float, full: bool) -> tuple[bool, bool]:
    """One part's steps under the hard stop at `end`: (the build got better, something was left undone)."""
    from builder.search import inner

    build = search.build
    entry = memory(search)["parts"].setdefault(part, {"turns": 0})
    at = next((i for i, step in enumerate(steps) if step[0] == entry.get("next")), 0)
    until = clock.now() + WORK * max(0.0, end - clock.now())
    start, cut, entry["next"], had = build.score, False, None, entry.setdefault("had", [])
    begin = build.snapshot()
    for i, (phase, fn, args) in enumerate(steps[at:] + steps[:at]):
        if phase in SWEEPS and not full and not (phase.startswith("meta") and "meta" in search.kicked):
            continue
        if i and clock.now() >= until:
            entry["next"], cut = phase, True
            break
        fn, args = _call(search, phase, fn, args, until, full)
        before, began, search.in_turn = build.score, clock.now(), True
        try:
            _, stopped = inner.kept_stop(search, end, phase, fn, *args)
        finally:
            search.in_turn = False
        if phase not in had and (not stopped or clock.now() - began >= LEAST):
            had.append(phase)
        if stopped:
            cut = True
            if build.score > before and callable(getattr(search, "checkpoint", None)):
                search.checkpoint()
            later = (steps[at:] + steps[:at])[i + 1:]
            entry["next"] = later[0][0] if later else phase
            break
    entry["undone"] = [phase for phase, *_ in steps if phase not in had]
    if build.score > start + WEIGHED:
        weighed(search, begin)
    return build.score > start + inner.EPSILON, cut


def with_curse(search: Any, steps: list[tuple], deadline: float) -> list[tuple]:
    """The seeded curse trial (Gems.curse_round) after the persistent skills, until the line has made it whole. It used to come
    before everything: 62 of the first round's 69 s in POE2T39916, then a quarter of that round, 11 s in each of POE2T39924
    to 39926, for nothing. Stopped, it goes on where it was (trials_read); a turn too short for one of its trials comes again
    only with MORE time."""
    gems = search.gems
    if not getattr(gems, "curse_task", False) or getattr(gems, "curses_tried", False):
        return steps

    def trial(until: float) -> bool:
        kept, given = memory(search), until - clock.now()
        if given < MORE * kept.get("curse", 0.0):
            return False
        had = len(trials_read(gems, "curse", search.build.score))
        try:
            return gems.curse_round(until)
        finally:
            kept["curse"] = given if len(trials_read(gems, "curse", search.build.score)) <= had else 0.0

    at = next((i for i, step in enumerate(steps) if step[0] == "persistent"), len(steps) - 1) + 1
    return [*steps[:at], ("curses", trial, (deadline,)), *steps[at:]]


def lap(search: Any, steps: list[tuple], deadline: float) -> bool:
    """Search.blocks' pass over `steps` ((phase, function, arguments), as it built them) with their parts taking turns, one
    turn for each part at most twice over. True when the build got better."""
    from builder.search import stage_log

    build, kept = search.build, memory(search)
    parts: dict[str, list[tuple]] = {}
    for step in with_curse(search, steps, deadline):
        parts.setdefault(part_of(step[0]), []).append(step)
    names = [p for p in ORDER if p in parts]
    improved, served = False, set()
    for _ in range(2 * len(names)):
        left = deadline - clock.now()
        if left <= LEAST:
            break
        kicked = set(search.kicked) - served
        part = choose(kept, names, build.score, kicked, left)
        if part is None:
            break
        awake = sum(1 for p in names if not rests(kept["parts"].get(p), build.score))
        given = length(left, awake)
        entry = kept["parts"].get(part) or {}
        full = bool(entry.get("cut") and entry.get("full")) or entry.get("since", FULL_EVERY) >= FULL_EVERY - 1 or any(
            KICKS.get(k) == part for k in kicked)
        now, before = clock.now(), build.score
        gained, cut = turn(search, part, parts[part], now + given, full)
        took, rose = max(clock.now() - now, 1e-3), build.score - before
        rate = rose / took
        entry = kept["parts"][part]
        entry.update(last=kept["n"], given=given, cut=cut, full=full, turns=entry.get("turns", 0) + 1,
                     rate=rate if entry.get("rate") is None else (entry["rate"] + rate) / 2.0,
                     seconds=round(entry.get("seconds", 0.0) + took, 2), gain=round(entry.get("gain", 0.0) + rose, 4),
                     since=0 if full else entry.get("since", 0) + 1,
                     rest=build.score if full and not gained and not cut else None)
        if not full and not gained and not cut:
            entry["since"] = FULL_EVERY  # (the short list has nothing left: a whole sweep comes next)
        kept["n"] += 1
        served |= {k for k in kicked if KICKS.get(k) == part}
        stage_log.event("turn", part=part, given=round(given, 1), took=round(took, 1), full=full, cut=cut, gain=round(rose, 4))
        improved = gained or improved
    if all(p in kept["parts"] for p in names):  # (coarse_fill's notes: the fine pass reached every pick)
        search.passes_done += 1
    search.current_step = None
    search.kicked -= served
    return improved


# The tree: the quick turn's points looked at again --------------------------------------------------------------------

def regrow(search: Any, until: float) -> bool:
    """The tree that the quick turn filled, grown anew against the build as it is now; the better one stays. Once a line, in
    a turn that is long enough (a tree grown half-way only loses); until then its branches are looked at one by one (prune)."""
    if until - clock.now() < REGROW_LEAST:
        return False
    from builder.search.state import EPSILON

    kept, build, tree = memory(search), search.build, search.tree
    kept["quick"] = {**kept["quick"], "passives": None}
    snap, before = build.snapshot(), build.score
    tree.reset()
    tree.grow(until)
    tree.attributes_round()
    search.resolve()  # (as Search.tree_rebuild: a cleared passive may have been a condition's source)
    if build.score > before + EPSILON:
        return True
    build.restore(snap)
    tree.candidates.clear()
    tree.round += 1
    return False


def prune(search: Any, until: float) -> bool:
    """Tree.swap_round again and again while it gains and the turn has time."""
    improved = False
    while clock.now() < until and search.tree.swap_round(until):
        improved = True
        if callable(getattr(search, "checkpoint", None)):
            search.checkpoint()
    return improved


# What was tried already ----------------------------------------------------------------------------------------------

def _tried(owner: Any) -> dict[str, float]:
    return owner.__dict__.setdefault("tried", {})


def untried(tree: Any, ranked: list[tuple[float, frozenset]], attempts: int) -> list[tuple[float, frozenset]]:
    """The branches Tree.swap_round tries now: the weakest `attempts` that it hasn't tried on this build; of several engines on a
    setup (share_finds) each its own. Off: the weakest."""
    if not on():
        return ranked[:attempts]
    tried, score = _tried(tree), tree.build.score
    left = [(loss, branch) for loss, branch in ranked if abs(score - tried.get(_key(branch), math.inf)) > MOVED]
    skip = (getattr(tree, "apart", None) or (0, 1))[0] * attempts
    return left[skip if skip < len(left) else 0:][:attempts]


def began(tree: Any, branch: frozenset) -> None:
    if on():
        _tried(tree)[_key(branch)] = tree.build.score


def _key(branch: frozenset) -> str:
    return ",".join(str(i) for i in sorted(branch))


def waiting_first(gems: Any, groups: list[tuple[bool, int | None]]) -> list[tuple[bool, int | None]]:
    """The skills in the order in which the supports step works on them: whoever has waited longest first; of several engines on a
    setup (share_finds) each begins with another. Off: as given."""
    if not on():
        return groups
    visits, at = _tried(gems), (getattr(gems, "apart", None) or (0, 1))[0] % max(1, len(groups))
    groups = groups[at:] + groups[:at]
    return sorted(groups, key=lambda g: visits.get(f"{g[0]}:{g[1]}", 0))


def visited(gems: Any, meta: bool, index: int | None) -> None:
    if on():
        visits = _tried(gems)
        visits[f"{meta}:{index}"] = visits["n"] = visits.get("n", 0) + 1


def trials_read(gems: Any, what: str, score: float) -> dict:
    """What a round of trials has read on this build so far: {trial: its score over the build's, and the gems}; anew once the build
    has moved. The seeded curses (Gems.curse_round) began from nothing in every turn: six turns of 0.4 to 7.6 s in POE2T39931,
    39936 and 39939, all cut, and the whole takes about 11 (39920 to 39926). So did the meta gems (Gems.meta_round): 14 to 15 s
    whole on three engines of POE2T39960, nothing found, and 3 to 5 s again in each later turn; and the condition sources
    (sources.Sources): 4 s for the list of what a condition would bring, then the trials. Off: an empty one each time, so
    nothing is kept."""
    if not on():
        return {}
    kept = _tried(gems).get(what)
    if kept is None or abs(score - kept[0]) > MOVED:
        kept = _tried(gems)[what] = (score, {})
    return kept[1]


def forget(gems: Any, what: str) -> None:
    if on():
        _tried(gems).pop(what, None)


def _play(search: Any) -> dict | None:
    """The play choices that the line's turns have made on this build; None outside a turn, so every other round makes them all."""
    if not (on() and getattr(search, "in_turn", False)):
        return None
    kept = memory(search).get("play")
    if kept is None or abs(search.build.score - kept["score"]) > MOVED:
        kept = memory(search)["play"] = {"score": search.build.score, "made": []}
    return kept


def play_made(search: Any, choice: str) -> bool:
    """A turn has made this play choice (Search.choose_play) on the build as it is: the next one goes on after it. The step was cut in
    32 of its 34 logged turns of 0.7 to 5.6 s, and each began again with the distance to the boss; the two whole ones took 9 and
    10 s. So the later choices (curses, Remnants, rolls) had little chance; no log says which were reached (30 Dec 2026)."""
    kept = _play(search)
    return kept is not None and choice in kept["made"]


def play_making(search: Any, choice: str, changed: bool) -> None:
    """Made. Where it changed something the build has moved by it, and a stop in the next choice comes back to it."""
    kept = memory(search).get("play") if on() and getattr(search, "in_turn", False) else None
    if kept is None:
        return
    kept["made"].append(choice)
    kept["score"] = search.build.score
    if changed and callable(getattr(search, "checkpoint", None)):
        search.checkpoint()


def play_through(search: Any) -> None:
    """The step came to its end: the next one makes them all again."""
    if on():
        memory(search).pop("play", None)


def main_rests(gems: Any) -> bool:
    """The main skill's last whole sweep found nothing, and neither its gems nor the build have moved since (as side_idle
    has it for the other skills)."""
    idle = _tried(gems).get("main idle") if on() else None
    return idle is not None and idle[0] == _main_names(gems) and abs(gems.build.score - idle[1]) <= MOVED


def main_idle(gems: Any, score: float) -> None:
    if on():
        _tried(gems)["main idle"] = (_main_names(gems), score)


def _main_names(gems: Any) -> list[str]:
    group = gems.build.main_group()
    return [g["name"] for g in group["gems"]] if group else []


# With the line's state ------------------------------------------------------------------------------------------------

def saved(search: Any) -> dict:
    """{} with the switch off."""
    if not on():
        return {}
    return copy.deepcopy({"turns": memory(search), "tree": _tried(search.tree), "gems": _tried(search.gems)})


def loaded(search: Any, state: dict | None) -> None:
    if not on() or not state:
        return
    state = copy.deepcopy(state)
    search.fine, search.tree.tried, search.gems.tried = state["turns"], state["tree"], state["gems"]
