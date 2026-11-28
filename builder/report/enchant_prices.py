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
        except RateLimited:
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


def path(league: str | None) -> Path:
    return DATA_ROOT / "prices" / (league or "") / FILE


def save(league: str, rows: dict) -> Path:
    out = path(league)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"league": league, "fetched_at": time.time(), "rows": rows}, indent=1), encoding="utf-8")
    return out


def load(league: str | None) -> dict:
    """{key: {premium, enchanted listed, plain listed, ...}} from the last job, {} when none was run."""
    p = path(league)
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
    args = parser.parse_args()
    table = PriceFeed().table(args.league, refresh=False)
    rows = calibrate(TradeClient(), table.league, table.currency, wait={"even": True})
    print(save(table.league, rows))
    for k, row in rows.items():
        e, p = row.get("enchanted") or {}, row.get("plain") or {}
        print(f"{k}: premium {row.get('premium')} div (enchanted {e.get('price')} of {e.get('listed')} listed; "
              f"plain {p.get('price')} of {p.get('listed')}) {row.get('error') or ''}")


if __name__ == "__main__":
    main()
