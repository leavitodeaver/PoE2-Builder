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
    a = client(tmp_path, clock, FakeSite([{"id": f"q{n}", "total": 1, "result": []} for n in (1, 2, 4)]))
    a.search("L", {"query": {"type": "One"}})
    a.search("L", {"query": {"type": "Two"}})
    a.search("L", {"query": {"type": "Four"}})  # (WIN1: three clicks' lookups in 10 s, PACE)
    other = FakeSite([{"id": "q3", "total": 1, "result": []}])
    b = TradeClient(tmp_path / "b", RateLimiter(tmp_path / "limits.json", clock=clock), opener=other,
                    sleep=lambda s: None)
    with pytest.raises(RateLimited):
        b.search("L", {"query": {"type": "Three"}}, max_wait=1)
    assert other.requests == []  # (refused without asking the site)
    saved = json.loads((tmp_path / "limits.json").read_text())
    assert len(saved["history"][SEARCH]) == 3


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


# THE USER's small-batch rule (28 Nov ~15:57, R71-8; AUDIT43 A43-8) ---------------------------------------------------

class AlwaysSite:
    """Answers every search; a 429 at the n-th request when `fail_at` is set."""

    def __init__(self, fail_at: int | None = None) -> None:
        self.requests = []
        self.fail_at = fail_at

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if self.fail_at is not None and len(self.requests) == self.fail_at:
            raise urllib.error.HTTPError("u", 429, "Too Many", Headers({"Retry-After": "600"}), None)
        return Response({"id": f"q{len(self.requests)}", "total": 1, "result": []})


def run_batch(c, n):
    """n distinct background (even) searches; the TradeStopped that ended it, or None."""
    for i in range(n):
        try:
            c.search("L", {"query": {"type": f"T{i}-{id(c)}"}}, even=True)
        except trade.TradeStopped as stop:
            return stop
    return None


def test_a_batch_stops_at_25_requests(tmp_path):
    clock = Clock()
    site = AlwaysSite()
    c = client(tmp_path, clock, site)
    stop = run_batch(c, 30)
    assert len(site.requests) == trade.BATCH_MAX == 25
    assert stop is not None and "batch full" in str(stop)


def test_one_batch_an_hour_across_processes(tmp_path):
    clock = Clock()
    first = client(tmp_path, clock, AlwaysSite())
    assert run_batch(first, 3) is None
    other_site = AlwaysSite()
    other = TradeClient(tmp_path / "b", RateLimiter(tmp_path / "limits.json", clock=clock), opener=other_site,
                        sleep=lambda s: setattr(clock, "now", clock.now + s))
    stop = run_batch(other, 1)  # (another process or lane, inside the hour)
    assert stop is not None and "one batch an hour" in str(stop) and other_site.requests == []
    clock.now += trade.BATCH_EVERY
    later = TradeClient(tmp_path / "c", RateLimiter(tmp_path / "limits.json", clock=clock), opener=other_site,
                        sleep=lambda s: setattr(clock, "now", clock.now + s))
    assert run_batch(later, 1) is None and len(other_site.requests) == 1


def test_clicks_count_toward_the_hours_25(tmp_path):
    """(WIN1; the manager, 30 Dec 2026) Clicks have 60 searches an hour of their own; the jobs keep their 25 lookups, clicks
    counted in."""
    clock = Clock()
    site = AlwaysSite()
    c = client(tmp_path, clock, site)
    for i in range(trade.HOUR_MAX):
        c.search("L", {"query": {"type": f"click{i}"}})
    assert "this hour's 25 requests are used" in str(run_batch(c, 1))  # (a batch can't start on a spent hour)
    c.search("L", {"query": {"type": "one more"}})
    assert len(site.requests) == 26


def test_a_429_is_a_full_stop_for_the_session_and_never_waited_out(tmp_path):
    clock = Clock()
    slept = []
    site = AlwaysSite(fail_at=3)
    c = TradeClient(tmp_path, RateLimiter(tmp_path / "limits.json", clock=clock), opener=site,
                    sleep=lambda s: (slept.append(s), setattr(clock, "now", clock.now + s)))
    stop = run_batch(c, 10)
    assert stop is not None and trade.STOP_MESSAGE in str(stop) and len(site.requests) == 3
    clock.now += 700  # (past Retry-After: this session's jobs still send nothing)
    with pytest.raises(trade.TradeStopped) as again:
        c.search("L", {"query": {"type": "after"}}, even=True)
    assert str(again.value) == trade.STOP_MESSAGE and len(site.requests) == 3
    assert all(s <= 60 for s in slept)  # (pacing waits only; the 600 s block was never slept through)
    # A new process inside the block is refused at once, not made to wait; after it, no batch for the hour
    clock.now -= 700
    fresh = TradeClient(tmp_path / "b", RateLimiter(tmp_path / "limits.json", clock=clock), opener=site,
                        sleep=lambda s: (slept.append(s), setattr(clock, "now", clock.now + s)))
    with pytest.raises(trade.TradeStopped) as blocked:
        fresh.search("L", {"query": {"type": "blocked"}})
    assert "GGG's block has" in str(blocked.value) and len(site.requests) == 3
    clock.now += 700
    assert "one batch an hour" in str(run_batch(fresh, 1))
