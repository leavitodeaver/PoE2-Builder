"""SEARCHC9: the enchant price jobs: the package-matched rows (the manager 28 Nov 01:50) and Glimpse of Chaos's rows
(RESEARCH71 R71-3). Recorded answers, never the network."""
from __future__ import annotations

import dataclasses
import re

import pytest

from builder import clock
from builder.search.context import ItemOption
from builder.search.rares import special_corruption_enchants
from tests.test_searchc9_glimpse import CHAOS, EIGHT, ctx, engine  # noqa: F401 (fixtures)


# The package-matched enchant price job (the manager 28 Nov 01:50: "a small fixed job") ----------------------------------

class PackageClient:
    """Answers like TradeClient: a search with the enchant (no "not" group) lists ENCHANTED, a negated one PLAIN."""
    ENCHANTED = [{"listing": {"price": {"amount": a, "currency": "exalted"}}} for a in (400, 500, 600, 700, 800, 5000)]
    PLAIN = [{"listing": {"price": {"amount": a, "currency": "exalted"}}} for a in (50, 60, 70, 80, 90, 900)]

    def __init__(self):
        self.searches = []

    def search(self, league, body, max_age=0, **wait):
        self.searches.append(body)
        kind = "not" if any(g["type"] == "not" for g in body["query"]["stats"]) else "and"
        return {"id": f"{kind}{len(self.searches)}", "total": 120 if kind == "and" else 3000,
                "result": [f"{kind}-{i}" for i in range(6)], "url": "u"}

    def fetch(self, ids, query_id, max_age=0, **wait):
        return self.ENCHANTED[:len(ids)] if query_id.startswith("and") else self.PLAIN[:len(ids)]


def trade_stats(data) -> dict:
    """A trade stats index for every explicit mod's trade hash (the text with its numbers as #)."""
    out = {}
    for pool in data.mods.values():
        for mod in pool:
            for h, lines in (mod.get("tradeHashes") or {}).items():
                text = re.sub(r"\(-?[\d.]+-[\d.]+\)|-?\d+(?:\.\d+)?", "#", " ".join(lines))
                out.setdefault(f"explicit.stat_{h}", {"text": text})
    return out


def test_the_package_job_prices_the_enchant_on_the_slots_usual_package(ctx):
    from builder.report import enchant_prices

    client = PackageClient()
    targets = (("armour.gloves", "CorruptionLightningPenetration1", "818778753"),
               ("armour.gloves", "CorruptionFirePenetration1", "2653955271"),
               ("weapon.wand", "CorruptionGlobalFireSpellGemsLevel1", "591105508"))
    rows = enchant_prices.calibrate_packages(client, "Forbidden Rites", {"exalted": 0.01}, ctx.data,
                                             trade_stats(ctx.data), targets)
    row = rows["package|armour.gloves|CorruptionLightningPenetration1"]
    assert row["enchanted"]["price"] == pytest.approx(6.0) and row["plain"]["price"] == pytest.approx(0.7)
    assert row["premium"] == pytest.approx(5.3) and row["tier"] == enchant_prices.PACKAGE_TIER
    assert len(row["package"]) == 2 and any("Life" in t for t in row["package"])  # (GENERIC's Life + Attack Speed)
    wand = rows["package|weapon.wand|CorruptionGlobalFireSpellGemsLevel1"]
    assert wand["premium"] is not None and any("Spell Damage" in t for t in wand["package"])
    assert len(client.searches) == 5  # (each class's plain search is shared)
    q = client.searches[0]["query"]
    ids = [f["id"] for g in q["stats"] for f in g["filters"]]
    assert "enchant.stat_818778753" in ids and sum(i.startswith("explicit.") for i in ids) >= 2
    assert all("min" in f["value"] or "max" in f["value"] for f in q["stats"][0]["filters"])
    assert q["filters"]["misc_filters"]["filters"]["corrupted"]["option"] == "true"
    plain = client.searches[1]["query"]["stats"]
    assert plain[0]["filters"] == q["stats"][0]["filters"] and plain[1]["type"] == "not"


def test_the_package_reading_is_a_row_beside_the_tries_cost(engine, monkeypatch):
    from tests.test_searchc8_corrupt_enchant import enchant_gear
    from builder.search.gear import CORRUPT_ENCHANT_SHARE

    ctx, gear, gloves, option = enchant_gear(engine, monkeypatch)
    ctx.payload["corrupt_enchant_prices"] = {"package|armour.gloves|CorruptionLightningPenetration1": {
        "premium": 5.3, "package": ["+# to maximum Life", "#% increased Attack Speed"], "tier": 3,
        "enchanted": {"listed": 120, "price": 6.0}, "plain": {"listed": 3000, "price": 0.7}}}
    out = gear.corrupt_enchant_trial("Gloves", option, clock.now() + 60)
    runes = sum(gear.runes.price(n) or 0.0 for n in out.runes[len(out.bound):])
    assert out.price == pytest.approx((2.0 + 0.02) / (CORRUPT_ENCHANT_SHARE / 9) + runes)  # (still the tries cost)
    assert "package-matched (a row only, not the price): 5.3 div" in out.craft_route[-1]


def test_the_glimpse_price_searches_the_unique_with_each_enchant_and_with_none(ctx):
    from builder.report import enchant_prices

    client = PackageClient()
    rows = enchant_prices.calibrate_glimpse(client, "Forbidden Rites", {"exalted": 0.01},
                                            special_corruption_enchants(ctx))
    assert {k.split("|", 1)[1] for k in rows} == EIGHT and all(k.startswith("glimpse|") for k in rows)
    row = rows["glimpse|SpecialCorruptionDamageGainedAsChaos1"]
    assert row["premium"] == pytest.approx(5.3)
    assert len(client.searches) == 9  # (one plain search for all 8)
    plain = client.searches[0]["query"]
    assert plain["name"] == "Glimpse of Chaos" and plain["type"] == "Tribal Mask"
    assert plain["stats"][0]["type"] == "not" and len(plain["stats"][0]["filters"]) == 8
    assert client.searches[1]["query"]["stats"][0]["filters"][0]["id"].startswith("enchant.stat_")
