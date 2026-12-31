"""PRICE1, part 2, the asking and reading half (builder/market): questions a visitor may ask, listings read without their
sellers, the store of what was seen, and the desk that spends a search's 20 requests. Pure: a made-up site behind the real
TradeClient and its limiter, never the network. fixtures/price1_listings.json holds listings of made-up public questions
(27 Dec 2026), sellers left out, ids made up."""
from __future__ import annotations

import gzip
import base64
import io
import json
import re
import urllib.error
import urllib.parse
from pathlib import Path

import pytest

from builder import market
from builder.data import trade
from builder.data.trade import HOUR_MAX, SEARCH_MAX, RateLimiter, TradeClient, TradeStopped
from builder.market import ask, desk as desk_module, read
from builder.market.ask import Line, Want
from builder.market.desk import Desk
from builder.market.store import Store

LEAGUE = "Conquerors of Wraeclast"
RATES = {"divine": 1.0, "exalted": 1 / 400, "chaos": 1 / 20}
LIFE, FIRE, COLD = "explicit.stat_3299347043", "explicit.stat_3372524247", "explicit.stat_4220027924"
ROWS = json.loads((Path(__file__).parent / "fixtures" / "price1_listings.json").read_text(encoding="utf-8"))
RING = Want("Ring 1", "accessory.ring", (Line(LIFE, 0.5, 120), Line(FIRE, 1.0, 45), Line(COLD, 1.0, 45)), 2.0, level=80)


# Questions -----------------------------------------------------------------------------------------------------------

def test_steps_are_worth_the_same_to_the_build():
    found = ask.steps(RING.lines)
    assert 10 <= len(found) <= 12
    by = {stat: sorted(at for s, at, _ in found if s == stat) for stat in (LIFE, FIRE, COLD)}
    assert by[FIRE] == by[COLD] and len(by[LIFE]) > len(by[FIRE])  # (60 worth of Life against 45 of a resistance)
    worth = {stat: 0.5 if stat == LIFE else 1.0 for stat in by}
    firsts = [ats[0] * worth[stat] for stat, ats in by.items()]
    assert max(firsts) - min(firsts) <= 1.0
    assert all(b > a for ats in by.values() for a, b in zip(ats, ats[1:]))


def test_a_line_worth_nothing_is_not_asked_for():
    lines = (Line(LIFE, 0.5, 120), Line(FIRE, 0.0, 45), Line(COLD, -1.0, 45))
    assert {stat for stat, _, _ in ask.steps(lines)} == {LIFE}
    assert ask.steps((Line(FIRE, 0.0, 45),)) == []


def test_a_line_where_less_is_better_asks_for_at_most():
    stat = "explicit.stat_1"
    found = ask.steps((Line(stat, 1.0, 30, lower=True),), 3)  # 7, 15, 22: the last step stays short of the best roll there is
    assert ask._filter(*found[-1]) == {"id": stat, "value": {"max": -22}}
    assert ask.reach({stat: -20.0}, found) == 2 and ask.reach({stat: 20.0}, found) == 0


def test_the_question_is_one_a_visitor_may_ask():
    asked = ask.question(RING, ask.steps(RING.lines), 7, RATES)
    query = asked["query"]
    assert [g["type"] for g in query["stats"]] == ["count"] and query["stats"][0]["value"] == {"min": 7}  # no weights
    assert asked["sort"] == {"price": "asc"} and query["status"] == {"option": "securable"}
    filters = query["filters"]
    assert filters["type_filters"]["filters"] == {"rarity": {"option": "nonunique"}, "category": {"option": "accessory.ring"}}
    assert filters["trade_filters"]["filters"]["price"] == {"max": 800}  # 2 divines at 400 exalted
    assert filters["req_filters"]["filters"]["lvl"] == {"max": 80}
    assert filters["misc_filters"]["filters"] == {"corrupted": {"option": "false"}, "mirrored": {"option": "false"}}
    assert "misc_filters" not in ask.question(RING, ask.steps(RING.lines), 7, RATES, bare=True)["query"]["filters"]
    assert ask.size(asked) == len(ask.steps(RING.lines)) + 6


