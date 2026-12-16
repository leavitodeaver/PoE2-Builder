"""(R10 REL6, the manager 16 Dec 06:22; FOR SEARCH-C, parked with the manager's OK) The trade limiter counts each of our
requests ONCE. Before: RateLimiter.update() turned every window's shortfall against GGG's -State count into extra hits
stamped `now`; GGG's 6-hour bucket counts more than our searches (16 Dec 03:07: 22 in 21600 s for search AND fetch, our
13 / 3), so every answer added a phantom hit, which counted in THE USER's 25-an-hour cap (~12 real requests an hour)
and in every short window. Now GGG's counts are kept per window as reported (when, how many): a window counts the larger
of our own hits and GGG's count plus our hits since, so GGG's limits still bind (another tab on the IP still paces us),
and the hourly cap counts our requests once, never fewer than any reported count of an hour or less."""
from __future__ import annotations

import json

from builder.data import trade
from builder.data.trade import BATCH_EVERY, COUPLED, FETCH, HOUR_MAX, SEARCH, RateLimiter, allowed_hits


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


class Headers(dict):
    def get(self, key, default=None):
        for k, v in self.items():
            if k.lower() == key.lower():
                return v
        return default


def _search(state: str) -> Headers:  # (16 Dec 03:07's search rules, the state as given)
    return Headers({"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip": "5:10:60,15:60:300,30:300:1800,600:21600:3600",
                    "X-Rate-Limit-Ip-State": state})


def _fetch(state: str) -> Headers:
    return Headers({"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip": "12:4:10,16:12:300,50:300:300,1000:21600:1800",
                    "X-Rate-Limit-Ip-State": state})


def test_each_request_counts_once_toward_the_hour_though_ggg_counts_more_over_six_hours(tmp_path):
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    for i in range(5):  # (a search, then its fetch, as the calibrate job does; GGG's 6 h bucket 21 + ... as on 16 Dec)
        limiter.record(SEARCH)
        clock.now += 0.2
        limiter.update(SEARCH, _search(f"1:10:0,{1 + i % 2}:60:0,{i + 1}:300:0,{21 + 2 * i}:21600:0"))
        clock.now += 21
        limiter.record(FETCH)
        clock.now += 0.2
        limiter.update(FETCH, _fetch(f"1:4:0,1:12:0,{i + 1}:300:0,{22 + 2 * i}:21600:0"))
        clock.now += 21
    assert limiter.hour_used(clock.now) == 10  # (5 searches + 5 fetches; before REL6: 20)
    assert len(limiter.history[SEARCH]) == 5 and len(limiter.history[FETCH]) == 5
    again = RateLimiter(tmp_path / "limits.json", clock=clock)  # (another process reads the same count)
    assert again.hour_used(clock.now) == 10


def test_ggg_counts_still_bind_each_window_until_they_can_have_aged_out(tmp_path):
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    # another tab on the IP: GGG counts 14 searches in 300 s, we made none; our share of 30 is allowed_hits(30)
    limiter.update(SEARCH, _search("0:10:0,0:60:0,14:300:0,14:21600:0"))
    assert allowed_hits(30) <= 15
    limiter.record(SEARCH)  # (one of ours after the report: 15 now, at or over our share)
    wait = limiter.delay(SEARCH)
    assert wait > 200  # (the reported hits can't be known to age out before the report's time + the padded window)
    assert wait <= 300 + trade.age_out_pad(300) + 1e-6
    clock.now += wait
    assert limiter.delay(SEARCH) < 2.0  # (aged out: only our own one search, MIN_SPACING at most)
    # the other process sees GGG's count too
    other = RateLimiter(tmp_path / "limits.json", clock=Clock())
    other.clock.now = 1_000_000.0 + 1
    assert other.delay(SEARCH) > 200


def test_the_hourly_cap_is_never_below_a_reported_count_of_an_hour_or_less(tmp_path):
    """When in doubt the stricter count: GGG reports 26 fetches in 300 s on the IP (other traffic) while we made 2:
    the hour is used, and it frees when the report can have aged out."""
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    limiter.record(SEARCH)
    limiter.record(FETCH)
    clock.now += 0.2
    limiter.update(FETCH, _fetch("1:4:0,1:12:0,26:300:0,26:21600:0"))
    assert limiter.hour_used(clock.now) >= HOUR_MAX
    free = limiter.hour_free_at(clock.now)
    assert clock.now < free <= clock.now + 300 + trade.age_out_pad(300) + 1e-6
    # a 6-hour count says nothing about the hour: it never makes it stricter on its own
    fresh = RateLimiter(tmp_path / "other.json", clock=clock)
    fresh.update(SEARCH, _search("0:10:0,0:60:0,0:300:0,500:21600:0"))
    assert fresh.hour_used(clock.now) == 0


def test_old_phantom_hits_in_the_shared_file_still_count(tmp_path):
    """A file written by an older process (phantom hits in its history) is never read as fewer requests: stricter."""
    clock = Clock()
    path = tmp_path / "limits.json"
    path.write_text(json.dumps({"history": {SEARCH: [clock.now - 10, clock.now - 9.8]}, "batches": []}), encoding="utf-8")
    assert RateLimiter(path, clock=clock).hour_used(clock.now) == 2
    assert all(p in COUPLED for p in (SEARCH, FETCH)) and BATCH_EVERY == 3600.0


def test_ggg_counts_of_searches_and_fetches_together_bind_the_search_rules(tmp_path):
    """(SEARCHC9's coupled budget: both policies under the search rules) GGG's counts reach it through the reports now,
    as they did through the phantom hits: 8 searches + 8 fetches reported in 300 s are at our share of 30."""
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    limiter.update(SEARCH, _search("0:10:0,0:60:0,8:300:0,8:21600:0"))
    limiter.update(FETCH, _fetch("0:4:0,0:12:0,8:300:0,8:21600:0"))
    assert 8 < allowed_hits(30) <= 16  # (neither alone is at the share)
    assert limiter.delay(SEARCH) > 200 and limiter.delay(FETCH) > 200
