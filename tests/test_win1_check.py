"""(WIN1) The price check of one item: what it asks for, whose offers it counts, what it leaves out, what it keeps. The stand-in
trade site (standin_trade.py) answers; nothing here asks the real one."""
from __future__ import annotations

import json
import sqlite3
import urllib.error
import urllib.request

import pytest
from standin_trade import Standin, listing

from builder.data import trade
from builder.data.trade import RateLimiter, TradeClient, TradeError, TradeStopped
from builder.market import check
from builder.market.store import Store

LEAGUE = "Made-up League"
RATES = {"exalted": 0.01, "divine": 1.0}
LIFE, COLD, CAST, LIGHT = ("explicit.stat_3299347043", "explicit.stat_4220027924", "explicit.stat_2891184298", "explicit.stat_1263695895")


def affix(text, stat, roll, worth=None, **more):
    return {"text": text, "tier": 1, "searchable": True, "trade": [{"id": stat, "text": "", "roll": roll, "floor": roll * 0.8, "invert": False}],
            **({} if worth is None else {"worth": worth}), **more}


def ring(*affixes, **more):
    return {"slot": "Ring 1", "kind": "rare", "name": "Rare Ring", "base": "Sapphire Ring", "type": "Ring", "category": "accessory.ring",
            "price": 1.0, "affixes": list(affixes), "model_category": "ring", **more}


MEASURED = ring(affix("+120 to maximum Life", LIFE, 120, 0.06), affix("+40% to Cold Resistance", COLD, 40, 0.03),
                affix("28% increased Cast Speed", CAST, 28, 0.03), affix("30% increased Light Radius", LIGHT, 30, 0.0))


# The question --------------------------------------------------------------------------------------------------------

def test_it_asks_for_what_the_lines_are_worth_to_this_build():
    asked = check.question(MEASURED, least=check.NEAR, level=60)
    assert (asked.what, asked.points, asked.least) == ("rings", 12, 10)
    assert asked.lines == [{"text": "+120 to maximum Life", "points": 6, "at": [16, 36, 56, 76, 96, 116]},
                           {"text": "+40% to Cold Resistance", "points": 3, "at": [10, 24, 37]},
                           {"text": "28% increased Cast Speed", "points": 3, "at": [7, 16, 26]}]
    assert [(left["text"], left["why"]) for left in asked.left] == [("30% increased Light Radius", "it adds next to nothing to this build")]
    query = asked.query["query"]
    assert query["stats"][0]["type"] == "count" and query["stats"][0]["value"] == {"min": 10} and len(query["stats"][0]["filters"]) == 12
    assert query["filters"]["type_filters"]["filters"] == {"rarity": {"option": "nonunique"}, "category": {"option": "accessory.ring"}}
    assert query["filters"]["req_filters"] == {"filters": {"lvl": {"max": 60}}} and "trade_filters" not in query["filters"]
    assert query["status"] == {"option": "securable"} and "type" not in query and asked.looser == 8


def test_a_stat_of_two_affixes_is_asked_for_as_their_sum():
    """(the site sums a stat an item has twice, builder/market/read.py stats_of)"""
    both = ring(affix("+60 to maximum Life", LIFE, 60), affix("+40 to maximum Life / +5 to Strength", LIFE, 40))
    asked = check.question(both, least=check.NEAR)
    assert [line["at"][-1] for line in asked.lines] == [98] and asked.points == 12
    assert check.question(both).query["query"]["stats"][0]["filters"] == [{"id": LIFE, "value": {"min": 80}}]  # (48 + 32, their tiers' least)


def test_many_lines_are_a_point_each():
    asked = check.question(ring(*(affix(f"line {n}", f"explicit.stat_{n}", 50) for n in range(7))), least=check.NEAR)
    assert (asked.points, asked.least) == (7, 6) and all(line["at"] == [40] for line in asked.lines)