def test_must_haves_are_fixed_minimums_and_no_kind_means_any_item():
    want = Want("any", None, RING.lines, 1.0, must=((COLD, 30.0), (FIRE, None)), own={"equipment_filters": {"pdps": 300}})
    query = ask.question(want, ask.steps(want.lines), 4, RATES)["query"]
    assert query["stats"][0] == {"type": "and", "filters": [{"id": COLD, "value": {"min": 30}}, {"id": FIRE}]}
    assert "category" not in query["filters"]["type_filters"]["filters"]
    assert query["filters"]["equipment_filters"] == {"filters": {"pdps": {"min": 300}}}


def test_the_ranked_search_opens_in_the_users_own_browser():
    asked = ask.ranked(RING, RATES)
    assert asked["query"]["stats"][0]["type"] == "weight" and asked["sort"] == {"statgroup.0": "desc"}
    link = ask.browser_link(LEAGUE, asked)
    assert link.startswith("https://www.pathofexile.com/trade2/search/poe2/Conquerors%20of%20Wraeclast?q=")
    assert json.loads(urllib.parse.unquote(link.split("?q=")[1])) == asked
    many = Want("Ring 1", "accessory.ring", tuple(Line(f"explicit.stat_{n}", 1.0, 40 + n) for n in range(28)), 2.0)
    long = ask.browser_link(LEAGUE, ask.ranked(many, RATES))
    code = long.rsplit("/", 1)[1]
    assert "?q=" not in long and len(long) < ask.READABLE_LINK
    assert json.loads(gzip.decompress(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4)))) == ask.ranked(many, RATES)["query"]


# Reading -------------------------------------------------------------------------------------------------------------

def line(text, stat, how="explicit", **more):
    return {"description": text, "domain": how, "hash": f"stat.{how}.stat_{stat}", "mods": [{"name": "x", "tier": "P1", "level": 60,
            "magnitudes": [{"min": "1", "max": "2"}]}], **more}


def row(number="a", mods=(), price=(1, "divine"), **item):
    return {"id": number, "listing": {"indexed": "2026-12-26T10:00:00Z", "price": price and {"type": "~b/o", "amount": price[0], "currency": price[1]},
                                      "account": {"name": "Seller#1234"}, "stash": {"name": "TheirTab"}, "whisper": "@Seller hi"},
            "item": {"league": LEAGUE, "rarity": "Rare", "name": "Doom Loop", "typeLine": "Sapphire Ring", "baseType": "Sapphire Ring", "ilvl": 75,
                     "identified": True, "requirements": [{"name": "Level", "values": [["62", 0]]}], "explicitMods": list(mods), **item}}


def test_a_listing_is_kept_without_its_seller():
    kept = read.listing(row(mods=[line("+80 to maximum Life", 3299347043)]), "q1", RATES, "accessory.ring", now=5.0)
    assert not re.search(r"Seller|TheirTab", repr(kept))
    assert (kept.divine, kept.seen, kept.query, kept.level, kept.kind) == (1.0, 5.0, "q1", 62, "accessory.ring")
    assert kept.stats == {LIFE: 80.0} and kept.usable(62) is None and kept.usable(61) == "needs level 62"
    assert kept.listed == 1798279200.0


def test_crafted_fractured_and_desecrated_lines_count_as_the_stat_a_search_finds():
    mods = [line("+20% to [Resistances|Fire Resistance]", 3372524247), line("+15% to [Resistances|Fire Resistance]", 3372524247, "desecrated"),
            line("+30% to [Resistances|Cold Resistance]", 4220027924, "fractured"), line("+40 to maximum Life", 3299347043, "crafted")]
    kept = read.listing(row(mods=mods, implicitMods=[line("+25% to [Resistances|Cold Resistance]", 4220027924, "implicit")]), "q", RATES)
    assert kept.stats == {FIRE: 35.0, COLD: 30.0, LIFE: 40.0, COLD.replace("explicit", "implicit"): 25.0}
    text = kept.text.split("\n")
    assert "+15% to Fire Resistance (desecrated)" in text and "+30% to Cold Resistance (fractured)" in text
    assert "+40 to maximum Life (crafted)" in text and "+25% to Cold Resistance (implicit)" in text


