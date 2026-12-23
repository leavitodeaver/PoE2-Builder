"""PERF192: the finish's deadlines count the time its worker got the processor (clock.WorkedClock), so a busy PC makes a finish
longer, not worse (run1fixed: 192,152 DPS against 176,612, POE2T37067 / 37163)."""
from __future__ import annotations

import inspect
import json
import random

import pytest

from builder import clock
from builder.pob import data10
from builder.search import focus, inner


class PC:
    """A PC that gives this process `share` of the passing time."""

    def __init__(self):
        self.wall, self.cpu = 1000.0, 7.0

    def run(self, seconds, share=1.0):
        self.wall += seconds
        self.cpu += seconds * share


def made(pc, slowest=3.0):
    return clock.WorkedClock(lambda: pc.wall, slowest, lambda: pc.cpu)


def test_a_busy_pc_stretches_the_time_and_not_the_work():
    pc = PC()
    worked = made(pc)
    assert worked.now() == 1000.0  # (goes on from the running clock's reading)
    pc.run(100)
    assert worked.now() == 1100.0 and worked.left_out() == 0.0
    pc.run(100, share=0.4)
    assert worked.now() == pytest.approx(1140.0) and worked.left_out() == pytest.approx(60.0)


def test_a_wait_on_purpose_counts_and_a_stuck_step_still_reaches_its_deadline():
    pc = PC()
    worked = made(pc)
    with worked.waiting():
        pc.run(20, share=0.0)
        assert worked.now() == pytest.approx(1020.0)  # (while it waits too)
        with worked.waiting():
            pc.run(10, share=0.5)
    assert worked.now() == pytest.approx(1030.0)
    pc.run(20, share=1.0)
    assert worked.now() == pytest.approx(1050.0)
    pc.run(850, share=0.0)  # (nothing marked: a third of the time that passed)
    assert worked.now() == pytest.approx(1300.0)


def test_it_never_goes_back_nor_ahead_of_the_time_that_passed():
    pc, rng = PC(), random.Random(3)
    worked, last = made(pc), 0.0
    for _ in range(400):
        seconds, share = rng.random() * 5, rng.choice((0.0, 0.2, 0.7, 1.0, 2.5))  # (2.5: threads)
        if rng.random() < 0.3:
            with worked.waiting():
                pc.run(seconds, share)
        else:
            pc.run(seconds, share)
        now = worked.now()
        assert last <= now <= pc.wall + 1e-6 and now - 1000.0 >= (pc.wall - 1000.0) / 3 - 1e-6
        last = now


def test_a_finish_runs_on_it_and_puts_the_running_clock_back(monkeypatch):
    monkeypatch.delenv("POE2_FINALIZE_WORKED_CLOCK", raising=False)
    before = clock.now
    assert before is clock._running
    with inner.finish_clock({}) as worked:
        assert clock.worked_clock() is worked and clock.now is not before
        with inner.finish_clock({}) as again:  # (a seeded finish: finalize_task inside code_finalize_task)
            assert again is worked
        assert clock.worked_clock() is worked
    assert clock.now is before
    with pytest.raises(RuntimeError), inner.finish_clock({}):
        raise RuntimeError
    assert clock.now is before
    for payload, off in (({"cpu_clock": True}, "1"), ({}, "0")):  # (a gate's own clock; the switch)
        monkeypatch.setenv("POE2_FINALIZE_WORKED_CLOCK", off)
        with inner.finish_clock(payload):
            assert clock.now is before
    monkeypatch.delenv("POE2_FINALIZE_WORKED_CLOCK")
    other = lambda: 5.0  # noqa: E731
    monkeypatch.setattr(clock, "now", other)
    with inner.finish_clock({}) as worked:
        assert worked is None and clock.now is other


def test_the_finish_tasks_are_on_it():
    source = inspect.getsource(inner.finalize_task)
    assert source.startswith("@on_finish_clock\ndef finalize_task(")
    for task in (focus.seed_finalize_task, focus.code_finalize_task):
        text = inspect.getsource(task)
        assert text.index("with finish_clock(payload):") < text.index("started = clock.now()")

    @inner.on_finish_clock
    def task(engine, report, payload, *, more):
        assert clock.worked_clock() is not None
        return {"more": more}

    out = task(None, None, {}, more=3)
    assert out["more"] == 3 and out["busy_seconds"] >= 0.0


def test_the_step_costs_are_read_on_the_finishs_own_clock():
    trace = [["loaded", 1.0, 5.0, 9.0, 0], ["press rates", 1.0, 8.0, 30.0, 4]]
    assert inner.tail_costs(trace, 0) == {"press rates": 3.0}


def test_the_stub_verdicts_file_is_read_once(monkeypatch, tmp_path):
    path = tmp_path / "live.json"
    path.write_text(json.dumps({"gems": {"A": {"status": "live"}, "B": {"sources": []}}}), encoding="utf-8")
    monkeypatch.setattr(data10, "manifest", lambda folder=None: {"game_build": "1"})
    monkeypatch.setattr(data10, "live_json_path", lambda build: path)
    reads, real = [], json.loads
    monkeypatch.setattr(data10.json, "loads", lambda text, *a, **k: reads.append(1) or real(text, *a, **k))
    assert [data10.live_status(n) for n in ("A", "B", "C", "A")] == ["live", "?", "not in game-1/live.json", "live"]
    assert len(reads) == 1


def test_the_player_is_told_when_a_busy_pc_made_the_finish_longer():
    from builder.search.run import busy_note

    assert busy_note({"busy_seconds": 12.0}) is None and busy_note({}) is None and busy_note(None) is None
    assert busy_note({"busy_seconds": 95.4}) == ("Your PC was busy during the finish, so it took 95 s longer than planned "
                                                 "instead of skipping steps.")