def test_without_a_measure_every_line_counts_the_same_but_the_fillers():
    item = ring(affix("+120 to maximum Life", LIFE, 120), affix("+40% to Cold Resistance", COLD, 40),
                affix("+41 to maximum Mana", "explicit.stat_1050105434", 41), {"text": "Odd line", "tier": None, "searchable": False},
                utility=["+41 to maximum Mana"])
    asked = check.question(item, least=check.NEAR)
    assert [(line["text"], line["points"]) for line in asked.lines] == [("+120 to maximum Life", 6), ("+40% to Cold Resistance", 6)]
    assert {left["text"]: left["why"] for left in asked.left} == {
        "+41 to maximum Mana": "it only fills a free place", "Odd line": "the trade site can't be asked for it: check it by eye"}


def test_a_line_that_could_not_be_measured_is_asked_for_like_the_others():
    item = ring(affix("+120 to maximum Life", LIFE, 120, 0.04), affix("+40% to Cold Resistance", COLD, 40))
    assert [line["points"] for line in check.question(item, least=check.NEAR).lines] == [6, 6]


def test_a_crafted_jewels_lines_belong_together():
    jewel = ring(affix("60% increased Effect of Prefixes", "explicit.stat_1443502073", 60, 0.0, crafted=True),
                 affix("32% increased maximum Energy Shield", "explicit.stat_2482852589", 20, 0.05), base="Sapphire", type="Jewel",
                 category="jewel", model_category="jewel")
    asked = check.question(jewel)
    assert len(asked.lines) == 2 and asked.left == [] and asked.query["query"]["type"] == "Sapphire" and asked.what == "Sapphire"


def test_uniques_gems_and_bases_are_asked_for_by_name():
    plain = {"slot": "Helmet", "kind": "unique", "name": "Made-up Crown", "base": "Hewn Mask", "affixes": []}
    asked = check.question(plain)
    assert asked.query["query"]["name"] == "Made-up Crown" and asked.what == "Made-up Crown" and asked.points == 0 and asked.looser is None
    versions = {**plain, "version_lines": [{"text": "Allocates One", "id": "enchant.stat_1|1"}, {"text": "Allocates Two", "id": "enchant.stat_1|2"}]}
    asked = check.question(versions)
    assert asked.what == "Made-up Crown (this version)" and asked.exact and asked.looser == 0
    looser = check.question(versions, least=0)
    assert "1 of its 2 chosen lines" in looser.what and not looser.exact and looser.looser is None
    gem = {"slot": "Gem", "kind": "gem", "name": "Mjolner's Wish", "listed_as": "Mjölner's Wish"}
    assert check.question(gem).query["query"]["type"] == "Mjölner's Wish"
    shield = {"slot": "Weapon 2", "kind": "rare", "name": "x", "base": "Tower Shield", "type": "Shield", "affixes": []}
    assert check.question(shield).query["query"]["type"] == "Tower Shield"


def test_first_the_item_itself_is_asked_for_its_base_and_every_line_at_its_tier():
    """(THE USER, 30 Dec: "the helmet listed on that build wasn't the first one it brought up")"""
    fire, bolt = "explicit.stat_3372524247", "explicit.stat_1671376347"
    helmet = {"slot": "Helmet", "kind": "rare", "name": "Rare Helmet", "base": "Runeforged Imperial Greathelm", "type": "Helmet", "ward": 240,
              "category": "armour.helmet", "price": 0.5, "model_category": "helmet",
              "affixes": [affix("+44% to Cold Resistance", COLD, 44), affix("+44% to Lightning Resistance", bolt, 44), affix("+39% to Fire Resistance", fire, 39)]}
    for part, low in zip((a["trade"][0] for a in helmet["affixes"]), (41, 41, 36)):
        part["floor"] = low
    asked = check.question(helmet)
    query = asked.query["query"]
    assert query["type"] == asked.what == "Runeforged Imperial Greathelm" and (asked.mode, asked.exact) == ("same", True)
    assert query["stats"] == [{"type": "count", "value": {"min": 3}, "filters": [
        {"id": COLD, "value": {"min": 41}}, {"id": bolt, "value": {"min": 41}}, {"id": fire, "value": {"min": 36}}]}]
    assert [line["at"] for line in asked.lines] == [[41], [41], [36]]
    # its Ward can't be made up for by rolls: the looser question keeps the base; a ring's may be another one first
    assert asked.looser == check.NEAR and check.question(helmet, least=check.NEAR).query["query"]["type"] == "Runeforged Imperial Greathelm"
    plain = check.question(MEASURED)
    assert plain.query["query"]["type"] == "Sapphire Ring" and plain.looser == check.ANY_BASE and [l["text"] for l in plain.left] == ["30% increased Light Radius"]
    other = check.question(MEASURED, least=check.ANY_BASE)
    assert "type" not in other.query["query"] and (other.mode, other.what, other.looser) == ("base", "rings", check.NEAR) and not other.exact
    assert other.query["query"]["stats"] == plain.query["query"]["stats"]


