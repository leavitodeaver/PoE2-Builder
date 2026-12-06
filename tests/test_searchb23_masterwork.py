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


def test_upgrade_note_names_the_base_tier_and_count():
    assert rares.upgrade_note("Perfect Iron Rune", 1).startswith("Bought as a Greater Iron Rune and upgraded with 1 Masterwork Rune ")
    assert "with 2 Masterwork Runes" in rares.upgrade_note("Perfect Iron Rune", 2)
    assert rares.upgrade_note("Perfect Iron Rune", 2).startswith("Bought as an Iron Rune")


def test_describe_marks_masterwork_priced_runes(monkeypatch):
    from builder.search.context import ItemOption

    option = ItemOption("x", "Austere Garb", "Body Armour", None, "Rarity: Normal\nAustere Garb", False, 0.0, "found", 1,
                        runes=("Perfect Body Rune",))
    monkeypatch.delenv(rares.SWITCH_MASTERWORK, raising=False)
    assert "masterwork_prices" not in option.describe()
    monkeypatch.setenv(rares.SWITCH_MASTERWORK, "1")
    assert option.describe()["masterwork_prices"] is True
    plain = ItemOption("x", "Austere Garb", "Body Armour", None, "Rarity: Normal\nAustere Garb", False, 0.0, "found", 1,
                       runes=("Greater Rune of Alacrity",))
    assert "masterwork_prices" not in plain.describe()  # (no tier chain)


def test_the_shopping_list_says_a_rune_is_upgraded():
    from builder.data import GameData
    from builder.report.shopping import shopping_list

    data = GameData()
    gear = {"name": "Rare Body Armour", "base": "Austere Garb", "type": "Body Armour", "unique": False, "rare": True,
            "price": 2.0, "confidence": "estimate", "affixes": [], "runes": ["Perfect Body Rune", "Perfect Desert Rune"]}
    prices = {"augments": {"Perfect Body Rune": 2.59, "Greater Body Rune": 0.08, "Masterwork Rune": 1.11,
                           "Perfect Desert Rune": 0.5, "Greater Desert Rune": 0.01}, "gems": {}, "league": "Test"}
    plain = shopping_list({"request": {}, "gear": {"Body Armour": gear}}, data, prices, {}, variants=lambda name: None)
    assert [r["price"] for r in plain["items"][0]["runes"]] == [2.59, 0.5] and "route" not in plain["items"][0]["runes"][0]
    marked = {"request": {}, "gear": {"Body Armour": {**gear, "masterwork_prices": True}}}
    body, desert = shopping_list(marked, data, prices, {}, variants=lambda name: None)["items"][0]["runes"]
    assert body["price"] == pytest.approx(0.08 + 1.11) and "Greater Body Rune" in body["route"]
    assert "Masterwork" in body["confidence"]
    assert desert["price"] == 0.5 and "route" not in desert  # (the market is cheaper there)


def test_r98_10_exceptions_have_no_route_and_one_tier_per_masterwork(monkeypatch):
    """RESEARCH98 R98-10: one tier per Masterwork (used up); no next tier for five Greater runes."""
    monkeypatch.setenv(rares.SWITCH_MASTERWORK, "1")
    for name in ("Greater Rune of Leadership", "Greater Rune of Tithing", "Greater Rune of Alacrity",
                 "Greater Rune of Nobility", "Greater Tempered Rune"):
        prices = {name: 0.01, "Masterwork Rune": 0.5}
        perfect = name.replace("Greater ", "Perfect ")
        assert lower_tier(perfect) is None and rares.upgrade_price(perfect, prices) == (None, 0)
    assert lower_tier("Greater Tempered Rune") == "Tempered Rune"  # (its own chain below still works)
    prices = {"Lesser Storm Rune": 0.01, "Masterwork Rune": 0.1}
    assert rares.upgrade_price("Perfect Storm Rune", prices) == (pytest.approx(0.31), 3)  # (Lesser -> Perfect: three)
    assert rares.upgrade_note("Perfect Storm Rune", 3).startswith("Bought as a Lesser Storm Rune and upgraded with 3 ")
