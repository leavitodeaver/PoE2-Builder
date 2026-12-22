"""Prices from poe.ninja's documented PoE2 economy API, cached locally. Values are in divine orbs.

Only the economy endpoints are used: poe.ninja doesn't allow third-party use of its build or
character data. Upstream overviews refresh about hourly, so the cache refreshes at most hourly,
sends ETags, and spaces requests out. Set POE2_BUILDER_CONTACT to add a contact to the
User-Agent, as poe.ninja asks.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from builder.data import DATA_ROOT

API = "https://poe.ninja/poe2/api/economy"
EXCHANGE_TYPES = [
    "Currency", "Fragments", "Abyss", "UncutGems", "LineageSupportGems", "Essences", "SoulCores",
    "Idols", "Runes", "Ritual", "Expedition", "Delirium", "Breach", "Verisium",
]
UNIQUE_TYPES = ["UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueFlasks", "UniqueCharms", "UniqueJewels"]
MAX_AGE_SECONDS = 3600
LEAGUES_MAX_AGE_SECONDS = 24 * 3600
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

    @property
    def confidence(self) -> str:
        return confidence(self.listings)


class PriceTable:
    def __init__(self, league: str, exchange: dict[str, Price], uniques: dict[str, list[Price]], fetched_at: float,
                 currency: dict[str, float] | None = None, warnings: list[str] | None = None) -> None:
        self.league = league
        self.warnings = list(warnings or [])  # what the result says about these prices (PriceFeed.league_warnings)
        self.exchange = exchange
        self.uniques = uniques
        self.fetched_at = fetched_at
        # Divines per unit by poe.ninja's currency id, which is the trade site's ("exalted", "chaos", ...)
        self.currency = currency or {}

    def unique(self, name: str) -> Price | None:
        """The most-listed uncorrupted copy: a representative price, not the cheapest outlier."""
        lines = self.uniques.get(name) or []
        candidates = [p for p in lines if not p.corrupted] or lines
        return max(candidates, key=lambda p: p.listings or 0, default=None)

    def item(self, name: str) -> Price | None:
        return self.exchange.get(name)


class PriceFeed:
    def __init__(self, cache_dir: Path | None = None) -> None:
        self.cache_dir = cache_dir or DATA_ROOT / "prices"
        contact = os.environ.get("POE2_BUILDER_CONTACT")
        self.user_agent = "poe2-builder/0.1 (personal build optimizer; single-user local tool" + (f"; {contact})" if contact else ")")

    # Network ------------------------------------------------------------------------------

    def _fetch(self, url: str, cache_file: Path, max_age: float, force: bool) -> tuple[dict | list, str]:
        """Return (payload, status) where status is 'cached', 'not-modified' or 'fetched'."""
        cached = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else None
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
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps({"fetched_at": time.time(), "etag": etag, "url": url, "payload": payload}), encoding="utf-8")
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

    def refresh(self, league: str, force: bool = False) -> dict[str, str]:
        statuses = {}
        quoted = urllib.parse.quote(league)
        for kind, types, path in (
            ("exchange", EXCHANGE_TYPES, "exchange/current/overview"),
            ("uniques", UNIQUE_TYPES, "stash/current/item/overview"),
        ):
            for type_name in types:
                url = f"{API}/{path}?league={quoted}&type={type_name}"
                cache_file = self.cache_dir / league / kind / f"{type_name}.json"
                try:
                    _, status = self._fetch(url, cache_file, MAX_AGE_SECONDS, force)
                except (urllib.error.URLError, TimeoutError) as error:
                    status = f"failed ({error}); {'using cache' if cache_file.exists() else 'no cache'}"
                statuses[type_name] = status
                if status in ("fetched", "not-modified"):
                    time.sleep(REQUEST_SPACING_SECONDS)
        return statuses

    # Reading -------------------------------------------------------------------------------

    def table(self, league: str | None = None, refresh: bool = True) -> PriceTable:
        league = league or self.default_league()
        if refresh:
            self.refresh(league)
        exchange: dict[str, Price] = {}
        uniques: dict[str, list[Price]] = {}
        currency: dict[str, float] = {"divine": 1.0}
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
        for type_name in UNIQUE_TYPES:
            cache_file = self.cache_dir / league / "uniques" / f"{type_name}.json"
            if not cache_file.exists():
                continue
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            oldest = min(oldest, cached["fetched_at"])
            for line in cached["payload"].get("lines", []):
                price = Price(line["name"], line["primaryValue"], line.get("listingCount"), type_name,
                              line.get("baseType"), line.get("variant"), bool(line.get("corrupted")))
                uniques.setdefault(price.name, []).append(price)
        warnings = self.league_warnings(league, bool(exchange or uniques))
        return PriceTable(league, exchange, uniques, oldest, currency, warnings)
