"""What things really traded for on the game's own Currency Exchange: GGG's public hourly feed.

Documented by GGG (pathofexile.com/developer/docs/reference, "Currency Exchange", read 27 Dec 2026: a Public API, no
sign-in): https://web.poecdn.com/api/currency-exchange/poe2/<hour> holds every pair of goods traded in that finished
hour, in every league, with the amounts that changed hands (about 230 KB packed). The hour still running isn't there.

A good's price is the divines paid for it over the last HOURS finished hours divided by how many were bought, in
trades against Divine, Exalted and Chaos Orbs.

Why this and not poe.ninja's exchange lists (PRICE1, 27 Dec 2026; scratch/prices/work/cx_cmp.py, cx_pred.py): the feed
held all 677 goods of poe.ninja's 14 lists, plus 18 more, and every id had a name in the game's files. Asked to foretell
the trades of the next hour (666 goods), poe.ninja's list was off by more than x2 on 133 and read thinly traded goods at
x0.56 of their price; six hours of the feed were off by more than x2 on 64, at x0.99 over all. (One evening, one league.)

A file seems to stop at 5,000 pairs (4 of 12 hours looked at had exactly that many), so a busy hour may lack a few:
another reason to pool several.
"""

from __future__ import annotations

import gzip
import itertools
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

API = "https://web.poecdn.com/api/currency-exchange/poe2"
SOURCE = "GGG's currency exchange"
HOUR = 3600
HOURS = 6  # the finished hours a price is made of
KEEP_HOURS = 24  # hours kept on disk: a good nobody traded in the last HOURS is priced on these
SPACING_SECONDS = 0.5
TIMEOUT_SECONDS = 20
FOLDER = "ggg-exchange"
_ORB = "Metadata/Items/Currency/"
UNITS = {_ORB + "CurrencyModValues": "divine", _ORB + "CurrencyAddModToRare": "exalted", _ORB + "CurrencyRerollRare": "chaos"}
DIVINE = _ORB + "CurrencyModValues"
_WRITES = itertools.count()  # (a number for each file written: write_atomic)


@dataclass(frozen=True)
class Traded:
    divine: float  # what one cost
    turnover: float  # divines that changed hands for it over the hours read
    hours: int  # how many hours back those reach


def write_atomic(path: Path, text: str) -> None:
    """Write a file so that a reader (this process's or another's) sees the old one or the new one, never half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # (U303) a name of its own for each writing, not for each process: the button pressed while the tool refreshed by itself
    # wrote the same file twice at once, and one of the two took the other's away
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{next(_WRITES)}.tmp")
    tmp.write_text(text, encoding="utf-8")
    for attempt in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:  # Windows: somebody is reading the old one this instant
            if attempt == 19:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.05)


def compact(digest: dict) -> dict:
    """{league: {good: {unit: [bought, paid]}}}: what a digest says about goods traded against the three orbs. (U304) A market
    that isn't told as GGG documents it is passed over; the others of that hour still price."""
    out: dict[str, dict] = {}
    for market in digest.get("markets") or []:
        if not isinstance(market, dict):
            continue
        pair, volume, league = market.get("market_pair"), market.get("volume_traded"), market.get("league")
        if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(good, str) for good in pair)
                and isinstance(volume, dict) and isinstance(league, str) and league
                and all(isinstance(volume.get(good, 0), (int, float)) for good in pair)):
            continue
        for good, orb in (pair, pair[::-1]):
            if orb in UNITS and volume.get(good) and volume.get(orb):
                units = out.setdefault(league, {}).setdefault(good, {})
                bought, paid = units.get(orb, (0, 0))
                units[orb] = [bought + volume[good], paid + volume[orb]]
    return out


def pooled(hours: list[dict]) -> dict[str, tuple[float, float]]:
    """{good: (price, turnover)} in divines over these hours of ONE league (each {good: {orb: [bought, paid]}})."""
    total: dict[str, dict[str, list[int]]] = {}
    for hour in hours:
        for good, units in hour.items():
            for orb, (bought, paid) in units.items():
                sums = total.setdefault(good, {}).setdefault(orb, [0, 0])
                sums[0] += bought
                sums[1] += paid
    rates = {DIVINE: 1.0}
    for orb in UNITS:
        if orb != DIVINE and DIVINE in total.get(orb, {}):
            bought, paid = total[orb][DIVINE]
            rates[orb] = paid / bought
    out = {}
    for good, units in total.items():
        known = [(bought, paid * rates[orb]) for orb, (bought, paid) in units.items() if orb in rates]
        if good != DIVINE and known:
            out[good] = (sum(p for _, p in known) / sum(b for b, _ in known), sum(p for _, p in known))
    return out


