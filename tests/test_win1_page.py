"""(WIN1) The price check from the click on the page to the stand-in trade site and back, in headless Edge (no window). The tool's
window is a stand-in too: it does what windows.py does, without a screen. The real window is tried on a hidden desktop by hand."""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

import pytest
from standin_trade import Standin, listing
from test_ui10_page import drive  # noqa: F401  (the fixture)
from test_win1_check import MEASURED, RATES

from builder import window
from builder.data.trade import HOST, RateLimiter, TradeClient
from builder.market.store import Store


class Shell:
    """A window without a screen: a trade view that opens pages of the stand-in site with the cookies the site gave it."""

    def __init__(self, site: Standin) -> None:
        self.site, self.alive, self.moved = site, True, threading.Event()
        self.trade = {"state": "closed", "status": None}
        self.told: list[dict] = []
        self.passed = False

    def _get(self, method: str, path: str, body=None):
        request = urllib.request.Request(self.site.address + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                         headers={"Cookie": "passed=1"} if self.passed else {})
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                return answer.status, dict(answer.headers.items()), answer.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers.items()), error.read().decode()

    def tell(self, **what) -> bool:
        self.told.append(what)
        if what["do"] == "trade" and what.get("path"):
            status, _, _ = self._get("GET", what["path"])
            self.trade = {"state": {200: "open", 403: "check"}.get(status, "unreachable"), "status": status}
            self.moved.set()
        return True

    def ask(self, method: str, path: str, body=None, timeout: float = 30.0) -> dict:
        status, headers, text = self._get(method, path, body)
        return {"status": status, "headers": headers, "body": text}

    def user_passes_the_check(self) -> None:
        self.passed = True
        self.tell(do="trade", path="/trade2")


@pytest.fixture
def shop(monkeypatch, tmp_path):
    """The server's trade client pointed at the stand-in site through the stand-in window."""
    from builder.web import app as web

    site = Standin(lambda asked: [listing(n, p, hours=1 + n) for n, p in enumerate([2, 50, 55, 60, 60, 70, 80, 90, 95, 99, 100, 101])])
    shell = Shell(site)
    monkeypatch.setattr(window, "current", shell)
    monkeypatch.setattr(window, "why_not", None)
    monkeypatch.setattr(web.trade, "cache_dir", tmp_path / "trade")
    monkeypatch.setattr(web.trade, "limiter", RateLimiter(tmp_path / "limits.json"))
    monkeypatch.setattr(web.trade, "stopped", None)
    monkeypatch.setattr(web.trade, "stats", lambda offline=False: {})
    monkeypatch.setattr(web.checks, "_store", Store(tmp_path / "seen.sqlite3"))
    table = type("Table", (), {"currency": RATES})()
    monkeypatch.setattr(web.prices, "table", lambda league=None, refresh=True: table)
    shell.site = site
    yield shell
    site.close()


def shown(*items) -> str:
    """The shopping list of these items, put on the page."""
    shopping = {"league": "Made-up League", "level": 90, "items": list(items), "total": 1.0, "budget": None, "ssf": False}
    return ("(() => { document.getElementById('shop')?.remove(); const at = document.createElement('div'); at.id = 'shop'; "
            f"at.append(shoppingSection({json.dumps(shopping)})); document.querySelector('main').prepend(at); return 'SHOWN it'; }})()")


def until(words: str, seconds: int = 25, where: str = "#shop") -> dict:
    """Wait for a text in the list."""
    return {"eval": f"new Promise((done) => {{ let n = 0; const t = setInterval(() => {{ n += 1; const text = document.querySelector('{where}').innerText; "
                    f"if (text.includes({json.dumps(words)})) {{ clearInterval(t); done('SAW it'); }} else if (n > {seconds * 5}) "
                    f"{{ clearInterval(t); done('no ' + {json.dumps(words)} + ' in: ' + text); }} }}, 200); }})"}


def text_as(name: str, where: str = "#shop .check") -> dict:
    return {"eval": f"'{name} ' + [...document.querySelectorAll('{where}')].map((n) => n.innerText).join(' || ')"}


OTHER = {**MEASURED, "slot": "Ring 2", "affixes": [{**MEASURED["affixes"][0], "text": "+110 to maximum Life"}]}
CLICK = "#shop button.check-button"