def test_a_line_where_less_is_better_keeps_its_direction():
    item = ring(affix("20% reduced Mana Cost", "explicit.stat_474294393", 20))
    item["affixes"][0]["trade"][0]["invert"] = True
    assert check.question(item).query["query"]["stats"][0]["filters"] == [{"id": "explicit.stat_474294393", "value": {"max": -16}}]


# The offers ----------------------------------------------------------------------------------------------------------

def test_odd_cheap_offers_are_left_out_by_the_rule():
    assert check.odd([3, 10, 11, 15, 15, 15]) == 1
    assert check.odd([1, 5, 10, 15, 15, 20]) == 1  # (5 to 10 is not MORE than twice)
    assert check.odd([4, 4, 15, 15, 15, 15]) == 2  # two sellers of the same bait
    assert check.odd([1, 1, 1, 9, 9, 9, 9]) == 0  # three agree: that is a price
    assert check.odd([1, 10, 10, 10]) == 0  # too few others to say so
    assert check.odd([10, 12, 13, 100, 900]) == 0  # dear ones at the end aren't touched
    assert check.odd([]) == check.odd([5]) == 0


def test_one_price_per_seller_their_cheapest():
    rows = [listing(1, 5, seller="A"), listing(2, 3, seller="A"), listing(3, 4, seller="B"), listing(4, 1, "mirror-shard", seller="C")]
    found, unread = check.offers(rows, RATES)
    assert [o["divine"] for o in found] == [pytest.approx(0.03), pytest.approx(0.04)] and unread == 1


# The whole check, against the stand-in site ----------------------------------------------------------------------------

class Clock:
    now = 1_798_600_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def world(tmp_path):
    """A stand-in site, and `make(market)`: a Checks that asks it."""
    sites = []

    def make(market=None):
        site = Standin(market, check=False)
        sites.append(site)
        clock = Clock()

        def opener(request, timeout=None):
            request.full_url = request.full_url.replace(trade.HOST, site.address)
            return urllib.request.urlopen(request, timeout=timeout)

        client = TradeClient(tmp_path, RateLimiter(tmp_path / "limits.json", clock=clock), opener=opener,
                             sleep=lambda s: setattr(clock, "now", clock.now + s))
        client.stats = lambda offline=False: {}
        return site, check.Checks(client, Store(tmp_path / "seen.sqlite3"), clock), clock

    yield make
    for site in sites:
        site.close()


def test_one_search_one_read_a_range_with_sellers_and_ages(world):
    prices = [2, 50, 55, 60, 60, 70, 80, 90, 95, 99, 100, 101]
    site, checks, clock = world(lambda asked: [listing(n, p, hours=1 + n) for n, p in enumerate(prices)])
    found = checks.run(LEAGUE, MEASURED, RATES, least=check.NEAR)
    assert [s["method"] for s in site.seen] == ["POST", "GET"]
    assert found["state"] == "found" and found["total"] == 12 and found["read"] == 10 and found["sellers"] == 9
    assert (found["low"], found["high"], found["odd"]) == (pytest.approx(0.5), pytest.approx(0.7), [pytest.approx(0.02)])
    assert found["newest"] - found["oldest"] == pytest.approx(8 * 3600, abs=2)
    assert found["url"] == f"https://www.pathofexile.com/trade2/search/poe2/Made-up%20League/query1"
    assert found["asked"]["least"] == 10 and found["looser"] == 8
    assert checks.known(LEAGUE, MEASURED) == found and checks.known("Other", MEASURED) is None
    # no seller's name is kept anywhere
    kept = json.dumps(found) + "".join(str(row) for table in ("items", "prices", "facts") for row in
                                       sqlite3.connect(checks.store.path).execute(f"SELECT * FROM {table}"))
    assert "Seller" not in kept and "Char" not in kept and "+90 to maximum Life" in kept


