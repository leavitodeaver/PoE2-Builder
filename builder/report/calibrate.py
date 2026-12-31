"""Rare price calibration (PLAN.md §7): a job the user starts from the web page.

It prices a small, fixed set of representative affix packages on the official trade site, one
search and one fetch each, at the pace the site's rate limits allow (builder/data/trade.py), then
fits the rare price model (builder/data/rare_prices.py) and stores it with the fit date and the
samples it used. Packages come from the rares the latest optimizer result asked for (what the
optimizer actually buys) and a generic set per slot (life, resistances, damage, speed).

THE USER's small-batch rule (28 Nov; builder/data/trade.py): at most BATCH_MAX searches + fetches a batch, one batch
an hour. A job bigger than one batch (MAX_SEARCHES packages are up to two requests each) is split across hours: when
its batch is full it waits, cancellable and saying so on the page, until the next batch may start, and goes on from
the package it was on (the searches already made answer from the cache). A 429 / 403 ends the job for good: the model
isn't changed, and the priced answers stay cached for SAMPLE_MAX_AGE, so a later start reuses them.

A package's price is the median of the five cheapest instant-buyout listings that have every one
of its affixes at or above its tier's floor: what buying that package costs today. Searches with
no listings are kept in the report but not fitted.
"""

from __future__ import annotations

import json
import math
import statistics
import threading
import time
from pathlib import Path

from builder.data import DATA_ROOT, GameData, rare_prices
from builder.data.rules import rules
from builder.data.trade import BATCH_MAX, Cancelled, RateLimited, TradeClient, TradeError, TradeStopped
from builder.report.shopping import ladder, listing_divines, ranked_affixes, shopping_list, trade_category, trade_filters

MAX_SEARCHES = 30  # (REL6: 24 -> 30 for GENERIC_TOP; up to 60 requests = three of THE USER's hourly batches)
LISTINGS = 10  # fetched per search (one fetch request)
CHEAPEST = 5  # the price is the median of this many cheapest
STATUS = "securable"  # instant buyout: listed prices are real prices
SAMPLE_MAX_AGE = 6 * 3600  # a rerun within this reuses the same searches instead of repeating them
# (slot, base type or base name, affix groups per package); groups a base can't roll are skipped,
# so a renamed group after a patch costs a sample, not the job
GENERIC = [
    ("Helmet", "Helmet", [["IncreasedLife", "ColdResistance", "FireResistance"], ["IncreasedLife", "LightningResistance"]]),
    ("Body Armour", "Body Armour", [["IncreasedLife", "BaseSpirit"], ["IncreasedLife", "FireResistance", "ColdResistance"]]),
    ("Gloves", "Gloves", [["IncreasedLife", "IncreasedAttackSpeed"], ["PhysicalDamage", "IncreasedLife", "LightningResistance"]]),
    ("Boots", "Boots", [["MovementVelocity", "IncreasedLife"], ["MovementVelocity", "IncreasedLife", "FireResistance", "ColdResistance"]]),
    ("Amulet", "Amulet", [["IncreasedLife", "CriticalStrikeMultiplier"], ["AllAttributes", "IncreasedLife", "ColdResistance"]]),
    ("Ring 1", "Ring", [["IncreasedLife", "FireResistance", "LightningResistance"], ["PhysicalDamage", "IncreasedAccuracy"]]),
    ("Belt", "Belt", [["IncreasedLife", "ColdResistance", "LightningResistance"], ["IncreasedLife", "StunThreshold"]]),
    ("Weapon 1", "Bow", [["LocalPhysicalDamagePercent", "LocalPhysicalDamage"],
                         ["LocalPhysicalDamagePercent", "LocalIncreasedAttackSpeed", "LocalCriticalStrikeMultiplier"]]),
    ("Weapon 2", "Shield", [["IncreasedLife", "FireResistance"], ["IncreasedLife", "AllResistances", "StunThreshold"]]),
    ("Jewel", "Emerald", [["AttackCriticalStrikeMultiplier", "IncreasedAttackSpeed"],
                          ["AttackDamage", "AttackCriticalStrikeChance", "IncreasedAccuracyPercent"]]),
]
# Tier of each affix in a package, by position; varied so the fit can tell tiers apart
PATTERNS = [[2, 2, 2, 2], [1, 2, 3, 3], [1, 1, 2, 2], [3, 3, 3, 3]]
# (R10 REL6; AUDIT97 A67-337, the manager 16 Dec 06:22) Rares with 3-4 tier-1 lines: GENERIC's patterns hold at most two,
# so the model's stacking term (log-price per tier-1 line past two) had no sample and the dearest rares, the ones top
# builds buy, were extrapolated. One package per slot, every line at tier 1, priced after both GENERIC sets (so a short
# run still covers every slot first); 4 lines on boots and rings, 3 elsewhere.
GENERIC_TOP = [
    ("Helmet", "Helmet", ["IncreasedLife", "ColdResistance", "FireResistance"]),
    ("Body Armour", "Body Armour", ["IncreasedLife", "FireResistance", "ColdResistance"]),
    ("Gloves", "Gloves", ["IncreasedLife", "IncreasedAttackSpeed", "PhysicalDamage"]),
    ("Boots", "Boots", ["MovementVelocity", "IncreasedLife", "FireResistance", "ColdResistance"]),
    ("Amulet", "Amulet", ["IncreasedLife", "CriticalStrikeMultiplier", "AllAttributes"]),
    ("Ring 1", "Ring", ["IncreasedLife", "FireResistance", "LightningResistance", "ColdResistance"]),
    ("Belt", "Belt", ["IncreasedLife", "ColdResistance", "LightningResistance"]),
    ("Weapon 1", "Bow", ["LocalPhysicalDamagePercent", "LocalPhysicalDamage", "LocalIncreasedAttackSpeed"]),
    ("Weapon 2", "Shield", ["IncreasedLife", "FireResistance", "AllResistances"]),
    ("Jewel", "Emerald", ["AttackDamage", "AttackCriticalStrikeChance", "IncreasedAccuracyPercent"]),
]


