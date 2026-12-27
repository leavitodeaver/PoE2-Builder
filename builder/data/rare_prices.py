"""The rare price model (PLAN.md §7): what a rare with these affixes costs, in divines.

    log(price) = base[slot] + sum over affixes of factor[tier] + stack * max(0, tier-1 affixes - 2)

(tier 1 = best, 4 = "4 or lower"). The stack term is there because the market is convex: on
2026-10-24 rares with one or two tier-1 affixes sold at the 1-Exalted floor while a 4x T1 helmet
cost 19 divines, and the optimizer's 6x T1 gloves had no listings at all.

The uncalibrated defaults (a 0.02-divine rare, x4 per tier-1 affix, x1.8 tier 2, x1.25 tier 3,
x1.05 lower, x2 for the main weapon) are the prior. Calibration (builder/report/calibrate.py)
prices representative affix packages on the official trade site and fits the model by ridge
regression toward that prior, so a slot with little data stays near the prior and is labelled an
estimate. Every price has a floor: nothing is ever priced at 0.
"""

from __future__ import annotations

import json
import math
import os
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from builder.data import DATA_ROOT

CATEGORIES = ["weapon", "offhand", "helmet", "body", "gloves", "boots", "amulet", "ring", "belt", "jewel"]
TIERS = [1, 2, 3, 4]
PRIOR_BASE = 0.02
PRIOR_SLOT = {"weapon": 2.0}
PRIOR_TIER = {1: 4.0, 2: 1.8, 3: 1.25, 4: 1.05}
MIN_PRICE = 0.002  # divine (about an Exalted Orb): the floor for any rare
# Ridge strength toward the prior, in samples' worth: (sample noise / prior uncertainty)^2 in log
# space, with listings scattering about x2.7 around a package's price, base prices guessed within
# about x7 and tier factors within about x2.7
PRIOR_WEIGHT_BASE = 0.25
PRIOR_WEIGHT_TIER = 1.0
PRIOR_WEIGHT_STACK = 1.0
CALIBRATED_SAMPLES = 3  # samples a slot needs before its prices count as calibrated
FULL_SUPPORT = 5  # listings behind a sample for full weight; fewer weigh in proportion (two
# listings at 4,000 and 11,504 divines aren't a market price)
MODEL_FILE = "rare_model.json"
# (SEARCHB24; the manager's ruling 21:40, THE USER's market rule "trust the user over thin samples") POE2_SEARCH_THIN_SAMPLES=0
# drops samples backed by fewer than FULL_SUPPORT listings from the fit when the model is loaded (refit from the file's
# samples_detail; no new trade lookups). Why: ONE 5xT1 Biostatic Ring asked at 7,752 div on 2 listings set the stacking
# factor to x16.32 per top-tier line past two, which priced a rare wand at 276K div (COV80) and a 40-div budget's whole
# spend on one weapon (bt6). Every rare price moves with it, so it is OFF ("1", the samples kept) until gated.
SWITCH_THIN_SAMPLES = "POE2_SEARCH_THIN_SAMPLES"


def thin_samples_kept() -> bool:
    """POE2_SEARCH_THIN_SAMPLES: "1" (the default) keeps thin samples in the fit; "0" drops them (read at call time)."""
    return os.environ.get(SWITCH_THIN_SAMPLES, "1").strip() != "0"