def test_a_click_shows_the_check_first_then_the_price_and_keeps_it(drive, shop):  # noqa: F811
    first = drive([{"eval": shown(MEASURED)}, {"click": CLICK}, until("shows its check for people"), text_as("CHECK")])
    assert "Pass it, then click again" in first["CHECK"]
    assert shop.site.seen == [] and shop.told[-1]["show"] and "person" in shop.told[-1]["words"]  # nothing asked; the user sees the check
    shop.user_passes_the_check()
    said = drive([{"eval": shown(MEASURED)}, {"click": CLICK}, until("sellers ·"), text_as("PRICE"),
                  {"eval": "document.querySelector('#shop details').open = true, 'OPENED it'"}, text_as("ASKED"),
                  {"eval": shown(MEASURED)}, until("sellers ·"), text_as("KEPT")])
    assert "0.5 to 0.7 divine · 9 sellers · their offers 2 h to 10 h old · looked at" in said["PRICE"] and ", just now" in said["PRICE"] and "Left out: 2 exalted." in said["PRICE"]
    assert "Asked for: Sapphire Ring with all 3 of these lines, at the same tier or better" in said["PRICE"] and "Nobody" not in said["PRICE"]
    assert "Ask on any base" in said["PRICE"] and "weaker" not in said["PRICE"]
    assert "+120 to maximum Life · counts from 96" in said["ASKED"]
    assert "Not asked for: 30% increased Light Radius" in said["ASKED"]
    assert "0.5 to 0.7 divine · 9 sellers" in said["KEPT"]  # (shown again without asking)
    assert [s["method"] for s in shop.site.seen] == ["POST", "GET"]


def test_a_site_that_wants_a_sign_in_is_put_before_the_user(drive, shop):  # noqa: F811
    shop.user_passes_the_check()
    shop.site.refuse = [(401, {})]
    said = drive([{"eval": shown(MEASURED, OTHER)}, {"eval": f"document.querySelectorAll('{CLICK}').forEach((b) => b.click()), 'CLICKED both'"},
                  until("signed in"), text_as("STOPPED")])
    assert "answers only when you are signed in. Sign in there, then click again." in said["STOPPED"]
    assert shop.told[-1]["show"] and "Sign in here" in shop.told[-1]["words"] and len(shop.site.seen) == 1  # (nobody in line is sent)


def test_clicks_stand_in_line_and_wait_for_the_pace_in_plain_sight(drive, shop):  # noqa: F811
    shop.user_passes_the_check()
    shop.site.slow = 0.7
    said = drive([{"eval": shown(MEASURED, OTHER)}, {"eval": f"document.querySelectorAll('{CLICK}').forEach((b) => b.click()), 'CLICKED both'"},
                  text_as("LINE"), until("The next look goes out in", 10), text_as("WAIT"),
                  {"eval": f"'BUTTONS ' + [...document.querySelectorAll('{CLICK}')].map((b) => b.textContent).join()"},
                  {"eval": "new Promise((done) => { let n = 0; const t = setInterval(() => { n += 1; const all = document.querySelectorAll('#shop .check-price').length; "
                           "if (all === 2 || n > 150) { clearInterval(t); done(all === 2 ? 'BOTH answered' : 'no second answer: ' + document.querySelector('#shop').innerText); } }, 200); })"}])
    assert "In line: 1 check before it" in said["LINE"] and "so that the trade site doesn't shut us out" in said["WAIT"]
    assert said["BUTTONS"] == "Check price,Don't wait"
    times = [s["at"] for s in shop.site.seen]
    assert len(times) == 4 and times[3] - times[0] > 10  # three in ten seconds, not four


def test_a_refusal_is_said_with_its_end_and_nobody_in_line_is_sent(drive, shop):  # noqa: F811
    shop.user_passes_the_check()
    shop.site.refuse = [(429, {"Retry-After": "60"})]
    said = drive([{"eval": shown(MEASURED, OTHER)}, {"eval": f"document.querySelectorAll('{CLICK}').forEach((b) => b.click()), 'CLICKED both'"},
                  until("told us to stop"), {"wait": 1500}, text_as("BOTH")])
    assert said["BOTH"].count("Nothing goes out until") == 2 and len(shop.site.seen) == 1


def test_nobody_sells_one_and_the_looser_question_is_a_click(drive, shop):  # noqa: F811
    shop.user_passes_the_check()
    shop.site.market = lambda asked: []
    said = drive([{"eval": shown(MEASURED)}, {"click": CLICK}, until("Nobody sells one like it"), text_as("NONE")])
    assert "Ask for weaker ones too" in said["NONE"] and "on any base" not in said["NONE"] and len(shop.site.seen) == 2
    said = drive([{"eval": shown(MEASURED)}, until("Nobody sells one like it"),
                  {"eval": "[...document.querySelectorAll('#shop .check button')].find((b) => b.innerText === 'Ask for weaker ones too').click(), 'CLICKED it'"},
                  until("Ask for 8 of 12"), text_as("NEAR")])
    assert "at least 10 of 12 points" in said["NEAR"] and len(shop.site.seen) == 3