def generic_packages(data: GameData, stats: dict) -> list[dict]:
    top = [(slot, kind, [groups], [1] * len(groups)) for slot, kind, groups in GENERIC_TOP]
    sets = [(slot, kind, group_lists, None) for slot, kind, group_lists in GENERIC] + top
    packages = []
    for slot_index, (slot, kind, group_lists, fixed) in enumerate(sets):
        # Bases the game drops as normal items (not ones only uniques use: builder/data/rules.py)
        bases = [b for b in data.bases if (b["type"] == kind or b["name"] == kind) and rules().normal_base_ok(b)]
        if not bases:
            continue
        base = max(bases, key=lambda b: (b.get("req") or {}).get("level") or 0)
        pool = "Jewel" if base["type"] == "Jewel" else "Item"
        by_group: dict[str, list[tuple[dict, int]]] = {}
        for mod, tier in ranked_affixes(data, base["name"], pool):
            by_group.setdefault(mod["group"], []).append((mod, tier))
        for k, groups in enumerate(group_lists):
            pattern = fixed or PATTERNS[(slot_index + k) % len(PATTERNS)]
            if fixed:
                k = 2  # (REL6) GENERIC_TOP after both GENERIC sets
            affixes = []
            for i, group in enumerate(groups):
                mods = sorted(by_group.get(group) or [], key=lambda m: m[1])
                if not mods:
                    continue
                mod, tier = mods[min(pattern[i % len(pattern)], len(mods)) - 1]
                filters = trade_filters(mod, 0.5, stats)
                if filters:
                    affixes.append({"text": " / ".join(mod_text(mod)), "tier": tier, "searchable": True, "trade": filters})
            if len(affixes) >= 2:
                packages.append((k, slot_index, package(slot, base, affixes, "generic")))
    # Every slot's first package before any slot's second, so a short run still covers every slot
    return [p for _, _, p in sorted(packages, key=lambda x: (x[0], x[1]))]


def mod_text(mod: dict) -> list[str]:
    return [mod[key] for key in sorted((k for k in mod if k.isdigit()), key=int)]


