"""How a build search spends its few requests at the trade site (PRICE1): what to ask next, which items to read.

Tried on made-up markets as a visitor may ask (scratch/prices/work/plan.py, 12 markets): 20 requests reach about 93 % of the
best outfit, 100 about 97 %. What made the difference:
- a question must end with at least LEAST matches, else it is asked one step looser (the strictest question alone left slots
  empty); more than an answer can name (50 ids) means stricter, by more steps the more there are;
- every answer paid for is kept: the strictest list first, then a spread over the looser one's prices;
- every place gets its first question before any gets a second;
- a place where nothing new comes up is asked looser;
- ids of several questions share a read of ten.

It calculates nothing: the caller hands in Wants in the order that matters to the build and gets items back. It never goes
round a limit: TradeClient refuses, and the desk then stops asking and says why.
"""
from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from builder.data.trade import SEARCH_MAX, Cancelled, TradeClient, TradeError, TradeStopped, site_url
from builder.market import ask, read
from builder.market.ask import Want
from builder.market.read import Listing
from builder.market.store import Store

LEAST = 5  # matches a question should end with
PLENTY = 50  # ids an answer names (checked: every recorded answer since October)
START = 7  # of 12 steps, where nothing is known yet
TRIES = 4  # questions for one place in one round
FEWER = 7.0  # one step more divides the matches by about this (seen live 27 Dec: 6, 7 and 11 for quivers, helmets, amulets)
# What a first round may take: the limiter lets 14 requests go in about two and a half minutes, the 16th only when the site's
# own count of the last five minutes has aged out (live, 27 Dec: 20 requests took nine minutes, five of them one wait)
FIRST_ROUND = 14
READ = 10  # items a read brings
AGAIN = 600.0  # the same question within ten minutes is answered from the last time
KNOWN = 6 * 3600.0  # an item read this recently, and named by an answer now, isn't read again: only before it is shown (check)
SHAPES = ((ask.STEPS, False), (ask.STEPS, True), (ask.SHORT_STEPS, True))  # after "too complex": (steps, without filters)
REFUSED = "trade question refused as too complex"  # the store's fact: the fewest filters the site refused
REMEMBER = 7 * 86400.0
FAILURES = 2  # answers in a row that failed for another reason: then the desk stops


@dataclass
class Answer:
    """One question's answer: ids, cheapest first."""
    least: int
    total: int
    ids: list[str]
    query: str


@dataclass
class Place:
    """What the desk knows of one Want from the rounds before."""
    least: int | None = None  # the strictest question that found something
    looser: int = 0  # steps to go down: rounds in a row that brought nothing new
    ids: list[str] = field(default_factory=list)  # every id an answer named, the strictest question's first


@dataclass
class Try:
    """One want in the round going on."""
    want: Want
    place: Place
    steps: list[tuple[str, float, bool]]
    next: int | None  # the least to ask for next; None: enough asked
    answers: dict[int, Answer] = field(default_factory=dict)
    down: bool = False  # a question brought too few: no stricter one after it
    off: float = 0.0  # how badly the last answer missed LEAST to PLENTY, in steps