# (BUILDTEST8 F9, 11 Dec) The ceiling on any rare's estimate. The fit is log-linear with a convex stack term, fitted on 1-3
# samples a slot; extrapolated to six top-tier lines it priced a rare crossbow at 3,289,234 divines (BUILDTEST7 bt8:
# weapon base 0.091 x T1 3.17^6 x stack 13.77^4, Forbidden Rites' model; the only bound was exp(20)). THE USER's rule:
# never fail on joke prices. So no estimate exceeds CEILING_FACTOR x the dearest well-listed trade sample (at least
# FULL_SUPPORT listings: a lone listing is no market price), and never less than CEILING_MIN. Both numbers are a LABELLED
# ASSUMPTION (LOW): how far above the dearest price seen a rare can sell is the market's call and no sample gives it;
# the shopping list says so on a capped item. Forbidden Rites: the dearest is a [1, 1, 1] ring at 173 div (546 listed),
# so the ceiling is 1,730 div
CEILING_FACTOR = 10.0
CEILING_MIN = 1000.0  # divines
# (R10 REL6; AUDIT97 A67-337, the manager 16 Dec 06:22) The fit only KNOWS rares like its samples: a rare with more
# tier-1 lines (or more tier-1 + tier-2 lines) than any well-listed priced sample is an extrapolation of the convex
# market, and the 13 Dec check found such rares priced x5-100 too low. Its label says so (RarePriceModel.extrapolated)
# until samples cover it; the league line says which rares (prices.PriceFeed.league_warnings).
# (R10 REL6, the manager 16 Dec 06:22) A sample priced at 1 Exalted or less is CENSORED: sellers of common rares pile
# up at 1 Exalted (7 of 19 samples on 16 Dec sat exactly there; cheaper currencies exist, e.g. a Regal at 0.0025 div,
# but few list in them), so the package is worth AT MOST that: the fit only pulls a prediction above it down to it,
# never a lower one up (a one-sided hinge, fitted by iterating the active set). Calibration marks it ("censored").
CENSOR_ITERATIONS = 50
# Crafting a rare jewel (0.5): the materials, priced from poe.ninja's exchange by these names
CRAFT_MATERIALS = ("Chaos Orb", "Exalted Orb", "Divine Orb", "Potent Liquid Contempt", "Potent Liquid Ferocity",
                   "Omen of Sinistral Erasure", "Omen of Dextral Erasure")
BASE_MODS = 2  # mods the jewel bought to craft from already has: the two hardest to roll
# A sum of chaos spams is skewed: about the 25th and 90th percentiles of the random part, as
# multiples of its expected cost
LUCKY, UNLUCKY = 0.4, 2.3


def category(slot: str) -> str:
    """Model category for an equipment slot ("Ring 2", "Jewel 26725", "Weapon 1", ...)."""
    if " Jewel Socket " in slot:  # (JEWEL1) a jewel in an item's socket: PoB's "Body Armour Jewel Socket 1", ...
        return "jewel"
    if slot.startswith("Weapon 1"):
        return "weapon"
    if slot.startswith("Weapon 2"):
        return "offhand"
    if slot.startswith("Ring"):
        return "ring"
    if slot.startswith("Jewel"):
        return "jewel"
    return {"Helmet": "helmet", "Body Armour": "body", "Gloves": "gloves", "Boots": "boots",
            "Amulet": "amulet", "Belt": "belt"}.get(slot, "helmet")


def tier_bucket(tier: int) -> int:
    return min(max(int(tier), 1), 4)


def prior() -> dict:
    return {"base": {c: math.log(PRIOR_BASE * PRIOR_SLOT.get(c, 1.0)) for c in CATEGORIES},
            "tier": {str(t): math.log(PRIOR_TIER[t]) for t in TIERS}, "stack": {"t1": 0.0}}


def tiers_in_order(factors: dict) -> bool:
    """(PRICE1) Whether no tier's factor is above a better tier's (log factors by tier, as RarePriceModel.params)."""
    found = [factors[str(t)] for t in TIERS]
    return all(better >= worse - 1e-9 for better, worse in zip(found, found[1:]))


def stacked(tiers: list[int]) -> int:
    """Tier-1 affixes beyond the second."""
    return max(0, sum(1 for t in tiers if tier_bucket(t) == 1) - 2)