def test_numbers_as_the_site_filters_on_them():
    assert read.number("Adds 12 to 19 Physical Damage to Attacks") == 15.5
    assert read.number("Adds 12 to 19 Physical Damage", "Adds # to # Physical Damage") == 15.5
    assert read.number("25% reduced Attribute Requirements", "#% increased Attribute Requirements") == -25.0
    assert read.number("25% reduced Attribute Requirements") == -25.0
    assert read.number("20% reduced Something", "#% reduced Something") == 20.0
    assert read.number("-13 to Life", "# to Life") == -13.0 and read.number("Culling Strike") is None


def test_values_already_raised_are_not_raised_again():
    """The site shows 47 % where the roll's best is 40 and the belt has "29% increased Explicit Resistance Modifier magnitudes":
    in the search's own form of a text our item ledger raises such lines itself, so that line and a catalyst's quality are left
    out of the text; the kept lines show them."""
    mods = [line("29% increased Explicit Resistance Modifier magnitudes", 1972391381, "crafted"), line("+47% to [Resistances|Cold Resistance]", 4220027924)]
    kept = read.listing(row(mods=mods, properties=[{"name": "Quality (Mana Modifiers)", "values": [["+20%", 1]]}]), "q", RATES)
    assert "magnitudes" not in kept.text and "Quality" not in kept.text and "+47% to Cold Resistance" in kept.text
    assert any("magnitudes" in l["text"] for l in kept.lines)
    weapon = read.game_text(row(properties=[{"name": "[Quality]", "values": [["+20%", 1]]}])["item"])
    assert "Quality: +20% (augmented)" in weapon


@pytest.mark.parametrize(("item", "price", "why"), [
    ({"corrupted": True}, (1, "divine"), "corrupted"), ({"doubleCorrupted": True}, (1, "divine"), "corrupted"),
    ({"duplicated": True}, (1, "divine"), "mirrored"), ({"identified": False}, (1, "divine"), "unidentified"),
    ({}, (1, "unheard-of"), "no price we can read"), ({}, None, "no price we can read")])
def test_what_a_new_character_cannot_take(item, price, why):
    assert read.listing(row(price=price, **item), "q", RATES).usable(90) == why


def test_our_item_reader_takes_every_recorded_listing():
    from builder.data import GameData
    from builder.request.owned import read_item

    data = GameData()
    for one in ROWS:
        kept = read.listing(one, "q", RATES)
        got = read_item(kept.text, data)
        assert not got.error or got.error.startswith("choose its slot"), (kept.text, got.error)
        assert got.base == kept.base and kept.stats and kept.league == LEAGUE
        shown = [l["text"] for l in kept.lines if l["how"] in ("explicit", "desecrated", "crafted", "fractured")]
        assert all(part in kept.text for text in shown for part in text.split("\n") if "Modifier magnitudes" not in part)


# The store -----------------------------------------------------------------------------------------------------------

def test_the_store_keeps_every_price_and_the_newest_look(tmp_path):
    store, other = Store(tmp_path / "seen.sqlite3"), Store(tmp_path / "seen.sqlite3")  # (two processes, one file)
    first = read.listing(row("a", [line("+80 to maximum Life", 3299347043)], (3, "divine")), "q1", RATES, "accessory.ring", now=100.0)
    later = read.listing(row("a", [line("+80 to maximum Life", 3299347043)], (2, "divine")), "q1", RATES, "accessory.ring", now=200.0)
    assert store.add([first]) == 1 and other.add([later, later]) == 0
    store.add([first])  # an older look never replaces the newer one
    assert other.get(["a", "b"]) == {"a": later}
    assert [(at, amount) for at, amount, _, _ in store.prices("a")] == [(100.0, 3.0), (200.0, 2.0)]
    assert store.find(LEAGUE, "accessory") == store.find(LEAGUE, "accessory.ring") == [later]
    assert store.find(LEAGUE, "accessory.belt") == store.find("Standard") == store.find(LEAGUE, since=201.0) == []
    store.gone(["a"], 300.0)
    assert store.find(LEAGUE) == [] and store.find(LEAGUE, live=False)[0].gone == 300.0
    other.learn("x", 5)
    assert store.fact("x") == 5 and store.fact("y") is None and store.count() == 1


# The desk ------------------------------------------------------------------------------------------------------------

class Clock:
    def __init__(self) -> None:
        self.now = 1_798_370_000.0

    def __call__(self) -> float:
        return self.now


