"""Corruption-enchant prices from the official trade site (SEARCHC8; THE USER, 28 Nov 2026: the tool should fetch trade
prices; the manager 28 Nov 01:27). A job the user starts (`python -m builder.report.enchant_prices`), never a timer.

For each (item class, damage enchant) in TARGETS: one search for instant-buyout Corrupted rares of that class carrying
the enchant, and one search per class for instant-buyout Corrupted rares of that class without it (the enchant filter
negated); one fetch of the cheapest LISTINGS each. A price is the median of the CHEAPEST cheapest listings in divines.
The enchant's market PREMIUM is enchanted - plain (at least 0): what the enchant adds at the cheap end of the market,
a LOW reading (the cheapest listings are mostly junk affixes; a rare with good affixes and the enchant may ask more),
stored with both listing counts so every use says its sample. A fixed, small number of requests: 2 x len(TARGETS) at
most (the plain searches are shared per class), paced and cached by builder.data.trade.TradeClient (GGG's rate-limit
headers). Checked 28 Nov 01:40: the search answers without a sign-in (rare gloves with the Lightning Penetration
enchant: 1,828 listed in Forbidden Rites).

Gear.corrupt_enchant_trial reads the result (payload "corrupt_enchant_prices") to price buying a copy with the enchant
beside crafting it by Vaal Orb tries."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

from builder.data import DATA_ROOT
from builder.data.trade import RateLimited, TradeClient, TradeError

FILE = "corrupt_enchants.json"
LISTINGS = 10
CHEAPEST = 5
MAX_AGE = 6 * 3600  # a rerun within this reuses the cached searches
# (trade category, mod id of PoB's Corruption pool, its trade stat hash): the damage enchants RESEARCH69 R69-7 ranks
# biggest (gloves Penetration, +1 melee, +1 Frenzy; ring / quiver damage, skill speed, crit; amulet +1 all skills; wand /
# staff +1 element spell levels, spell damage). Other enchants stay priced by their tries alone.
TARGETS = (
    ("armour.gloves", "CorruptionFirePenetration1", "2653955271"),
    ("armour.gloves", "CorruptionColdPenetration1", "3417711605"),
    ("armour.gloves", "CorruptionLightningPenetration1", "818778753"),
    ("armour.gloves", "CorruptionGlobalMeleeSkillGemsLevel1", "9187492"),
    ("armour.gloves", "CorruptionMaximumFrenzyCharges1", "4078695"),
    ("accessory.ring", "CorruptionAllDamage1", "2154246560"),
    ("accessory.ring", "CorruptionIncreasedSkillSpeed1", "970213192"),
    ("accessory.ring", "CorruptionCriticalStrikeMultiplier1", "3556824919"),
    ("accessory.amulet", "CorruptionGlobalSkillGemLevel1", "4283407333"),
    ("weapon.wand", "CorruptionGlobalFireSpellGemsLevel1", "591105508"),
    ("weapon.wand", "CorruptionGlobalColdSpellGemsLevel1", "2254480358"),
    ("weapon.wand", "CorruptionGlobalLightningSpellGemsLevel1", "1545858329"),
    ("weapon.wand", "CorruptionGlobalChaosSpellGemsLevel1", "4226189338"),
    ("weapon.staff", "CorruptionGlobalFireSpellGemsLevel1", "591105508"),
    ("weapon.staff", "CorruptionGlobalColdSpellGemsLevel1", "2254480358"),
    ("weapon.staff", "CorruptionGlobalLightningSpellGemsLevel1", "1545858329"),
    ("weapon.staff", "CorruptionGlobalChaosSpellGemsLevel1", "4226189338"),
)


def key(category: str, mod_id: str) -> str:
    return f"{category}|{mod_id}"


def trade_hash(mod: dict) -> str | None:
    """A Corruption-pool row's trade stat hash (PoB's tradeHashes), or None."""
    hashes = list((mod.get("tradeHashes") or {}).keys())
    return str(hashes[0]) if hashes else None


def query(category: str, stat: str | None, negate: str | None = None) -> dict:
    """Instant-buyout Corrupted rares of `category`, with the enchant `stat` (or without the enchant `negate`)."""
    stats = [{"type": "and", "filters": [{"id": f"enchant.stat_{stat}", "value": {"min": 1}}]}] if stat else \
        [{"type": "not", "filters": [{"id": f"enchant.stat_{negate}"}]}] if negate else [{"type": "and", "filters": []}]
    return {"query": {"status": {"option": "securable"}, "stats": stats,
                      "filters": {"type_filters": {"filters": {"rarity": {"option": "rare"},
                                                               "category": {"option": category}}},
                                  "misc_filters": {"filters": {"corrupted": {"option": "true"}}}}},
            "sort": {"price": "asc"}}


def listing_divines(listing: dict, rates: dict[str, float]) -> float | None:
    price = (listing.get("listing") or {}).get("price") or {}
    rate = rates.get(price.get("currency"))
    return float(price["amount"]) * rate if rate is not None and price.get("amount") else None


def sample(client, league: str, body: dict, rates: dict[str, float], wait: dict) -> dict:
    """{listed, price (divines, median of the cheapest) or None, cheapest, url} for one search + one fetch."""
    for _ in range(3):
        try:
            answer = client.search(league, body, max_age=MAX_AGE, **wait)
            break
        except RateLimited as stop:
            if getattr(stop, "final", False):  # (FIX1, U323: said as what it is, not as a pace)
                raise
            continue
    else:
        return {"listed": None, "price": None, "error": "rate limited three times"}
    out = {"listed": answer["total"], "price": None, "url": answer.get("url")}
    if answer["total"] and answer.get("result"):
        listings = client.fetch(answer["result"][:LISTINGS], answer["id"], max_age=MAX_AGE, **wait)
        prices = sorted(x for x in (listing_divines(l, rates) for l in listings) if x)
        if prices:
            out.update(price=statistics.median(prices[:CHEAPEST]), cheapest=prices[:CHEAPEST])
    return out


def calibrate(client, league: str, rates: dict[str, float], targets=TARGETS, wait: dict | None = None) -> dict:
    """{key: row} for every target: enchanted / plain samples and the premium (divines, at least 0) or None."""
    wait = wait or {}
    plain: dict[str, dict] = {}
    rows = {}
    for category, mod_id, stat in targets:
        if stat is None:
            rows[key(category, mod_id)] = {"category": category, "mod": mod_id, "error": "no trade stat hash"}
            continue
        try:
            enchanted = sample(client, league, query(category, stat), rates, wait)
            if category not in plain:
                plain[category] = sample(client, league, query(category, None, negate=stat), rates, wait)
        except TradeError as error:
            rows[key(category, mod_id)] = {"category": category, "mod": mod_id, "error": str(error)}
            continue
        base = plain[category]
        premium = None
        if enchanted.get("price") is not None and base.get("price") is not None:
            premium = max(0.0, enchanted["price"] - base["price"])
        rows[key(category, mod_id)] = {"category": category, "mod": mod_id, "enchanted": enchanted, "plain": base,
                                       "premium": premium}
    return rows


# (SEARCHC9; the manager 28 Nov 01:50: "the package-matched premium is the next step, as a small fixed job") The same
# enchant priced on rares that carry the slot's usual affix package, with and without it, so the premium is read on
# comparable items rather than junk at the cheap end. The package per trade category: calibrate.GENERIC's first package
# for that slot (gloves, ring, amulet), and for wands / staves (GENERIC has none) spell damage + cast speed (FIXUP10: the
# 1.0 data rolls the class's own spell damage group, WandMoreSpellDamage / StaffMoreSpellDamage, and weighs
# WeaponSpellDamage 0 on them: game-27464856 ModItem.lua, FIXUP9's known_failures row; so each class lists its candidates
# and the first whose groups all roll on a base is used, 0.5's group still first for 0.5 data); each affix
# at the floor of its PACKAGE_TIER-th best tier, any roll within it (a mid-good package: MEDIUM-LOW, a search setting).
# Both arms are Corrupted rares of the class; one plain search per class (shared). At most 2 x len(TARGETS) requests
# again, paced and cached by TradeClient. Stored as rows "package|<category>|<mod id>" beside the cheap-end rows.
PACKAGE_TIER = 3
SPELL_PACKAGE = ["WeaponSpellDamage", "IncreasedCastSpeed"]
SPELL_PACKAGES = {"weapon.wand": [SPELL_PACKAGE, ["WandMoreSpellDamage", "IncreasedCastSpeed"]],
                  "weapon.staff": [SPELL_PACKAGE, ["StaffMoreSpellDamage", "IncreasedCastSpeed"]]}
PACKAGE_SLOTS = {"armour.gloves": "Gloves", "accessory.ring": "Ring 1", "accessory.amulet": "Amulet"}
PACKAGE_KEY = "package"


def package_candidates(category: str) -> list[list[str]]:
    """The category's usual package as candidate group lists, in order (the note above); [] when it has none."""
    from builder.report.calibrate import GENERIC

    if category in SPELL_PACKAGES:
        return SPELL_PACKAGES[category]
    slot = PACKAGE_SLOTS.get(category)
    return next(([groups[0]] for s, _, groups in GENERIC if s == slot), [])


