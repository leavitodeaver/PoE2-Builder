"""SEARCHC9: the trade limiter after the 28 Nov 429s (the manager 28 Nov: pace from GGG's headers at about half of each
rule, share the limiter's state across processes under a lock, and stop every caller on a 429 / 403 until Retry-After,
persisted). Pure: recorded headers and a fake site, never the network."""
from __future__ import annotations

import io
import json
import os
import time
import urllib.error

import pytest

from builder.data import trade
from builder.data.trade import FETCH, IP, SEARCH, RateLimited, RateLimiter, TradeClient, TradeError, allowed_hits


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Headers(dict):
    def get(self, key, default=None):  # case-insensitive, like http.client's
        for k, v in self.items():
            if k.lower() == key.lower():
                return v
        return default


# GGG's search headers as the 24 Oct note recorded them (the rules saved in data/trade/limits.json since)
SEARCH_HEADERS = Headers({"X-Rate-Limit-Policy": "trade-search-request-limit", "X-Rate-Limit-Rules": "Ip",
                          "X-Rate-Limit-Ip": "5:10:60,15:60:300,30:300:1800",
                          "X-Rate-Limit-Ip-State": "1:10:0,1:60:0,1:300:0"})


class Response(io.BytesIO):
    def __init__(self, payload, headers=SEARCH_HEADERS) -> None:
        super().__init__(json.dumps(payload).encode())
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSite:
    def __init__(self, answers) -> None:
        self.answers = list(answers)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Response(answer)


def client(tmp_path, clock, site) -> TradeClient:
    return TradeClient(tmp_path, RateLimiter(tmp_path / "limits.json", clock=clock), opener=site,
                       sleep=lambda s: setattr(clock, "now", clock.now + s))


def test_the_tool_uses_about_half_of_each_rule():
    assert [allowed_hits(n) for n in (1, 2, 5, 12, 15, 16, 30, 50, 600)] == [1, 1, 2, 6, 7, 8, 15, 25, 300]


def test_a_burst_like_28_nov_is_paced_at_half_the_five_minute_rule(tmp_path):
    """28 Nov 07:38-07:41: 16 searches 11 s apart, the 17th answered 429 (Retry-After 600). Now a background job's
    searches go at most 15 per padded 5 minutes, one per 21 s."""
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    limiter.update(SEARCH, SEARCH_HEADERS)
    times = []
    for _ in range(17):
        clock.now += max(limiter.delay(SEARCH), limiter.even_delay(SEARCH))
        limiter.record(SEARCH)
        times.append(clock.now)
    assert all(b - a >= 21 - 1e-6 for a, b in zip(times, times[1:]))
    assert max(sum(1 for t in times if s <= t < s + 315) for s in times) <= 15


def test_two_processes_share_one_budget(tmp_path):
    """A second process (its own limiter, the same file) sees the first one's hits before it asks the site."""
    clock = Clock()
    a = client(tmp_path, clock, FakeSite([{"id": "q1", "total": 1, "result": []},
                                          {"id": "q2", "total": 1, "result": []}]))
    a.search("L", {"query": {"type": "One"}})
    a.search("L", {"query": {"type": "Two"}})  # (2 of 5 per 10 s: the half used up)
    other = FakeSite([{"id": "q3", "total": 1, "result": []}])
    b = TradeClient(tmp_path / "b", RateLimiter(tmp_path / "limits.json", clock=clock), opener=other,
                    sleep=lambda s: None)
    with pytest.raises(RateLimited):
        b.search("L", {"query": {"type": "Three"}}, max_wait=1)
    assert other.requests == []  # (refused without asking the site)
    saved = json.loads((tmp_path / "limits.json").read_text())
    assert len(saved["history"][SEARCH]) == 2


def test_a_429_on_fetches_stops_searches_too_and_every_process(tmp_path):
    """28 Nov 01:34: a fetch got 429, a search 11 s later got 429 with Retry-After 590: GGG's penalty is the IP's."""
    clock = Clock()
    site = FakeSite([urllib.error.HTTPError("u", 429, "Too Many", Headers({"Retry-After": "600"}), None)])
    c = client(tmp_path, clock, site)
    with pytest.raises(RateLimited):
        c.fetch(["i1"], "q1")
    assert c.limiter.delay(SEARCH) >= 600 - 1e-6 and c.limiter.delay(FETCH) >= 600 - 1e-6
    fresh = RateLimiter(tmp_path / "limits.json", clock=clock)  # (a new process)
    assert fresh.delay(SEARCH) >= 600 - 1e-6 and fresh.blocked_until[IP] == pytest.approx(1600.0)
    with pytest.raises(RateLimited):
        c.search("L", {"query": {"type": "x"}}, max_wait=5)
    assert len(site.requests) == 1
    clock.now += 601
    assert fresh.delay(SEARCH) <= 1.0


