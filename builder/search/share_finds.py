"""(U330, part G) The engines that improve one setup share the work and what they find (POE2_SEARCH_SHARE_FINDS=1, OFF).

As it was, every engine of a setup went through the same parts in the same order, from the same build, and only the best
one's build counted at the end: what the others had found was thrown away. Ice Shot, 10 minutes, 5 engines (30 Dec 2026):
after the quick turn all five improved ONE setup; two of them found the same ascendancy (+0.116) and the same way to play
(+0.034), each in its own time, and each one's gear turn went through the slots from the first on and was cut on the way.

- **Apart:** in a round's first turns each engine begins somewhere else: the gear at another slot, the supports at another
  skill, the tree's branches at others of the weak ones, and the parts that can't be split (ascendancy, jewels, play, other
  skills) in another order. Engines that do different things needn't be kicked apart first (Run.diverge).
- **Exchange:** each round begins with the others' finds: their items slot by slot, their ascendancy, the passives they
  changed, their supports skill by skill. An offer is read as a what-if, then put in for real, and stays where the build is
  better with it; nothing is taken on trust. With engines to share there are ROUNDS rounds instead of two.
- **The last exchange:** after the last round every engine takes from the others once more, so that the finish begins with
  what all of them found, not with one engine's part of it.

Not passed on: jewels, and skills that another engine added (an aura, a curse, a meta gem); each engine looks for these
itself, as before. An engine of its own (one a setup) works as before. LOW, search-effort settings: ROUNDS, LONG, SHARE, MOST, LAST.
"""

from __future__ import annotations

import os
from collections import deque
from typing import Any

from builder import clock

SWITCH = "POE2_SEARCH_SHARE_FINDS"
ROUNDS = 3  # improving rounds where a setup has several engines (run.FOCUS_ROUNDS otherwise)
LONG = 120.0  # seconds that all of them must have together for the third (a round ends when its slowest engine does)
SHARE = 0.12  # of a round, for taking what the others found
MOST = 15.0  # seconds
LAST = 0.06  # of all rounds together, for the exchange after the last one
LAST_LEAST = 5.0  # seconds under which there is none
STEP = "others' finds"


def on() -> bool:
    return os.environ.get(SWITCH, "0") == "1"


# The run: who gets what ------------------------------------------------------------------------------------------------

def rounds(usual: int, seconds: float, replicas: int) -> int:
    """How many improving rounds share `seconds`."""
    return max(usual, ROUNDS) if on() and replicas > 1 and seconds >= LONG else usual


def last_seconds(seconds: float, replicas: int) -> float:
    """What the exchange after the last round gets of the rounds' `seconds`; 0: there is none."""
    given = min(MOST, LAST * seconds)
    return given if on() and replicas > 1 and given >= LAST_LEAST else 0.0


def restarted(top: dict, own: dict | None) -> dict:
    """(Run.restart_behind) Where an engine far behind the best of its setup goes on: from the best one's build, kicked first. Shared:
    without the kick, and what it had found itself is offered to it and to the others."""
    if on() and own and own.get("finds"):
        return {**top, "finds": own["finds"], "behind": True}
    return {**top, "restarted": True}


def _setup(args: dict) -> str:
    from builder.search.skeletons import Skeleton

    return Skeleton(**args["skeleton"]).label


def give(tasks: list[tuple[str, dict]]) -> int:
    """Each task gets its place among its setup's engines ("apart": which, of how many) and what the others of them held at the end of
    the last round ("offers", the best first). Returns how many offers were given."""
    if not on():
        return 0
    setups: dict[str, list[dict]] = {}
    for _, args in tasks:
        setups.setdefault(_setup(args), []).append(args)
    given = 0
    for engines in setups.values():
        if len(engines) < 2:
            continue
        found = [(args.get("state") or {}).get("finds") for args in engines]
        for i, args in enumerate(engines):
            args["apart"] = [i, len(engines)]
            behind = (args.get("state") or {}).get("behind")
            if (args.get("state") or {}).get("restarted"):  # (kicked on purpose: nothing that takes the kick back)
                continue
            others = [f for j, f in enumerate(found) if f and (behind or j != i and f != found[i])]
            distinct = [f for j, f in enumerate(others) if f not in others[:j]]
            args["offers"] = sorted(distinct, key=lambda f: -f["score"])
            given += len(args["offers"])
    return given


