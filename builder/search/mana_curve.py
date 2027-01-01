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
# (U425, AUD1, 31 Dec: an OVERCOUNT of survival) The Mana that has paid for your casts protects you no more. Under Mind over Matter and
# the "Damage is taken from Mana before Life" lines PoB's hit pools hold all of your unreserved Mana, while the casts above are paid out
# of the same Mana. `spent` reads off this curve what the casts have taken: on average over the fight (off the biggest hit you survive,
# models.with_darkness), and by its end, less what the hits themselves took (off what you can lose in a fight, lived_hits.pool).
# models.mana_missing turns it into the part of each damage type's pool that the Mana really held. The sister of U412's Runic Ward.
# Or you cast only as fast as your Mana comes back, and the full pool stands between you and each hit: a way to play, so the search
# tries both (inner.choose_pool_keep, KEEP on the objective) and keeps what scores better, its survival counted.
# Skills that cost Life the same way: the cap hands them the whole starting Life (LIFE_KEY's curve, `plain`), which the floors read full.
# POE2_MANA_SPENT=0: the full Mana and Life, as before.
SPENT = os.environ.get("POE2_MANA_SPENT", "1") != "0"
# (U820, the manager, 31 Dec: an OVERCOUNT of survival) THE LIFE THAT STANDS, one number. Life that your skills Sacrifice (Extraction,
# Sacrificial Offering, Guatelitzi's Ablation: "Sacrifice N% of Life on use"; the lines on "maximum Life"; Blood Sacrifice ...) drains
# the pool that skill costs and the boss's hits drain, yet all of it still stood in the hit pool. `stand` follows your Life over the
# fight: what comes back, less the hits it pays for, the costs and the Sacrifices. Its average is the Life that protects you
# (models.pool_missing), the Life the supports take their share of (assumptions.sacrifice_life) and the "Life Sacrificed" of every floor.
# - A SHARE OF WHAT YOU HAVE. The three supports say "N% of Life", as Dark Pact does ("% of Minion's life"); the three item lines that
#   Sacrifice a share of the maximum say so ("Sacrifice N% of maximum Life to gain ...", stat_descriptions 27643583). So they take less
#   as Life falls, and it settles where the recovery meets them: the rule of U413's Dark Pact. MEDIUM-LOW (UNVERIFIED: poe2db, the
#   guides found and the patch notes 0.1.0 to 1.0.1 only repeat the line); the other reading is a row.
# - A cost comes first: "You cannot Sacrifice a resource you do not have. Sacrificing Life cannot reduce you below 1 Life" (KeywordPopups
#   Sacrifice). What has come back since the last cast pays the next one's cost, the Sacrifice takes from the rest. So the cost cap and
#   the sustain check don't take the Sacrifice off the income (objective.sacrifice_yields).
# - Temporal Rift gives back what the last 4 s took, so it slows the fall; where Life has settled it gives nothing.
# POE2_LIFE_STANDS=0: the Sacrifices at your maximum Life, off the cost income, and the pool full, as before.
STANDS = os.environ.get("POE2_LIFE_STANDS", "1") != "0"
KEEP = "pool_keep"
LIFE_KEY = "_life_flow"  # (U820: the same of the Life that your skills Sacrifice; build.life_flow)
KEY = "_mana_curve"  # (in poba4.POOLS_KEY's dict; on the build: build.mana_curve, carried with the snapshot)
LIFE_COST_KEY = "_life_curve"  # (U425: the same of the Life that skill costs take; build.life_curve)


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
    parts: list[tuple[float, float, float]] = []  # (U425: each stretch's level at its start, its seconds, the rest after it)
    level, out = free, {"seconds": 0.0, "low": 0.0, "casts": 0.0, "low_casts": 0.0, "kind": kind, "down": time_to(free, x, line, off, on),
                        "parts": parts}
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
            return {**out, "seconds": 1.0, "low": bottom, "casts": steady, "low_casts": bottom * steady, "parts": []}
        parts.append((level, seconds, float(rest or 0.0)))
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


