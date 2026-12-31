"""(FIX3; MISSING_LIST U286 with U264, the manager's ruling of 31 Dec 2026) Your Mana over the fight, one curve for two readings.

Before, two rules read the same Mana and could contradict each other. Assumptions.mana_cap took what the boss's hits take from Mana
(Mind over Matter) off the income and let the build pay for, say, 22 % of its casts, while poba4.pool_low_share compared the casts
with the whole income and said "never on Low Mana". So a build whose Mana was empty all fight counted as not on Low Mana (17 to 31 %
too low on nine changes of a Spark build), and a little Mana recoup took a build off Low Mana.

THE CURVE. The fight starts on a full pool (THE USER's 27 Nov rule). While there is Mana you cast at your full pace, and the level
falls by what the casts, the boss's hits and the damage over time take, less what comes back (regeneration, Leech, on hit, flasks,
recoup: mana_cap's own income). At the bottom you cast what the income pays. Of that one curve
- the share of the fight at or under the line (35 %, or your own threshold line) is the state's share (low_share), and
- the casts that can't be paid at the bottom are missing from the use rate (cast_start hands mana_cap's cost_pace the Mana that the
  casts get out of the full pool, so its pace is this curve's).
A named boss's phases (models.phase_pace) are walked one after the other, the pool refilling between them as there.

THE STATE FEEDS ITSELF. "25% increased Mana Cost Efficiency while on Low Mana", "16% increased Mana Regeneration Rate while not on Low
Mana" and "25% of Damage is taken from Mana before Life while not on Low Mana" change the curve on either side of the line. Both sides
are read (bridge.regenFlips: PoB's own formulas with the condition the other way round, no recalculation), whichever PoB holds now.
Where Mana falls above the line and rises below it, it stays around the line: the settled middle, the share at which both sides
cancel, off / (off - on); every cast is paid there, and the note says so.

Not counted (the lower reading for the state): several hits landing close together on a build whose Mana refills in time; attack or
cast speed lines of the state (they change the pace of the spending: "15% increased Attack Speed while not on Low Mana"). MEDIUM.
POE2_MANA_CURVE=0: both readings as before.
"""

from __future__ import annotations

import math
import os

ON = os.environ.get("POE2_MANA_CURVE", "1") != "0"
KEY = "_mana_curve"  # (in poba4.POOLS_KEY's dict; on the build: build.mana_curve, carried with the snapshot)


def time_to(level: float, x: float, line: float, off: float, on: float) -> float:
    """Seconds until a pool at `level` has fallen to `x`: by `off` a second above the `line`, by `on` below it; inf: never."""
    if level <= x:
        return 0.0
    seconds = 0.0
    if level > line:
        if off <= 0:
            return math.inf
        seconds = (level - max(x, line)) / off
    if x >= line:
        return seconds
    return seconds + (min(level, line) - x) / on if on > 0 else math.inf


def level_after(level: float, seconds: float, top: float, line: float, off: float, on: float) -> float:
    """The level `seconds` later (between empty and `top`)."""
    if level > line:
        if off <= 0:
            return min(top, level - off * seconds)
        down = (level - line) / off
        if seconds <= down:
            return level - off * seconds
        level, seconds = line, seconds - down
    if on <= 0:  # (it climbs back to the line, and stays there while it falls above it)
        reach = level - on * seconds
        return reach if reach < line else line if off > 0 else min(top, reach)
    return max(0.0, level - on * seconds)


def cast_start(flow: dict) -> float:
    """The Mana of the full pool that the casts get, as models.cost_pace takes it: (their spend - their income) x the seconds until
    the pool is empty; the whole pool where it never runs dry."""
    seconds = time_to(flow["free"], 0.0, flow["low"] * flow["top"], flow["off"], flow["on"])
    short = flow["spend"] - flow["income"]
    return short * seconds if short > 0 and math.isfinite(seconds) else flow["free"]