def test_a_page_in_a_browser_without_the_window_keeps_its_links_and_says_how_to_get_it(drive, monkeypatch):  # noqa: F811
    from builder.window import get

    monkeypatch.setattr(window, "current", None)
    monkeypatch.setattr(get, "way", lambda: {"why": "one small package is missing", "how": "Get it here (about 1 MB, from pypi.org).", "click": True})
    monkeypatch.setattr(get, "fetch", lambda: "no way out to pypi.org")
    said = drive([{"eval": shown(MEASURED)}, {"wait": 500},
                  {"eval": f"'BUTTONS ' + [...document.querySelectorAll('#shop td.buy button')].filter((b) => !b.hidden).map((b) => b.textContent).join()"},
                  text_as("NOTE", ".window-note"), {"click": ".window-note button"}, until("did not work", 20, ".window-note"),
                  text_as("TRIED", ".window-note"),
                  text_as("CARD", "#window-card dd")])
    assert said["BUTTONS"] == "Trade" and "one small package is missing" in said["NOTE"] and "Get the window" in said["NOTE"]
    assert "no way out to pypi.org" in said["TRIED"] and "in your browser" in said["CARD"]


# The server's side ---------------------------------------------------------------------------------------------------

@pytest.fixture
def server(shop):
    import uvicorn

    from builder.web import app as web
    from test_ui9 import _free_port

    port = _free_port()
    running = uvicorn.Server(uvicorn.Config(web.app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=running.run, daemon=True)
    thread.start()
    until_there = time.monotonic() + 30
    while not running.started and time.monotonic() < until_there:
        time.sleep(0.05)

    def ask(path: str, body: dict | None = None) -> tuple[int, dict]:
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=None if body is None else json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return answer.status, json.load(answer)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    yield ask
    running.should_exit = True
    thread.join(timeout=10)


def test_only_the_trade_site_opens_in_the_window(server, shop):
    for url in ("https://example.com/", f"{HOST}/account", "file:///C:/", f"{HOST}.example.com/trade2", "javascript:1"):
        assert server("/api/window/open", {"url": url})[0] == 422
    assert shop.told == []
    url = f"{HOST}/trade2/search/poe2/Made-up%20League/abc"
    assert server("/api/window/open", {"url": url}) == (200, {"opened": True})
    assert shop.told[-1]["path"] == "/trade2/search/poe2/Made-up%20League/abc" and shop.told[-1]["show"]
    from builder.web import app as web

    assert len(web.trade.limiter._coupled(web.trade.limiter.clock())) == 2  # (the page's own search and read count)
    server("/api/window/open", {"url": f"{HOST}/trade2"})
    assert len(web.trade.limiter._coupled(web.trade.limiter.clock())) == 2


def test_without_a_window_nothing_is_asked(server, shop):
    shop.alive = False
    status, answer = server("/api/market/check", {"item": MEASURED})
    assert status == 409 and "own window" in answer["detail"] and shop.site.seen == []
    assert server("/api/window/open", {"url": f"{HOST}/trade2"}) == (200, {"opened": False})


def test_a_background_job_goes_through_the_window_and_never_shows_it(shop):
    from builder.data.trade import TradeStopped
    from builder.web import app as web

    with pytest.raises(TradeStopped, match="open it from Settings"):
        web.trade.search("Made-up League", {"query": {"type": "x"}}, even=True)
    assert [t.get("show") for t in shop.told] == [False] and shop.site.seen == []
    shop.user_passes_the_check()
    web.trade.limiter.check = 1.0  # (the plain way is closed; the window's isn't)
    assert web.trade.search("Made-up League", {"query": {"type": "x"}}, even=True)["total"] == 12
    assert isinstance(web.trade, TradeClient) and len(shop.site.seen) == 1


def test_the_check_coming_back_in_the_middle_is_put_before_the_user(server, shop):
    shop.user_passes_the_check()
    shop.passed = False  # (the site forgot)
    _, answer = server("/api/market/check", {"item": MEASURED, "league": "Made-up League"})
    assert answer["state"] == "stopped" and answer["kind"] == "check" and answer["until"] is None
    assert shop.told[-1]["show"] and shop.trade["state"] == "check"


def test_the_log_is_read_from_its_end(server, monkeypatch, tmp_path):
    monkeypatch.delenv("POE2_LOG", raising=False)
    assert server("/api/log")[0] == 404
    path = tmp_path / "log.txt"
    path.write_text("\n".join(f"line {n}" for n in range(500)), encoding="utf-8")
    monkeypatch.setenv("POE2_LOG", str(path))
    _, found = server("/api/log")
    assert found["lines"][-1] == "line 499" and len(found["lines"]) == 200
