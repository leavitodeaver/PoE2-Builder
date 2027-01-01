"""(PRICE1, part 1; THE USER 26 Dec 2026: "the tool needs to be able to look up prices on the fly") Prices refresh without
a button (builder/data/prices.py freshen), goods of the Currency Exchange at what they really traded for (GGG's public
feed, builder/data/exchange_feed.py), and the result says where its prices are from and how old. Nothing here asks the net."""
import gzip
import io
import json
import threading
import time
import urllib.error

import pytest

from builder.data import exchange_feed, prices
from builder.data.exchange_feed import HOUR, HOURS, KEEP_HOURS, ExchangeFeed, compact, pooled

ORB = "Metadata/Items/Currency/"
DIV, EX, CH = ORB + "CurrencyModValues", ORB + "CurrencyAddModToRare", ORB + "CurrencyRerollRare"
RUNE = "Metadata/Items/SoulCores/RuneWardSpecial3"
L = "Conquerors of Wraeclast"
NOW = 1798353000.0  # 27 Dec 2026, some minutes after an hour began
LAST = int(NOW) // HOUR * HOUR - HOUR


def market(good, orb, bought, paid, league=L):
    return {"league": league, "market_pair": [good, orb], "volume_traded": {good: bought, orb: paid}}


def digest(hour, *markets):
    return {"next_change_id": hour + HOUR, "markets": list(markets)}


class Net:
    """Stands in for urllib's urlopen: answers by url, counts what was asked, or has no net at all."""

    def __init__(self, answers=None, down=False):
        self.answers, self.down, self.asked = answers or {}, down, []

    def __call__(self, request, timeout=None):
        self.asked.append(request.full_url)
        if self.down:
            raise urllib.error.URLError("no net")
        answer = self.answers(request.full_url) if callable(self.answers) else self.answers.get(request.full_url)
        if answer is None:
            raise urllib.error.HTTPError(request.full_url, 404, "not found", {}, None)
        body = io.BytesIO(gzip.compress(json.dumps(answer).encode("utf-8")) if "poecdn" in request.full_url
                          else json.dumps(answer).encode("utf-8"))
        body.headers = {"ETag": "x"}
        return body


def ninja_list(kind, lines):
    return {"items": [{"id": i, "name": n} for i, n, _ in lines], "lines": [{"id": i, "name": n, "primaryValue": v}
                                                                           for i, n, v in lines]}


def write_lists(folder, at, currency=(("exalted", "Exalted Orb", 0.004),), uniques=(("x", "Benevolence", 7.0),)):
    for name in prices.EXCHANGE_TYPES + prices.UNIQUE_TYPES:
        kind = "uniques" if name in prices.UNIQUE_TYPES else "exchange"
        lines = currency if name == "Currency" else uniques if name == "UniqueAccessories" else ()
        path = folder / L / kind / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"fetched_at": at, "etag": "e", "url": "", "payload": ninja_list(name, lines)}), encoding="utf-8")


@pytest.fixture
def names(monkeypatch):
    monkeypatch.setattr(prices, "item_names", lambda: {DIV: "Divine Orb", EX: "Exalted Orb", CH: "Chaos Orb",
                                                       RUNE: "Warding Rune of Disintegration"})


@pytest.fixture
def awake(monkeypatch):
    monkeypatch.setenv(prices.SWITCH_REFRESH, "1")
    monkeypatch.setattr(prices, "REQUEST_SPACING_SECONDS", 0.0)
    monkeypatch.setattr(exchange_feed, "SPACING_SECONDS", 0.0)


# What a digest says --------------------------------------------------------------------------