def package_groups(category: str) -> list[str] | None:
    """The affix groups of the category's first candidate package, or None."""
    return next(iter(package_candidates(category)), None)


def package_filters(data, category: str, stats: dict) -> tuple[list[dict], list[str]] | None:
    """(trade stat filters at each affix's tier floor, the affix texts) for the category's package on the highest-level
    normal base of that trade category that rolls every group; None when none does or a stat has no trade filter."""
    from builder.data.rules import rules
    from builder.report.calibrate import mod_text
    from builder.report.shopping import ranked_affixes, trade_category, trade_filters

    candidates = [g for g in package_candidates(category) if g]
    if not candidates:
        return None
    bases = sorted((b for b in data.bases if trade_category(b) == category and rules().normal_base_ok(b)),
                   key=lambda b: -((b.get("req") or {}).get("level") or 0))
    for base in bases:
        by_group: dict[str, list[tuple[dict, int]]] = {}
        for mod, tier in ranked_affixes(data, base["name"], "Item"):
            by_group.setdefault(mod["group"], []).append((mod, tier))
        groups = next((c for c in candidates if all(by_group.get(g) for g in c)), None)
        if groups is None:
            continue
        filters, texts = [], []
        for group in groups:
            mods = sorted(by_group[group], key=lambda m: m[1])
            mod, _ = mods[min(PACKAGE_TIER, len(mods)) - 1]
            found = trade_filters(mod, 0.0, stats)
            if not found:
                return None
            filters += [{"id": f["id"], "value": {"max": -f["floor"]} if f.get("invert") else {"min": f["floor"]}}
                        for f in found if f.get("floor") is not None]
            texts.append(" / ".join(mod_text(mod)))
        return filters, texts
    return None


