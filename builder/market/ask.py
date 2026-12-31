"""What to ask the trade site for one build (PRICE1).

The site ranks items by a weighted sum only for someone who is signed in ("Query is too complex ... Logging in will increase
this limit" with 10, 5, 3 and 1 weights: scratch/prices/live, live3, 27 Dec 2026). What a visitor may ask: "at least N of
these filters". So each line is cut into STEPS worth the same to the build (Life 40 / 80 / 120, Cold 15 / 30), and the
question is "at least N of 12 steps, cheapest first, up to this price". N says how good the item must be; `total` in the
answer says whether it was too much. The weighing itself is ours, on the items read.
"""
from __future__ import annotations

import base64
import json
import math
import urllib.parse
import zlib
from dataclasses import dataclass, field

from builder.data.trade import HOST

STEPS = 12  # the steps of one question (accepted 27 Dec 03:56 beside kind, price, level and rarity: `complexity` 32)
SHORT_STEPS = 6  # after "too complex"
STATUS = "securable"  # instant buyout: a listed price is a price one can pay now
# A signed-in search takes 200 points: 54 for the weighted group, 4 a filter, 3 a price or level limit
# (vendor/PathOfBuilding-PoE2/src/Classes/TradeQueryGenerator.lua:1000)
RANKED_LINES = 28
# A longer link takes the packed form. THE USER opened both, 27 Dec 04:40: 1,311 characters readable, 443 packed; where a
# readable one gets too long for the site is not known, so the limit stays near what was tried
READABLE_LINK = 2000


@dataclass(frozen=True)
class Line:
    """One line of an item, as the trade site knows it, and what it is worth to the build now."""
    stat: str  # the trade stat id ("explicit.stat_3299347043"): the site finds crafted, fractured and desecrated ones by it too
    worth: float  # what ONE point of it is worth to the build; any unit, the same for all lines of a Want
    top: float  # the most of it one item of this kind can have
    text: str = ""
    lower: bool = False  # less is better (a stat the site keeps as a negative number)


@dataclass(frozen=True)
class Want:
    """What the build could use in one place (or in any place: `slot` empty, `category` None)."""
    slot: str
    category: str | None
    lines: tuple[Line, ...]
    most: float  # divines at most
    must: tuple[tuple[str, float | None], ...] = ()  # the request's own must-haves: (stat id, at least)
    level: int | None = None
    # the site's filters on the item itself, by group: {"equipment_filters": {"pdps": 300, "crit": 5}} (minimums)
    own: dict = field(default_factory=dict)
    reads: int = 5  # items to read for it
    start: int | None = None  # the N to begin with; None: from what was seen before


def steps(lines, most: int = STEPS) -> list[tuple[str, float, bool]]:
    """At most `most` steps, each worth about the same to the build: (stat id, at least, `lower`). A line worth much and
    rolling high gets several, a line worth little none."""
    lines = [line for line in lines if line.worth > 0 and line.top > 0]
    if not lines:
        return []
    tops = [line.worth * line.top for line in lines]
    low, high = max(tops) / (most * 1000.0), max(tops)
    for _ in range(60):  # the smallest step that gives no more than `most`
        middle = math.sqrt(low * high)
        if sum(int(t / middle + 1e-9) for t in tops) > most:
            low = middle
        else:
            high = middle
    found: dict[tuple[str, float], bool] = {}
    for line, top in zip(lines, tops):
        for n in range(1, int(top / high + 1e-9) + 1):
            found.setdefault((line.stat, rounded(n * high / line.worth)), line.lower)
    return [(stat, at, lower) for (stat, at), lower in found.items()]


def rounded(value: float) -> float:
    """A minimum as the site shows rolls: whole numbers from 5 up, one decimal below."""
    return float(math.floor(value + 1e-6)) if value >= 5 else max(0.1, math.floor(value * 10 + 1e-6) / 10)


def reach(stats: dict[str, float], wanted: list[tuple[str, float, bool]]) -> int:
    """How many of the steps an item has (`stats`: {stat id: value}, read.stats_of)."""
    return sum(1 for stat, at, lower in wanted if (-stats.get(stat, 0.0) if lower else stats.get(stat, 0.0)) >= at - 1e-9)


def _filter(stat: str, at: float | None, lower: bool = False) -> dict:
    if at is None:
        return {"id": stat}
    at = int(at) if float(at).is_integer() else at
    return {"id": stat, "value": {"max": -at} if lower else {"min": at}}