def exchange(run: Any, pool: Any, tasks: list[tuple[str, dict]], lines: dict, states: dict, seconds: float) -> bool:
    """After the last round: the same engines take from each other once more, `seconds` long, and do nothing else."""
    if seconds <= 0 or not tasks or run.should_cancel():
        return False
    from builder.search.skeletons import Skeleton

    again, count = [], {}
    for name, args in tasks:
        label = Skeleton(**args["skeleton"]).label
        replica = count[label] = count.get(label, -1) + 1
        state = run.line_state(lines, states, label, replica, args.get("goal"))
        kept = {k: v for k, v in args.items() if k in ("payload", "skeleton", "seed", "goal", "full", "half")}
        again.append((name, {**kept, "seconds": seconds, "state": state, "exchange": True}))
    if not give(again):
        return False
    run.emit("status", message=f"Each search takes what the others found ({seconds:.0f}s)")
    raw = run._tasks(pool, again)
    run.keep_lines(lines, again, raw)
    run.keep_states(states, run._record(raw))
    return True


# An engine: what it holds, and what it takes ----------------------------------------------------------------------------

def _skill(group: dict) -> tuple:
    return (str(group.get("label") or ""), *(g["name"] for g in group["gems"] if not g["support"]))


def _skills(build: Any) -> dict[tuple, dict]:
    """The build's own skill groups by what they hold; the second of two alike has a 1 at its end."""
    found: dict[tuple, dict] = {}
    for group in build.groups():
        if group["enabled"] and group["gems"] and not group["gems"][0]["support"]:
            key = _skill(group)
            found[(*key, sum(1 for k in found if k[:-1] == key))] = group
    return found


def _supports(group: dict) -> list[str]:
    return [g["name"] for g in group["gems"] if g["support"]]


def _ascendancy(search: Any) -> list[int]:
    from builder.search.state import ascendancy_passive_ids

    return sorted(ascendancy_passive_ids(search.build))