class Response(io.BytesIO):
    headers: dict = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Site:
    """A made-up trade site: `matches(asked)` -> item ids, cheapest first; every id can be read unless it is in `sold`."""

    def __init__(self, matches, limit=None) -> None:
        self.matches, self.limit, self.sold = matches, limit, set()
        self.searches: list[dict] = []
        self.reads: list[list[str]] = []
        self.refuse: Exception | None = None

    @property
    def requests(self) -> int:
        return len(self.searches) + len(self.reads)

    def __call__(self, request, timeout=None):
        path = urllib.parse.urlparse(request.full_url).path
        if "/fetch/" in path:
            ids = path.rsplit("/", 1)[1].split(",")
            self.reads.append(ids)
            if self.refuse:
                raise self.refuse
            answer = {"result": [None if i in self.sold else self.row(i) for i in ids]}
        else:
            asked = json.loads(request.data)
            self.searches.append(asked)
            if self.refuse:
                raise self.refuse
            if self.limit is not None and ask.size(asked) > self.limit:
                raise urllib.error.HTTPError("u", 400, "Bad Request", {}, io.BytesIO(json.dumps(
                    {"error": {"message": "Query is too complex. Please reduce the amount of filters used."}}).encode()))
            ids = self.matches(asked)
            answer = {"id": f"s{len(self.searches)}", "total": len(ids), "result": ids[:100]}
        return Response(json.dumps(answer).encode())

    @staticmethod
    def row(number):
        return row(number, [line("+80 to maximum Life", 3299347043)], (int(number.rsplit("-", 1)[1]) + 1, "exalted"))


def least_of(asked) -> int:
    return next(g["value"]["min"] for g in asked["query"]["stats"] if g["type"] == "count")


def kind_of(asked) -> str:
    return asked["query"]["filters"]["type_filters"]["filters"].get("category", {}).get("option", "any")


def set_up(tmp_path, site, clock=None, name="a", **more):
    clock = clock or Clock()
    client = TradeClient(tmp_path / name, RateLimiter(tmp_path / "limits.json", clock=clock), opener=site,
                         sleep=lambda s: setattr(clock, "now", clock.now + s))
    client.stats = lambda offline=False: {}
    return Desk(client, LEAGUE, Store(tmp_path / "seen.sqlite3"), RATES, clock=clock, **more), clock


def some(n, name="i"):
    return [f"{name}-{k}" for k in range(n)]


def test_too_few_matches_ask_one_step_looser_and_both_lists_count(tmp_path):
    site = Site(lambda asked: some(3, "strict") if least_of(asked) == 7 else some(30, "loose"))
    desk, _ = set_up(tmp_path, site)
    items = desk.round([RING])
    assert [least_of(q) for q in site.searches] == [7, 6]
    ids = [i for part in site.reads for i in part]
    assert ids == ["strict-0", "strict-1", "strict-2", "loose-0", "loose-29"]  # the strict list first, then a spread of prices
    assert sorted(i.id for i in items) == sorted(ids) and all(i.stats == {LIFE: 80.0} for i in items)


def test_more_than_an_answer_names_asks_one_step_stricter(tmp_path):
    site = Site(lambda asked: some({7: 400, 8: 90, 9: 20}[least_of(asked)], f"n{least_of(asked)}"))
    desk, _ = set_up(tmp_path, site)
    desk.round([RING])
    assert [least_of(q) for q in site.searches] == [7, 8, 9]
    assert all(i.startswith("n9") for part in site.reads for i in part)


def test_thousands_of_matches_go_up_several_steps_at_once(tmp_path):
    """Live, 27 Dec 2026: boots and belts for a made-up bow build still had 10,000 matches at 8 steps of 10."""
    site = Site(lambda asked: some({7: 9000, 10: 30}[least_of(asked)], f"n{least_of(asked)}"))
    desk, _ = set_up(tmp_path, site)
    desk.round([RING])
    assert [least_of(q) for q in site.searches] == [7, 10]


def test_a_first_round_fits_what_the_limiter_lets_go_quickly(tmp_path):
    """The 15th and 16th request wait minutes (REL6's count): the first round's questions AND reads fit into 14, and an empty
    place gets its second question before a list that is only too long."""
    kinds = [f"kind.{n}" for n in range(8)]
    site = Site(lambda asked: [] if kind_of(asked) == "kind.6" and least_of(asked) > 6 else some(300, f"{kind_of(asked)}.{least_of(asked)}"))
    desk, clock = set_up(tmp_path, site)
    started = clock.now
    items = desk.round([Want(kind, kind, RING.lines, 2.0) for kind in kinds], desk_module.FIRST_ROUND)
    assert site.requests == 14 and [len(part) for part in site.reads] == [10, 10, 10, 10] and len(items) == 40
    assert [kind_of(q) for q in site.searches[:8]] == kinds and kind_of(site.searches[8]) == "kind.6"
    assert clock.now - started < 240 and desk.left == 6