def area(level: float, seconds: float, top: float, line: float, off: float, on: float) -> float:
    """Mana x seconds under the curve from `level` on (level_after's straight pieces)."""
    marks = [0.0, seconds, time_to(level, line, line, off, on), time_to(level, 0.0, line, off, on)]
    marks += [(to - level) / -by for to, by in ((line, on), (top, on), (top, off)) if by < 0 and to > level]
    marks = sorted(t for t in marks if t <= seconds)
    heights = [level_after(level, t, top, line, off, on) for t in marks]
    return sum((b - a) * (x + y) / 2 for a, b, x, y in zip(marks, marks[1:], heights, heights[1:]))


def plain(top: float, free: float, cost: float, asks: float, income: float, own: float, back: float, taken: float, regen: float,
          fight, main_share: float, breaks: tuple = (), phases: tuple | None = None) -> dict:
    """(U425) The curve of a pool that no line of yours changes on its way down (Life): `asks` the casts' spend a second, `income` what
    the cap lets them have of what comes `back`, `taken` the boss's part, `own` what the skill's own hits bring."""
    off = asks + taken - back
    return {"top": top, "free": free, "low": 0.0, "off": off, "on": off, "asks": asks, "taken": taken, "back": back, "cost": cost,
            "low_cost": cost, "uses": asks / cost if cost > 0 else 0.0, "hit_size": 0.0, "hits": 0.0, "spend": asks, "income": income,
            "own": own, "pace_income": income, "pace_own": own, "ratio": fight[0] if fight else 0.0, "main": main_share, "regen": regen,
            "phases": [tuple(p) for p in phases[0]] if phases else [],
            "breaks": sum(max(-free, min(regen * t, free)) for t in breaks) if fight and not phases else 0.0}


def spent(flow: dict, pool: str = "Mana") -> tuple[float, float, str]:
    """(U425) (the Mana your casts keep you short of on average over the fight, what they have taken of the full pool by its end that the
    boss's hits didn't get, how). Average: the curve without your casts less the curve with them. The end: the pool's fall less the hits'
    own part. The pool filling up in the breaks of an unphased fight isn't in the average (a little too much missing there)."""
    free, line, off, on = flow["free"], flow["low"] * flow["top"], flow["off"], flow["on"]
    if free <= 0 or not SPENT:
        return 0.0, 0.0, ""
    if off <= 0:  # (it refills in time: each cast's own dip)
        refill = flow["cost"] * flow["uses"] - off
        dip = min(free, flow["cost"] ** 2 * flow["uses"] / (2 * refill)) if refill > 0 else 0.0
        return dip, 0.0, f"it refills between your casts: {dip:,.0f} of {free:,.0f} missing on average"
    alone = max(flow["taken"] - flow["back"], 0.0)  # (how fast the hits would drain it without your casts)
    bottom = min(max(flow["low_cost"], 0.0), free) / 2  # (at the bottom it runs from nothing to one use's cost and back)
    parts = walk(flow, 0.0)["parts"]
    if not parts:  # (no length of the fight: the state it settles in)
        gone = max((free if alone <= 0 else bottom) - (line if on <= 0 else bottom), 0.0)
        return gone, gone, f"your casts hold it {gone:,.0f} under its {free:,.0f} (the settled state, no length of the fight read)"
    without, end, short, whole, took, back = free, free, 0.0, 0.0, 0.0, flow["breaks"]
    for level, seconds, rest in parts:
        dry = min(time_to(level, 0.0, line, off, on), seconds)
        gone = min(time_to(without, 0.0, 0.0, alone, alone), seconds)  # (from here on it would be empty without your casts too)
        mine = area(level, seconds, free, line, off, on) + max(gone - dry, 0.0) * bottom
        short += max(area(without, seconds, free, 0.0, alone, alone) - mine, 0.0)
        whole += seconds
        took += flow["taken"] * dry + min(flow["taken"], max(flow["back"] - flow["income"], 0.0)) * (seconds - dry)
        end, without = level_after(level, seconds, free, line, off, on), max(without - alone * seconds, 0.0)
        if rest:
            filled = min(free, max(0.0, end + flow["regen"] * rest))
            back, end, without = back + filled - end, filled, min(free, max(0.0, without + flow["regen"] * rest))
    mean, last = min(short / whole, free), min(max(free + back - end - took, 0.0), free)
    return mean, last, (f"over the {whole:,.1f} s that you fight your casts keep you {mean:,.0f} of {free:,.0f} {pool} short on average, and take "
                        f"{last:,.0f} of the full pool by the end")


