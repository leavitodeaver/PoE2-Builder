"""Prices, cached locally, in divine orbs: uniques from poe.ninja's documented PoE2 economy API, everything traded on the
Currency Exchange (currency, runes, soul cores, gems, essences, ...) from GGG's public feed of real trades
(builder/data/exchange_feed.py), with poe.ninja's exchange lists for what nobody traded there.

Only the economy endpoints are used: poe.ninja doesn't allow third-party use of its build or
character data. Upstream overviews refresh about hourly, so the cache refreshes at most hourly,
sends ETags, and spaces requests out. Set POE2_BUILDER_CONTACT to add a contact to the
User-Agent, as poe.ninja asks.

FRESH WITHOUT A BUTTON (PRICE1; THE USER, 26 Dec 2026: "the tool needs to be able to look up prices on the fly"): prices
had changed only when someone pressed 'Refresh prices'; they stood 13 days while the middle unique fell to x0.07.
freshen() asks in the background for what has grown old (the exchange: an hour; the lists: a day), when the tool starts,
when the page opens and before a search. Nothing runs on a timer. Without a net the old prices stay, with their age said
(PriceTable.origin). The official trade site isn't asked here: a user's click does that (builder/data/trade.py).
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from builder.data import DATA_ROOT, exchange_feed, liveness

API = "https://poe.ninja/poe2/api/economy"
EXCHANGE_TYPES = [
    "Currency", "Fragments", "Abyss", "UncutGems", "LineageSupportGems", "Essences", "SoulCores",
    "Idols", "Runes", "Ritual", "Expedition", "Delirium", "Breach", "Verisium",
]
UNIQUE_TYPES = ["UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueFlasks", "UniqueCharms", "UniqueJewels"]
MAX_AGE_SECONDS = 3600
LEAGUES_MAX_AGE_SECONDS = 24 * 3600
# (PRICE1) what freshen() lets grow old: the lists a day; the exchange an hour (GGG's feed has a new file each hour; if it
# can't be had, poe.ninja's currency list, which every price in another currency hangs on)
LISTS_MAX_AGE_SECONDS = 24 * 3600
OLD_SECONDS = 3 * 24 * 3600  # older than this is said in red (the manager, 26 Dec: U294)
RETRY_SECONDS = 300  # freshen() asks at most this often, whatever came of the last time (no net; an hour not out yet)
SEARCH_WAIT_SECONDS = 25  # how long a search waits for a refresh that is under way before it goes on with the old prices
SWITCH_REFRESH = "POE2_PRICE_REFRESH"  # "0": freshen() asks nobody (the tests; a comparison that needs one frozen table)
REQUEST_SPACING_SECONDS = 0.5
# The league the search prices on when a request names none (the manager, 18 Nov 14:50): an explicit setting, not
# poe.ninja's first listed league. default_league() took the first non-hardcore, non-Standard league poe.ninja listed,
# and poe.ninja lists the event league "Forbidden Rites" before the challenge league "Runes of Aldur", so builds were
# priced on that economy without anyone choosing it. The manager's ruling (18 Nov 17:50): the default stays "Forbidden
# Rites" (the 0.5.5 event league; today's behaviour: the only local price cache, and the rare price model was fitted on
# it, 24 Oct), now as an explicit setting said in every result; "Runes of Aldur" (the 0.5.0 challenge league) has no
# local prices or fitted model yet. The user decides which to use. POE2_LEAGUE overrides it (the page and a request's
# `league` field choose per run).
# (R10 REL4, 13 Dec 2026; RELEASE_DAY.md step 6) SWITCHED to 1.0's softcore trade league: poe.ninja's league list
# (fetched 13 Dec 16:29 CST) gives its exact id "Conquerors of Wraeclast" (release_league_id) and no longer lists
# Forbidden Rites (it ended 7 Dec). Forbidden Rites' cache and fitted rare model stay on disk, for a request naming it.
DEFAULT_LEAGUE = "Conquerors of Wraeclast"
# (R10 REL1; THE USER, 8 Dec 2026, card: price league "Conquerors trade (Recommended)", from 11 Dec) 1.0's challenge
# league (1.0.0 line 26 "### Conquerors of Wraeclast League"), softcore trade.
RELEASE_LEAGUE = "Conquerors of Wraeclast"
# (R10 REL4) The league the code's FIXED trade samples were taken on, until RELEASE_DAY step 4 re-fits them (planned
# ~16-18 Dec, once the 1.0 economy settles): jewels.VERSION_FLOORS / ADORNED_ROLLS (23 Nov), influence.MARKET_SAMPLES
# (19 Nov), shopping.CRAFTED_JEWEL_ASK (23 Nov). A result priced on any other league says so (league_warnings). The
# rare price model, corruption-enchant and unique-version prices are stored per league (data/prices/<league>/), so a
# league without them is already said ("isn't fitted") or falls back to the feed, never to Forbidden Rites' files.
SAMPLES_LEAGUE = "Forbidden Rites"
SAMPLES_NOTE = (f"some fixed trade samples were taken on '{SAMPLES_LEAGUE}' (Nov 2026), not on this league: jewel "
                "version floors (Voices' sockets, The Adorned's rolls), influence-mod rune prices and the finished "
                "crafted-jewel asking price; they are re-fitted once the 1.0 economy settles")
# (REL6, RELEASE_DAY step 6 step 4, 16 Dec 2026) Re-fitted on 1.0's league: under the 1.0 rules the fixed samples are
# Conquerors of Wraeclast's (jewels.VERSION_FLOORS_10 / ADORNED_ROLLS_10, influence.MARKET_SAMPLES_10; the 0.5 crafted-
# jewel ask isn't shown under 1.0: shopping.jewel_prices). The 0.5 rules keep Forbidden Rites' samples and note above.
SAMPLES_LEAGUE_10 = RELEASE_LEAGUE
SAMPLES_NOTE_10 = (f"some fixed trade samples were taken on '{SAMPLES_LEAGUE_10}' (16 Dec 2026), not on this league: "
                   "jewel version floors (Voices' sockets, The Adorned's rolls) and influence-mod rune prices")


def samples_league() -> str:
    """(REL6) The league the fixed trade samples of the active rules were taken on."""
    from builder import rules10
    return SAMPLES_LEAGUE_10 if rules10.on() else SAMPLES_LEAGUE


def samples_note() -> str:
    from builder import rules10
    return SAMPLES_NOTE_10 if rules10.on() else SAMPLES_NOTE
# (R10 REL4, the manager 13 Dec 16:39) Rares on 1.0's league before its re-fit. One trade batch (13 Dec 16:42-16:49 CST,
# 18 requests; scratch/rel4/rare_check.py / rare_check.json): 10 calibrate.GENERIC packages (3-4 affixes, tiers 1-3),
# 8 priced (instant buyout, median of the 5 cheapest). Against those, the UNFITTED default parameters were off by a
# median x3.47 (signed: too low, median x0.29); Forbidden Rites' fitted model converted by the two leagues' exalted rates
# (x3.93) by x10.05 (too low, x0.10). So the interim is the unfitted default (what a league without a fitted model
# already uses: no code change to the prices), labelled here. Per sample (live / default): helmet 0.092 / 0.117, body
# armour 0.69 / 0.58, gloves 0.046 / 0.039, boots 1.80 / 0.21, ring 0.46 / 0.18, belt 13.0 / 0.58 (11 listed), amulet
# 0.85 / 0.18 (2 listed), bow 25.0 / 0.23 (1 listed). LOW confidence: 8 samples, day-3 asking prices.
# (R10 REL6, RELEASE_DAY step 6 step 4) RE-FITTED 16 Dec 03:04-05:08 CST: the calibrate job's 19 GENERIC packages (two
# hourly batches, 39 requests, no 429; scratch/rel6/refit.py, samples.json), saved as data/prices/Conquerors of
# Wraeclast/rare_model.json, so this line no longer shows there (it shows only while a league has no model). Fit vs the
# live prices: median x2.65 off, unbiased (signed x1.04), worst x6.1; the default had been x6.24 off and x3.6 too HIGH
# on common rares (plain 2-line rares now sell at the 1-Exalted floor). Each slot has 2 samples (thin, labelled so);
# no sample has 3+ tier-1 lines, so the stack term stays at its prior (x1).
# (REL6 run 2, AUDIT97 A67-337, the manager 06:22) That model priced 3-4 x tier-1 rares a median x7.9 too LOW, so: 9 more
# packages with 3-4 tier-1 lines (calibrate.GENERIC_TOP; 06:30-06:35, 17 requests, no 429; samples_run1.json = run 1),
# floor-priced samples fitted as upper bounds (rare_prices: censored), re-fitted and saved 06:42 (27 priced, 7 censored).
# Fit vs live: multi-T1 (8) median x1.76 off (signed x0.79), the rest (19) x2.12 (x0.96); stack x2.21 per tier-1 line
# past two. The samples cover up to 4 tier-1 lines (4 tier-1/2): a rare beyond that is labelled an extrapolation on its
# item, and the league line says so (extrapolation_line), in place of this blanket one.
INTERIM_RARES = {RELEASE_LEAGUE: (
    "rares are priced with the unfitted default parameters: interim, until the re-fit (a 13 Dec check of 8 trade "
    "samples: typically within x3.5 of the asking price, and mostly TOO LOW, up to x20-100 on items with several "
    "tier-1/2 lines such as a belt or a bow; closer than Forbidden Rites' model, which was x10 off)")}
_NOT_SOFTCORE_TRADE = ("hc ", "hardcore", "ssf", "solo self-found", "ruthless")


def extrapolation_line(model_path) -> str | None:
    """(R10 REL6; AUDIT97 A67-337, the manager 16 Dec 06:22) The targeted successor of INTERIM_RARES once a league has a
    fitted rare model: which rares the model's trade samples don't cover (more tier-1, or tier-1 + tier-2, lines than any
    well-listed sample); each such rare's own label says so too (RarePriceModel.confidence). None: unreadable model."""
    from builder.data import rare_prices
    try:
        model = rare_prices.RarePriceModel.from_payload(json.loads(model_path.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if model.fitted_at is None:
        return None
    cover = model.covered or {}
    return (f"the rare price model's trade samples cover rares with at most {cover.get('t1', 0)} tier-1 lines "
            f"({cover.get('top', 0)} tier-1/2 lines, {cover.get('lines', 0)} lines in all), fewer for some item kinds: a "
            "rare beyond the samples of its kind is an extrapolation, labelled on its item and in the Budget check, and "
            "may be priced far too low (check the trade site)")


def release_league_id(leagues: list[dict], name: str = RELEASE_LEAGUE) -> str | None:
    """poe.ninja's exact id of the softcore trade version of `name` (1.0's league) in its league list, or None while
    it isn't listed: an entry whose id or name holds `name`, and no Hardcore / HC / SSF / Ruthless word."""
    want = name.casefold()
    for league in leagues:
        ident = str(league.get("id") or "")
        label = f"{ident} {league.get('name') or ''}".casefold()
        if want in label and not any(word in f" {label}" for word in _NOT_SOFTCORE_TRADE):
            return ident
    return None
RARE_MODEL_FILE = "rare_model.json"  # (builder/data/rare_prices.MODEL_FILE: the rare price model fitted on a league)


def configured_league() -> str:
    """The league a request without one is priced on: POE2_LEAGUE, else DEFAULT_LEAGUE."""
    return os.environ.get("POE2_LEAGUE", "").strip() or DEFAULT_LEAGUE


def confidence(listings: int | None) -> str:
    if listings is None:
        return "unknown"
    return "high" if listings >= 20 else "medium" if listings >= 5 else "low"


@dataclass(frozen=True)
class Price:
    name: str
    divine: float
    listings: int | None
    category: str
    base: str | None = None
    variant: str | None = None
    corrupted: bool = False
    source: str = "poe.ninja"
    quiet: str | None = None  # (PRICE1) in words, when nobody traded this good in the last HOURS: what its price is then

    @property
    def confidence(self) -> str:
        return confidence(self.listings)


def named(prices: dict, name: str):
    """What `prices` holds under `name`, or under the same name written with or without accents (FIX1, U331: the lists write
    "Mórrigan's Insight", "Oisín's Oath" and "Mjölner" as the game does, Path of Building "Morrigan's Insight", "Oisin's
    Oath" and "Mjolner", so those read as having no price and were never offered). None if neither is there."""
    found = prices.get(name)
    if found is None:
        bare = liveness.plain(name)
        found = next((v for n, v in prices.items() if not (n.isascii() and name.isascii()) and liveness.plain(n) == bare), None)
    return found


class PriceTable:
    """Every price a search may use, as one set. (PRICE1; the manager, 27 Dec 2026: "a run should be handed ONE set of
    prices, uniques, exchange and rares together") `beside` holds what a run used to read from the shared folder itself,
    whatever table it was given: the rare price formula, the unique versions' and the corruption enchants' trade prices,
    read with the lists from the same folder. None (a table made by hand, or saved before this): the shared folder's."""

    origin: dict = {}  # (class defaults: a table pickled before these fields still reads)
    beside: dict | None = None

    def __init__(self, league: str, exchange: dict[str, Price], uniques: dict[str, list[Price]], fetched_at: float,
                 currency: dict[str, float] | None = None, warnings: list[str] | None = None,
                 origin: dict | None = None, beside: dict | None = None) -> None:
        self.league = league
        self.beside = beside
        self.origin = origin or {}  # (PRICE1) where the prices are from and from when (PriceFeed.origin)
        self.warnings = list(warnings or [])  # what the result says about these prices (PriceFeed.league_warnings)
        self.exchange = exchange
        self.uniques = uniques
        self.fetched_at = fetched_at
        # Divines per unit by poe.ninja's currency id, which is the trade site's ("exalted", "chaos", ...)
        self.currency = currency or {}

    def exchange_from(self) -> str:
        """(PRICE1) In words, for the shopping list: where a rune's, a gem's or a currency's price is from."""
        traded = (self.origin.get("exchange") or {}).get("source") == exchange_feed.SOURCE
        return "what it traded for on the game's exchange" if traded else "poe.ninja exchange"

    def exchange_quiet(self) -> dict[str, str]:
        """{good: in words, where its price is from} for goods nobody traded in the feed's last hours (the manager, 27 Dec:
        said in such a good's own price line; a busy hour's file may also lack a good, exchange_feed.py)."""
        quiet = {name: price.quiet for name, price in self.exchange.items() if price.quiet}
        return {**{liveness.plain(name): how for name, how in quiet.items()}, **quiet}  # (FIX1, U331: and PoB's spelling)

    def unique(self, name: str) -> Price | None:
        """The most-listed uncorrupted copy: a representative price, not the cheapest outlier."""
        lines = named(self.uniques, name) or []
        candidates = [p for p in lines if not p.corrupted] or lines
        return max(candidates, key=lambda p: p.listings or 0, default=None)

    def item(self, name: str) -> Price | None:
        return named(self.exchange, name)


class PriceFeed:
    def __init__(self, cache_dir: Path | None = None) -> None:
        self.cache_dir = cache_dir or DATA_ROOT / "prices"
        contact = os.environ.get("POE2_BUILDER_CONTACT")
        self.user_agent = "poe2-builder/0.1 (personal build optimizer; single-user local tool" + (f"; {contact})" if contact else ")")
        self.exchange = exchange_feed.ExchangeFeed(self.cache_dir, self.user_agent)
        self._freshening: dict[str, threading.Thread] = {}  # league -> the refresh under way
        self._tried: dict[str, float] = {}  # league -> when its last refresh of this kind ended
        self._freshen_lock = threading.Lock()

    # Network ------------------------------------------------------------------------------

    def _fetch(self, url: str, cache_file: Path, max_age: float, force: bool) -> tuple[dict | list, str]:
        """Return (payload, status) where status is 'cached', 'not-modified' or 'fetched'."""
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else None
            cached = cached if isinstance(cached, dict) and {"fetched_at", "payload"} <= cached.keys() else None
        except ValueError:  # (U302) a file cut off by an older version of the tool: asked for again as if it weren't there
            cached = None
        if cached and not force and time.time() - cached["fetched_at"] < max_age:
            return cached["payload"], "cached"
        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        if cached and cached.get("etag"):
            headers["If-None-Match"] = cached["etag"]
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
                etag = response.headers.get("ETag")
                status = "fetched"
        except urllib.error.HTTPError as error:
            if error.code != 304 or not cached:
                raise
            payload, etag, status = cached["payload"], cached.get("etag"), "not-modified"
        # (PRICE1: whole or not at all, now that a refresh runs while a search or the page reads)
        exchange_feed.write_atomic(cache_file, json.dumps({"fetched_at": time.time(), "etag": etag, "url": url, "payload": payload}))
        return payload, status

    def leagues(self, force: bool = False) -> list[dict]:
        payload, _ = self._fetch(f"{API}/leagues", self.cache_dir / "leagues.json", LEAGUES_MAX_AGE_SECONDS, force)
        return payload

    def default_league(self) -> str:
        """The configured league (configured_league): never poe.ninja's first listed one, which was an event league."""
        return configured_league()

    def listed_leagues(self) -> list[str] | None:
        """The league ids of the CACHED poe.ninja list (no request of its own), None when none is cached."""
        try:
            cached = json.loads((self.cache_dir / "leagues.json").read_text(encoding="utf-8"))
            return [entry["id"] for entry in cached["payload"]]
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def league_warnings(self, league: str, priced: bool) -> list[str]:
        """What a result priced on `league` must say: the league missing from poe.ninja's list, no local prices for it
        (`priced` False: nothing cached), or no rare price model fitted on it (the default parameters price rares)."""
        out = []
        listed = self.listed_leagues()  # (the cached list only: pricing a run makes no request of its own)
        if listed is None:
            out.append(f"poe.ninja's league list isn't cached: '{league}' not checked")
        elif league not in listed:
            out.append(f"'{league}' isn't in poe.ninja's league list ({', '.join(listed)}): its prices may be missing "
                       "or stale")
        if not priced:
            out.append(f"no local poe.ninja prices for '{league}': uniques, gems and currency are unpriced (fetch them: "
                       f"python -m builder.data prices \"{league}\")")
        model_path = self.cache_dir / league / RARE_MODEL_FILE
        if not model_path.exists():
            out.append(f"the rare price model isn't fitted on '{league}': "
                       + INTERIM_RARES.get(league, "rares are priced with its default parameters"))
        elif (line := extrapolation_line(model_path)) is not None:
            out.append(line)
        if league != samples_league():
            out.append(samples_note())
        return out

    def _lists(self, league: str) -> list[tuple[str, Path, str]]:
        """(type, cache file, url) for each of poe.ninja's lists of a league."""
        quoted = urllib.parse.quote(league)
        return [(name, self.cache_dir / league / kind / f"{name}.json", f"{API}/{path}?league={quoted}&type={name}")
                for kind, types, path in (("exchange", EXCHANGE_TYPES, "exchange/current/overview"),
                                          ("uniques", UNIQUE_TYPES, "stash/current/item/overview")) for name in types]

    def refresh(self, league: str, force: bool = False, max_age: float = MAX_AGE_SECONDS,
                currency_age: float | None = None) -> dict[str, str]:
        """Ask for everything older than `max_age` (`force`: for everything), at each source's pace; poe.ninja's currency
        list from `currency_age` on if GGG's feed couldn't be had. What came of each, by name."""
        got = self.exchange.refresh()
        statuses = {"GGG exchange": f"failed ({got['problem']}); using what is on disk" if got["problem"]
                    else f"fetched {got['fetched']} hour(s)" if got["fetched"] else "cached"}
        for name, cache_file, url in self._lists(league):
            age = currency_age if name == "Currency" and got["problem"] and currency_age is not None else max_age
            try:
                _, status = self._fetch(url, cache_file, age, force)
            except (OSError, ValueError) as error:  # (URLError and a timeout are OSErrors; ValueError: a cut-off answer)
                status = f"failed ({error}); {'using cache' if cache_file.exists() else 'no cache'}"
            statuses[name] = status
            if status in ("fetched", "not-modified"):
                time.sleep(REQUEST_SPACING_SECONDS)
        return statuses

    # Fresh without a button (PRICE1) ----------------------------------------------------------

    def old(self, league: str) -> bool:
        """Whether something about this league has grown old (see LISTS_MAX_AGE_SECONDS)."""
        if self.exchange.missing():
            return True
        now = time.time()
        for _, cache_file, _ in self._lists(league):
            try:
                if now - json.loads(cache_file.read_text(encoding="utf-8"))["fetched_at"] > LISTS_MAX_AGE_SECONDS:
                    return True
            except (OSError, ValueError, KeyError):
                return True
        return False

    def freshening(self, league: str) -> bool:
        thread = self._freshening.get(league)
        return thread is not None and thread.is_alive()

    def freshen(self, league: str | None = None, wait: float = 0.0) -> bool:
        """Refresh in the background what has grown old, one refresh a league at a time; `wait`: stay at most this many
        seconds for it. True when none is under way any more. It doesn't raise: old prices are better than no search."""
        league = league or self.default_league()
        if os.environ.get(SWITCH_REFRESH, "").strip() == "0":
            return True
        with self._freshen_lock:
            if not self.freshening(league):
                if time.time() - self._tried.get(league, 0.0) < RETRY_SECONDS or not self.old(league):
                    return True
                self._freshening[league] = threading.Thread(target=self._freshen, args=(league,), daemon=True)
                self._freshening[league].start()
            thread = self._freshening[league]
        if wait > 0:
            thread.join(wait)
        return not thread.is_alive()

    def _freshen(self, league: str) -> None:
        try:
            self.refresh(league, max_age=LISTS_MAX_AGE_SECONDS, currency_age=MAX_AGE_SECONDS)
        except Exception as error:  # (a refresh nobody asked for must not be what stops the tool)
            print(f"prices: the refresh stopped ({type(error).__name__}: {error}); the old ones stay", flush=True)
        finally:
            self._tried[league] = time.time()

    # Reading -------------------------------------------------------------------------------

    def table(self, league: str | None = None, refresh: bool = True) -> PriceTable:
        league = league or self.default_league()
        if refresh:
            self.refresh(league)
        exchange: dict[str, Price] = {}
        uniques: dict[str, list[Price]] = {}
        currency: dict[str, float] = {"divine": 1.0}
        units: dict[str, str] = {}  # the trade site's id of a currency -> its name
        oldest = time.time()
        for type_name in EXCHANGE_TYPES:
            cache_file = self.cache_dir / league / "exchange" / f"{type_name}.json"
            if not cache_file.exists():
                continue
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            oldest = min(oldest, cached["fetched_at"])
            payload = cached["payload"]
            names = {item["id"]: item["name"] for item in payload.get("items", [])}
            for line in payload.get("lines", []):
                name = names.get(line["id"], line["id"])
                exchange[name] = Price(name, line["primaryValue"], None, type_name)
                if type_name == "Currency":
                    currency[line["id"]] = line["primaryValue"]
                    units[line["id"]] = name
        listed_at = oldest if exchange else None
        traded, traded_at = self.exchange_prices(league)
        # (PRICE1) what really traded beats poe.ninja's list, unless that is the newer by more than the feed's own span
        # (then someone refreshed the lists while the feed couldn't be had)
        if traded_at is not None and (listed_at is None or listed_at - traded_at < exchange_feed.HOURS * exchange_feed.HOUR):
            lately = f"no trade of it seen on the game's exchange in the last {exchange_feed.HOURS} hours"
            for name, good in traded.items():
                exchange[name] = Price(name, good.divine, None, exchange[name].category if name in exchange else "Exchange",
                                       source=exchange_feed.SOURCE, quiet=None if good.hours == exchange_feed.HOURS
                                       else f"what it traded for in the last {good.hours} hours ({lately})")
            for name in exchange.keys() - traded.keys() - {units.get("divine")}:  # (the Divine Orb is the unit: no price)
                exchange[name] = dataclasses.replace(exchange[name], quiet=f"poe.ninja exchange ({lately})")
            currency.update({unit: traded[name].divine for unit, name in units.items() if name in traded})
            oldest = min(oldest, traded_at)
        else:
            traded_at = None
        uniques_at = None
        for type_name in UNIQUE_TYPES:
            cache_file = self.cache_dir / league / "uniques" / f"{type_name}.json"
            if not cache_file.exists():
                continue
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            oldest = min(oldest, cached["fetched_at"])
            uniques_at = min(uniques_at or cached["fetched_at"], cached["fetched_at"])
            for line in cached["payload"].get("lines", []):
                price = Price(line["name"], line["primaryValue"], line.get("listingCount"), type_name,
                              line.get("baseType"), line.get("variant"), bool(line.get("corrupted")))
                uniques.setdefault(price.name, []).append(price)
        warnings = self.league_warnings(league, bool(exchange or uniques))
        beside = self.beside(league)
        origin = self.origin(league, exchange, uniques, uniques_at, traded_at, listed_at, beside)
        return PriceTable(league, exchange, uniques, oldest, currency, warnings, origin, beside)

    def beside(self, league: str) -> dict:
        """(PRICE1) The league's other prices from THIS feed's folder (PriceTable.beside)."""
        from builder.data import unique_versions
        from builder.data.rare_prices import RarePriceModel
        from builder.report import enchant_prices
        return {"rare_model": RarePriceModel.load(league, self.cache_dir).payload(),
                "unique_versions": unique_versions.load(league, self.cache_dir),
                "corrupt_enchants": enchant_prices.load(league, self.cache_dir)}

    def exchange_prices(self, league: str) -> tuple[dict[str, exchange_feed.Traded], float | None]:
        """({name: what it traded for on the game's exchange}, when the newest hour read ended)."""
        traded, at = self.exchange.traded(league)
        names = item_names() if traded else {}
        out: dict[str, exchange_feed.Traded] = {}
        for good, price in traded.items():
            name = names.get(good)
            if name and (name not in out or price.turnover > out[name].turnover):  # (two ids of one name: the traded one)
                out[name] = price
        return out, at if out else None

    def origin(self, league: str, exchange: dict[str, Price], uniques: dict[str, list[Price]], uniques_at: float | None,
               traded_at: float | None, listed_at: float | None, beside: dict) -> dict:
        """(PRICE1) What a result and the page say of these prices: each kind's source and time, the rare price formula's
        fit, and `stamp`, the same for two tables only if every price in them is (two searches compare on one stamp)."""
        model = beside["rare_model"]
        said = json.dumps([sorted((n, p.divine) for n, p in exchange.items()), beside,
                           sorted((n, p.divine, p.listings or 0, p.base or "", p.variant or "", p.corrupted)
                                  for n, copies in uniques.items() for p in copies)], sort_keys=True)
        return {"league": league, "read_at": time.time(), "old_after": OLD_SECONDS,
                "uniques": {"source": "poe.ninja", "at": uniques_at, "count": len(uniques)},
                "exchange": {"source": exchange_feed.SOURCE if traded_at is not None else "poe.ninja",
                             "at": traded_at if traded_at is not None else listed_at, "count": len(exchange),
                             "hours": exchange_feed.HOURS if traded_at is not None else None},
                "rares": {"source": "estimate", "at": model.get("fitted_at"),
                          "count": sum((model.get("samples") or {}).values())},
                "stamp": hashlib.sha256(said.encode("utf-8")).hexdigest()[:12]}


def item_names() -> dict[str, str]:
    """The game's own item id -> name (the live build's BaseItemTypes, builder/live_build.py), {} without the game's files."""
    from builder import live_build
    folder = live_build.game_dir(live_build.DATA, "BaseItemTypes")
    return _item_names(folder) if folder is not None else {}


@functools.lru_cache(maxsize=2)
def _item_names(folder: Path) -> dict[str, str]:
    rows = json.loads((folder / "tables" / "BaseItemTypes.json").read_text(encoding="utf-8"))
    return {row["Id"]: row["Name"] for row in rows if row.get("Id") and row.get("Name")}