def package(slot: str, base: dict, affixes: list[dict], source: str) -> dict:
    return {"slot": slot, "kind": "rare", "name": f"Rare {base['type']}", "base": base["name"], "type": base["type"],
            "category": trade_category(base), "model_category": rare_prices.category(slot), "affixes": affixes,
            "source": source}


def result_packages(data: GameData, stats: dict, results_dir: Path | None = None) -> list[dict]:
    """The rares in the newest saved optimizer result that has any."""
    folder = results_dir or DATA_ROOT / "results"
    for path in sorted(folder.glob("*.json"), reverse=True) if folder.exists() else []:
        try:
            result = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if not any(g.get("rare") for g in (result.get("gear") or {}).values()):
            continue
        shopping = shopping_list(result, data, {}, stats)
        found = []
        for entry in shopping["items"]:
            if entry["kind"] == "rare" and sum(1 for a in entry["affixes"] if a.get("searchable")) >= 1:
                found.append({**entry, "source": f"result {path.name}"})
        return found
    return []


def choose(packages: list[dict], limit: int, per_category: int = 2) -> list[dict]:
    """Distinct packages, alternating result rares (at most `per_category` per slot category) and
    generic ones, at most `limit`."""
    seen, chosen, taken = set(), [], {}
    from_results = [p for p in packages if p["source"] != "generic"]
    generic = [p for p in packages if p["source"] == "generic"]
    order = []
    for i in range(max(len(from_results), len(generic))):
        order += from_results[i:i + 1] + generic[i:i + 1]
    for p in order:
        key = (p["model_category"], tuple(sorted((f["id"], f["floor"]) for a in p["affixes"] for f in a.get("trade") or [])))
        if key in seen or (p["source"] != "generic" and taken.get(p["model_category"], 0) >= per_category):
            continue
        seen.add(key)
        if p["source"] != "generic":
            taken[p["model_category"]] = taken.get(p["model_category"], 0) + 1
        chosen.append(p)
        if len(chosen) >= limit:
            break
    return chosen


listing_price = listing_divines


def censored(price: float | None, rates: dict[str, float]) -> bool:
    """(REL6, the manager 16 Dec 06:22) A package priced at 1 Exalted or less: the market's floor, an upper bound on its
    worth, not its price (rare_prices.fit). False without an Exalted rate."""
    floor = rates.get("exalted")
    return bool(price and floor and price <= floor * (1 + 1e-6))