def dips(flow: dict, x: float) -> float:
    """The share of the time a pool that refills in time is at or under `x`: each cast's and each of the boss's hits' own dip."""
    gap, share = flow["free"] - x, 0.0
    for size, rate, refill in ((flow["cost"], flow["uses"], flow["cost"] * flow["uses"] - flow["off"]),
                               (flow["hit_size"], flow["hits"], flow["hit_size"] * flow["hits"] - flow["off"])):
        if size > gap and rate > 0 and refill > 0:
            share += min(1.0, (size - gap) / refill * rate)
    return min(1.0, share)


def walk(flow: dict, at: float) -> dict:
    """The fight on the curve: {seconds, low (seconds at or under `at` of the maximum), casts, low_casts (in seconds of the full
    pace), kind}. `flow`: Assumptions.mana_flow's."""
    from builder.search.models import cost_pace, fight_speed

    top, free, line, x = flow["top"], flow["free"], flow["low"] * flow["top"], at * flow["top"]
    off, on = flow["off"], flow["on"]
    spend, income, own = flow["spend"], flow["pace_income"], flow["pace_own"]
    steady = cost_pace(income, spend, hit=own)
    ratio, main = flow["ratio"], flow["main"]
    kind = "full" if off <= 0 else "middle" if on <= 0 else "empty"
    # (at the bottom you cast as soon as a use is paid: the level runs from 0 to one use's cost and back)
    bottom = min(1.0, x / flow["low_cost"]) if flow["low_cost"] > x else 1.0
    phases = [(w, rest) for w, rest in flow["phases"] or [(1.0, None)] if w > 0]
    level, out = free, {"seconds": 0.0, "low": 0.0, "casts": 0.0, "low_casts": 0.0, "kind": kind, "down": time_to(free, x, line, off, on)}
    if ratio <= 0:  # (no length of the fight read: the state it settles in)
        low = dips(flow, x) if kind == "full" else bottom if kind == "empty" else (
            1.0 if x > line + 1e-9 else 0.0 if x < line - 1e-9 else off / (off - on))
        return {**out, "seconds": 1.0, "low": low, "casts": 1.0 if kind != "empty" else steady,
                "low_casts": low * (steady if kind == "empty" else 1.0)}
    for w, rest in phases:
        empty = time_to(level, 0.0, line, off, on)
        start = (spend - income) * empty if spend > income and math.isfinite(empty) else level
        pace = 1.0 if kind != "empty" else cost_pace(income, spend, start + flow["breaks"], ratio / w, own, main)
        speed = fight_speed(pace, main)
        seconds = w / (ratio * speed) if speed > 0 else math.inf
        if not math.isfinite(seconds):  # (never finished: the state at the bottom)
            return {**out, "seconds": 1.0, "low": bottom, "casts": steady, "low_casts": bottom * steady}
        down = time_to(level, x, line, off, on)
        if kind == "full":
            low = low_casts = dips(flow, x) * seconds
            casts = seconds
        elif kind == "middle":
            after = max(seconds - min(down, seconds), 0.0)
            low = low_casts = after if x > line + 1e-9 else after * off / (off - on) if x >= line - 1e-9 else 0.0
            casts = seconds
        else:
            down = min(down + max(flow["breaks"] - x, 0.0) / off, seconds)
            empty = min(empty + flow["breaks"] / off, seconds)
            low, casts = (seconds - empty) * bottom + max(empty - down, 0.0), empty + (seconds - empty) * steady
            low_casts = max(empty - down, 0.0) + (seconds - empty) * steady
        out.update(seconds=out["seconds"] + seconds, low=out["low"] + low, casts=out["casts"] + casts,
                   low_casts=out["low_casts"] + low_casts)
        level = level_after(level, seconds, free, line, off, on)
        if rest:
            level = min(free, max(0.0, level + flow["regen"] * rest))
    return out