def jewel_craft(affixes, materials: dict[str, float], base_price: Callable[[list], float],
                roll: float = 0.7) -> dict | None:
    """The expected cost of crafting this rare jewel from a bought one, step by step (the 0.5 method
    the guides describe, PLAN.md Phase 5 findings), or None without material prices or mod odds.

    `affixes` need .type, .crafted, .lines, .ranged, .odds (the mod's share of the spawn weight among
    all the base's mods: a Chaos Orb's chance on an open jewel) and .side_odds (among its own kind:
    the chance once the other side is locked). `base_price` prices the bought jewel's mods; `roll` is
    the modeled roll, which the Divine Orb line aims for (not in the total, like every rare's price,
    which is for any roll within the tiers)."""
    standard = [a for a in affixes if not a.crafted]
    effect = next((a for a in affixes if a.crafted), None)
    if any(materials.get(m) is None for m in CRAFT_MATERIALS) or not standard \
            or not all(getattr(a, "odds", 0) > 0 for a in standard):
        return None
    boosted = None if effect is None else ("Prefix" if effect.type == "Suffix" else "Suffix")
    keep = sorted([a for a in standard if a.type == boosted] if boosted else standard, key=lambda a: a.odds)[:BASE_MODS]
    rest = [a for a in standard if a not in keep]
    steps: list[dict] = []

    def add(step: str, item: str, count: float, random: bool = True) -> None:
        if count > 0:
            steps.append({"step": step, "item": item, "count": round(count, 1), "each": materials[item],
                          "cost": count * materials[item], "random": random})

    if effect is None:
        add(f"roll the other {len(rest)} mod{'s' if len(rest) != 1 else ''}", "Chaos Orb", sum(1 / a.odds for a in rest))
    else:
        kind = boosted.lower()
        third = [a for a in rest if a.type == boosted]
        other = [a for a in rest if a.type != boosted]
        add(f"open a third {kind} slot (a 50/50: about two tries)", "Exalted Orb", 2)
        add(f"open a third {kind} slot (a 50/50: about two tries)", "Potent Liquid Contempt", 2)
        if keep:  # a part-built jewel in the search may hold none of the boosted kind yet
            add(f"re-roll the {kind} a lost 50/50 removes", "Chaos Orb", statistics.mean(1 / a.odds for a in keep))
        add(f"roll the third {kind}", "Chaos Orb", sum(1 / a.odds for a in third))
        # "+1 Suffix Modifier allowed" is a prefix (Sinistral), "+1 Prefix ..." a suffix (Dextral)
        omen = "Omen of Sinistral Erasure" if boosted == "Suffix" else "Omen of Dextral Erasure"
        add(f"remove the +1 line, which locks the {kind}es", omen, 1, random=False)
        add(f"remove the +1 line, which locks the {kind}es", "Chaos Orb", 1, random=False)
        add("roll the " + ", ".join(a.lines[0] for a in other) if other else "", "Chaos Orb",
            sum(1 / a.side_odds for a in other))
        add(f"add the effect line (a 50/50: about two tries)", "Potent Liquid Ferocity", 2)
        if other:
            add("re-roll what a lost 50/50 removes", "Chaos Orb", statistics.mean(1 / a.side_odds for a in other))
    base = base_price(keep)
    fixed = sum(s["cost"] for s in steps if not s["random"])
    random = sum(s["cost"] for s in steps if s["random"])
    total = base + fixed + random
    ranged = sum(1 for a in affixes if getattr(a, "ranged", False))
    hit = (1 - roll) ** ranged if ranged and roll < 1 else None
    return {"base": {"mods": [" / ".join(a.lines) for a in keep], "price": base}, "steps": steps,
            "total": total, "low": base + fixed + LUCKY * random, "high": base + fixed + UNLUCKY * random,
            "roll": roll, "roll_divines": round(1 / hit) if hit else None,
            "divine": materials["Divine Orb"]}