def test_a_second_read_only_where_few_sellers_were_met(world):
    site, checks, clock = world(lambda asked: [listing(n, 10 + n, seller="One" if n < 9 else None) for n in range(40)])
    found = checks.run(LEAGUE, MEASURED, RATES)
    assert [s["method"] for s in site.seen] == ["POST", "GET", "GET"] and found["read"] == 20 and found["sellers"] == 10
    site, checks, clock = world(lambda asked: [listing(n, 10 + n, seller="One") for n in range(40)])
    found = checks.run("Second League", MEASURED, RATES)
    assert len(site.seen) == 3 and found["sellers"] == 1 and found["low"] == found["high"]


def test_nobody_sells_one_like_it(world):
    site, checks, _ = world(lambda asked: [])
    found = checks.run(LEAGUE, MEASURED, RATES)  # (the same base, then any base; then only by a click)
    assert found["state"] == "none" and found["total"] == 0 and len(site.seen) == 2 and "low" not in found
    assert found["looser"] == check.NEAR and found["asked"]["mode"] == "base" and found["asked"]["instead"]
    found = checks.run(LEAGUE, MEASURED, RATES, least=check.NEAR)
    assert found["state"] == "none" and len(site.seen) == 3 and found["looser"] == 8 and not found["asked"]["instead"]


def test_where_somebody_sells_the_very_same_nothing_looser_is_asked(world):
    site, checks, _ = world(lambda asked: [listing(1, 50)] if asked["query"].get("type") == "Sapphire Ring" else [listing(2, 1)])
    found = checks.run(LEAGUE, MEASURED, RATES)
    assert [s["method"] for s in site.seen] == ["POST", "GET"] and found["low"] == pytest.approx(0.5)
    assert found["asked"]["mode"] == "same" and found["asked"]["exact"] and not found["asked"]["instead"] and found["looser"] == check.ANY_BASE


def test_looser_is_a_new_question_and_only_on_a_click(world):
    site, checks, _ = world(lambda asked: [listing(1, 5)] if asked["query"]["stats"][0]["value"]["min"] <= 8 else [])
    assert checks.run(LEAGUE, MEASURED, RATES, least=check.NEAR)["state"] == "none" and len(site.seen) == 1
    found = checks.run(LEAGUE, MEASURED, RATES, least=8)
    assert found["state"] == "found" and found["asked"]["least"] == 8 and found["looser"] == 6


def test_too_long_a_question_is_said_and_a_shorter_one_asked_next(world):
    site, checks, _ = world()
    real = checks.client.search

    def refuse(league, query, **more):
        if check.ask.size(query) > 14:
            raise TradeError("trade site answered 400: Query is too complex.")
        return real(league, query, **more)

    checks.client.search = refuse
    with pytest.raises(TradeError, match="click again and a shorter one is asked"):
        checks.run(LEAGUE, MEASURED, RATES, least=check.NEAR)
    assert checks.run(LEAGUE, MEASURED, RATES, least=check.NEAR)["asked"]["points"] <= 6 and len(site.seen) == 2


@pytest.mark.parametrize("code, headers, wait", [(429, {"Retry-After": "60"}, 600), (403, {}, 3600)])
def test_a_refusal_stops_the_next_check_too(world, code, headers, wait):
    site, checks, clock = world()
    site.refuse = [(code, headers)]
    with pytest.raises(TradeStopped) as stopped:
        checks.run(LEAGUE, MEASURED, RATES)
    assert stopped.value.kind == "ggg" and stopped.value.wait == wait
    with pytest.raises(TradeStopped):
        checks.run(LEAGUE, ring(affix("+90 to maximum Life", LIFE, 90)), RATES)
    assert len(site.seen) == 1
    clock.now += wait + 1
    assert checks.run(LEAGUE, MEASURED, RATES)["state"] == "found"