def test_a_good_costs_the_divines_paid_for_it_by_the_number_bought():
    hour = compact(digest(0, market(EX, DIV, 4000, 10), market(RUNE, EX, 2, 800), market(DIV, RUNE, 3, 1),
                          market(RUNE, DIV, 0, 5), market(RUNE, DIV, 7, 7, league="Standard")))
    assert set(hour) == {L, "Standard"}
    found = pooled([hour[L]])
    assert found[EX] == (10 / 4000, 10)
    # 2 runes for 800 Exalted (2 divine) and 1 for 3 divine: 5 divine for 3 runes; the market with nothing sold says nothing
    assert found[RUNE][0] == pytest.approx(5 / 3) and found[RUNE][1] == pytest.approx(5)
    assert DIV not in found


def test_an_orb_nobody_sold_for_divines_prices_nothing():
    found = pooled([compact(digest(0, market(RUNE, CH, 1, 25)))[L]])
    assert RUNE not in found  # (its worth in divines isn't known: no price beats a made-up one)


# Asking for it --------------------------------------------------------------------------------

def feed(tmp_path, net, now=NOW):
    return ExchangeFeed(tmp_path, "test", opener=net, clock=lambda: now, sleep=lambda s: None)


def every_hour(url):
    hour = int(url.rsplit("/", 1)[1])
    return digest(hour, market(EX, DIV, 400, 1), market(RUNE, DIV, 1, 2))


def test_the_first_refresh_asks_for_six_hours_then_one_an_hour(tmp_path):
    net = Net(every_hour)
    assert feed(tmp_path, net).refresh() == {"fetched": HOURS, "problem": None}
    assert net.asked[0].endswith(f"/poe2/{LAST}") and len(net.asked) == HOURS
    assert feed(tmp_path, net).refresh()["fetched"] == 0 and len(net.asked) == HOURS  # nothing new: nobody asked
    assert feed(tmp_path, net, NOW + HOUR).refresh()["fetched"] == 1
    assert net.asked[-1].endswith(f"/poe2/{LAST + HOUR}")
    # what is older than a day leaves the disk
    feed(tmp_path, net, NOW + (KEEP_HOURS + 8) * HOUR).refresh()
    assert min(feed(tmp_path, net).held()) >= LAST + 8 * HOUR


def test_an_hour_not_out_yet_is_passed_over(tmp_path):
    net = Net(lambda url: digest(LAST) if url.endswith(str(LAST)) else every_hour(url))
    assert feed(tmp_path, net).refresh() == {"fetched": HOURS - 1, "problem": None}
    assert LAST not in feed(tmp_path, net).held()


def test_without_a_net_the_hours_on_disk_stay(tmp_path):
    feed(tmp_path, Net(every_hour)).refresh()
    down = Net(down=True)
    got = feed(tmp_path, down, NOW + 3 * HOUR).refresh()
    assert got["fetched"] == 0 and "no net" in got["problem"] and len(down.asked) == 1  # (one try, no hammering)
    traded, at = feed(tmp_path, down, NOW + 3 * HOUR).traded(L)
    assert traded[RUNE].divine == 2 and at == LAST + HOUR


def test_a_good_nobody_traded_lately_is_priced_on_the_day(tmp_path):
    def answer(url):
        hour = int(url.rsplit("/", 1)[1])
        return digest(hour, market(EX, DIV, 400, 1), *([market(RUNE, DIV, 1, 9)] if hour == LAST else []))

    feed(tmp_path, Net(answer)).refresh()
    feed(tmp_path, Net(answer), NOW + 8 * HOUR).refresh()
    traded, _ = feed(tmp_path, Net(answer), NOW + 8 * HOUR).traded(L)
    assert traded[RUNE].hours == KEEP_HOURS and traded[RUNE].divine == 9 and traded[EX].hours == HOURS


# The table ------------------------------------------------------------------------------------