def low_share(flow: dict, at: float) -> tuple[float, str]:
    """(the share of the fight your Mana is at or under `at` of its maximum, how): PoB's conditionLowMana box, off the curve."""
    top, free, line = flow["top"], flow["free"], at * flow["top"]
    if top <= 0:
        return 0.0, "no Mana pool"
    if free <= line:
        return 0.0, (f"unreserved Mana {free:,.0f} is at or below {at:.0%} of {top:,.0f}: reserved there all fight, PoB's own LowMana "
                     "(CalcDefence 338-352) and LOWLIFE1's (not counted here)")
    got = walk(flow, at)
    share = min(max(got["low"] / got["seconds"], 0.0), 1.0) if got["seconds"] > 0 else 0.0
    paid = got["casts"] / got["seconds"] if got["seconds"] > 0 else 1.0
    takes = (f"of {free:,.0f} Mana the casts take {flow['asks']:,.1f} a second at their full pace"
             + (f", the boss's hits and the damage over time {flow['taken']:,.1f} (Mind over Matter)" if flow["taken"] > 0 else "")
             + f", and {flow['back']:,.1f} comes back (regeneration, Leech, on hit, flasks, recoup, less your other skills' costs)")
    if flow["on"] != flow["off"]:
        takes += (f"; under {flow['low']:.0%} it changes by {-flow['on']:+,.1f} a second, above it by {-flow['off']:+,.1f} (your own lines "
                  "for that state, read on both sides)")
    if got["kind"] == "full":
        return share, takes + f": it refills in time; at or under {at:.0%} for {share:.0%} of the fight, in the dips after a cast or a hit (MEDIUM)"
    seconds = f"{got['down']:,.1f} s" if math.isfinite(got["down"]) else "never"
    length = f" of the {got['seconds']:,.1f} s that you fight" if flow["ratio"] > 0 else ""
    if got["kind"] == "middle":
        return share, (takes + f": it falls to the line in {seconds}{length} and stays around it, where falling above and rising below "
                       f"cancel: the settled middle, at or under {at:.0%} for {share:.0%} of the fight, every cast paid (MEDIUM)")
    return share, (takes + f": at or under {at:.0%} after {seconds}{length}, {share:.0%} of the fight; by the same curve {paid:.0%} of the "
                   f"casts are paid (row: of the casts you make, {got['low_casts'] / got['casts'] if got['casts'] > 0 else 0:.0%} come in "
                   "that time) (MEDIUM)")


def reads_state(lines: list[str]) -> bool:
    """Whether a line of yours asks for Low Mana, or counts Mana at a threshold of its own."""
    from builder.search import poba4

    return any(poba4.LOW_MANA_USE.search(t) and not poba4.ENEMY_SIDE.search(t) or poba4.LIFE_FROM_MANA.match(t.strip()) for t in lines)


def flips(build) -> tuple[bool, float, float, float]:
    """(whether PoB holds Low Mana on now, and with it the other way round: the regeneration a second - now, the main skill's cost /
    now, the percent of damage taken from Mana before Life - now) (bridge.regenFlips); no change on a stand-in build."""
    try:
        got = build.call("regenFlips", vars=["LowMana"]) or {}
    except Exception:  # (a stand-in build with no PoB)
        return False, 0.0, 1.0, 0.0

    def one(name: str, *way: str) -> float | None:
        at = got.get(name)
        for step in (*way, "LowMana"):
            at = at.get(step) if isinstance(at, dict) else None  # (an empty Lua table comes back as a list)
        return at

    cost = one("cost")
    return bool(one("state")), float(one("flips", "Mana") or 0.0), 1.0 if cost is None else float(cost), float(one("mom") or 0.0)


