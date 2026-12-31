"""(WIN1; the manager, 30 Dec 2026) What a click may ask the trade site, and how fast: at most 3 lookups in 10 s, 9 in 60 s and
15 in 5 minutes, searches and reads together, 60 searches an hour; slower while others on the connection ask too; a full stop
after a 429 or 403; the jobs' own limits and the clicks' in one count. Pure: made-up answers, no site."""

import urllib.error

import pytest
from test_trade_limits import AlwaysSite, Clock, Headers, client

from builder.data import trade
from builder.data.trade import FETCH, SEARCH, RateLimited, RateLimiter, TradeStopped


def most_in(times: list[float], seconds: float) -> int:
    return max(sum(1 for t in times if s <= t < s + seconds) for s in times)


def rules(state: str, limits: str = "5:10:60,15:60:300,30:300:1800") -> Headers:
    return Headers({"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip": limits, "X-Rate-Limit-Ip-State": state})


READS = "12:4:10,16:12:300,50:300:300"


def test_clicks_keep_every_window_over_both_kinds(tmp_path):
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    times = []
    for n in range(80):  # (a price check after the other, as fast as it lets them go)
        policy = FETCH if n % 2 else SEARCH
        clock.now += limiter.click_delay(policy)
        limiter.record(policy)
        times.append(clock.now)
    assert [most_in(times, s) for s in (10, 60, 300, 900)] == [3, 9, 15, 28]
    assert times[7] - times[0] < 60  # four checks within the first minute


def test_a_price_check_waits_for_its_reads_before_it_searches(tmp_path):
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    limiter.record(SEARCH)
    clock.now += 2
    limiter.record(FETCH)
    clock.now += 2
    assert limiter.click_delay(SEARCH) == 0 and limiter.click_delay(SEARCH, more=1) == pytest.approx(7)


def test_60_searches_an_hour_the_jobs_counted_in(tmp_path):
    clock = Clock()
    site = AlwaysSite()
    c = client(tmp_path, clock, site)
    for n in range(20):  # an earlier search's own lookups
        c.limiter.history.setdefault(SEARCH, []).append(clock.now + n)
    clock.now += 100
    for n in range(40):
        c.search("L", {"query": {"type": f"click{n}"}})
    with pytest.raises(TradeStopped) as stopped:
        c.search("L", {"query": {"type": "one more"}})
    assert stopped.value.kind == "hour" and "60 searches" in str(stopped.value) and stopped.value.wait > 0 and len(site.requests) == 40
    clock.now += stopped.value.wait + 1
    c.search("L", {"query": {"type": "one more"}})


def test_others_on_the_connection_make_it_slower(tmp_path):
    """The site counts 14 searches and 9 reads in five minutes, none of them ours: with them there is room for one lookup."""
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    limiter.update(SEARCH, rules("0:10:0,0:60:0,14:300:0"))
    limiter.update(FETCH, rules("0:4:0,0:12:0,9:300:0", READS))
    assert limiter.others(300, clock.now) == [clock.now] * 23
    assert limiter.click_delay(FETCH) == 0 and limiter.click_delay(SEARCH, more=1) > 200
    clock.now += 316  # (they can have aged out)
    assert limiter.click_delay(SEARCH, more=1) == 0


def test_our_own_lookups_in_the_sites_count_are_not_others(tmp_path):
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    for n in range(1, 7):
        limiter.record(SEARCH)
        clock.now += 0.1
        limiter.update(SEARCH, rules(f"1:10:0,1:60:0,{n}:300:0"))
        clock.now += 60
    assert limiter.others(300, clock.now) == [] and limiter.click_delay(SEARCH, more=1) == 0


def test_a_stricter_rule_of_the_site_binds(tmp_path):
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    limiter.update(SEARCH, rules("1:10:0,1:60:0", "2:10:60,5:60:300"))
    limiter.record(SEARCH)
    clock.now += 1.5
    assert limiter.click_delay(SEARCH) > 8  # (one of two in ten seconds)


def test_signed_in_the_higher_of_the_two_counts_holds(tmp_path):
    limiter = RateLimiter(tmp_path / "limits.json", clock=Clock())
    limiter.update(SEARCH, Headers({"X-Rate-Limit-Rules": "Ip,Account", "X-Rate-Limit-Ip": "30:300:1800", "X-Rate-Limit-Ip-State": "20:300:0",
                                    "X-Rate-Limit-Account": "30:300:1800", "X-Rate-Limit-Account-State": "2:300:0"}))
    assert limiter.reported[SEARCH]["300"][1] == 20


@pytest.mark.parametrize("code, headers, seconds", [(429, {"Retry-After": "60"}, 600), (429, {"Retry-After": "900"}, 900), (403, {}, 3600)])
def test_a_refusal_stops_everything_and_a_click_goes_again_when_it_is_over(tmp_path, code, headers, seconds):
    clock = Clock()
    site = AlwaysSite()
    refused = [urllib.error.HTTPError("u", code, "No", Headers(headers), None)]

    def answer(request, timeout=None):
        if refused:
            raise refused.pop()
        return site(request, timeout)

    c = client(tmp_path, clock, answer)
    with pytest.raises(TradeStopped) as stopped:
        c.search("L", {"query": {"type": "x"}})
    assert stopped.value.kind == "ggg" and stopped.value.wait == seconds
    clock.now += seconds - 1
    for ask in (lambda: c.search("L", {"query": {"type": "y"}}), lambda: c.fetch(["i"], "q"), c.ready):
        with pytest.raises(TradeStopped) as again:
            ask()
        assert 0 < again.value.wait <= 1
    assert site.requests == []  # nothing by itself
    clock.now += 2
    c.search("L", {"query": {"type": "y"}})
    assert len(site.requests) == 1
    with pytest.raises(TradeStopped, match=trade.STOP_MESSAGE):  # (the jobs stay stopped for this session)
        c.search("L", {"query": {"type": "z"}}, even=True)


def test_a_click_that_cannot_wait_is_told_how_long(tmp_path):
    clock = Clock()
    c = client(tmp_path, clock, AlwaysSite())
    for n in range(3):
        c.search("L", {"query": {"type": str(n)}})
    assert 0 < c.ready(more=1) <= 11
    with pytest.raises(RateLimited) as waits:
        c.search("L", {"query": {"type": "more"}}, max_wait=1)
    assert waits.value.wait <= 11


@pytest.mark.parametrize("order", ["cj", "ccj", "cccjj", "jjc", "jcccccc"])
def test_clicks_and_jobs_together_never_pass_the_pace(tmp_path, order):
    """(The manager, 30 Dec) each has a limit of its own, and both count into one total."""
    clock = Clock()
    limiter = RateLimiter(tmp_path / "limits.json", clock=clock)
    limiter.rules[SEARCH] = [(5, 10, 60), (15, 60, 300), (30, 300, 1800)]
    limiter.rules[FETCH] = [(12, 4, 10), (16, 12, 300), (50, 300, 300)]
    times = []
    for n in range(90):
        policy = FETCH if n % 3 else SEARCH
        clock.now += limiter.click_delay(policy) if order[n % len(order)] == "c" else limiter.delay(policy)
        limiter.record(policy)
        times.append(clock.now)
    assert [m <= most for m, most in zip([most_in(times, s) for s in (10, 60, 300)], (3, 9, 15), strict=True)] == [True] * 3, order