class Calibration:
    """One calibration job at a time, in a background thread; `status` is what the page shows."""

    def __init__(self, client: TradeClient, feed, data: GameData) -> None:
        self.client = client
        self.feed = feed
        self.data = data
        self.status: dict = {"state": "idle"}
        self.cancel = False
        self.lock = threading.Lock()
        self.sleep = time.sleep  # (SEARCHC10) the waits between batches; tests replace it

    def start(self, league: str, limit: int = MAX_SEARCHES) -> dict:
        with self.lock:
            if self.status.get("state") == "running":
                raise RuntimeError("a calibration is already running")
            self.cancel = False
            self.status = {"state": "running", "league": league, "done": 0, "total": 0, "started": time.time(),
                           "message": "Choosing packages"}
        threading.Thread(target=self._run, args=(league, limit), daemon=True).start()
        return self.status

    def _wait(self, seconds: float) -> None:
        self.status["message"] = f"Waiting {seconds:.0f}s for the trade site's rate limit"

    def _run(self, league: str, limit: int) -> None:
        status = self.status
        try:
            rates = self.feed.table(league, refresh=False).currency
            stats = self.client.stats()
            packages = choose(result_packages(self.data, stats) + generic_packages(self.data, stats), limit)
            status["total"] = len(packages)
            # (SEARCHC10) up to a search + a fetch a package: the batches THE USER's rule splits it into
            status.update(batch=1, batches=max(1, math.ceil(2 * len(packages) / BATCH_MAX)))
            samples = []
            status["samples"] = samples
            for p in packages:
                status["message"] = (f"Searching: {p['slot']} with {len(p['affixes'])} affixes "
                                     f"(batch {status['batch']} of about {status['batches']})")
                samples.append(self.price(league, p, rates))
                status["done"] += 1
            model = rare_prices.fit(samples, league)
            model.save({"samples_detail": samples})
            status.update(state="done", finished=time.time(), model=model.describe(),
                          message=f"Fitted on {model.describe()['total_samples']} priced packages "
                                  f"of {len(samples)} searched", samples=samples)
        except Cancelled:
            status.update(state="cancelled", finished=time.time(), message="Cancelled; the model wasn't changed")
        except TradeStopped as stop:  # (SEARCHC10) GGG slowed us down: a full stop, never retried
            status.update(state="stopped", finished=time.time(),
                          message=f"Stopped after {status['done']} of {status['total']} packages: {stop}. The model "
                                  f"wasn't changed; the answers so far stay cached {SAMPLE_MAX_AGE // 3600} h, so "
                                  f"starting again later reuses them")
        except Exception as error:  # reported on the page; the old model stays
            status.update(state="error", finished=time.time(), message=f"Stopped: {error}")

    def _hold(self, until: float, why: str) -> None:
        """(SEARCHC10) Wait (cancellable) until `until` on the limiter's clock, saying why and when on the page."""
        clock = self.client.limiter.clock
        self.status["next_batch_at"] = until
        while clock() < until:
            if self.cancel:
                raise Cancelled("cancelled")
            left = until - clock()
            self.status["message"] = (f"{why}; {self.status['done']} of {self.status['total']} packages priced; "
                                      f"going on at {time.strftime('%H:%M', time.localtime(until))} "
                                      f"(in {left / 60:.0f} min)")
            self.sleep(min(left, 30.0))
        self.status.pop("next_batch_at", None)

    def _call(self, fn, *args, **kwargs):
        """(SEARCHC10) A search or fetch under THE USER's caps: a full batch waits for the next one (an hour after it
        began), a spent hour or another process's batch waits its stated time; GGG's stop (kind "ggg") goes up."""
        while True:
            try:
                return fn(*args, **kwargs)
            except TradeStopped as stop:
                if stop.final:  # (GGG's stop, or the site only answers a browser: FIX1, U323)
                    raise
                if stop.kind == "batch_full":
                    until = self.client.next_batch_at()
                    self.client.new_batch()
                    self.status["batch"] = self.status.get("batch", 1) + 1
                    self.status["batches"] = max(self.status.get("batches", 1), self.status["batch"])
                    why = f"Batch {self.status['batch'] - 1} done ({BATCH_MAX} requests, THE USER's one batch an hour)"
                else:
                    until = self.client.limiter.clock() + max(stop.wait, 1.0)
                    why = f"Waiting: {stop}"
                self._hold(until, why)

    def price(self, league: str, p: dict, rates: dict[str, float]) -> dict:
        label, query = ladder(p, status=STATUS)[1]  # each affix at its tier's floor
        wait = {"on_wait": self._wait, "cancel": lambda: self.cancel, "even": True}
        sample = {"slot": p["slot"], "category": p["model_category"], "base": p["base"], "source": p["source"],
                  "tiers": [a["tier"] for a in p["affixes"] if a.get("searchable")],
                  "affixes": [a["text"] for a in p["affixes"] if a.get("searchable")], "price": None}
        for attempt in range(3):
            try:
                answer = self._call(self.client.search, league, query, max_age=SAMPLE_MAX_AGE, **wait)
                break
            except (Cancelled, TradeStopped):
                raise
            except RateLimited as error:  # the site asked for a pause: wait it out, then retry this package
                self.status["message"] = f"The trade site asked for a {error.wait:.0f}s pause; waiting"
            except TradeError as error:
                return {**sample, "error": str(error)}
        else:
            return {**sample, "error": "rate limited three times"}
        sample.update(listed=answer["total"], url=answer["url"])
        if not answer["total"]:
            return sample
        listings = self._call(self.client.fetch, answer["result"][:LISTINGS], answer["id"], max_age=SAMPLE_MAX_AGE,
                              **wait)
        prices = sorted(x for x in (listing_price(l, rates) for l in listings) if x)
        if prices:
            sample.update(price=statistics.median(prices[:CHEAPEST]), cheapest=prices[:CHEAPEST])
            sample["censored"] = censored(sample["price"], rates)
        return sample