def test_every_place_is_asked_before_any_gets_a_second_question_and_reads_are_shared(tmp_path):
    wants = [Want(slot, kind, RING.lines, 2.0) for slot, kind in (("Ring 1", "accessory.ring"), ("Belt", "accessory.belt"), ("Amulet", "accessory.amulet"))]
    site = Site(lambda asked: some(2 if least_of(asked) == 7 and kind_of(asked).endswith("ring") else 10, kind_of(asked) + str(least_of(asked))))
    desk, _ = set_up(tmp_path, site)
    desk.round(wants)
    assert [kind_of(q) for q in site.searches] == ["accessory.ring", "accessory.belt", "accessory.amulet", "accessory.ring"]
    assert [len(part) for part in site.reads] == [10, 5]  # 15 items of three questions in two requests


def test_where_nothing_new_comes_up_the_next_question_is_looser(tmp_path):
    site = Site(lambda asked: some(5, "same") if least_of(asked) >= 6 else some(9, "other"))
    desk, _ = set_up(tmp_path, site)
    assert len(desk.round([RING])) == 5
    assert {i.id for i in desk.round([RING])} == {f"other-{n}" for n in (0, 2, 4, 6, 8)}
    assert [least_of(q) for q in site.searches] == [7, 6, 5]  # the first question isn't sent twice within ten minutes
    assert [len(part) for part in site.reads] == [5, 5]  # and no read is spent on what is known


def test_a_search_takes_20_requests_an_hour_and_clicks_still_go(tmp_path):
    """THE USER, 27 Dec 04:40: the limit stays at 25 an hour, a search takes 20. (WIN1; the manager, 30 Dec 2026: clicks have a
    pace of their own, all in one count.)"""
    assert (HOUR_MAX, SEARCH_MAX) == (25, 20)
    count = iter(range(10_000))
    site = Site(lambda asked: some(20, f"n{next(count)}"))
    desk, clock = set_up(tmp_path, site)
    started = clock.now
    wants = [Want(f"slot {n}", f"kind.{n}", RING.lines, 2.0) for n in range(9)]
    for _ in range(5):
        desk.round(wants)
        if desk.left < 2:
            break
    assert site.requests <= 20 and desk.left <= 1 and clock.now - started < 3000
    before = site.requests
    second, _ = set_up(tmp_path, site, clock, "b")  # another search in the same hour, another process
    assert second.left == desk.left and second.round(wants) == [] and site.requests == before
    click = second.client
    assert click.room() == HOUR_MAX - before
    for n in range(click.room() + 5):
        click.search(LEAGUE, ask.question(RING, ask.steps(RING.lines), n % 12 + 1, {"exalted": 1 / (300 + n)}))
    assert site.requests == 30 and second.left == 0
    with pytest.raises(TradeStopped):
        click.search(LEAGUE, {"query": {"one": "more"}}, share=HOUR_MAX)


def test_a_refusal_for_speed_stops_the_desk_and_nothing_more_is_sent(tmp_path):
    site = Site(lambda asked: some(20))
    site.refuse = urllib.error.HTTPError("u", 429, "Too Many", {"Retry-After": "600"}, None)
    desk, clock = set_up(tmp_path, site)
    assert desk.round([RING, Want("Belt", "accessory.belt", RING.lines, 2.0)]) == []
    assert site.requests == 1 and desk.left == 0 and "slowed us down" in desk.why
    assert set_up(tmp_path, site, clock, "b")[0].left == 0  # every process sees the block
    assert desk.round([RING]) == [] and site.requests == 1