def make(build, lines: list[str], stats: dict, pools: dict, own: float, fed: float, taken: dict, regen: float, fight, main_share: float,
         breaks: tuple = (), phases: tuple | None = None, box_share: float | None = None) -> tuple[dict | None, tuple[float, float] | None]:
    """(the curve's numbers, (the income, the main skill's spend) a second at the bottom where Low Mana changes them, else None).
    `pools`: mana_cap's {"Mana": (income after the hits' part, how, the main skill's spend)}, `own` the part of it that the skill's own
    hits make, `fed` its feeders' spend, `taken` what the hits and the damage over time take (hit, steady, burst, cost, hits, charged,
    read; {} without Mind over Matter), `regen` a second, `box_share` the uptime at which that income counts a regeneration line of
    the state (Assumptions' regen_uptime_shift)."""
    from builder.search import poba4, recovery
    from builder.search.models import number

    income, _how, spend = pools["Mana"]
    top = number(stats.get("Mana"))
    if top <= 0:
        return None, None
    free = min(number(stats.get("ManaUnreserved")), top) if stats.get("ManaUnreserved") is not None else top
    reads = reads_state(lines)
    held_on, regen_flip, cost_flip, mom_flip = flips(build) if reads else (False, 0.0, 1.0, 0.0)
    if box_share is not None and regen_flip:  # (the state's own regeneration, not its average over the fight)
        income -= (1.0 - box_share) * regen_flip if held_on else box_share * regen_flip
    cost = number(taken.get("cost"))
    if cost <= 0 and reads:
        try:
            cost = number(build.call("stats", fields=["ManaCost"]).get("ManaCost"))
        except Exception:  # (a stand-in build with no PoB)
            cost = 0.0
    before = income + number(taken.get("charged"))  # (what comes back, before the boss's hits)

    def side(flipped: bool) -> dict:
        hit, steady, burst = number(taken.get("hit")), number(taken.get("steady")), taken.get("burst")
        back, use, asks = before, cost, spend
        if flipped:
            back, use, asks = before + regen_flip, cost * cost_flip, spend * cost_flip
            if mom_flip:
                read = taken.get("read") or recovery.mom_hit_reading(stats)[0]
                was = hit + steady
                hit, steady = recovery.mom_drain_parts(
                    {**read, "sharedMindOverMatter": min(max(number(read.get("sharedMindOverMatter")) + mom_flip, 0.0), 100.0)})
                burst = (burst[0] * (hit + steady) / was, burst[1]) if burst and was > 0 else None
        asks += fed
        paid = income
        if flipped:
            landed = number(taken.get("hits")) or recovery.mom_hit_reading(stats)[1]
            paid = back - (recovery.mom_cost_drain(hit, back, use, landed, steady, burst=burst)[0] if hit + steady > 0 else 0.0)
        return {"drain": asks + hit + steady - back, "asks": asks, "income": paid, "cost": use, "taken": hit + steady, "hit": hit, "back": back}

    now, other = side(False), side(True) if regen_flip or cost_flip != 1.0 or mom_flip else None
    above, below = (now, other or now) if not held_on else (other or now, now)
    landed = number(taken.get("hits"))
    flow = {"top": top, "free": free, "low": poba4._threshold(lines, poba4.MANA_AT), "off": above["drain"], "on": below["drain"],
            "asks": above["asks"], "taken": above["taken"], "back": above["back"],
            "cost": above["cost"], "low_cost": below["cost"], "uses": above["asks"] / above["cost"] if above["cost"] > 0 else 0.0,
            "hit_size": above["hit"] / landed if landed > 0 else 0.0, "hits": landed,
            "spend": below["asks"], "income": below["income"], "own": own, "pace_income": below["income"], "pace_own": own,
            "ratio": fight[0] if fight else 0.0, "main": main_share, "regen": regen, "phases": [tuple(p) for p in phases[0]] if phases else [],
            "breaks": sum(max(-free, min(regen * t, free)) for t in breaks) if fight and not phases else 0.0}
    return flow, (below["income"], below["asks"] - fed) if other is not None and flow["off"] > 0 else None


def at_pace(flow: dict, held: float) -> dict:
    """The curve with the skill held to `held` of its full pace by another pool (Life, Energy Shield)."""
    if held >= 1.0:
        return flow
    lost, main = 1.0 - held, flow["main"]
    speed = main * held + 1.0 - main
    own = min(max(flow["own"], 0.0), max(flow["income"], 0.0))
    return {**flow, "off": flow["off"] - lost * (flow["asks"] - own), "on": flow["on"] - lost * (flow["spend"] - own),
            "asks": flow["asks"] * held, "uses": flow["uses"] * held, "spend": flow["spend"] * held, "back": flow["back"] - lost * own,
            "income": flow["income"] - lost * own, "own": own * held,
            "pace_income": flow["pace_income"] - lost * flow["pace_own"], "pace_own": flow["pace_own"] * held,
            "ratio": flow["ratio"] * speed, "main": main * held / speed if speed > 0 else 0.0}
