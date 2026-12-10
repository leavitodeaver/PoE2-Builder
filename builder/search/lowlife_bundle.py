"""LOWLIFE1 (10 Dec 2026): the search PURSUES "always on Low Life" on purpose (POE2_SEARCH_LOWLIFE_BUNDLE=1; OFF by
default until the gate pair says otherwise).

THE USER (10 Dec): builds "rely on reserving a bunch of your health or increasing the 'low life' floor so the game always
counts you as low life, therefore increasing your damage/regen/whatever". CLAUDE.md's play-strategy rule: a player who
takes the mechanic plays to feed it, so the search may pick the source on purpose.

Why a round of its own: a Low Life payoff (a notable, a support, an affix) is worth 0 while the build isn't on Low
Life, and a source (Life reserved, a count-as line) only costs Life while nothing pays: every other round scores one
move at a time, so it takes neither. Sources.round (the condition sources) can't either: Low Life isn't a resolver
condition (PoB sets it from the reserved pool; lowlife.py's flag for the rest), and its sources are reservations.

The round (sweep passes only, as the condition sources):
1. Skip a build already on Low Life all fight (lowlife.all_fight) or with no source within reach (below).
2. Put the build "as if on Low Life" (lowlife.trial_mods, installed through Assumptions.wanted; LOWLIFE2, the manager's
   10 Dec 02:05 ruling on A67-75: NEVER PoB's conditionLowLife box, which caps the hit pool at the threshold even where
   Life isn't low and which POBA4's resolver writes on every settle): Condition:LowLife, plus Life reserved down to the
   build's threshold when every source in reach reserves Life (PoB's own reserved-pool rule: the hit pool is
   LifeUnreserved, the cost those sources really carry); a count-as source in reach (1.0 Coward's Legacy): the flag
   alone. Then let the tree grow and the supports be swept in that state, within PAYOFF_SHARE of the round's time: the
   payoffs come in where they pay. No gain of MIN_GAIN even then: nothing to pursue, the build goes back.
3. For each real source: the trial removed, install it, resolve (lowlife's flag / PoB's own reserved rule switch Low
   Life on for real), score. Kept: the best trial that holds Low Life all fight and beats BOTH the build before the round
   and the same picks without a source (so a gain from the rounds alone is never credited to Low Life). Else all goes
   back.

Sources tried (checked: lowlife.py's module note, the sources searched by meaning):
- the ascendancy round (tree.ascendancy_round, every full allocation scored) for an ascendancy holding the Beidat
  notables (Infernalist: two reserve 66% at 1.0, engine/bridge.lua's node patch; three 75% at 0.5);
- Coward's Legacy in the Belt slot: at 1.0 a NEW copy reads "You count as on Low Life" (1.0.0 line 396, with "5%
  increased Movement Speed" and "You are Cursed with Despair", the rest kept: best judgment, RE-CHECK at 1.0, the item
  data is MECHC2's row); under 0.5 the 75% 'instead' line, which needs Life reserved to 75%: tried with the ascendancy
  round as a pair.
NOT tried (named): Atziri's Communion (a Lineage support on a Persistent skill: 66% of its base Spirit as % of Life,
so only a skill of ~99+ base Spirit reaches 65% alone); "Socketed Gems ... Reserve Life" uniques; Low Mana (the
symmetric round is not built: its sources are spending, POBA4's).
"""

from __future__ import annotations

import dataclasses
import os

from builder import clock, rules10
from builder.search import lowlife
from builder.search.state import EPSILON

BUNDLE = os.environ.get("POE2_SEARCH_LOWLIFE_BUNDLE", "0") == "1"
MIN_GAIN = 0.01  # score (ln) gain with Low Life free that makes it worth pursuing (Sources.MIN_GAIN's ~1%)
ROUND_SECONDS = 90.0  # the most one round takes
PAYOFF_SHARE = 0.4  # of the round's time, the payoffs picked in the ticked state
COWARD = "Coward's Legacy"
COWARD_05_LINE = "You are considered on Low Life while at 75% of maximum Life or below instead"
COWARD_10_LINES = ("5% increased Movement Speed", "You are Cursed with Despair", "You count as on Low Life")
BELT = "Belt"


def coward_raw(raw: str) -> str:
    """Coward's Legacy's text under the rules in force: 1.0's new copy (1.0.0 line 396) replaces the 75% line."""
    if not rules10.on() or COWARD_05_LINE not in raw:
        return raw
    return raw.replace(COWARD_05_LINE, "\n".join(COWARD_10_LINES))