def package_query(category: str, package: list[dict], stat: str | None, negate: str | None = None) -> dict:
    """query(), with the package's affix filters added to its stat groups."""
    body = query(category, stat, negate)
    body["query"]["stats"] = [{"type": "and", "filters": list(package)}] + \
        [g for g in body["query"]["stats"] if g.get("filters")]
    return body


def calibrate_packages(client, league: str, rates: dict[str, float], data, stats: dict, targets=TARGETS,
                       wait: dict | None = None) -> dict:
    """{"package|<category>|<mod>": row} for every target: the package-matched enchanted / plain samples and the
    premium (divines, at least 0) or None, with the package's affixes."""
    wait = wait or {}
    plain: dict[str, dict] = {}
    rows = {}
    for category, mod_id, stat in targets:
        k = f"{PACKAGE_KEY}|{key(category, mod_id)}"
        found = package_filters(data, category, stats)
        if found is None:
            rows[k] = {"category": category, "mod": mod_id, "error": "no package for this class"}
            continue
        filters, texts = found
        try:
            enchanted = sample(client, league, package_query(category, filters, stat), rates, wait)
            if category not in plain:
                plain[category] = sample(client, league, package_query(category, filters, None, negate=stat), rates, wait)
        except TradeError as error:
            rows[k] = {"category": category, "mod": mod_id, "package": texts, "error": str(error)}
            continue
        base = plain[category]
        premium = None
        if enchanted.get("price") is not None and base.get("price") is not None:
            premium = max(0.0, enchanted["price"] - base["price"])
        rows[k] = {"category": category, "mod": mod_id, "package": texts, "tier": PACKAGE_TIER, "enchanted": enchanted,
                   "plain": base, "premium": premium}
    return rows