def test_what_traded_beats_the_list_and_every_currency_follows(tmp_path, names):
    write_lists(tmp_path, LAST)
    feed(tmp_path, Net(every_hour)).refresh()
    table = prices.PriceFeed(tmp_path).table(L, refresh=False)
    assert table.exchange["Exalted Orb"].divine == 1 / 400 and table.exchange["Exalted Orb"].category == "Currency"
    assert table.currency["exalted"] == 1 / 400 and table.currency["divine"] == 1.0
    assert table.exchange["Warding Rune of Disintegration"].divine == 2  # (poe.ninja doesn't list it)
    assert table.exchange["Exalted Orb"].source == exchange_feed.SOURCE
    assert table.unique("Benevolence").divine == 7.0 and table.unique("Benevolence").source == "poe.ninja"
    assert table.origin["exchange"] == {"source": exchange_feed.SOURCE, "at": LAST + HOUR, "count": 2, "hours": HOURS}
    assert table.origin["uniques"]["at"] == LAST


def test_a_list_refreshed_long_after_the_feed_stopped_wins(tmp_path, names):
    now = time.time()
    feed(tmp_path, Net(every_hour), now - 40 * HOUR).refresh()
    write_lists(tmp_path, now)
    table = prices.PriceFeed(tmp_path).table(L, refresh=False)
    assert table.exchange["Exalted Orb"].divine == 0.004 and table.currency["exalted"] == 0.004
    assert table.origin["exchange"]["source"] == "poe.ninja" and table.origin["exchange"]["at"] == now


def test_two_tables_share_a_stamp_only_with_the_same_prices(tmp_path, names):
    write_lists(tmp_path, LAST)
    first = prices.PriceFeed(tmp_path).table(L, refresh=False).origin["stamp"]
    assert prices.PriceFeed(tmp_path).table(L, refresh=False).origin["stamp"] == first
    write_lists(tmp_path, LAST, uniques=(("x", "Benevolence", 1.39),))
    assert prices.PriceFeed(tmp_path).table(L, refresh=False).origin["stamp"] != first


# Fresh without a button -----------------------------------------------------------------------

def ninja_or_ggg(url):
    if "poecdn" in url:
        return every_hour(url)
    return ninja_list("", [("exalted", "Exalted Orb", 0.0025)]) if "type=Currency" in url else ninja_list("", [])


def test_only_what_has_grown_old_is_asked_for(tmp_path, names, awake, monkeypatch):
    net = Net(ninja_or_ggg)
    monkeypatch.setattr("urllib.request.urlopen", net)
    write_lists(tmp_path, time.time() - 2 * HOUR)  # (lists of today: only the exchange's own hours are missing)
    fresh = prices.PriceFeed(tmp_path)
    assert fresh.freshen(L, wait=30)
    assert len(net.asked) == HOURS and all("poecdn" in url for url in net.asked)
    write_lists(tmp_path, time.time() - 30 * HOUR)
    net.asked.clear()
    fresh = prices.PriceFeed(tmp_path)
    assert fresh.freshen(L, wait=30)
    assert len(net.asked) == len(prices.EXCHANGE_TYPES + prices.UNIQUE_TYPES) and not any("poecdn" in u for u in net.asked)
    assert not any("pathofexile.com" in url for url in net.asked)  # the trade site is a click's alone
    net.asked.clear()
    assert fresh.freshen(L, wait=30) and net.asked == []


def test_no_net_leaves_the_old_prices_and_asks_again_only_after_a_while(tmp_path, names, awake, monkeypatch):
    net = Net(down=True)
    monkeypatch.setattr("urllib.request.urlopen", net)
    at = time.time() - 13 * 24 * HOUR
    write_lists(tmp_path, at)
    stale = prices.PriceFeed(tmp_path)
    assert stale.freshen(L, wait=30)
    asked = len(net.asked)
    assert asked == 1 + len(prices.EXCHANGE_TYPES + prices.UNIQUE_TYPES)  # (one try each)
    assert stale.freshen(L, wait=30) and len(net.asked) == asked  # (not again within RETRY_SECONDS)
    table = stale.table(L, refresh=False)
    assert table.unique("Benevolence").divine == 7.0
    assert table.origin["read_at"] - table.origin["uniques"]["at"] > table.origin["old_after"]  # (the page says it in red)


