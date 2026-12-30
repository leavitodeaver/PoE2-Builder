"""(U330, proposal I) The quick turns in waves, so that the choice falls between more builds (POE2_SEARCH_QUICK_WAVES=1, OFF).

As it was with the quick turn on, as many setups as there are engines got one long quick turn each, 150 to 190 s of a search of
10 minutes: five of 788 to 1,027, and one of them went on. Where setups differed clearly, their order was the final one after 40 to
60 s, once the ascendancy had had its step (16 logged runs and two pairs, 30 Dec 2026).

Here the same time holds as many waves as fit at NEED seconds each, and no setup is probed first:

- **The first wave** goes across the skills as they come: those that the request names, then the best screened.
- **Each later wave** learns from the ones before: OWN of its places go to neighbours of the best build so far (the same skill
  with another ascendancy or other weapons, one thing changed at a time), of the skill that the request names where it names one;
  the others to skills not tried yet, then to neighbours of the next best. No setup comes twice.
- **Into the improving rounds** goes the best build, and a second one where it is NEAR; after the first of those rounds the best
  alone. A named skill's own best build goes on beside it (Run.with_required). What a short turn left open on them is filled
  first there (REST).

The setups come in the order they are given (fit_order puts those that suit the skill first). LOW, search-effort settings: OWN,
NEAR, REST.
"""

from __future__ import annotations

import math
import os
from typing import Any

SWITCH = "POE2_SEARCH_QUICK_WAVES"
OWN = 0.6  # of a later wave's places, for the best build's neighbours
NEAR = math.log(2.0)  # how far behind the best (ln, half its damage) a second build may be and still go on
REST = 0.3  # of the first improving round, at most, for what the short turn left open
REST_MOST = 30.0  # seconds


def on() -> bool:
    from builder.search import quick_turn

    return quick_turn.on() and os.environ.get(SWITCH, "0") == "1"


def count(whole: float, setups: int, places: int, workers: int) -> int:
    """How many waves of `places` setups `whole` seconds hold."""
    from builder.search import turn_plan

    need = turn_plan.QUICK_NEED * math.ceil(places / max(1, workers))
    return max(1, min(math.floor(whole / need), math.ceil(setups / max(1, places))))


def first(setups: list, places: int) -> list:
    """The first wave: a setup of each skill in turn."""
    from builder.search.run import spread_by_skill

    return spread_by_skill(setups)[:places]


def _weapons(setup: Any) -> tuple:
    return (setup.weapon, setup.weapon_sub, setup.offhand)


def neighbours(left: list, best: Any) -> list:
    """The setups of `best`'s skill: another ascendancy with its weapons and other weapons with its ascendancy in turns, then the
    rest, each in the order given."""
    mine = [s for s in left if s.main_skill == best.main_skill]
    others = [s for s in mine if _weapons(s) == _weapons(best)]
    weapons = [s for s in mine if s.ascendancy == best.ascendancy and _weapons(s) != _weapons(best)]
    near = []
    for i in range(max(len(others), len(weapons))):
        near += others[i:i + 1] + weapons[i:i + 1]
    held = {s.label for s in near}
    return near + [s for s in mine if s.label not in held]


def following(setups: list, tried: list, places: int, named: set[str] = frozenset()) -> list:
    """The next wave, `tried` being the setups that had their turn, best first; `named`: the skills that the request names, in
    lower case."""
    had = {s.label for s in tried}
    left = [s for s in setups if s.label not in had]
    if not tried:
        return left[:places]
    lead = next((s for s in tried if s.main_skill.lower() in named), tried[0])
    picked = neighbours(left, lead)[:math.ceil(OWN * places)]
    known = list(dict.fromkeys([lead.main_skill, *(s.main_skill for s in tried)]))
    # (a skill that had no turn yet, then the next best ones' neighbours, one each in turns)
    rows = [[s for s in left if s.main_skill == name] for name in dict.fromkeys(s.main_skill for s in left) if name not in known]
    for name in known[1:]:
        rows.append(neighbours(left, next(s for s in tried if s.main_skill == name)))
    turns = [s for i in range(max(map(len, rows), default=0)) for row in rows for s in row[i:i + 1]]
    for setup in [*turns, *neighbours(left, lead), *left]:
        if len(picked) >= places:
            break
        if setup.label not in {s.label for s in picked}:
            picked.append(setup)
    return picked