# (SEARCHC9; RESEARCH71 R71-3, the manager 28 Nov) Glimpse of Chaos with one of its 8 special corruption enchants is a
# trade-priced upgrade (never a craft plan): one search for instant-buyout copies of the unique with each enchant, and
# one for copies with none of the 8 (a "not" group of all 8), the premium the difference. Rows "glimpse|<mod id>".
# The trade site's stat kind for these lines is taken as "enchant" like the rare corruption enchants (UNVERIFIED: a
# wrong kind returns 0 listings, which the row shows).
GLIMPSE = "Glimpse of Chaos"
GLIMPSE_BASE = "Tribal Mask"
GLIMPSE_KEY = "glimpse"


def glimpse_query(stat: str | None, none_of: list[str] = ()) -> dict:
    stats = [{"type": "and", "filters": [{"id": f"enchant.stat_{stat}", "value": {"min": 1}}]}] if stat else \
        [{"type": "not", "filters": [{"id": f"enchant.stat_{h}"} for h in none_of]}]
    return {"query": {"status": {"option": "securable"}, "name": GLIMPSE, "type": GLIMPSE_BASE, "stats": stats},
            "sort": {"price": "asc"}}


def calibrate_glimpse(client, league: str, rates: dict[str, float], mods: list[dict], wait: dict | None = None) -> dict:
    """{"glimpse|<mod id>": row} for each special corruption enchant (rares.special_corruption_enchants' rows)."""
    wait = wait or {}
    hashes = [(m["id"], trade_hash(m)) for m in mods]
    hashes = [(i, h) for i, h in hashes if h]
    rows = {}
    try:
        plain = sample(client, league, glimpse_query(None, [h for _, h in hashes]), rates, wait)
    except TradeError as error:
        return {f"{GLIMPSE_KEY}|{i}": {"mod": i, "error": str(error)} for i, _ in hashes}
    for mod_id, stat in hashes:
        try:
            enchanted = sample(client, league, glimpse_query(stat), rates, wait)
        except TradeError as error:
            rows[f"{GLIMPSE_KEY}|{mod_id}"] = {"mod": mod_id, "error": str(error)}
            break
        premium = None
        if enchanted.get("price") is not None and plain.get("price") is not None:
            premium = max(0.0, enchanted["price"] - plain["price"])
        rows[f"{GLIMPSE_KEY}|{mod_id}"] = {"mod": mod_id, "enchanted": enchanted, "plain": plain, "premium": premium}
    return rows


def path(league: str | None, folder: Path | None = None) -> Path:
    return (folder or DATA_ROOT / "prices") / (league or "") / FILE


def save(league: str, rows: dict) -> Path:
    out = path(league)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"league": league, "fetched_at": time.time(), "rows": rows}, indent=1), encoding="utf-8")
    return out


def load(league: str | None, folder: Path | None = None) -> dict:
    """{key: {premium, enchanted listed, plain listed, ...}} from the last job, {} when none was run. `folder`: a price
    folder of its own (PRICE1: PriceFeed.table), else the tool's."""
    p = path(league, folder)
    if not p.exists():
        return {}
    try:
        return (json.loads(p.read_text(encoding="utf-8")) or {}).get("rows") or {}
    except (OSError, ValueError):
        return {}


def main() -> None:
    import argparse

    from builder.data.prices import PriceFeed

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--league", default=None, help="the price league (default: the tool's setting)")
    parser.add_argument("--no-packages", action="store_true", help="only the cheap-end searches (SEARCHC8's first job)")
    args = parser.parse_args()
    table = PriceFeed().table(args.league, refresh=False)
    client = TradeClient()
    rows = calibrate(client, table.league, table.currency, wait={"even": True})
    if not args.no_packages:
        from builder.data import GameData

        data = GameData()
        rows.update(calibrate_packages(client, table.league, table.currency, data, client.stats(),
                                       wait={"even": True}))
        special = [m for m in data.mods.get("Corruption", []) if m.get("type") == "SpecialCorrupted"]
        rows.update(calibrate_glimpse(client, table.league, table.currency, special, wait={"even": True}))
    print(save(table.league, rows))
    for k, row in rows.items():
        e, p = row.get("enchanted") or {}, row.get("plain") or {}
        print(f"{k}: premium {row.get('premium')} div (enchanted {e.get('price')} of {e.get('listed')} listed; "
              f"plain {p.get('price')} of {p.get('listed')}) {row.get('package') or ''} {row.get('error') or ''}")


if __name__ == "__main__":
    main()