def _filters(want: Want, rates: dict[str, float], bare: bool) -> dict:
    kind = {"rarity": {"option": "nonunique"}}
    if want.category:
        kind["category"] = {"option": want.category}
    found: dict = {"type_filters": {"filters": kind}}
    if rates.get("exalted"):  # (the site's unit when none is named: "Exalted Orb Equivalent")
        found["trade_filters"] = {"filters": {"price": {"max": max(1, round(want.most / rates["exalted"]))}}}
    if want.level:
        found["req_filters"] = {"filters": {"lvl": {"max": int(want.level)}}}
    if not bare:
        found["misc_filters"] = {"filters": {"corrupted": {"option": "false"}, "mirrored": {"option": "false"}}}
    for group, limits in want.own.items():
        found[group] = {"filters": {name: {"min": low} for name, low in limits.items()}}
    return found


def question(want: Want, wanted: list[tuple[str, float, bool]], least: int, rates: dict[str, float], bare: bool = False) -> dict:
    """"At least `least` of these steps", with the must-haves, the price and the level; cheapest first. `bare`: without the
    filters for corrupted and mirrored items (they are left out after reading instead)."""
    groups = []
    if want.must:
        groups.append({"type": "and", "filters": [_filter(stat, at) for stat, at in want.must]})
    if wanted and least > 0:
        groups.append({"type": "count", "value": {"min": min(least, len(wanted))}, "filters": [_filter(*s) for s in wanted]})
    return {"query": {"status": {"option": STATUS}, "stats": groups or [{"type": "and", "filters": []}],
                      "filters": _filters(want, rates, bare)}, "sort": {"price": "asc"}}


def size(asked: dict) -> int:
    """How many filters a question holds: the site's "too complex" grows with it (12 steps for one kind counted 32 there, 6
    for "accessory" 26, 6 without a kind 25)."""
    query = asked["query"]
    return (sum(len(group["filters"]) for group in query["stats"])
            + sum(len(group["filters"]) for group in query["filters"].values()))


def ranked(want: Want, rates: dict[str, float], low: float | None = None) -> dict:
    """The full ranked search: every line with its worth, best sum first. For the user's own browser, signed in; a visitor
    is refused. Worths are scaled so that a point of the dearest line counts 10."""
    lines = sorted((l for l in want.lines if l.worth > 0 and l.top > 0), key=lambda l: -l.worth * l.top)[:RANKED_LINES]
    scale = 10.0 / max((l.worth for l in lines), default=1.0)
    weights = [{"id": l.stat, "value": {"weight": max(0.01, round(l.worth * scale, 2)) * (-1 if l.lower else 1)}} for l in lines]
    if low is None:  # a good part of what the two best lines bring: short of it an item isn't worth a look
        low = 0.6 * scale * sum(sorted((l.worth * l.top for l in lines), reverse=True)[:2])
    groups = [{"type": "weight", "value": {"min": math.floor(low)}, "filters": weights}]
    if want.must:
        groups.append({"type": "and", "filters": [_filter(stat, at) for stat, at in want.must]})
    return {"query": {"status": {"option": STATUS}, "stats": groups, "filters": _filters(want, rates, False)},
            "sort": {"statgroup.0": "desc"}}


def packed(query: dict) -> str:
    """A question as the site writes it into a search's address: gzip, then base64 for addresses, no padding (checked: 494 of
    our recorded ids unpack to our own question; Path of Building writes its links so, TradeQuery.lua:1398)."""
    raw = json.dumps(query, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    pack = zlib.compressobj(6, zlib.DEFLATED, -15)
    body = pack.compress(raw) + pack.flush()
    whole = (bytes.fromhex("1f8b0800000000000003") + body + zlib.crc32(raw).to_bytes(4, "little")
             + (len(raw) & 0xFFFFFFFF).to_bytes(4, "little"))
    return base64.urlsafe_b64encode(whole).decode().rstrip("=")


def browser_link(league: str, asked: dict) -> str:
    """The address that opens a question on the trade site in the user's browser; asks nobody. THE USER, 27 Dec 04:40: "both
    links brought up searches with a sum of 100 to max life, cold res, ...". Readable where it isn't too long."""
    base = f"{HOST}/trade2/search/poe2/{urllib.parse.quote(league)}"
    readable = f"{base}?q={urllib.parse.quote(json.dumps(asked, separators=(',', ':'), ensure_ascii=False))}"
    return readable if len(readable) <= READABLE_LINK else f"{base}/{packed(asked['query'])}"
