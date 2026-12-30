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
from builder.data.trade import RateLimiter, TradeClient, TradeStopped, ready_url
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


# ---- U329: the anvil gives one of several versions
SVALINN = "Runemastered Crucible Tower Shield"


def test_a_wanted_version_takes_as_many_tries_as_there_are_versions():
    t = table({"Svalinn": [("Crucible Tower Shield", 1.0)]})
    once = bv.copy_price(t, "Svalinn", SVALINN, row="Runic Ward 250")
    wanted = bv.copy_price(t, "Svalinn", SVALINN, row="Runic Ward 250", versions=4)
    assert once["divine"] == pytest.approx(1.0 + 25 * 0.001 + 0.2) and wanted["divine"] == pytest.approx(4 * once["divine"])
    assert wanted["how"].startswith("about 4 tries, each poe.ninja: Svalinn on Crucible Tower Shield") and wanted["confidence"] == "low"
    # bought: a listing says the base, not the version; making it is the most it should cost
    t = table({"Svalinn": [("Crucible Tower Shield", 1.0), (SVALINN, 2.0)]})
    bought = bv.copy_price(t, "Svalinn", SVALINN, row="Runic Ward 250", versions=4)
    assert bought["divine"] == 2.0 and bought["confidence"] == "low"
    assert "check it's the Runic Ward 250 one" in bought["how"] and "mixes its 4 versions" in bought["how"] and "4.9 div" in bought["how"]
    # (one version: as before)
    assert "mixes" not in bv.copy_price(t, "Svalinn", SVALINN)["how"]


def test_quill_rains_second_version_is_a_second_step_not_a_draw():
    t = table({"Quill Rain": [("Shortbow", 0.01)]})
    base = "Runeforged Shortbow"
    first, second = (bv.copy_price(t, "Quill Rain", base, step=n)["divine"] for n in (1, 2))
    assert first == pytest.approx(0.01 + 200 * 0.0001 + 0.002)
    assert second == pytest.approx(first + 5 * 0.001 + 0.04)
    assert "then again: Exceptional Verisium x5" in bv.copy_price(t, "Quill Rain", base, step=2)["how"]
    no_crest = {k: v for k, v in MATS.items() if k != "Uhtred's Crest of the Chalice"}
    t = table({"Quill Rain": [("Shortbow", 0.01)]}, no_crest)
    assert bv.copy_price(t, "Quill Rain", base, step=2) is None and bv.copy_price(t, "Quill Rain", base) is not None
    copy = {"base": base, "row_id": "FourBowVerisium2b", "anvil": True, "index": 2, "raw": ""}
    assert bv.with_versions("Quill Rain", copy)["step"] == 2 and "versions" not in bv.with_versions("Quill Rain", copy)
    assert bv.with_versions("Quill Rain", {**copy, "row_id": "FourBowVerisium2a"}) == {**copy, "row_id": "FourBowVerisium2a"}


def test_every_copy_says_what_the_draw_means():
    belt = "Rarity: UNIQUE\nWaistgate\nHeavy Belt\n{base:2}Runemastered Heavy Belt\n{base:1,2}Has (1-2) Charm Slot\n{base:2}Flasks gain charges"
    got = bv.with_versions("Waistgate", {"base": "Runemastered Heavy Belt", "index": 2, "raw": belt, "anvil": True})
    assert got["versions"] == 4 and 'the version with "Flasks gain charges"' in got["price_note"] and "at random" in got["price_note"]
    row = bv.with_versions("Svalinn", {"base": SVALINN, "row": "Runic Ward 250", "index": 3, "raw": "", "anvil": True})
    assert row["versions"] == 4 and "this is the version" not in row["price_note"]
    # a version no recipe makes isn't in the draw; nor is a unique whose recipe gives one result
    eyes = {"base": "Runemastered Venerable Defender", "row": "Armour 112, Evasion 102", "index": 2, "raw": "", "anvil": False}
    assert bv.with_versions("Eyes of the Runefather", eyes) == eyes
    other = {"base": "Runemastered Heavy Belt", "index": 2, "raw": belt, "anvil": True}
    assert bv.with_versions("Headhunter", other) == other