def test_a_slow_source_holds_a_search_only_so_long(tmp_path, names, awake, monkeypatch):
    go = threading.Event()

    def slow(url):
        go.wait(20)
        return ninja_or_ggg(url)

    monkeypatch.setattr("urllib.request.urlopen", Net(slow))
    write_lists(tmp_path, time.time() - 30 * HOUR)
    late = prices.PriceFeed(tmp_path)
    start = time.monotonic()
    assert not late.freshen(L, wait=0.3) and time.monotonic() - start < 5
    assert late.table(L, refresh=False).unique("Benevolence").divine == 7.0  # (the search goes on with the old ones)
    go.set()
    assert late.freshen(L, wait=30)


def test_the_tests_and_a_frozen_comparison_ask_nobody(tmp_path, monkeypatch):
    net = Net(down=True)
    monkeypatch.setattr("urllib.request.urlopen", net)
    monkeypatch.setenv(prices.SWITCH_REFRESH, "0")
    assert prices.PriceFeed(tmp_path).freshen(L, wait=5) and net.asked == []


def test_a_reader_never_sees_half_a_file(tmp_path):
    path, stop, wrong = tmp_path / "list.json", threading.Event(), []
    exchange_feed.write_atomic(path, json.dumps({"n": 0, "pad": "x" * 200_000}))

    def read():
        while not stop.is_set():
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except ValueError as error:
                wrong.append(error)
            except PermissionError:  # (Windows, the instant the file is swapped)
                pass

    reader = threading.Thread(target=read)
    reader.start()
    for n in range(60):
        exchange_feed.write_atomic(path, json.dumps({"n": n, "pad": "x" * 200_000}))
    stop.set()
    reader.join()
    assert wrong == [] and [p.name for p in tmp_path.iterdir()] == ["list.json"]


def test_two_writers_of_one_file_never_take_each_others_away(tmp_path):
    """(U303) The button pressed while the tool refreshes by itself: both write the same lists at once."""
    path, wrong, start = tmp_path / "list.json", [], threading.Barrier(2)

    def write(who):
        start.wait()
        for n in range(80):
            try:
                exchange_feed.write_atomic(path, json.dumps({"who": who, "n": n, "pad": "x" * 50_000}))
            except OSError as error:
                wrong.append(error)

    writers = [threading.Thread(target=write, args=(who,)) for who in "ab"]
    for thread in writers:
        thread.start()
    for thread in writers:
        thread.join()
    assert wrong == [] and [p.name for p in tmp_path.iterdir()] == ["list.json"]
    assert json.loads(path.read_text(encoding="utf-8"))["n"] == 79


@pytest.mark.parametrize("answer", [[], [{"league": L}], "sorry", {"markets": "none"}, {"markets": {"a": 1}}, 7])
def test_an_odd_answer_of_the_feed_ends_the_asking_not_the_refresh(tmp_path, answer):
    """(U304) It raised out of the refresh, so poe.ninja's lists weren't asked either."""
    got = feed(tmp_path, Net(lambda url: answer if url.endswith(str(LAST)) else every_hour(url))).refresh()
    assert got["fetched"] == 0 and "something else" in got["problem"]


def test_a_market_told_oddly_is_passed_over_and_the_others_still_price():
    whole = market(RUNE, DIV, 1, 2)
    odd = [None, "text", {}, {**whole, "league": None}, {k: v for k, v in whole.items() if k != "league"},
           {**whole, "market_pair": RUNE}, {**whole, "market_pair": [RUNE, None]}, {**whole, "volume_traded": [1, 2]},
           {**whole, "volume_traded": {RUNE: "1", DIV: 2}}]
    assert compact(digest(0, *odd, whole)) == compact(digest(0, whole)) == {L: {RUNE: {DIV: [1, 2]}}}


