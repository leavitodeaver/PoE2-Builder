"""SEARCHC10: calibrate.py's rare price job under THE USER's small-batch rule (28 Nov: at most 25 searches + fetches
a batch, one batch an hour, a full stop after any 429 / 403). A job bigger than one batch waits for the next batch and
goes on; GGG's stop ends it with the model unchanged. Pure: a fake site and a fake clock, never the network."""
from __future__ import annotations

import urllib.error

import pytest

from builder.data import trade
from builder.data.trade import RateLimiter, TradeClient
from builder.report import calibrate
from builder.report.calibrate import Calibration
from tests.test_trade_limits import AlwaysSite, Clock


def setup(tmp_path, site):
    clock = Clock()
    tick = lambda s: setattr(clock, "now", clock.now + s)
    client = TradeClient(tmp_path, RateLimiter(tmp_path / "limits.json", clock=clock), opener=site, sleep=tick)
    cal = Calibration(client, feed=None, data=None)
    cal.sleep = tick
    cal.status = {"state": "running", "done": 0, "total": 30}
    return clock, client, cal


def search(cal, i):
    return cal._call(cal.client.search, "L", {"query": {"type": f"T{i}"}}, even=True)


def test_a_job_past_one_batch_waits_an_hour_and_goes_on(tmp_path):
    site = AlwaysSite()
    clock, client, cal = setup(tmp_path, site)
    start = clock.now
    times = []
    for i in range(30):
        search(cal, i)
        times.append(clock.now)
    assert len(site.requests) == 30  # (every package priced, none dropped)
    assert times[trade.BATCH_MAX] - start >= trade.BATCH_EVERY  # (the 26th waited for the next batch)
    assert cal.status["batch"] == 2 and "next_batch_at" not in cal.status
    assert len(client.limiter.batches) == 2
    assert client.limiter.batches[1] - client.limiter.batches[0] >= trade.BATCH_EVERY


def test_the_wait_between_batches_is_cancellable_and_says_when(tmp_path):
    site = AlwaysSite()
    clock, client, cal = setup(tmp_path, site)
    for i in range(trade.BATCH_MAX):
        search(cal, i)
    messages = []

    def tick(s):
        messages.append(cal.status["message"])
        cal.cancel = True
        clock.now += s

    cal.sleep = tick
    with pytest.raises(trade.Cancelled):
        search(cal, 99)
    assert len(site.requests) == trade.BATCH_MAX
    assert "Batch 1 done" in messages[0] and "one batch an hour" in messages[0] and "going on at" in messages[0]


def test_a_429_ends_the_job_never_waited_out_and_the_model_is_kept(tmp_path, monkeypatch):
    site = AlwaysSite(fail_at=3)
    clock, client, cal = setup(tmp_path, site)
    slept = []
    cal.sleep = lambda s: (slept.append(s), setattr(clock, "now", clock.now + s))
    search(cal, 0)
    search(cal, 1)
    with pytest.raises(trade.TradeStopped) as stopped:
        search(cal, 2)
    assert stopped.value.kind == "ggg" and slept == [] and len(site.requests) == 3

    # The whole job: state "stopped", the fit never run (the saved model unchanged)
    class Feed:
        def table(self, league, refresh=False):
            return type("T", (), {"currency": {}})()

    cal.feed = Feed()
    monkeypatch.setattr(client, "stats", lambda: {})
    monkeypatch.setattr(calibrate, "result_packages", lambda data, stats: [])
    monkeypatch.setattr(calibrate, "generic_packages", lambda data, stats: [{"slot": "Helmet", "affixes": []}, {"slot": "Boots", "affixes": []}])
    monkeypatch.setattr(calibrate, "choose", lambda packages, limit: packages)
    fitted = []
    monkeypatch.setattr(calibrate.rare_prices, "fit", lambda *a: fitted.append(a))
    monkeypatch.setattr(cal, "price", lambda league, p, rates: (_ for _ in ()).throw(trade.TradeStopped("GGG", 600)))
    cal.status = {"state": "running", "done": 0, "total": 0}
    cal._run("L", 24)
    assert cal.status["state"] == "stopped", cal.status["message"]
    assert "model wasn't changed" in cal.status["message"] and fitted == []
