"""The price check: what sellers ask for an item like one of the result's, by one click of the user (WIN1).

One search and one read of ten, a second read only where the first names fewer than ENOUGH sellers. What makes the answer
better than a price per name:
- it asks for the item as the build has it first: its base, and every line that does something for this build at its own tier or
  better (THE USER, 30 Dec, on the first real check: a helmet of 240 Ward and three resistances was priced by helmets without
  Ward and with 20 % less Fire Resistance). Where nobody sells that, one step looser by itself, and it says so; more only by a click;
- "near it" asks for what the item does FOR THIS BUILD: its lines share ask.STEPS points by what each is worth to the build (ask.py),
  and an item with LIKE of them counts as like it, so a missing line the build doesn't use costs nothing and a weaker roll is
  weighed;
- one price per seller, and the range from the cheapest to the middle of the first SHOWN sellers;
- odd cheap offers at the start of the list are left out by a rule that is said (`odd`);
- it says what it asked for, how many sellers there were, how old their offers are; and "nobody sells one like it".

What was found is kept with its time (store.py), without a seller's name: names live only in `offers`, to count each once.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from builder.data.trade import TradeClient, TradeError, site_url
from builder.market import ask, read
from builder.market.desk import REFUSED, REMEMBER
from builder.market.store import Store
from builder.report import shopping

ANY_BASE, NEAR = -1, -2  # `least` of the looser questions: the same tiers on any base; LIKE of the points
LIKE = 0.8  # of the item's points an item like it has (12 -> 10, 7 -> 6, 5 -> 4)
SLACK = 0.2  # of a point: with three points for a line, 27 %, 60 % and 93 % of its roll bring one each; a line's only point 80 %
READ = 10
ENOUGH = 5  # sellers; with fewer, ten more items are read (where there are more)
SHOWN = 10  # sellers the range looks at
# An offer at the start of the list is odd when the next seller asks more than ODD times as much: a slip of the hand, or bait.
# At most ODD_MOST are left out, and only while ODD_LEAVES others remain to say what the item goes for
ODD, ODD_MOST, ODD_LEAVES = 2.0, 2, 4
FRESH = 300.0  # the same question within five minutes is answered from the last time
NAMES = {"Ring": "rings", "Amulet": "amulets", "Belt": "belts", "Helmet": "helmets", "Body Armour": "body armours",
         "Gloves": "gloves", "Boots": "boots", "Shield": "shields", "Buckler": "bucklers", "Focus": "foci", "Quiver": "quivers"}


@dataclass
class Asked:
    """One question and how it reads."""
    query: dict
    what: str  # "rings"
    points: int = 0  # steps in all; 0: asked for by name
    least: int = 0
    lines: list[dict] = field(default_factory=list)  # {text, points, at: [...]}: what counts
    left: list[dict] = field(default_factory=list)  # {text, why}: lines of the item that weren't asked for
    looser: int | None = None  # the `least` of a looser question, None when there is none
    exact: bool = True  # the item itself was asked for (a unique's own version), not something near it
    mode: str = ""  # "same": its base, every line at its tier; "base": every line at its tier, any base; "near": by points


# The question --------------------------------------------------------------------------------------------------------

def question(item: dict, part: str = "item", least: int | None = None, level: int | None = None, most: int = ask.STEPS) -> Asked:
    """What to ask for one line of the shopping list (report/shopping.py). `least`: None the item as the build has it, ANY_BASE,
    NEAR, or the points of a looser or stricter try before;
    `level`: the character's, an item it can't wear yet is none like it."""
    if part == "base":
        return _by_lines({**item, "affixes": item["craft"]["base"]["affixes"], "kind": "rare"}, least, level, most)
    if part != "item":
        name = part.split(":", 1)[1]
        return Asked(_query(type=name), name)
    if item["kind"] in ("rare", "magic") and any(a.get("searchable") for a in item.get("affixes") or []):
        return _by_lines(item, least, level, most)
    if item["kind"] == "unique":
        ladder = shopping.unique_ladder(item, ask.STATUS)
        at = len(ladder) - 1 if least == 0 else 0
        label, query = ladder[at]
        lines = [{"text": line.get("text") or "", "points": 1, "at": []} for line in item.get("version_lines") or [] if line.get("text")]
        return Asked(query, f"{item['name']} ({label})" if lines else item["name"], lines=lines,
                     looser=0 if len(ladder) > 1 and at == 0 else None, exact=at == 0)
    if item["kind"] == "gem":
        return Asked(_query(type=item.get("listed_as") or item["name"]), item["name"])
    return Asked(_query(type=item["base"], filters=shopping._type_filters(None, "normal" if item["kind"] == "normal" else "nonunique")),
                 f"{item['base']}, any lines")


def _query(**fields) -> dict:
    return shopping._query(status=ask.STATUS, **fields)


def _by_lines(item: dict, least: int | None, level: int | None, most: int) -> Asked:
    affixes = item.get("affixes") or []
    # (a crafted jewel's effect line raises the others: all its lines belong together, whatever each alone is worth)
    weighed = any((a.get("worth") or 0) > 0 for a in affixes) and not any(a.get("crafted") for a in affixes)
    utility = set() if weighed else set(item.get("utility") or ())
    known = [float(a["worth"]) for a in affixes if (a.get("worth") or 0) > 0]
    usual = sum(known) / len(known) if weighed else 1.0  # (a line that couldn't be measured counts as the others do)
    lines, texts, left = [], {}, []
    for affix in affixes:
        if not affix.get("searchable"):
            left.append({"text": affix["text"], "why": "the trade site can't be asked for it: check it by eye"})
            continue
        if affix["text"] in utility:
            left.append({"text": affix["text"], "why": "it only fills a free place"})
            continue
        parts = affix.get("trade") or []
        for part in parts:
            top = abs(part["roll"] if part["roll"] is not None else 1.0) or 1.0
            worth = (float(affix["worth"]) if weighed and affix.get("worth") is not None else usual) / len(parts)
            lines.append(ask.Line(part["id"], max(worth, 0.0) / top, top, affix["text"], bool(part.get("invert"))))
            texts.setdefault(part["id"], affix["text"])
    counted: dict[str, list[float]] = {}
    for line, points in shared(lines, most):
        counted[line.stat] = sorted({ask.rounded((n - SLACK) * line.top / points) for n in range(1, points + 1)})
    lower = {line.stat: line.lower for line in lines}
    steps = [(stat, at, lower[stat]) for stat, ats in counted.items() for at in ats]
    for stat, text in texts.items():
        if stat not in counted and text not in [entry["text"] for entry in left]:
            left.append({"text": text, "why": "it adds next to nothing to this build"})
    shown: dict[str, dict] = {}
    for stat, at in counted.items():
        row = shown.setdefault(texts[stat], {"text": texts[stat], "points": 0, "at": []})
        row["points"] += len(at)
        row["at"] = sorted(at) if not row["at"] else []  # (a line of two numbers: its points only)
    points = len(steps)
    category = item.get("category")
    want = ask.Want(item["slot"], category, tuple(lines), 0.0, level=level)
    # (a base with Ward: no roll makes up for its Ward, and the site isn't known to filter by it, so the base is always named)
    keeps = (item.get("model_category") in shopping.KEEP_BASE or category == "jewel" or item["kind"] == "magic" or not category
             or bool(item.get("ward")))
    kind = NAMES.get(item["type"], f"{item['type'].lower()}s")
    if points and least in (None, ANY_BASE):
        floors = _floors([a for a in affixes if a.get("searchable") and a["text"] not in utility], counted)
        asked = ask.question(want, [(stat, at, lower[stat]) for stat, at in floors.items()], len(floors), {})
        if same := least is None:
            asked["query"]["type"] = item["base"]
        whole: dict[str, dict] = {}
        for stat, at in floors.items():
            row = whole.setdefault(texts[stat], {"text": texts[stat], "points": 1, "at": []})
            row["at"] = [at] if at is not None and not row["at"] else []
        return Asked(asked, item["base"] if same else kind, len(floors), len(floors), list(whole.values()), left,
                     ANY_BASE if same and not keeps else NEAR, same, "same" if same else "base")
    least = max(1, min(points, math.ceil(LIKE * points - 1e-9) if least in (None, NEAR) else least)) if points else 0
    asked = ask.question(want, steps, least, {})
    if keeps:
        asked["query"]["type"] = item["base"]
    looser = least - max(1, round(points / 6))
    return Asked(asked, item["base"] if keeps else kind, points, least, list(shown.values()), left,
                 looser if looser >= 1 else None, False, "near")


def _floors(affixes: list[dict], counted) -> dict[str, float | None]:
    """{stat: the least its tier rolls} for the lines that count; a stat two affixes share: their sum, as the site sums it."""
    floors: dict[str, float | None] = {}
    for affix in affixes:
        for part in affix.get("trade") or []:
            if part["id"] in counted:
                low, had = part.get("floor"), floors.get(part["id"], 0.0)
                floors[part["id"]] = None if low is None or had is None else had + abs(low)
    return floors


def shared(lines: list[ask.Line], most: int) -> list[tuple[ask.Line, int]]:
    """The points each line gets (ask.steps' share), those with none left out. A stat two affixes share counts once, summed."""
    merged: dict[str, ask.Line] = {}
    for line in lines:
        if (had := merged.get(line.stat)) is not None:
            top = had.top + line.top
            line = ask.Line(line.stat, (had.worth * had.top + line.worth * line.top) / top, top, had.text, line.lower)
        merged[line.stat] = line
    given = [stat for stat, _, _ in ask.steps(list(merged.values()), most)]
    return [(line, given.count(stat)) for stat, line in merged.items() if stat in given]


def key(league: str, item: dict, part: str = "item") -> str:
    """The same item in the same league, whichever result it stands in."""
    said = [league, part, item["kind"], item.get("name") if item["kind"] in ("unique", "gem") else "", item.get("base"),
            sorted(a["text"] for a in item.get("affixes") or []), sorted(str(l.get("text")) for l in item.get("version_lines") or [])]
    return "check:" + hashlib.sha1(json.dumps(said, ensure_ascii=False).encode()).hexdigest()


# The answer ----------------------------------------------------------------------------------------------------------

def offers(rows: list[dict], rates: dict[str, float]) -> tuple[list[dict], int]:
    """[{divine, listed}] with one offer per seller, their cheapest, cheapest first; and how many had no price we can read."""
    best: dict[str, dict] = {}
    unread = 0
    for row in rows:
        offer = row.get("listing") or {}
        price = shopping.listing_divines(row, rates)
        if not price:
            unread += 1
            continue
        seller = str((offer.get("account") or {}).get("name") or row.get("id"))
        if seller not in best or price < best[seller]["divine"]:
            best[seller] = {"divine": price, "listed": read.moment(offer.get("indexed"))}
    return sorted(best.values(), key=lambda o: o["divine"]), unread


def odd(prices: list[float]) -> int:
    """How many offers at the start of the list are left out (ODD's rule). `prices`: cheapest first, one per seller."""
    out = 0
    for n in range(1, ODD_MOST + 1):  # (two sellers of bait may ask the same: the gap behind them counts)
        if len(prices) - n >= ODD_LEAVES and prices[n] > ODD * prices[n - 1]:
            out = n
    return out


def summed(found: list[dict]) -> dict:
    """The range over the offers, and what was left out of it."""
    out = odd([o["divine"] for o in found])
    kept = found[out:][:SHOWN]
    listed = sorted(o["listed"] for o in kept if o["listed"])
    return {"low": kept[0]["divine"], "high": kept[len(kept) // 2]["divine"], "sellers": len(kept),
            "odd": [o["divine"] for o in found[:out]], "oldest": listed[0] if listed else None,
            "newest": listed[-1] if listed else None}


class Checks:
    """The checks of one server: asks through its client, keeps what it finds."""

    def __init__(self, client: TradeClient, store: Store | None = None, clock: Callable[[], float] = time.time) -> None:
        self.client, self.clock = client, clock
        self._store = store

    @property
    def store(self) -> Store:
        if self._store is None:
            self._store = Store(self.client.cache_dir / "seen.sqlite3")
        return self._store

    def known(self, league: str, item: dict, part: str = "item") -> dict | None:
        """The last check of this item, whenever that was."""
        return self.store.fact(key(league, item, part))

    def run(self, league: str, item: dict, rates: dict[str, float], part: str = "item", least: int | None = None,
            level: int | None = None, max_wait: float = 15.0) -> dict:
        """One check: one search, one or two reads. Raises what the client raises (TradeStopped, RateLimited, TradeError)."""
        refused = self.store.fact(REFUSED, REMEMBER)
        asked = question(item, part, least, level)
        if refused is not None and asked.mode == "near" and ask.size(asked.query) >= refused:
            asked = question(item, part, NEAR, level, ask.SHORT_STEPS)
        instead = False
        try:
            answer = self.client.search(league, asked.query, max_age=FRESH, max_wait=max_wait, more=1)
            if asked.mode == "same" and not answer.get("result"):  # nobody sells it: one step looser, once
                instead = True
                asked = question(item, part, asked.looser, level, most=ask.SHORT_STEPS if refused is not None else ask.STEPS)
                answer = self.client.search(league, asked.query, max_age=FRESH, max_wait=max_wait, more=1)
        except TradeError as error:
            if "too complex" in str(error).lower():
                self.store.learn(REFUSED, ask.size(asked.query))
                raise TradeError("the trade site found the question too long; click again and a shorter one is asked") from None
            raise
        ids, rows, reads = answer.get("result") or [], [], 0
        found: list[dict] = []
        unread = 0
        while ids and reads < 2 and len(rows) < len(ids) and (reads == 0 or len(found) < ENOUGH):
            part_of = ids[READ * reads:READ * (reads + 1)]
            rows += self.client.fetch(part_of, answer["id"], max_age=FRESH, keep=False, max_wait=max_wait)
            reads += 1
            found, unread = offers(rows, rates)
        now = self.clock()
        self._keep(rows, answer["id"], rates, item, now)
        result = {"state": "found" if found else "none", "at": now, "league": league, "url": site_url(league, answer["id"]),
                  "total": answer["total"], "read": len(rows), "unread": unread,
                  "asked": {"what": asked.what, "points": asked.points, "least": asked.least, "lines": asked.lines, "left": asked.left,
                            "exact": asked.exact, "mode": asked.mode, "instead": instead},
                  "looser": asked.looser, "exalted": rates.get("exalted"), **(summed(found) if found else {})}
        self.store.learn(key(league, item, part), result)
        return result

    def _keep(self, rows: list[dict], query: str, rates: dict[str, float], item: dict, now: float) -> None:
        """What was read, for a later search (no seller: read.listing leaves them out)."""
        kept = []
        for row in rows:
            try:
                kept.append(read.listing(row, query, rates, item.get("category"), self.client.stats(offline=True), now))
            except (KeyError, TypeError, AttributeError, ValueError):  # (a gem, or a row of a shape we don't know)
                continue
        self.store.add(kept)