@pytest.mark.parametrize("left", ['{"fetched_at": 1.0, "payl', "", "[]", '{"etag": "e"}'])
def test_a_list_cut_off_on_disk_is_asked_for_again(tmp_path, names, awake, monkeypatch, left):
    """(U302) Neither the refresh by itself nor the button got past a file that an older version had cut off."""
    write_lists(tmp_path, NOW)
    path = tmp_path / L / "exchange" / "Currency.json"
    path.write_text(left, encoding="utf-8")
    monkeypatch.setattr(prices.urllib.request, "urlopen", Net(lambda url: ninja_list("Currency", (("exalted", "Exalted Orb", 0.005),))))
    payload, status = prices.PriceFeed(tmp_path)._fetch("https://poe.ninja/x", path, 1e9, False)
    assert status == "fetched" and payload["lines"][0]["primaryValue"] == 0.005
    assert json.loads(path.read_text(encoding="utf-8"))["payload"] == payload


# Before a search ------------------------------------------------------------------------------

def test_a_search_asks_for_todays_prices_before_it_reads_them(tmp_path):
    from types import SimpleNamespace

    from builder.request.schema import BuildRequest
    from builder.web.runs import RunManager

    calls = []

    class Feed:
        def freshen(self, league, wait=0.0):
            calls.append(("freshen", league, wait))
            return wait > 0

        def table(self, league, refresh=False):
            calls.append(("table", league))
            return "table"

    told = []
    manager = SimpleNamespace(prices=Feed(), _note=lambda record, kind, message: told.append(message))
    assert RunManager._prices(manager, None, BuildRequest(league=L)) == "table"
    assert [c[0] for c in calls] == ["freshen", "freshen", "table"] and calls[1][2] > 0
    assert told == ["Asking for today's prices"]


# The page (headless Edge, no window) ----------------------------------------------------------

def test_a_good_nobody_traded_lately_says_so_in_its_own_line(tmp_path, monkeypatch):
    """(The manager, 27 Dec) a price that isn't the last six hours' trades names itself; the others stay as they are."""
    from builder.data.exchange_feed import Traded
    write_lists(tmp_path, time.time(), currency=(("divine", "Divine Orb", 1.0), ("exalted", "Exalted Orb", 0.004), ("a", "Busy Rune", 1.0), ("b", "Slow Rune", 2.0),
                                                 ("c", "Lost Rune", 3.0)))
    feed = prices.PriceFeed(tmp_path)
    traded = {"Exalted Orb": Traded(0.004, 9.0, HOURS), "Busy Rune": Traded(1.1, 9.0, HOURS), "Slow Rune": Traded(2.2, 9.0, KEEP_HOURS)}
    monkeypatch.setattr(feed, "exchange_prices", lambda league: (traded, time.time()))
    table = feed.table(L, refresh=False)
    quiet = table.exchange_quiet()
    assert set(quiet) == {"Slow Rune", "Lost Rune"}
    assert quiet["Slow Rune"].startswith("what it traded for in the last 24 hours") and "last 6 hours" in quiet["Slow Rune"]
    assert quiet["Lost Rune"].startswith("poe.ninja exchange") and table.exchange["Lost Rune"].divine == 3.0
    monkeypatch.setattr(feed, "exchange_prices", lambda league: ({}, None))  # (no feed at all: the head says so, not each line)
    assert feed.table(L, refresh=False).exchange_quiet() == {}


# One set of prices ------------------------------------------------------------------------------

def put_beside(folder, tier1, ask):
    """The three price files that aren't lists, in a price folder: the rare formula, a unique's version, an enchant."""
    from builder.data import rare_prices, unique_versions
    from builder.report import enchant_prices
    model = rare_prices.RarePriceModel(league=L, fitted_at=time.time(), samples={"ring": 3}, covered={"by_category": {}})
    model.params["tier"]["1"] = tier1
    (folder / L).mkdir(parents=True, exist_ok=True)
    (folder / L / rare_prices.MODEL_FILE).write_text(json.dumps(model.payload()), encoding="utf-8")
    (folder / L / unique_versions.FILE).write_text(json.dumps({"versions": {"Megalomaniac | A": {
        "name": "Megalomaniac", "variants": ["A"], "listed": 4, "price": ask, "priced_at": time.time()}}}), encoding="utf-8")
    (folder / L / enchant_prices.FILE).write_text(json.dumps({"rows": {"ring|x": {"premium": ask}}}), encoding="utf-8")