@dataclass
class RarePriceModel:
    params: dict = field(default_factory=prior)
    fitted_at: float | None = None  # None: uncalibrated
    league: str | None = None
    samples: dict = field(default_factory=dict)  # category -> samples used
    spread: float | None = None  # residual standard deviation (log space)
    materials: dict = field(default_factory=dict)  # crafting material prices (divine), from the payload
    top_price: float | None = None  # (F9) the dearest well-listed trade sample of the fit (divine); None: no samples
    # (REL6) the most tier-1 lines / tier-1 + tier-2 lines any well-listed priced sample had: {"t1": n, "top": m};
    # None: no samples (the unfitted prior, labelled uncalibrated anyway)
    covered: dict | None = None

    def extrapolated(self, tiers, slot: str | None = None) -> str | None:
        """(REL6, A67-337 / A67-361) Why a rare with these affix tiers lies beyond the samples OF ITS KIND (its slot's
        model category; every kind together when no slot is given), or None if they cover it: more tier-1 lines,
        tier-1/2 lines, or lines in all than any well-listed sample of that kind had."""
        if self.fitted_at is None or not tiers:
            return None
        cover = self.covered or {}
        kind = category(slot) if slot else None
        if kind is not None:
            cover = (cover.get("by_category") or {}).get(kind) or {}
        buckets = [tier_bucket(t) for t in tiers if t]
        found = {"t1": sum(1 for t in buckets if t == 1), "top": sum(1 for t in buckets if t <= 2), "lines": len(buckets)}
        words = {"t1": "tier-1 lines", "top": "tier-1/2 lines", "lines": "lines in all"}
        where = f"the {kind} trade samples" if kind else "the trade samples"
        for key in ("t1", "top", "lines"):
            if found[key] > cover.get(key, 0):
                return (f"{found[key]} {words[key]}; {where} have at most {cover.get(key, 0)}, so the price is an "
                        f"extrapolation and may be far too low: check the trade site")
        return None

    def ceiling(self) -> float | None:
        """(F9) The most any rare's estimate may be, in divines (None: no priced sample, e.g. the uncalibrated prior,
        whose stack factor is 1, so nothing explodes)."""
        return None if self.top_price is None else max(CEILING_MIN, CEILING_FACTOR * self.top_price)

    def capped(self, price: float | None) -> bool:
        """(F9) Whether a rare at this price sits at the ceiling."""
        cap = self.ceiling()
        return cap is not None and price is not None and price >= cap * 0.999

    def price(self, slot: str, affixes, craft: bool = True) -> float:
        """Price of a rare in this slot; `affixes` are objects with a `tier` (or tiers). A rare
        jewel's price may be its crafting cost (see `jewel`)."""
        if craft and category(slot) == "jewel" and self.materials:
            return self.jewel(slot, affixes)["price"]
        tiers = [affix if isinstance(affix, int) else affix.tier for affix in affixes]
        log_price = self.params["base"].get(category(slot), self.params["base"]["helmet"])
        log_price += sum(self.params["tier"][str(tier_bucket(t))] for t in tiers)
        # Only tier 1s of groups with lower tiers are scarce (a jewel's single-tier mods aren't)
        tops = sum(1 for a in affixes if a.top) if all(hasattr(a, "top") for a in affixes) else None
        stack = max(0, tops - 2) if tops is not None else stacked(tiers)
        log_price += self.params.get("stack", {}).get("t1", 0.0) * stack
        price = math.exp(min(log_price, 20.0))
        if (cap := self.ceiling()) is not None:
            price = min(price, cap)
        return max(MIN_PRICE, price)

    def jewel(self, slot: str, affixes, roll: float = 0.7) -> dict:
        """A rare jewel's budget price and what it rests on. A crafted jewel (4 + the effect line)
        always takes the crafting estimate (JEWEL2); a plain one the cheaper of the market model and
        crafting (JEWEL1)."""
        market = self.price(slot, affixes, craft=False)
        craft = jewel_craft(affixes, self.materials, lambda keep: self.price(slot, keep, craft=False), roll)
        if craft is None:
            return {"price": market, "basis": "market", "market": market, "craft": None}
        crafted = any(getattr(a, "crafted", False) for a in affixes)
        if crafted:
            # (JEWEL2, the manager's 23 Nov 19:12 ruling on COV54's sample, POE2T8021) The crafted shape (4 + the effect
            # line) always takes its craft route, however many jewel samples the model has: the market term has no term for
            # the shape (fit() credits five top-tier lines with a stacking bonus price() never gives jewels), so COV54's
            # trial fit priced a ~375 div ask at 0.735 div. Asks for the shape: median 375 div (160-800, 6 packages;
            # asking prices, 35 of 36 listings with a Desecrated mod; COV54's jewel_samples.json): shown beside, not used
            return {"price": max(MIN_PRICE, craft["total"]), "basis": "crafting", "market": market, "craft": craft}
        if self.samples.get("jewel", 0) < CALIBRATED_SAMPLES and market < craft["total"]:
            # (JEWEL1, the user 23 Nov: "it thinks a jewel can only have two mods that increase damage?") A plain jewel's
            # craft estimate Chaos-spams every chosen mod from scratch (1 / its spawn odds: ~58 Chaos, ~5.7 div a mod), but
            # finished plain jewels sell far below that (trade, Forbidden Rites, 23 Nov, instant buyout: 3 of "increased
            # Spell / Elemental Damage / Critical Spell Damage Bonus" from 0.4-0.5 div, 1,310 listed; 3 of the Oracle's
            # ailment-magnitude family from 0.7 / 10 / 35 div, 16 listed; scratch/jewel1/jewel_market_plain.json). So with
            # thin jewel samples a plain jewel costs the cheaper of the two. A crafted one (4 + the effect line) keeps the
            # craft route: its ~52 div sits inside what such jewels sell for (35-100 div for 2 of a family, 580 for 3 of 3)
            return {"price": max(MIN_PRICE, market), "basis": "market", "market": market, "craft": craft}
        if self.samples.get("jewel", 0) < CALIBRATED_SAMPLES or craft["total"] < market:
            return {"price": max(MIN_PRICE, craft["total"]), "basis": "crafting", "market": market, "craft": craft}
        return {"price": market, "basis": "market", "market": market, "craft": craft}

    def confidence(self, slot: str, price: float | None = None, tiers=None) -> str:
        """`tiers` (REL6): the rare's affix tiers when known (the shopping list); a rare beyond the samples says so."""
        if self.capped(price):  # (F9) say plainly that this price is the ceiling, not a market price
            return (f"capped at {self.ceiling():,.0f} divine: the model's estimate for this many top-tier affixes ran "
                    f"past {CEILING_FACTOR:g}x the dearest trade sample ({self.top_price:,.4g} divine), so the real "
                    f"price is a guess: check the trade site")
        if self.fitted_at is None:
            return "estimate (uncalibrated)"
        if (why := self.extrapolated(tiers, slot)) is not None:
            return f"estimate (extrapolated: {why})"
        count = self.samples.get(category(slot), 0)
        date = datetime.fromtimestamp(self.fitted_at).strftime("%Y-%m-%d")
        if count < CALIBRATED_SAMPLES:
            return f"estimate (thin data: {count} trade sample{'' if count == 1 else 's'}, {date})"
        return f"calibrated {date} ({count} trade samples)"

    def describe(self) -> dict:
        thin = [c for c in CATEGORIES if self.samples.get(c, 0) < CALIBRATED_SAMPLES]
        return {"fitted_at": self.fitted_at, "league": self.league, "samples": self.samples,
                "total_samples": sum(self.samples.values()), "spread": self.spread, "covered": self.covered,
                "error_factor": round(math.exp(self.spread), 2) if self.spread is not None else None,
                "thin": thin if self.fitted_at else CATEGORIES,
                "tier_factors": {t: round(math.exp(v), 2) for t, v in self.params["tier"].items()},
                "stack_factor": round(math.exp(self.params.get("stack", {}).get("t1", 0.0)), 2),
                "base_prices": {c: round(math.exp(v), 4) for c, v in self.params["base"].items()}}

    # Storage ---------------------------------------------------------------------------------

    def payload(self) -> dict:
        return {"params": self.params, "fitted_at": self.fitted_at, "league": self.league,
                "samples": self.samples, "spread": self.spread, "top_price": self.top_price, "covered": self.covered}

    @classmethod
    def from_payload(cls, payload: dict | None) -> "RarePriceModel":
        if not payload:
            return cls()
        detail = [s for s in payload.get("samples_detail") or [] if isinstance(s, dict)]
        top = payload.get("top_price")
        if top is None and detail:  # (F9) a model saved before top_price: its stored samples
            top = top_price(detail)
        cover = payload.get("covered")
        if (cover is None or "by_category" not in cover) and payload.get("fitted_at"):
            cover = covered(detail)  # (REL6) a model saved before (per-kind) coverage: its samples, or none
        return cls(payload["params"], payload.get("fitted_at"), payload.get("league"),
                   dict(payload.get("samples") or {}), payload.get("spread"), top_price=top, covered=cover)

    @classmethod
    def load(cls, league: str | None, folder: Path | None = None) -> "RarePriceModel":
        """`folder`: a price folder of its own (PRICE1: PriceFeed.table reads the model beside its lists)."""
        path = (folder or DATA_ROOT / "prices") / (league or "") / MODEL_FILE
        if league and path.exists():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                if not thin_samples_kept() and payload.get("samples_detail"):  # (SEARCHB24: the thin samples dropped)
                    return fit(payload["samples_detail"], league, payload.get("fitted_at"), min_listed=FULL_SUPPORT)
                if payload.get("samples_detail") and not tiers_in_order(payload["params"]["tier"]):
                    # (PRICE1: a model saved before the fit kept the tiers' order is fitted again from its own samples)
                    return fit(payload["samples_detail"], league, payload.get("fitted_at"))
                return cls.from_payload(payload)
            except (ValueError, KeyError, OSError):
                pass
        return cls(league=league)

    def save(self, extra: dict | None = None) -> None:
        path = DATA_ROOT / "prices" / (self.league or "") / MODEL_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**self.payload(), **(extra or {})}, indent=1), encoding="utf-8")