def held(build) -> bool:
    """On Low Life all fight now (lowlife.all_fight on PoB's numbers and the build's lines)."""
    lines = [e.get("text") or "" for e in build.call("sourceLines")["lines"]]
    return lowlife.all_fight(lines, build.call("stats", fields=list(lowlife.FIELDS)))["Life"][0]


def has_beidat(search) -> bool:
    """The build's ascendancy holds a Beidat notable."""
    try:
        start, adjacency = search.ctx.ascendancy_graph(search.build.call("facts", fields=[])["ascendClassName"])
    except Exception:  # noqa: BLE001 (no ascendancy)
        return False
    return start is not None and any((search.ctx.nodes.get(i) or {}).get("name") in lowlife.BEIDAT_NODES
                                     for i in adjacency)


def coward_option(search):
    """Coward's Legacy as an option for the Belt (priced within the budget), its text under the rules in force; None
    when the slot is locked or the item isn't offered."""
    ctx = search.ctx
    if BELT in getattr(search.build, "locked_slots", ()) or ctx.unique_price(COWARD) is None:
        return None
    option = ctx.unique_option(COWARD)
    return dataclasses.replace(option, raw=coward_raw(option.raw)) if option is not None else None


def sources(search, deadline: float) -> list[tuple[str, object, bool]]:
    """(label, apply, count_as) for each source within reach (module note); count_as: it holds Low Life by a line with
    Life full (1.0 Coward's Legacy), not by reserving Life."""
    found = []
    beidat = has_beidat(search)
    if beidat:
        found.append(("the ascendancy (Beidat's notables reserve Life)", lambda: search.tree.ascendancy_round(deadline),
                      False))
    belt = coward_option(search)
    if belt is not None:
        found.append((f"{COWARD} in the Belt", lambda: search.gear.put(BELT, belt), rules10.on()))
        if beidat and not rules10.on():  # (0.5: the 75% line needs Life reserved to 75%)
            found.append((f"{COWARD} + the ascendancy",
                          lambda: (search.gear.put(BELT, belt), search.tree.ascendancy_round(deadline)), False))
    return found


def trial(build, found) -> dict:
    """The "as if on Low Life" state (lowlife.trial_mods' note, LOWLIFE2 / A67-75): the Condition flag, and Life reserved
    down to the build's threshold unless a count-as source is in reach (then Life stays full: no defence cost)."""
    count_as = any(len(f) > 2 and f[2] for f in found)
    pct = 0.0 if count_as else lowlife.trial_reserve_pct(build.call("stats", fields=list(lowlife.TRIAL_FIELDS)))
    return {"reserve_pct": pct}


def _set_trial(build, value) -> None:
    if value is None:
        vars(build).pop(lowlife.TRIAL_ATTR, None)
    else:
        setattr(build, lowlife.TRIAL_ATTR, value)


def bundle_round(search, deadline: float) -> bool:
    """One bundle round (module note). True if a kept bundle raised the score."""
    if not BUNDLE:
        return False
    build = search.build
    if held(build):
        return False
    found = sources(search, deadline)
    if not found:
        return False
    end = min(deadline, clock.now() + ROUND_SECONDS)
    before, start = build.score, build.snapshot()
    try:
        _set_trial(build, trial(build, found))
        search.resolve()
        pay_until = clock.now() + PAYOFF_SHARE * max(0.0, end - clock.now())
        search.tree.grow(pay_until)
        if clock.now() < pay_until:
            search.gems.optimize_supports(pay_until, 12, False)
        search.resolve()  # (the picks settled before their score is read)
        gained = build.score >= before + MIN_GAIN
    finally:
        _set_trial(build, None)  # (never left on: every path below scores the build for real)
    if not gained:
        build.restore(start)
        search.tree.round += 1
        return False
    search.resolve()  # (the trial's mods out: Assumptions.wanted no longer holds them)
    plain, picks = build.score, build.snapshot()  # (the same picks, no source)
    best = None
    for label, apply, *_ in found:
        if clock.now() > end:
            break
        build.restore(picks)
        apply()
        search.resolve()
        if held(build) and build.score > max(before, plain) + EPSILON and (best is None or build.score > best[0]):
            best = (build.score, build.snapshot(), label)
    build.restore(start if best is None else best[1])
    search.tree.round += 1
    if best is None:
        return False
    search.resolve()
    kept = getattr(getattr(search, "sources", None), "kept", None)
    if kept is not None:
        kept.append(f"Low Life all fight (LOWLIFE1 bundle): {best[2]}")
    return build.score > before + EPSILON
