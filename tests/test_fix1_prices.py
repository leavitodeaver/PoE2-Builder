"""FIX1, the prices: names the game writes with accents (U331), uniques whose upgraded version is drawn at random (U329),
and the trade site's check for a browser (U323). Pure: hand-made price lists and a fake site, never the network."""
from __future__ import annotations

import base64
import collections
import gzip
import json
import re
import urllib.error
import urllib.parse
from types import SimpleNamespace

import pytest

from builder import ROOT
from builder.data import trade
from builder.data.prices import Price, PriceTable
from builder.data.trade import RateLimiter, TradeClient, TradeStopped
from builder.report import enchant_prices, shopping, version_prices
from builder.search import base_variants as bv
from builder.search.context import market_prices
from tests.test_searchc10_calibrate_batches import setup as calibration
from tests.test_trade_limits import Clock, FakeSite, Headers, client

MATS = {"Verisium": 0.0001, "Exceptional Verisium": 0.001, "Olroth's Crest of the Sun": 0.2,
        "Uhtred's Crest of the Chalice": 0.04, "Medved's Crest of the Circle": 0.002}


def table(uniques: dict, goods: dict = MATS, kind: str = "Verisium") -> PriceTable:
    return PriceTable("test", {n: Price(n, v, None, kind) for n, v in goods.items()},
                      {name: [Price(name, v, 100, "UniqueArmours", base, None, False) for base, v in lines]
                       for name, lines in uniques.items()}, 0.0)


# ---- U331: "Mórrigan's Insight" is Path of Building's "Morrigan's Insight"
def test_a_gem_listed_with_an_accent_has_its_price():
    t = table({}, {"M\u00f3rrigan's Insight": 3.0, "Ois\u00edn's Oath": 2.0, "Rakiata's Flow": 1.0}, "LineageSupportGems")
    gems = market_prices(t)["gem_prices"]
    assert gems["Morrigan's Insight"] == 3.0 and gems["Oisin's Oath"] == 2.0 and gems["Rakiata's Flow"] == 1.0
    assert t.item("Oisin's Oath").divine == 2.0 and t.item("Oisins Oath") is None
    t.exchange["M\u00f3rrigan's Insight"] = Price("M\u00f3rrigan's Insight", 3.0, None, "LineageSupportGems", quiet="poe.ninja")
    assert t.exchange_quiet()["Morrigan's Insight"] == "poe.ninja"


def test_the_shopping_list_asks_the_trade_site_for_the_games_own_spelling():
    data = SimpleNamespace(bases=[], uniques=[], mods=[], gems=[])
    prices = {"augments": {}, "gems": {"M\u00f3rrigan's Insight": 3.0, "Morrigan's Insight": 3.0}, "league": "L"}
    result = {"items": {}, "groups": [{"gems": [{"name": "Morrigan's Insight", "support": True}]}]}
    line = shopping.shopping_list(result, data, prices)["items"][0]
    assert line["name"] == "Morrigan's Insight" and line["price"] == 3.0
    assert shopping.ladder(line)[0][1]["query"]["type"] == "M\u00f3rrigan's Insight"
    assert shopping.ladder({"kind": "gem", "name": "Rakiata's Flow"})[0][1]["query"]["type"] == "Rakiata's Flow"


def test_a_unique_listed_with_an_accent_has_its_upgraded_copies_priced():
    t = table({"Mj\u00f6lner": [("Torment Club", 0.1), ("Runemastered Torment Club", 5.0)]})
    assert t.unique("Mjolner").divine is not None
    assert bv.copy_price(t, "Mjolner", "Runemastered Torment Club")["market"] == 5.0
    assert bv.copy_price(t, "Mjolner", "Runemastered Torment Club")["craft"] is not None  # (its plain copy is found too)