# The model this process prices rares with: set from the payload when a search Context is created
# (each worker holds one Context at a time, builder.search.context.context_for)
_active = RarePriceModel()


def use(model: RarePriceModel) -> None:
    global _active
    _active = model


def active() -> RarePriceModel:
    return _active


def top_price(samples: list[dict]) -> float | None:
    """(F9) The dearest priced sample backed by at least FULL_SUPPORT listings (a sample with no count counts as full);
    with none such, the dearest priced sample at all; None with no priced sample."""
    priced = [s for s in samples if s.get("price") and s["price"] > 0 and s.get("tiers")]
    full = [s["price"] for s in priced if (s.get("listed") or FULL_SUPPORT) >= FULL_SUPPORT]
    return max(full or [s["price"] for s in priced], default=None)


def covered(samples: list[dict]) -> dict:
    """(REL6, A67-337 / A67-361) The most tier-1, tier-1 + tier-2 and total lines of any priced sample backed by at least
    FULL_SUPPORT listings (a sample with no count counts as full; a thin one covers nothing: one listing is no market),
    over all samples and per model category ("by_category")."""
    full = [s for s in samples if s.get("price") and s["price"] > 0 and s.get("tiers")
            and (s.get("listed") or FULL_SUPPORT) >= FULL_SUPPORT]

    def most(group: list[dict]) -> dict:
        buckets = [[tier_bucket(t) for t in s["tiers"]] for s in group]
        return {"t1": max((sum(1 for t in b if t == 1) for b in buckets), default=0),
                "top": max((sum(1 for t in b if t <= 2) for b in buckets), default=0),
                "lines": max((len(b) for b in buckets), default=0)}

    kinds = sorted({s.get("category") for s in full if s.get("category")})
    return {**most(full), "by_category": {k: most([s for s in full if s.get("category") == k]) for k in kinds}}