def behind(result: dict, best: dict) -> bool:
    """Whether a build is too far behind the best one to go on beside it, or short of a requirement which that one meets."""
    from builder.search.trial_pick import trial_key

    return trial_key(result)[:2] > trial_key(best)[:2] or result["score"] < best["score"] - NEAR


def chosen(run: Any, ranked: list) -> list:
    """The builds that go on into the improving rounds: the best, and others NEAR it while each gets two engines at least."""
    most = max(1, run.workers // 2 if run.workers < 6 else run.workers // 3)
    kept = [ranked[0], *(r for r in ranked[1:] if not behind(r, ranked[0]))][:most]
    return run.with_required(kept, ranked)


def turn(run: Any, pool: Any, setups: list, states: dict, by_line: dict, finalize: float) -> list | None:
    """Run.execute's quick turns, in waves: the setups that go on, best first; None: none came back, all is as before."""
    from builder.search import quick_turn, trial_pick, unfinished
    from builder.search.skeletons import Skeleton

    if not setups or run.should_cancel():
        return None
    run.more_engines(pool)
    setups, results = list(setups), []
    places = quick_turn.lines(run.workers)
    whole = quick_turn.seconds(run, finalize, 1, fresh=not states)
    waves, end, named = count(whole, len(setups), places, run.workers), run.elapsed() + whole, run.named_centres()
    batch, tried, ranked = first(setups, places), [], []
    for wave in range(waves):
        left = (end - run.elapsed()) / (waves - wave)
        if not batch or run.should_cancel() or (wave and end - run.elapsed() < 0.5 * whole / waves):
            break
        results += quick_turn.batch(run, pool, batch, states, by_line, left / math.ceil(len(batch) / max(1, run.workers)),
                                    101 * wave, f" (wave {wave + 1} of {waves})" if waves > 1 else "")
        tried += batch
        ranked = sorted(results, key=trial_pick.trial_key)
        if wave + 1 < waves:
            best = [Skeleton(**r["skeleton"]) for r in ranked]
            if not wave and best:
                setups += run.lazy_twins(best[:1], setups, 0)
            held = {s.label for s in best}
            batch = following(setups, [*best, *(s for s in tried if s.label not in held)], places, named)
    if not ranked:
        return None
    if len(tried) < len(setups):
        run.notes.append(f"The search had time for a quick turn on {len(tried)} of {len(setups)} setups (skill, ascendancy and weapons); "
                         "a longer search time or more workers tries more of them.")
        unfinished.note(run, "probes", "skeleton choice", len(tried), len(setups), "skeletons probed",
                        "the build was chosen among the setups that had a quick turn in time")
    kept = chosen(run, ranked)
    run.rest_open = {r["label"] for r in kept if (r.get("coarse") or {}).get("cut")}
    return [Skeleton(**r["skeleton"]) for r in kept]


def rest(run: Any, tasks: list, seconds: float) -> None:
    """The first improving round's tasks fill first what a short quick turn left open on their build."""
    from builder.search.skeletons import Skeleton

    left = getattr(run, "rest_open", None) if on() else None
    for _, args in tasks if left else []:
        if Skeleton(**args["skeleton"]).label in left:
            args["rest"] = min(REST_MOST, REST * seconds)


def narrowed(run: Any, alive: list, results: list) -> list:
    """After the first improving round: the best build alone, and a named skill's own. Off, or with nothing read: `alive`."""
    from builder.search import trial_pick
    from builder.search.skeletons import Skeleton

    if not on() or len(alive) < 2 or not results:
        return alive
    ranked = sorted(results, key=trial_pick.trial_key)
    kept = run.with_required(ranked[:1], ranked)
    if len({r["label"] for r in kept}) == len(alive):
        return alive
    run.emit("status", message=f"Going on with {', '.join(r['label'] for r in kept)} after the first improving round")
    return [Skeleton(**r["skeleton"]) for r in kept]