def run_down(level: float, seconds: float, gain: float, pull: float, free: float, slow: float = 1.0) -> tuple[float, float, float]:
    """(U820) (the level after `seconds`, Life x seconds under the curve, the seconds it is empty) of a pool that gains `gain` a second
    (below 0: loses) and gives up the share `pull` of what stands a second, between empty and `free`; `slow`: how much of a fall is left
    with Temporal Rift."""
    if seconds <= 0:
        return level, 0.0, 0.0
    if pull <= 1e-9:
        rate = gain if gain >= 0 else gain * slow
        reach = (free - level) / rate if rate > 0 else level / -rate if rate < 0 else math.inf
        moving = min(reach, seconds)
        end = min(max(level + rate * moving, 0.0), free)
        under = (level + end) / 2 * moving
    else:
        goal = gain / pull
        k = pull * (slow if level > goal else 1.0)
        if k <= 0 or level == goal:
            return level, level * seconds, 0.0
        edge = free if goal > level else 0.0  # (the bound on its way, met where the goal lies past it)
        past = goal > free if goal > level else goal < 0
        reach = max(math.log((goal - level) / (goal - edge)), 0.0) / k if past else math.inf
        moving = min(reach, seconds)
        left = math.exp(-k * moving)
        end = edge if reach <= seconds else goal + (level - goal) * left
        under = goal * moving + (level - goal) * (1 - left) / k
    rest = seconds - moving
    return end, under + end * rest, rest if end <= 1e-9 else 0.0


def under_line(level: float, seconds: float, gain: float, pull: float, free: float, slow: float, line: float) -> float:
    """(U820) How many of the `seconds` of run_down's stretch the pool is at or under `line` (it moves one way within a stretch)."""
    end = run_down(level, seconds, gain, pull, free, slow)[0]
    if (level <= line) == (end <= line):
        return seconds if level <= line else 0.0
    if pull <= 1e-9:
        at = (line - level) / (gain if gain >= 0 else gain * slow)
    else:
        goal = gain / pull
        at = math.log((level - goal) / (line - goal)) / (pull * (slow if level > goal else 1.0)) if line != goal else seconds
    at = min(max(at, 0.0), seconds)
    return seconds - at if level > line else at


def stand_low_share(flow: dict, at: float) -> tuple[float, str]:
    """(U820) (the share of the fight that your Life is at or under `at` of its maximum while your skills Sacrifice it, how): `flow` is
    stand's own numbers with "top", the maximum. PoB's conditionLowLife box."""
    keys = ("free", "back", "taken", "asks", "fixed", "pull", "seconds", "rift", "parts", "regen", "uses")
    line, free = at * flow["top"], flow["free"]
    if free <= line:
        return 0.0, (f"unreserved Life {free:,.0f} is at or below {at:.0%} of {flow['top']:,.0f}: reserved there all fight, PoB's own LowLife "
                     "(CalcDefence 338-352) and LOWLIFE1's (not counted here)")
    now = stand(**{k: flow[k] for k in keys})
    if flow["seconds"] <= 0:
        share = 1.0 if now["end"] <= line else 0.0
    else:
        gain, slow = flow["back"] - now["hits"] - flow["asks"] - flow["fixed"], 1.0 - min(max(flow["rift"], 0.0), 1.0)
        level, low = free, 0.0
        for span, rest in flow["parts"] or [(flow["seconds"], 0.0)]:
            low += under_line(level, span, gain, flow["pull"], free, slow, line)
            level = run_down(level, span, gain, flow["pull"], free, slow)[0]
            if rest:
                level = min(free, level + max(flow["regen"], 0.0) * rest)
        share = min(low / now["seconds"], 1.0)
    return share, (f"your own skills Sacrifice it: of {free:,.0f} Life you stand at {now['mean']:,.0f} on average and {now['end']:,.0f} at the "
                   f"end of the {now['seconds']:,.1f} s that you fight, at or under {at:.0%} for {share:.0%} of it (MEDIUM-LOW)")


def share_taken(build, pull: float, life: float) -> tuple[float, float]:
    """(U820) (the Life a second that a skill taking the share `pull` a second of the Life you have takes, the Life that stood: a pass
    behind, your maximum `life` before the first). Noted on the build for the curve."""
    from builder.search.models import number

    stood = getattr(build, "life_stand", None) if STANDS else None
    at = life if stood is None else min(max(number(stood), 0.0), life)
    if STANDS and pull > 0:
        build.sacrifice_pull = number(getattr(build, "sacrifice_pull", 0.0)) + pull
        build.sacrifice_share = number(getattr(build, "sacrifice_share", 0.0)) + pull * at
    return pull * at, at


