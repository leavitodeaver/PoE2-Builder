"""What the page asks of the tool's own window (builder/window) and of the trade site through it: the price check, the trade
site beside the page, how to get the window where it is missing, the log (WIN1)."""

from __future__ import annotations

import math
import os
import time
import webbrowser
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from builder import window
from builder.data import unique_versions
from builder.data.trade import HOST, RateLimited, TradeClient, TradeError, TradeStopped
from builder.market.check import Checks
from builder.report.shopping import version_priced
from builder.window import get
from builder.window.door import Door

WORDS = "The trade site. Sign in here if you like: PoE2 Builder doesn't read what you type."
AT_ONCE = 2.0  # seconds a check waits by itself; a longer wait is told to the page, which counts it down
LOG_LINES = 200


class Page(BaseModel):
    url: str


class Item(BaseModel):
    item: dict
    part: str = Field("item", pattern=r"^(item|base|rune:.+)$")


class Check(Item):
    league: str | None = None
    least: int | None = Field(None, ge=-2, le=20)  # (check.ANY_BASE, check.NEAR, 0 a unique's looser version, or points)
    level: int | None = Field(None, ge=1, le=100)


class Known(BaseModel):
    items: list[Item] = Field(max_length=200)
    league: str | None = None


def alive() -> bool:
    return bool(window.current and window.current.alive)


def routes(checks: Checks, prices) -> APIRouter:
    """`prices`: the server's PriceFeed. From here on the client's lookups go through the window whenever there is one."""
    router, trade = APIRouter(), checks.client
    trade.door = Door(lambda: window.current)

    # The window ------------------------------------------------------------------------------------------------------

    @router.get("/api/window")
    def state() -> dict:
        """Whether the tool has its own window, what the trade site's view in it shows, and how to get a missing window."""
        here = alive()
        missing = None if here or window.current else {"said": window.why_not, **get.way()}
        return {"own": here, "trade": window.current.trade if here else None, "missing": missing, "log": bool(os.environ.get("POE2_LOG")),
                "stop": window.stop is not None and not here}

    @router.post("/api/window/front")
    def front() -> dict:
        """A second double-click on the launcher: the window comes to the front."""
        return {"shown": alive() and window.current.tell(do="front")}

    @router.post("/api/window/browser")
    def browser(request: Request) -> dict:
        """Our page in the user's own browser too."""
        webbrowser.open(str(request.base_url))
        return {"ok": True}

    @router.post("/api/window/get")
    def fetch() -> dict:
        """Add the missing package and open the window at once."""
        if (wrong := get.fetch()) is not None:
            raise HTTPException(502, f"That did not work: {wrong}")
        opened = window.open_now() if window.open_now else "start PoE2 Builder again"
        return {"opened": opened is None, "why": opened}

    @router.post("/api/stop")
    def stop() -> dict:
        if window.stop is None:
            raise HTTPException(409, "PoE2 Builder is stopped where it was started")
        window.stop()
        return {"ok": True}

    @router.get("/api/log")
    def log() -> dict:
        """The end of what the server has printed since it started (builder/start.py keeps it)."""
        path = os.environ.get("POE2_LOG")
        if not path:
            raise HTTPException(404, "PoE2 Builder was started without a log")
        try:
            lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as error:
            raise HTTPException(404, f"the log can't be read ({error})")
        return {"path": path, "lines": lines[-LOG_LINES:]}

    # The trade site beside the page ----------------------------------------------------------------------------------

    @router.post("/api/window/open")
    def open_trade(page: Page) -> dict:
        """Show a page of the trade site in the window: a search, or its start page. {"opened": False} without a window."""
        if not page.url.startswith(f"{HOST}/trade2"):
            raise HTTPException(422, "only the trade site opens here")
        if not alive():
            return {"opened": False}
        if len(page.url) > len(f"{HOST}/trade2/search/poe2/") and page.url.count("/") > 6:
            trade.page_opened()  # (a search: the site's page asks for it and reads its first items, which the pace counts)
        return {"opened": window.current.tell(do="trade", words=WORDS, path=page.url.removeprefix(HOST), show=True)}

    @router.post("/api/window/forget")
    def forget() -> dict:
        """Delete what the trade site left in the window: a sign-in, the passed check."""
        return {"ok": alive() and window.current.tell(do="forget")}

    # The price check -------------------------------------------------------------------------------------------------

    @router.post("/api/market/check")
    def check(body: Check) -> dict:
        """One item's price check: {"state": "found" | "none", ...} (market/check.py), or "wait" (seconds by the pace) or
        "stopped" (why, and until when). It asks once; what comes after a wait or a stop is the page's, or the user's, next call."""
        if not alive():
            raise HTTPException(409, "The price check needs PoE2 Builder's own window")
        league = body.league or prices.default_league()
        try:
            rates = prices.table(league, refresh=False).currency
        except Exception:
            rates = {}
        if not rates.get("exalted"):
            raise HTTPException(503, f"No currency rates for {league} yet, so asking prices can't be compared: refresh the prices in Settings")
        try:
            if (wait := trade.ready(more=1)) > AT_ONCE:
                return {"state": "wait", "wait": math.ceil(wait), "others": others(trade)}
            found = checks.run(league, body.item, rates, body.part, body.least, body.level)
        except TradeStopped as stopped:
            return {"state": "stopped", "kind": stopped.kind, "until": time.time() + stopped.wait if stopped.wait else None,
                    "why": str(stopped)}
        except RateLimited as limited:
            return {"state": "wait", "wait": math.ceil(limited.wait), "others": others(trade)}
        except TradeError as error:
            raise HTTPException(502, str(error)[:1].upper() + str(error)[1:])
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(422, f"not a shopping-list item ({error})")
        if body.item.get("kind") == "unique" and body.part == "item" and body.item.get("version_lines") and body.least is None:
            found["version"] = _version(league, body.item, found)
        return found

    @router.post("/api/market/known")
    def known(body: Known) -> dict:
        """The last check of each item, None where there was none."""
        league = body.league or prices.default_league()
        try:
            return {"checks": [checks.known(league, one.item, one.part) for one in body.items]}
        except (KeyError, TypeError) as error:
            raise HTTPException(422, f"not a shopping-list item ({error})")

    return router


def others(trade: TradeClient) -> int:
    """How many lookups of others on this connection the site counted in the last five minutes."""
    return len(trade.limiter.others(300, trade.limiter.clock()))


def _version(league: str, item: dict, found: dict) -> dict:
    """A unique's chosen version keeps its price for the next search, as a Trade click does (data/unique_versions.py)."""
    link = {"asking": {"cheapest": found["low"], "typical": found["high"], "listings": found["sellers"]}} if found["state"] == "found" else {}
    lines = item["version_lines"]
    priced = version_priced([{"matches": "this version", "total": found["total"], "url": found["url"]}], link, all(l.get("id") for l in lines))
    return unique_versions.record(league, item["name"], item["variants"], priced)