class ExchangeFeed:
    def __init__(self, cache_dir: Path, user_agent: str, opener: Callable | None = None,
                 clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> None:
        self.dir = cache_dir / FOLDER
        self.user_agent = user_agent
        self.opener = opener
        self.clock = clock
        self.sleep = sleep
        self._read: tuple = (None, None)  # (what was read, its answer): an hour's file doesn't change once written

    def last_hour(self) -> int:
        """The newest finished hour (its start, as the feed names it)."""
        return int(self.clock()) // HOUR * HOUR - HOUR

    def held(self) -> list[int]:
        """The hours on disk, oldest first."""
        if not self.dir.exists():
            return []
        return sorted(int(p.stem) for p in self.dir.glob("*.json") if p.stem.isdigit())

    def missing(self) -> list[int]:
        """The hours a refresh would ask for, newest first (an interrupted refresh then has the newest)."""
        last, held = self.last_hour(), set(self.held())
        return [h for h in range(last, last - HOURS * HOUR, -HOUR) if h not in held]

    def refresh(self) -> dict:
        """Fetch the finished hours we lack: at most HOURS files the first time, one an hour after that. A failed hour ends
        it (no retry): the hours on disk still price."""
        fetched, problem = 0, None
        for hour in self.missing():
            if fetched:
                self.sleep(SPACING_SECONDS)
            try:
                digest = self._get(hour)
            except (OSError, ValueError, EOFError) as error:  # (no net, a refusal, a cut-off file)
                problem = f"{type(error).__name__}: {error}"
                break
            if not isinstance(digest, dict) or not isinstance(digest.get("markets") or [], list):
                problem = "the feed answered with something else than its list of markets"  # (U304: poe.ninja is asked instead)
                break
            if not digest.get("markets"):
                if hour == self.last_hour():  # not published yet: the hours before it are
                    continue
                problem = f"the feed has nothing for {time.strftime('%d %b %H:%M', time.localtime(hour))}"
                break
            write_atomic(self.dir / f"{hour}.json", json.dumps(compact(digest)))
            fetched += 1
        for hour in self.held():
            if hour < self.last_hour() - KEEP_HOURS * HOUR:
                (self.dir / f"{hour}.json").unlink(missing_ok=True)
        return {"fetched": fetched, "problem": problem}

    def _get(self, hour: int) -> dict:
        request = urllib.request.Request(f"{API}/{hour}", headers={
            "User-Agent": self.user_agent, "Accept": "application/json", "Accept-Encoding": "gzip"})
        with (self.opener or urllib.request.urlopen)(request, timeout=TIMEOUT_SECONDS) as response:
            raw = response.read()
        return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)

    def traded(self, league: str) -> tuple[dict[str, Traded], float | None]:
        """({good's game id: Traded}, when the newest hour read ended), ({}, None) with nothing on disk for the league.
        The HOURS up to the newest one held; a good not traded in those, on the KEEP_HOURS."""
        held = self.held()
        key = (league, tuple(held))
        if self._read[0] == key:
            return self._read[1]
        hours = {}
        for hour in held:
            if hour <= held[-1] - KEEP_HOURS * HOUR:
                continue
            try:
                hours[hour] = json.loads((self.dir / f"{hour}.json").read_text(encoding="utf-8")).get(league) or {}
            except (OSError, ValueError):
                continue
        hours = {hour: goods for hour, goods in hours.items() if goods}
        if not hours:
            return {}, None
        newest = max(hours)
        recent = pooled([goods for hour, goods in hours.items() if hour > newest - HOURS * HOUR])
        older = pooled(list(hours.values()))
        out = {good: Traded(*older[good], KEEP_HOURS) for good in older}
        out.update({good: Traded(*recent[good], HOURS) for good in recent})
        self._read = (key, (out, float(newest + HOUR)))
        return self._read[1]