def stand(free: float, back: float, taken: float, asks: float, fixed: float, pull: float, seconds: float, rift: float = 0.0,
          parts: list | None = None, regen: float = 0.0, uses: float = 0.0) -> dict:
    """(U820) Your Life over a fight in which your skills Sacrifice it: {mean, end, own (what costs and Sacrifices took of the full pool
    and the recovery didn't bring back), sacrificed (a second, by the share alone), hits (what the recovery pays of them), empty (the
    seconds until nothing stands, inf: never)}. `back` comes back a second, `taken` goes to the boss's hits (counted up to `back`: the
    rest is what the pool is for), `asks` to skill costs, `fixed` to Sacrifices of a set size, `pull` is the share of what stands that
    the supports Sacrifice a second, `rift` the share of a fall that Temporal Rift gives back; `parts` the fight's stretches (seconds,
    the rest after it, `regen` a second), `uses` the uses a second (at the bottom Life runs from 1 to what came back between two)."""
    hits = min(max(taken, 0.0), max(back, 0.0))
    left, gain, slow = max(back - hits, 0.0), back - hits - asks - fixed, 1.0 - min(max(rift, 0.0), 1.0)
    bottom = min(left / uses / 2, free) if uses > 0 else 0.0
    goal = gain / pull if pull > 1e-9 else 0.0
    empty = math.inf
    if gain < 0 and slow > 0:
        empty = (math.log((free - goal) / -goal) / pull if pull > 1e-9 else free / -gain) / slow
    if seconds <= 0:  # (no length of the fight: the state it settles in)
        mean = min(max(goal, 0.0), free) if pull > 1e-9 else free if gain >= 0 else 0.0
        mean = max(mean, bottom) if gain < 0 else mean
        return {"mean": mean, "end": mean, "own": free - mean, "sacrificed": pull * mean, "hits": hits, "empty": empty, "seconds": 0.0}
    level, under, dry, spans = free, 0.0, 0.0, parts or [(seconds, 0.0)]
    for span, rest in spans:
        level, more, none = run_down(level, span, gain, pull, free, slow)
        under, dry = under + more, dry + none
        if rest:
            level = min(free, level + max(regen, 0.0) * rest)
    whole = sum(p[0] for p in spans)
    mean = min((under + bottom * dry) / whole, free)
    gone = (asks + fixed) * (whole - dry) + min(asks + fixed, left) * dry + pull * under
    return {"mean": mean, "end": level, "own": min(max(gone - back * whole, 0.0), free), "sacrificed": pull * mean, "hits": hits,
            "empty": empty, "seconds": whole}


def low_share(flow: dict, at: float, pool: str = "Mana") -> tuple[float, str]:
    """(the share of the fight your Mana (`pool`) is at or under `at` of its maximum, how): PoB's conditionLowMana box, off the curve."""
    top, free, line = flow["top"], flow["free"], at * flow["top"]
    if top <= 0:
        return 0.0, f"no {pool} pool"
    if free <= line:
        return 0.0, (f"unreserved {pool} {free:,.0f} is at or below {at:.0%} of {top:,.0f}: reserved there all fight, PoB's own Low{pool} "
                     "(CalcDefence 338-352) and LOWLIFE1's (not counted here)")
    got = walk(flow, at)
    share = min(max(got["low"] / got["seconds"], 0.0), 1.0) if got["seconds"] > 0 else 0.0
    paid = got["casts"] / got["seconds"] if got["seconds"] > 0 else 1.0
    takes = (f"of {free:,.0f} {pool} the casts take {flow['asks']:,.1f} a second at their full pace"
             + (f", the boss's hits and the damage over time {flow['taken']:,.1f}{' (Mind over Matter)' if pool == 'Mana' else ''}"
                if flow["taken"] > 0 else "")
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


def kept(flow: dict, held: float) -> dict:
    """(U425) The curve with the skill used only as fast as Mana comes back (`held` of its full pace): it stays full."""
    flow = at_pace(flow, held)
    return {**flow, "off": min(flow["off"], 0.0), "on": min(flow["on"], 0.0)}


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