def begin(search: Any, apart: list) -> None:
    """A task's start: where this engine begins (fine_turns reads it, the gear goes on from its slot), and the passives it has."""
    search.passives_were = set(search.tree.allocated())
    from builder.search import fine_turns

    at, engines = search.gems.apart = search.tree.apart = apart
    kept = fine_turns.memory(search)
    fresh = not kept.get("apart")  # (later rounds go on where the gear was cut)
    kept["apart"] = [at, engines]
    if fresh and at and search.gear.resume is None:
        slots = list(search.gear.slots)
        search.gear.resume = slots[at * len(slots) // engines] if slots else None


def finds(search: Any) -> dict:
    """What this engine's build holds at its task's end, for the others."""
    build, held = search.build, set(search.tree.allocated())
    were = getattr(search, "passives_were", held)
    return {"score": build.score, "gear": {slot: option for slot, option in build.equipped.items() if slot in search.gear.slots},
            "supports": [[list(key), _supports(group)] for key, group in _skills(build).items()],
            "ascendancy": _ascendancy(search), "added": sorted(held - were), "removed": sorted(were - held)}


def window(seconds: float) -> float:
    return min(MOST, SHARE * seconds)


def take(search: Any, offers: list[dict], end: float) -> bool:
    """The others' finds tried on this engine's build until `end`, by the clock; what makes it better stays. True where some did."""
    from builder.search import fine_turns, inner

    build = search.build
    begin_, before = build.snapshot(), build.score
    until = clock.now() + fine_turns.WORK * max(0.0, end - clock.now())  # (the rest is for ending the trial it is in)
    halves = getattr(search, "halves", None)
    if halves is not None:
        halves.start()
    search.in_turn = True  # (cut with nothing found: nothing to settle)
    try:
        inner.kept_stop(search, end, STEP, _take, search, offers, until)
    finally:
        search.in_turn = False
    if build.score > before + inner.EPSILON:
        fine_turns.weighed(search, begin_)
    return build.score > before + inner.EPSILON


def _take(search: Any, offers: list[dict], until: float) -> None:
    for part in (_take_ascendancy, _take_passives, _take_gear, _take_supports):
        if clock.now() >= until:
            return
        part(search, offers, until)


def _kept(search: Any, before: tuple[float, float], snap: dict) -> bool:
    """Whether the build is better than before the trial and lacks no more of what it must have; its start comes back where it isn't."""
    from builder.search.state import EPSILON

    score, short = _reading(search)
    if score > before[0] + EPSILON and short <= before[1] + 1e-9:
        if callable(getattr(search, "checkpoint", None)):
            search.checkpoint()
        return True
    search.build.restore(snap)
    return False


def _reading(search: Any) -> tuple[float, float]:
    from builder.search.gear import shortfall_of

    return search.build.score, shortfall_of(search.build)


def _promising(search: Any, cases: list[dict]) -> list[int]:
    """Which of the passives' what-ifs read better than the build, the best first."""
    from builder.search.state import EPSILON

    scored = search.build.node_deltas(cases) if cases else []
    return sorted((i for i, (score, _) in enumerate(scored) if score > search.build.score + EPSILON), key=lambda i: -scored[i][0])


def _take_ascendancy(search: Any, offers: list[dict], until: float) -> None:
    """Another's ascendancy whole: its points are chosen together (Tree.ascendancy_round)."""
    from builder.search.tree import relinked_10

    build, tree = search.build, search.tree
    facts = build.call("facts", fields=[])
    start, adjacency = search.ctx.ascendancy_graph(facts["ascendClassName"])
    if start is None:
        return
    adjacency = relinked_10(adjacency, search.ctx.nodes)
    current = [i for i in _ascendancy(search) if i in adjacency and i != start]
    others: list[list[int]] = []
    for offer in offers:
        ids = [i for i in offer["ascendancy"] if i in adjacency and i != start]
        if ids and ids != current and ids not in others:
            others.append(ids)
    if not others:
        return
    tree.anchored = tree.path_anchored(facts, adjacency)
    cases = [{"add": ids, "remove": tree.removal(current, ids)} for ids in others]
    for i in _promising(search, cases):
        if clock.now() >= until:
            return
        snap, before = build.snapshot(), _reading(search)
        tree.swap(current, tree.bfs_order(start, set(others[i]) | {start}, adjacency))
        if tree.enforce is not None:
            tree.enforce()
        tree.trim_to_budget()  # (the old one may have granted a passive point)
        search.resolve()
        tree.round += 1
        if _kept(search, before, snap):
            return


def _in_order(nodes: dict, held: set[int], add: set[int]) -> list[int]:
    """`add` so that each passive follows one that is held or came before it; those with no such way are left out."""
    order, seen, queue = [], set(held), deque(sorted(held))
    while queue:
        for other in (nodes.get(queue.popleft()) or {}).get("linked") or ():
            if other in add and other not in seen:
                seen.add(other)
                order.append(other)
                queue.append(other)
    return order


def _take_passives(search: Any, offers: list[dict], until: float) -> None:
    """What another changed in the tree in its last task, as one change: each engine tries other branches, so their changes add up.
    Not where a passive that must stay or a filled jewel socket would go, nor where the points don't cover it."""
    build, tree = search.build, search.tree
    held = set(tree.allocated())
    stay = set(tree.protected()) | {int(s[6:]) for s in build.equipped if s.startswith("Jewel ") and s[6:].isdigit()}
    left = None
    trials: list[tuple[list[int], list[int]]] = []
    for offer in offers:
        remove = set(offer["removed"]) & held - stay
        if set(offer["removed"]) & held & stay:
            continue
        add = _in_order(tree.ctx.nodes, held - remove, set(offer["added"]) - held)
        if not add or len(add) < len(set(offer["added"]) - held):
            continue
        left = tree.points_left() if left is None else left
        if len(add) <= len(remove) + left and (add, sorted(remove)) not in trials:
            trials.append((add, sorted(remove)))
    for i in _promising(search, [{"add": add, "remove": remove} for add, remove in trials]):
        if clock.now() >= until:
            return
        add, remove = trials[i]
        now = set(tree.allocated())
        if not set(remove) <= now or set(add) & now:
            continue  # (an earlier one of them changed the same passives)
        snap, before = build.snapshot(), _reading(search)
        if remove:
            build.allocate(remove=remove)
        kept = now - set(remove)  # (what hung on the removed ones comes back where the new ones reach it)
        left_of = set(tree.allocated())
        build.allocate(add=_in_order(tree.ctx.nodes, left_of, (kept | set(add)) - left_of), attribute=tree.attribute)
        tree.trim_to_budget()
        tree.attributes_round()
        search.resolve()
        tree.round += 1
        tree.candidates.clear()
        _kept(search, before, snap)


def _fits(gear: Any, slot: str, option: Any) -> bool:
    """Whether the gear step itself could put this item there now (Gear.candidates and gear_round's checks), and the build's runes
    leave room for its own."""
    from builder.search import wildwood10
    from builder.search.gear import CHARM_SLOTS

    build = gear.build
    if slot not in gear.slots or slot in build.locked_slots or slot in gear.pick_groups or gear.held_row(slot) is not None:
        return False
    if slot in CHARM_SLOTS and CHARM_SLOTS.index(slot) >= wildwood10.charm_slots(build, gear.charges.charm_limit):
        return False
    if (option.price or 0.0) > gear.left_for(slot) + 1e-9 or not gear.allowed(slot, option):
        return False
    if option.unique and any(o is not None and o.unique and o.name == option.name for s, o in build.equipped.items() if s != slot):
        return False
    used = gear.runes_used(slot)
    for name in option.runes:
        if limit := gear.runes.limit(name):
            used[limit[0]] = used.get(limit[0], 0) + 1
            if used[limit[0]] > limit[1]:
                return False
    return True


def _take_gear(search: Any, offers: list[dict], until: float) -> None:
    from builder.search.state import EPSILON

    build, gear = search.build, search.gear
    slots: dict[str, list] = {}
    for offer in offers:
        for slot, option in offer["gear"].items():
            mine = build.equipped.get(slot)
            if option is None or (mine is not None and mine.raw == option.raw) or any(o.raw == option.raw for o in slots.get(slot, ())):
                continue
            if _fits(gear, slot, option):
                slots.setdefault(slot, []).append(option)
    better = []
    for slot, options in slots.items():
        if clock.now() >= until:
            break
        now = gear.adjusted(build.score, build.equipped.get(slot))
        scored = gear.deltas(slot, [o.raw for o in options])
        better += [(gear.adjusted(score, option) - now, slot, option) for (score, _), option in zip(scored, options)]
    done: set[str] = set()
    for gain, slot, option in sorted(better, key=lambda b: -b[0]):
        if gain <= EPSILON or clock.now() >= until:
            return
        if slot in done or not _fits(gear, slot, option):  # (what went in before it may have taken the money or the rune)
            continue
        snap, before = build.snapshot(), _reading(search)
        gear.put(slot, option)
        gear.settle()
        if _kept(search, before, snap):
            done.add(slot)


def _take_supports(search: Any, offers: list[dict], until: float) -> None:
    """Another's supports for a skill that this build has too, the main skill first; one that another of this build's skills holds
    already, as often as the game allows, stays out of the trial (Gems.candidates)."""
    from builder.search.gems import is_kalguuran, kalguuran_limit

    build, gems = search.build, search.gems
    mine = _skills(build)
    offered: dict[tuple, list[list[str]]] = {}
    for offer in offers:
        for key, names in offer["supports"]:
            key = tuple(key)
            if key in mine and names and set(names) != set(_supports(mine[key])) and names not in offered.get(key, []):
                offered.setdefault(key, []).append(names)
    for key in sorted(offered, key=lambda k: not mine[k].get("main")):
        for names in offered[key]:
            if clock.now() >= until:
                return
            groups = build.groups()
            group = _skills(build).get(key)
            if group is None or not gems.settable_group(group):
                break
            held = _supports(group)
            legal = set(held) | set(gems.candidates(group["index"], groups))
            put = [n for n in names if n in legal]
            others = sum(is_kalguuran(n) for g in groups if g["index"] != group["index"] for n in _supports(g))
            if not put or set(put) == set(held) or others + sum(map(is_kalguuran, put)) > kalguuran_limit(gems.ctx.level):
                continue
            cost = sum(gems.gem_cost(n) for n in put if n not in held) - sum(gems.gem_cost(n) for n in held if n not in put)
            if cost > gems.budget_left() + 1e-9:
                continue
            snap, before = build.snapshot(), _reading(search)
            gems.commit(group["index"], [g["name"] for g in group["gems"] if not g["support"]] + put, group)
            _kept(search, before, snap)