def test_the_versions_counted_are_the_games_own_rows():
    rows = ROOT / "data" / "game-27643583" / "tables" / "BaseItemTypes.json"
    if not rows.exists():
        pytest.skip("no game tables 27643583")
    count = collections.Counter(r["Name"] for r in json.loads(rows.read_text(encoding="utf-8"))
                                if re.search(r"Verisium(Unique\d+|\d+[a-d]?)$", r["Id"]))
    shared = {"Runemastered Torment Club": 6, "Runemastered Venerable Defender": 4}  # (two uniques; one row without a recipe)
    for (unique, base), n in bv.ANVIL_VERSIONS.items():
        assert count[base] == shared.get(base, n), (unique, base)


# ---- U323: a check for a browser is no pace
CHECK = Headers({"Cf-Mitigated": "challenge"})


def refused(headers=CHECK, code=403):
    return urllib.error.HTTPError("u", code, "Forbidden", headers, None)


def test_the_check_is_named_and_never_asked_again(tmp_path):
    clock = Clock()
    site = FakeSite([refused()])
    c = client(tmp_path, clock, site)
    with pytest.raises(TradeStopped) as stopped:
        c.search("L", {"query": {"type": "x"}})
    assert stopped.value.kind == "check" and stopped.value.final and "Cloudflare" in str(stopped.value)
    assert "slowed" not in str(stopped.value) and stopped.value.wait == 0
    clock.now += 7 * 24 * 3600  # (a week on, in another process: still not asked)
    other = FakeSite([])
    fresh = TradeClient(tmp_path / "b", RateLimiter(tmp_path / "limits.json", clock=clock), opener=other, sleep=lambda s: None)
    for ask in (lambda: fresh.search("L", {"query": {"type": "y"}}), lambda: fresh.fetch(["i"], "q")):
        with pytest.raises(TradeStopped) as again:
            ask()
        assert again.value.kind == "check"
    assert len(site.requests) == 1 and other.requests == []


def test_a_click_gets_the_search_ready_to_open(tmp_path):
    c = client(tmp_path, Clock(), FakeSite([refused()]))
    line = {"kind": "gem", "name": "Rakiata's Flow"}
    for _ in range(2):  # (the click that meets the check, and the next one)
        link = shopping.trade_link(c, "Some League", line)
        assert link["total"] is None and "browser" in link["unasked"] and "version" not in link
        head, packed = link["url"].rsplit("/", 1)
        assert head == "https://www.pathofexile.com/trade2/search/poe2/Some%20League"
        assert json.loads(gzip.decompress(base64.urlsafe_b64decode(packed))) == shopping.ladder(line)[0][1]["query"]
    assert link["url"] == ready_url("Some League", shopping.ladder(line)[0][1])
    # GGG's own refusals are still what they were
    c = client(tmp_path / "ggg", Clock(), FakeSite([refused(Headers({"Retry-After": "600"}), 429)]))
    with pytest.raises(TradeStopped) as stopped:
        shopping.trade_link(c, "Some League", line)
    assert stopped.value.kind == "ggg" and stopped.value.wait == 600


def test_the_price_jobs_stop_at_once_and_say_why(tmp_path, monkeypatch):
    site = FakeSite([refused()])
    clock, c, cal = calibration(tmp_path / "rares", site)
    cal.sleep = lambda s: pytest.fail("nothing to wait for")
    with pytest.raises(TradeStopped):
        cal._call(c.search, "L", {"query": {"type": "T"}}, even=True)
    # the corruption enchants: every row names it, without a request
    rows = enchant_prices.calibrate(c, "L", {}, targets=[("weapon.wand", "SomeMod", "123")])
    assert [r["error"] for r in rows.values()] == [trade.CHECK_MESSAGE]
    # the unique versions: the job ends
    entry = {"kind": "unique", "name": "Some Unique", "base": "Some Base", "variants": ["One"], "version_lines": []}
    monkeypatch.setattr(version_prices, "version_entries", lambda data, stats: ([entry, entry], []))
    job = version_prices.VersionPricing(c, SimpleNamespace(table=lambda league, refresh: SimpleNamespace(currency={})), None)
    job.status = {"state": "running", "done": 0, "total": 0}
    job._run("L")
    assert job.status["state"] == "stopped" and trade.CHECK_MESSAGE in job.status["message"] and "0 of 2" in job.status["message"]
    assert len(site.requests) == 1