def test_too_complex_asks_shorter_and_remembers_it(tmp_path):
    full = ask.size(ask.question(RING, ask.steps(RING.lines), 7, RATES))
    site = Site(lambda asked: some(20, f"n{ask.size(asked)}"), limit=full - 3)
    desk, clock = set_up(tmp_path, site)
    assert desk.round([RING])
    sizes = [ask.size(q) for q in site.searches]
    assert sizes[0] == full and sizes[-1] <= full - 3 and len(sizes) == 3
    clock.now += 700
    count = len(site.searches)
    set_up(tmp_path, site, clock, "b")[0].round([RING])
    assert [ask.size(q) <= full - 3 for q in site.searches[count:]] == [True]  # no request is lost on it again
    bare = site.searches[-1]["query"]["filters"]
    assert "misc_filters" not in bare  # (corrupted and mirrored ones are then left out after reading)


def test_known_items_cost_no_read_and_the_last_look_finds_what_is_sold(tmp_path):
    site = Site(lambda asked: some(5))
    desk, clock = set_up(tmp_path, site)
    items = desk.round([RING])
    again, _ = set_up(tmp_path, site, clock, "b")
    assert {i.id for i in again.known(RING)} == {i.id for i in items} and site.requests == 2
    assert {i.id for i in again.round([RING])} == {i.id for i in items}
    assert len(site.reads) == 1  # named by the new answer, read by the first search
    site.sold = {"i-2"}
    clock.now += 60
    now = again.check(items)
    assert len(site.reads) == 2 and set(now) == {i.id for i in items}
    assert now["i-2"].gone and now["i-2"].usable() == "sold or taken down" and not now["i-1"].gone
    assert now["i-1"].seen == clock.now and "i-2" not in {i.id for i in again.known(RING)}
    assert not list((tmp_path / "b").glob("fetches/*"))  # what names the sellers is not written down


def test_no_request_left_says_nothing_about_an_item(tmp_path):
    site = Site(lambda asked: some(5))
    desk, _ = set_up(tmp_path, site)
    items = desk.round([RING])
    desk.why = "stopped"
    assert desk.check(items) == {}


# The rules -----------------------------------------------------------------------------------------------------------

def test_one_door_for_all_requests_and_off_until_the_proof(monkeypatch):
    for path in Path(market.__file__).parent.glob("*.py"):
        assert not re.search(r"urlopen|http\.client|import requests|import socket|cookie\b.*=|POESESSID", path.read_text(encoding="utf-8"), re.I), path
    monkeypatch.delenv("POE2_REAL_ITEMS", raising=False)
    assert not market.on()
    monkeypatch.setenv("POE2_REAL_ITEMS", "1")
    assert market.on()
    assert trade.SEARCH_MAX < trade.HOUR_MAX and desk_module.SEARCH_MAX is trade.SEARCH_MAX


def test_room_counts_this_hours_requests_whoever_sent_them(tmp_path):
    site = Site(lambda asked: some(1))
    desk, clock = set_up(tmp_path, site)
    client = desk.client
    assert (client.room(), client.room(20)) == (25, 20)
    client.search(LEAGUE, {"query": {"a": 1}})
    clock.now += 5
    other = set_up(tmp_path, site, clock, "b")[0].client
    assert (other.room(), other.room(20)) == (24, 19)
    clock.now += 3601
    assert other.room(20) == 20


# What can be asked for ------------------------------------------------------------------------------------------------

def test_what_a_kind_of_item_can_have():
    from builder.data import GameData
    from builder.market import lines

    data, wordings = GameData(), trade.vendored_stats()
    ring = lines.rolls(lines.mods_of(data, "accessory.ring"), wordings)
    assert ring[LIFE].top > 100 and not ring[LIFE].lower and "maximum Life" in ring[LIFE].text
    assert 40 <= ring[COLD].top <= 60
    chest = lines.rolls(lines.mods_of(data, "armour.chest"), wordings)
    assert chest[LIFE].top > ring[LIFE].top
    assert not any("Damage to Attacks" in r.text for r in chest.values())  # (a ring's, on a Grasping Mail)
    assert any(r.lower for r in chest.values())  # "35% reduced Attribute Requirements"
    low = lines.rolls(lines.mods_of(data, "accessory.ring", level=20), wordings)
    assert low[LIFE].top < ring[LIFE].top and all(lines.needs_level(m) <= 20 for m in lines.mods_of(data, "accessory.ring", level=20))
    kind = lines.kinds(data)
    assert (kind("Sapphire Ring"), kind("Zenith Vestments"), kind("no such base")) == ("accessory.ring", "armour.chest", None)