class Desk:
    """One build search's (or one click's) visits to the trade site."""

    def __init__(self, client: TradeClient, league: str, store: Store, rates: dict[str, float], share: int = SEARCH_MAX,
                 kinds: Callable[[str], str | None] | None = None, cancel: Callable[[], bool] | None = None,
                 on_wait: Callable[[float], None] | None = None, clock: Callable[[], float] = time.time) -> None:
        self.client, self.league, self.store, self.rates, self.share = client, league, store, rates, share
        self.kinds = kinds or (lambda base: None)  # base name -> the site's category
        self.wait = {"cancel": cancel, "on_wait": on_wait, "share": share}
        self.clock = clock
        self.wordings = client.stats(offline=True)
        self.places: dict[tuple[str, str | None], Place] = {}
        self.queries: dict[str, str] = {}  # item id -> the search that named it
        self.found_as: dict[str, str] = {}  # item id -> the kind asked for, where our data doesn't know its base
        self.given: set[str] = set()  # items handed out
        self.asked: list[dict] = []  # what went out, for the page and the report
        self.why: str | None = None  # why nothing more is asked
        self.failures = 0

    @property
    def left(self) -> int:
        """Requests this desk may still send now."""
        return 0 if self.why else self.client.room(self.share)

    # A round ----------------------------------------------------------------------------------------------------------

    def round(self, wants: list[Want], most: int | None = None) -> list[Listing]:
        """Ask for each want in turn while requests last (`most` of them in this round), then read. The usable items this desk
        hasn't handed out before, those the store knew already included. Every want gets its first question before any gets a
        second; then those that found nothing come first, and those furthest from a list one can read."""
        tries = [t for t in (self._start(want) for want in wants) if t is not None]
        end = max(0, self.left - (self.left if most is None else most))  # what must be left after this round
        for n in range(TRIES):
            for one in sorted((t for t in tries if t.next is not None), key=lambda t: -t.off if n else 0):
                reads = sum(t.want.reads for t in tries if t.answers or t is one)
                if self.left - end <= -(-reads // READ):  # the reads still to pay
                    break
                self._try(one)
        queue: list[str] = []
        level: dict[str, int | None] = {}
        known: dict[str, Listing] = {}
        for one in tries:
            want, place = one.want, one.place
            answers = sorted(one.answers.values(), key=lambda a: -a.least)
            if not answers:
                continue
            place.ids += [i for i in dict.fromkeys(i for a in answers for i in a.ids) if i not in place.ids]
            place.least = max((a.least for a in answers if a.total), default=place.least)
            had = {i: item for i, item in self.store.get(place.ids).items() if self.clock() - item.seen < KNOWN}
            fresh = {i: item for i, item in had.items() if i not in self.given}
            known.update(fresh)
            self.given.update(fresh)
            picked = self._pick(answers, want.reads, {*had, *queue})
            level.update({i: want.level for i in (*picked, *fresh)})
            place.looser = 0 if picked or fresh else place.looser + 1
            queue += picked
        items = [*known.values(), *self._read(queue[:READ * max(0, self.left - end)])]
        self.given.update(item.id for item in items)
        return [item for item in items if item.usable(level.get(item.id)) is None]

    def known(self, want: Want) -> list[Listing]:
        """What the store holds for a want already, the newest look first; costs no request. They may have been sold since."""
        return [item for item in self.store.find(self.league, want.category, self.clock() - KNOWN)
                if item.usable(want.level) is None and (item.priced(self.rates) or 0.0) <= want.most]

    def _pick(self, answers: list[Answer], reads: int, taken: set[str]) -> list[str]:
        """Up to `reads` ids not read yet: the strictest answer's, then the looser one's, spread over its prices."""
        picked: list[str] = []
        for answer in answers:
            rest = [i for i in answer.ids if i not in taken and i not in picked]
            room = reads - len(picked)
            if len(rest) > room:
                rest = [rest[round(n * (len(rest) - 1) / max(1, room - 1))] for n in range(room)]
            picked += rest
            if len(picked) >= reads:
                break
        return picked

    def _start(self, want: Want) -> Try | None:
        steps = ask.steps(want.lines)
        if not steps and not want.must:
            return None
        place = self.places.setdefault((want.slot, want.category), Place())
        least = (want.start or place.least or self._guess(want, steps)) - place.looser
        return Try(want, place, steps, max(min(1, len(steps)), min(len(steps), least)))

    def _try(self, one: Try) -> None:
        """One question for a want, and which to ask after it: stricter or looser until about LEAST to PLENTY items match and
        one of them is new to the caller."""
        least, one.next = one.next, None
        answer = self._search(one.want, one.steps, least)
        if answer is None:
            return
        one.answers[least] = answer
        nothing_new = all(i in self.given for i in answer.ids)
        one.off = math.log(answer.total / PLENTY, FEWER) if answer.total > PLENTY else 0.0
        if (answer.total < LEAST or nothing_new) and least > min(1, len(one.steps)):
            one.off = 99.0 if not answer.total else 9.0  # an empty place comes before a list that is too long
            least, one.down = least - 1, True
        elif answer.total > PLENTY and not one.down and not one.place.looser and least < len(one.steps):
            least = min(len(one.steps), least + max(1, round(one.off)))
        if least not in one.answers:
            one.next = least

    def _guess(self, want: Want, steps: list[tuple[str, float, bool]]) -> int:
        """Where to begin: what LEAST of the items seen in the last days reach, at least START."""
        have = sorted((ask.reach(item.stats, steps) for item in self.store.find(self.league, want.category, self.clock() - 3 * 86400)
                       if (item.priced(self.rates) or 1e9) <= want.most and item.usable(want.level) is None), reverse=True)
        return max(START, have[LEAST - 1] if len(have) >= LEAST else 0)

    # Requests ---------------------------------------------------------------------------------------------------------

    def _search(self, want: Want, steps: list[tuple[str, float, bool]], least: int) -> Answer | None:
        """One question; where the site finds it too complex, a shorter one (remembered for the next)."""
        for most, bare in SHAPES:
            wanted = steps if most >= len(steps) else ask.steps(want.lines, most)
            asked = ask.question(want, wanted, round(least * len(wanted) / len(steps)) if steps else 0, self.rates, bare)
            size, refused = ask.size(asked), self.store.fact(REFUSED, REMEMBER)
            if refused is not None and size >= refused:
                continue
            if self.left < 1:
                return None
            try:
                answer = self.client.search(self.league, asked, max_age=AGAIN, **self.wait)
            except TradeError as error:
                self._note(want, least, None, str(error))
                if "too complex" in str(error).lower():
                    self.store.learn(REFUSED, size)
                    continue
                self._failed(error)
                return None
            self.failures = 0
            for i in answer["result"]:
                self.queries.setdefault(i, answer["id"])
                if want.category:
                    self.found_as.setdefault(i, want.category)
            self._note(want, least, answer)
            return Answer(least, answer["total"], list(answer["result"]), answer["id"])
        self._note(want, least, None, "the site refuses even the shortest form of this question")
        return None

    def _read(self, ids: list[str]) -> list[Listing]:
        """Read items, ten a request, and keep them."""
        found: list[Listing] = []
        for at in range(0, len(ids), READ):
            part = ids[at:at + READ]
            if self.left < 1:
                break
            try:
                rows = self.client.fetch(part, self.queries[part[0]], max_age=0, keep=False, **self.wait)
            except TradeError as error:
                self._failed(error)
                continue
            self.failures = 0
            now = self.clock()
            items = [read.listing(row, self.queries.get(row["id"], ""), self.rates, self._kind(row), self.wordings, now) for row in rows]
            self.store.add(items)
            self.store.gone(set(part) - {item.id for item in items}, now)
            self.asked.append({"read": len(part), "came": len(items), "at": now})
            found += items
        return found

    def _kind(self, row: dict) -> str | None:
        return self.kinds(read.plain(row["item"].get("baseType") or "")) or self.found_as.get(row["id"])

    def check(self, items: list[Listing]) -> dict[str, Listing]:
        """Look at items again: {id: as it is now}, `gone` set where it is sold or taken down. An item that couldn't be asked
        about (no request left) is missing from the answer."""
        self.queries.update({item.id: item.query for item in items if item.query})
        asked = [item for item in items if item.id in self.queries]
        found: dict[str, Listing] = {}
        for at in range(0, len(asked), READ):
            part, before = asked[at:at + READ], len(self.asked)
            now = {item.id: item for item in self._read([item.id for item in part])}
            if len(self.asked) > before:  # (the site answered)
                found |= {item.id: now.get(item.id) or read.sold(item, self.clock()) for item in part}
        return found

    # What happened ----------------------------------------------------------------------------------------------------

    def _failed(self, error: TradeError) -> None:
        """A refusal for speed, a used-up hour or the user's stop ends the asking at once; anything else after FAILURES in
        a row."""
        self.failures += 1
        if isinstance(error, (TradeStopped, Cancelled)) or self.failures >= FAILURES:
            self.why = str(error)

    def _note(self, want: Want, least: int, answer: dict | None, error: str | None = None) -> None:
        self.asked.append({"slot": want.slot, "kind": want.category, "least": least, "most": want.most,
                           "total": answer["total"] if answer else None, "cached": bool(answer and answer.get("cached")),
                           "url": site_url(self.league, answer["id"]) if answer else None, "error": error, "at": self.clock()})
