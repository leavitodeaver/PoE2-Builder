"""SEARCHB23: the Masterwork Rune's upgrade as a price route to a higher-tier rune (rares.RuneCatalog.market_or_upgrade,
POE2_SEARCH_MASTERWORK, OFF by default). Engine-free."""

from types import SimpleNamespace

import pytest

from builder.search import rares
from builder.search.rares import RuneCatalog, lower_tier


def catalog(prices, cap=1000.0, ssf=False):
    return RuneCatalog(SimpleNamespace(ssf=ssf, price_cap=cap), prices)


def test_lower_tier_follows_the_game_chain():
    assert lower_tier("Perfect Iron Rune") == "Greater Iron Rune"
    assert lower_tier("Greater Iron Rune") == "Iron Rune"
    assert lower_tier("Iron Rune") == "Lesser Iron Rune"
    assert lower_tier("Lesser Iron Rune") is None
    assert lower_tier("Greater Rune of Alacrity") is None  # (no TierHigher chain)
    assert lower_tier("Masterwork Rune") is None


PRICES = {"Perfect Iron Rune": 2.7, "Greater Iron Rune": 0.014, "Iron Rune": 0.12, "Lesser Iron Rune": 0.12,
          "Masterwork Rune": 1.11, "Perfect Charging Rune": 7.62}


def test_off_by_default_keeps_the_market_price(monkeypatch):
    monkeypatch.delenv(rares.SWITCH_MASTERWORK, raising=False)
    assert catalog(PRICES).price("Perfect Iron Rune") == pytest.approx(2.7)


def test_on_takes_the_cheaper_upgrade(monkeypatch):
    monkeypatch.setenv(rares.SWITCH_MASTERWORK, "1")
    cat = catalog(PRICES)
    assert cat.market_or_upgrade("Perfect Iron Rune") == (pytest.approx(0.014 + 1.11), 1)
    assert cat.price("Perfect Iron Rune") == pytest.approx(1.124)
    assert cat.market_or_upgrade("Greater Iron Rune") == (0.014, 0)  # (the market is cheaper: no upgrade)
    assert cat.price("Perfect Charging Rune") == pytest.approx(7.62)  # (no Greater Charging price: market only)
    assert catalog(PRICES, cap=1.0).price("Perfect Iron Rune") is None  # (the cap still applies)
    assert catalog(PRICES, ssf=True).price("Perfect Iron Rune") == 0.0
    no_mw = {k: v for k, v in PRICES.items() if k != "Masterwork Rune"}
    assert catalog(no_mw).price("Perfect Iron Rune") == pytest.approx(2.7)


def test_unpriced_top_tier_gets_a_route(monkeypatch):
    monkeypatch.setenv(rares.SWITCH_MASTERWORK, "1")
    prices = {"Greater Iron Rune": 0.5, "Masterwork Rune": 1.0}
    assert catalog(prices).market_or_upgrade("Perfect Iron Rune") == (pytest.approx(1.5), 1)
