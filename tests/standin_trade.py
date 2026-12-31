"""A stand-in for the trade site on this PC (WIN1): its check page, a search, reads, the pace headers, a 429, a 403.

No test of ours asks the real site anything: the window's trade view and the lookups are pointed here. Made-up items and
sellers. Run by hand: python tests/standin_trade.py <port>

What it does like the real site (seen in our recordings of October to December 2026):
- the check: until the visitor's browser has passed it, every address answers 403 with "Cf-Mitigated: challenge" and a page;
  here a button passes it, and a cookie says so from then on;
- POST /api/trade2/search/poe2/<league> -> {"id", "total", "result": up to 100 ids}; GET /api/trade2/fetch/<ids>?query=<id>;
- X-Rate-Limit-Policy / -Rules / -Ip / -Ip-State on each answer, counted per kind of request over all visitors.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

RULES = {"trade-search-request-limit": [(5, 10, 60), (15, 60, 300), (30, 300, 1800), (600, 21600, 3600)],
         "trade-fetch-request-limit": [(12, 4, 10), (16, 12, 300), (50, 300, 300), (1000, 21600, 1800)]}
CHECK_PAGE = b"""<!doctype html><title>Just a moment...</title><body style="font:20px sans-serif;margin:60px">
<h2>Stand-in check: are you a person?</h2><button id="pass" onclick="document.cookie='passed=1;path=/';location.reload()">
I am a person</button>"""
SITE_PAGE = b"""<!doctype html><title>Trade</title><body style="font:20px sans-serif;margin:60px"><h2>Stand-in trade site</h2>"""


def listing(number: int, price: float, currency: str = "exalted", seller: str | None = None, hours: float = 2.0,
            lines: tuple[tuple[str, str], ...] = (("explicit.stat_3299347043", "+90 to maximum Life"),), **item) -> dict:
    """One made-up row of a read."""
    listed = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - hours * 3600))
    return {"id": f"item{number:04d}",
            "listing": {"indexed": listed, "price": {"type": "~price", "amount": price, "currency": currency},
                        "account": {"name": seller or f"Seller{number}#0001", "lastCharacterName": f"Char{number}"}},
            "item": {"rarity": "Rare", "name": "Doom Loop", "typeLine": "Sapphire Ring", "baseType": "Sapphire Ring", "ilvl": 80,
                     "identified": True, "requirements": [{"name": "Level", "values": [["60", 0]]}],
                     "explicitMods": [{"description": text, "hash": f"stat.{stat}", "domain": "explicit", "mods": []}
                                      for stat, text in lines], **item}}


class Standin:
    """The site and what it was asked. `market`: a question -> the rows it finds, cheapest first."""

    def __init__(self, market: Callable[[dict], list[dict]] | None = None, check: bool = True, port: int = 0) -> None:
        self.market = market or (lambda asked: [listing(n, 10 + n) for n in range(30)])
        self.check = check  # the visitor has to pass the check first
        self.refuse: list[tuple[int, dict]] = []  # the next lookups' refusals: (status, headers)
        self.others: dict[str, int] = {}  # policy -> requests of others on this connection, in its counts
        self.slow = 0.0  # seconds a lookup takes
        self.seen: list[dict] = []  # every lookup: {"at", "method", "path", "body", "agent", "headers"}
        self.pages = 0  # how often a page of the site was opened
        self.hits: dict[str, list[float]] = {policy: [] for policy in RULES}
        self.rows: dict[str, dict] = {}
        self.searches = 0
        self.lock = threading.Lock()
        site = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self) -> None:
                site.answer(self, None)

            def do_POST(self) -> None:
                site.answer(self, json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"))

            def log_message(self, *_) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    @staticmethod
    def send(to: BaseHTTPRequestHandler, status: int, body: bytes, kind: str, headers: dict | None = None) -> None:
        to.send_response(status)
        for name, value in {"Content-Type": kind, "Content-Length": str(len(body)), **(headers or {})}.items():
            to.send_header(name, value)
        to.end_headers()
        to.wfile.write(body)

    def pace(self, policy: str) -> dict:
        """Count one request and say how the counts stand, as the real headers do."""
        now, hits = time.time(), self.hits[policy]
        hits.append(now)
        state = [f"{sum(now - t < period for t in hits) + self.others.get(policy, 0)}:{period}:0" for _, period, _ in RULES[policy]]
        return {"X-Rate-Limit-Policy": policy, "X-Rate-Limit-Rules": "Ip",
                "X-Rate-Limit-Ip": ",".join(":".join(map(str, rule)) for rule in RULES[policy]),
                "X-Rate-Limit-Ip-State": ",".join(state)}

    def answer(self, to: BaseHTTPRequestHandler, body: dict | None) -> None:
        where = urlsplit(to.path)
        lookup = where.path.startswith("/api/trade2/")
        if self.check and "passed=1" not in (to.headers.get("Cookie") or ""):
            self.send(to, 403, CHECK_PAGE, "text/html", {"Cf-Mitigated": "challenge"})
            return
        if not lookup:
            self.pages += where.path.startswith("/trade2")
            self.send(to, 200, SITE_PAGE, "text/html")
            return
        with self.lock:
            self.seen.append({"at": time.time(), "method": to.command, "path": to.path, "body": body,
                              "agent": to.headers.get("User-Agent"), "headers": sorted(to.headers.keys())})
            refusal = self.refuse.pop(0) if self.refuse else None
            search = where.path.startswith("/api/trade2/search/")
            pace = self.pace("trade-search-request-limit" if search else "trade-fetch-request-limit")
            if refusal:
                status, headers = refusal
                found: dict = {"error": {"code": 3, "message": "Rate limit exceeded" if status == 429 else "Forbidden"}}
            elif search:
                self.searches += 1
                rows = self.market(body or {})
                self.rows.update({row["id"]: row for row in rows})
                status, headers = 200, {}
                found = {"id": f"query{self.searches}", "complexity": 12, "total": len(rows), "result": [r["id"] for r in rows[:100]]}
            else:
                ids = where.path.rsplit("/", 1)[1].split(",")
                status, headers = 200, {}
                found = {"result": [self.rows.get(i) for i in ids]} if len(ids) <= 10 and parse_qs(where.query).get("query") else {}
        time.sleep(self.slow)
        self.send(to, status, json.dumps(found).encode(), "application/json", {**pace, **headers, "Set-Cookie": "session=secret"})


if __name__ == "__main__":
    print(Standin(port=int(sys.argv[1])).address)
    threading.Event().wait()