def test_a_search_takes_every_price_from_the_table_it_was_given(tmp_path, names, monkeypatch):
    """(The manager, 27 Dec) a frozen table's run read the rare formula, the unique versions and the enchants from the
    shared folder all the same, so a refit in between changed one arm of a comparison."""
    from builder.data import rare_prices, unique_versions
    from builder.report import enchant_prices
    from builder.request.schema import BuildRequest
    from builder.search.context import make_payload
    frozen, shared = tmp_path / "frozen", tmp_path / "shared"
    write_lists(frozen, time.time())
    put_beside(frozen, 1.5, 7.0)
    put_beside(shared / "prices", 9.0, 99.0)
    for module in (rare_prices, unique_versions, enchant_prices):
        monkeypatch.setattr(module, "DATA_ROOT", shared)
    table = prices.PriceFeed(frozen).table(L, refresh=False)
    payload = make_payload(BuildRequest(), table)
    assert payload["rare_model"]["params"]["tier"]["1"] == 1.5
    assert [v["price"] for v in payload["unique_versions"].values()] == [7.0]
    assert payload["corrupt_enchant_prices"] == {"ring|x": {"premium": 7.0}}
    # a refit in the table's own folder is another set of prices, and the stamp says so
    put_beside(frozen, 1.6, 7.0)
    assert prices.PriceFeed(frozen).table(L, refresh=False).origin["stamp"] != table.origin["stamp"]


def test_a_table_saved_before_this_still_reads_the_shared_folder(tmp_path, monkeypatch):
    from builder.data import rare_prices, unique_versions
    from builder.report import enchant_prices
    from builder.request.schema import BuildRequest
    from builder.search.context import make_payload
    put_beside(tmp_path / "prices", 2.5, 11.0)
    for module in (rare_prices, unique_versions, enchant_prices):
        monkeypatch.setattr(module, "DATA_ROOT", tmp_path)
    old = prices.PriceTable(L, {}, {}, 0.0)
    del old.__dict__["origin"], old.__dict__["beside"]  # (as one pickled by an older version comes back)
    assert old.exchange_from() == "poe.ninja exchange"
    payload = make_payload(BuildRequest(), old)
    assert payload["rare_model"]["params"]["tier"]["1"] == 2.5 and payload["corrupt_enchant_prices"]["ring|x"]["premium"] == 11.0
    assert [v["price"] for v in payload["unique_versions"].values()] == [11.0]


from test_ui10_page import drive  # noqa: E402, F401 (the fixture)


def test_the_result_says_where_its_prices_are_from_and_how_old(drive):  # noqa: F811
    day = 24 * HOUR
    origin = {"league": L, "read_at": NOW, "old_after": 3 * day, "stamp": "x",
              "uniques": {"source": "poe.ninja", "at": NOW - 13 * day, "count": 478},
              "exchange": {"source": exchange_feed.SOURCE, "at": NOW - 40 * 60, "count": 695, "hours": 6},
              "rares": {"source": "estimate", "at": NOW - 2 * day, "count": 28}}
    look = (f"(() => {{ const line = pricesLine({{prices_from: {json.dumps(origin)}}}); return 'LINE ' + line.innerText + ' RED ' + "
            "[...line.querySelectorAll('.error-text')].map((n) => n.innerText).join('|'); })()")
    said = drive([{"eval": look}, {"eval": "'OLDER ' + (pricesLine({}) === null)"}])
    line, red = said["LINE"].split(" RED ")
    assert "uniques from poe.ninja, 13 days old" in line and "game's own exchange, 40 min old" in line, line
    assert "rares ESTIMATED by a formula from 28 trade samples, 48 h old" in line or "2 days old" in line, line
    assert red == "uniques from poe.ninja, 13 days old", red
    assert said["OLDER"] == "true"  # (a result saved before this says nothing)