def test_a_403_stops_every_caller(tmp_path):
    clock = Clock()
    site = FakeSite([urllib.error.HTTPError("u", 403, "Forbidden", Headers({}), None)])
    c = client(tmp_path, clock, site)
    with pytest.raises(RateLimited) as stopped:
        c.search("L", {"query": {"type": "x"}})
    assert stopped.value.wait == trade.BLOCK_403
    assert c.limiter.events[-1]["status"] == 403
    assert RateLimiter(tmp_path / "limits.json", clock=clock).delay(FETCH) >= trade.BLOCK_403 - 1e-6


def test_the_states_hits_count_and_a_successs_headers_are_kept(tmp_path):
    """GGG's -State counts hits we didn't make (another tab on the IP): they pace us; the last success's headers are
    saved so the rules in force can be read later (the 429s carry only Retry-After)."""
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    limiter.update(SEARCH, Headers({**SEARCH_HEADERS, "X-Rate-Limit-Ip-State": "2:10:0,2:60:0,2:300:0"}))
    assert limiter.delay(SEARCH) > 1.0  # (2 of 5 per 10 s counted by GGG: our half is used)
    saved = json.loads((tmp_path / "limits.json").read_text())
    assert saved["last_headers"][SEARCH]["X-Rate-Limit-Ip"] == "5:10:60,15:60:300,30:300:1800"
    assert saved["rules"][SEARCH] == [[5, 10, 60], [15, 60, 300], [30, 300, 1800]]


def test_a_dead_processs_lock_is_taken_over_and_a_held_one_waits(tmp_path, monkeypatch):
    path = tmp_path / "limits.json"
    lock = path.with_suffix(".lock")
    lock.write_text("")
    old = time.time() - trade.LOCK_STALE - 5
    os.utime(lock, (old, old))
    limiter = RateLimiter(path, clock=Clock())
    limiter.record(SEARCH)  # (stale: taken over)
    assert not lock.exists() and path.exists()
    lock.write_text("")  # (fresh: another process holds it)
    monkeypatch.setattr(trade, "LOCK_WAIT", 0.2)
    with pytest.raises(TradeError):
        limiter.record(SEARCH)
    lock.unlink()


# GGG's headers at the 28 Nov 15:20 429 (saved by last_headers): each policy at or under half its rule, yet a fetch got 429
FETCH_HEADERS = Headers({"X-Rate-Limit-Policy": "trade-fetch-request-limit", "X-Rate-Limit-Rules": "Ip",
                         "X-Rate-Limit-Ip": "12:4:10,16:12:300,50:300:300,1000:21600:1800",
                         "X-Rate-Limit-Ip-State": "1:4:0,1:12:0,14:300:0,14:21600:0"})


def test_searches_and_fetches_share_the_search_rules_budget(tmp_path):
    """28 Nov 15:14-15:20: a search + a fetch per target, 21 s apart, 16 + 15 in 300 s, got 429. Counted together under
    the search rules (30 per 300 s, half used), a job's requests now go at most 15 per padded 5 minutes."""
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    limiter.update(SEARCH, SEARCH_HEADERS)
    limiter.update(FETCH, Headers({**FETCH_HEADERS, "X-Rate-Limit-Ip-State": "0:4:0,0:12:0,0:300:0,0:21600:0"}))
    times = []
    for _ in range(17):  # (17 targets: a search, then its fetch)
        for policy in (SEARCH, FETCH):
            clock.now += max(limiter.delay(policy), limiter.even_delay(policy))
            limiter.record(policy)
            times.append(clock.now)
    assert max(sum(1 for t in times if s <= t < s + 315) for s in times) <= 15
    assert all(b - a >= 21 - 1e-6 for a, b in zip(times, times[1:]))  # (one request per 21 s, either kind)