def fit(samples: list[dict], league: str | None = None, now: float | None = None, min_listed: int = 0) -> RarePriceModel:
    """Fit the model to priced packages: [{"category", "tiers": [1, 2, ...], "price": divine,
    "listed": listings found, "censored": priced at the site's minimum}]. Weighted ridge regression in log space toward
    the prior; unpriced samples are ignored, and a sample backed by few listings counts less (or, with `min_listed`, a
    sample known to have fewer listings than that not at all: SEARCHB24). (REL6) A censored sample is an upper bound:
    it counts only while the fit predicts above it (iterated to a fixed active set, CENSOR_ITERATIONS at most).
    (PRICE1; the manager 27 Dec 01:10) A better tier never costs less than a worse one: 27 Dec's fit had tier 3 at x0.49
    a line and tier 4, which no sample held, at the prior's x1.05, so a rare got CHEAPER by a better roll. When the free
    fit breaks that order, neighbouring tiers share one factor: the best fit among those that keep the order."""
    usable = [s for s in samples if s.get("price") and s["price"] > 0 and s.get("tiers")
              and not (min_listed and s.get("listed") is not None and s["listed"] < min_listed)]
    names = [("base", c) for c in CATEGORIES] + [("tier", str(t)) for t in TIERS] + [("stack", "t1")]
    index = {name: i for i, name in enumerate(names)}
    start = prior()
    theta0 = [start[kind][key] for kind, key in names]
    weights = [PRIOR_WEIGHT_BASE] * len(CATEGORIES) + [PRIOR_WEIGHT_TIER] * len(TIERS) + [PRIOR_WEIGHT_STACK]
    size = len(names)
    rows = []  # (x, y, weight, censored)
    for sample in usable:
        x = [0.0] * size
        x[index[("base", sample["category"])]] = 1.0
        for tier in sample["tiers"]:
            x[index[("tier", str(tier_bucket(tier)))]] += 1.0
        x[index[("stack", "t1")]] = stacked(sample["tiers"])
        rows.append((x, math.log(sample["price"]), min(1.0, (sample.get("listed") or FULL_SUPPORT) / FULL_SUPPORT),
                     bool(sample.get("censored"))))

    def solve_for(active: list[tuple], ties: tuple = ()) -> list[float]:
        # Normal equations (X'X + L) theta = X'y + L theta0; `ties`: (i, j) pairs that share one value, j's row and
        # column added to i's
        a = [[0.0] * size for _ in range(size)]
        b = [0.0] * size
        for x, y, w, _ in active:
            for i in range(size):
                if x[i]:
                    b[i] += w * x[i] * y
                    for j in range(size):
                        a[i][j] += w * x[i] * x[j]
        for i in range(size):
            a[i][i] += weights[i]
            b[i] += weights[i] * theta0[i]
        if not ties:
            return solve(a, b)
        into = list(range(size))
        for i, j in ties:  # (from tier 1 down, so i's own leader is known)
            into[j] = into[i]
        own = [i for i in range(size) if into[i] == i]
        place = {i: n for n, i in enumerate(own)}
        small, right = [[0.0] * len(own) for _ in own], [0.0] * len(own)
        for i in range(size):
            right[place[into[i]]] += b[i]
            for j in range(size):
                small[place[into[i]]][place[into[j]]] += a[i][j]
        found = solve(small, right)
        return [found[place[into[i]]] for i in range(size)]

    def predict(x: list[float], theta: list[float]) -> float:
        return sum(xi * ti for xi, ti in zip(x, theta))

    def objective(theta: list[float]) -> float:
        # plain samples: squared error; censored: squared excess over the bound only; ridge toward the prior
        loss = 0.0
        for x, y, w, cens in rows:
            r = predict(x, theta) - y
            loss += w * (max(0.0, r) if cens else r) ** 2
        return loss + sum(l * (t - t0) ** 2 for l, t, t0 in zip(weights, theta, theta0))

    # (REL6) The censored objective is convex: Newton steps on the active set (censored samples predicted above their
    # bound), each step halved until the objective falls, so it can't cycle; without censored samples it is one step
    def settled(ties: tuple = ()) -> list[float]:
        theta = solve_for(rows, ties)
        for _ in range(CENSOR_ITERATIONS):
            target = solve_for([r for r in rows if not r[3] or predict(r[0], theta) > r[1]], ties)
            step, before = 1.0, objective(theta)
            while step > 1e-6 and objective([t + step * (n - t) for t, n in zip(theta, target)]) > before + 1e-15:
                step /= 2
            new = [t + step * (n - t) for t, n in zip(theta, target)]
            done = all(abs(p - q) < 1e-10 for p, q in zip(new, theta))
            theta = new
            if done:
                break
        return theta

    steps = [(index[("tier", str(better))], index[("tier", str(worse))]) for better, worse in zip(TIERS, TIERS[1:])]

    def in_order(theta: list[float]) -> bool:
        return all(theta[i] >= theta[j] - 1e-12 for i, j in steps)

    theta = settled()
    if not in_order(theta):  # (PRICE1: every way of tying neighbours, 7; all tied always keeps the order)
        ways = [settled(tuple(s for n, s in enumerate(steps) if which >> n & 1)) for which in range(1, 2 ** len(steps))]
        theta = min((way for way in ways if in_order(way)), key=objective)
    params = {"base": {}, "tier": {}, "stack": {}}
    for (kind, key), value in zip(names, theta):
        params[kind][key] = value
    spread = None
    if len(rows) >= 2:  # (a censored sample predicted below its bound is no error)
        residuals = [(w, 0.0 if c and predict(x, theta) <= y else y - predict(x, theta)) for x, y, w, c in rows]
        spread = math.sqrt(sum(w * r * r for w, r in residuals) / sum(w for w, _ in residuals))
    counts: dict[str, int] = {}
    for sample in usable:
        counts[sample["category"]] = counts.get(sample["category"], 0) + 1
    return RarePriceModel(params, now or time.time(), league, counts, spread, top_price=top_price(usable),
                          covered=covered(usable))


def solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting (the system is small and well-conditioned)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col and m[r][col]:
                factor = m[r][col] / m[col][col]
                for c in range(col, n + 1):
                    m[r][c] -= factor * m[col][c]
    return [m[i][n] / m[i][i] for i in range(n)]
