"""PERF190 row 2 (LATE_SKIPS): past finalize's hard end, the steps that aren't overcount guards are skipped with a "Not
finished" row instead of run whole: the play guide's second reading and the final choices before the fills. The finish
passes, the budget guards and the reload check still run. Stand-ins: no PoB."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

from builder.search import inner, unfinished


class _Build:
    def __init__(self, score):
        self.score, self.restores = score, 0

    def snapshot(self):
        return {"score": self.score}

    def restore(self, snap):
        self.restores += 1
        self.score = snap["score"]


def _past():
    hard = inner.FinalizeClock(0.0)
    hard.end -= 1.0  # (the hard end a second ago)
    return hard


def _guide(monkeypatch, hard, moves):
    build = _Build(-5.3613)
    calls = []

    def rows(search, fresh_base=None):
        calls.append(fresh_base)
        if moves:
            build.score = moves.pop(0)
        return [{"var": f"row{len(calls)}"}], ["sockets"]

    monkeypatch.setattr(inner, "_guide_rows", rows)
    trace = []
    play, _ = inner.guide_on_delivered(SimpleNamespace(build=build), trace, hard)
    return build, calls, trace, play


def test_past_the_hard_end_a_guide_that_moved_the_build_is_not_read_again(monkeypatch):
    monkeypatch.setattr(inner, "LATE_SKIPS", True)
    # (POE2T35446: the guide moved -5.3613 -> -5.4120, 0.95%, over GUIDE_RERUN_SHARE: a second guide ran, ~62 s)
    hard = _past()
    build, calls, trace, play = _guide(monkeypatch, hard, [-5.4120, -5.4122])
    assert calls == [None]  # (one guide only)
    assert build.score == -5.3613 and build.restores == 1  # (the delivered state put back: the headline unchanged)
    assert play == [{"var": "row1"}]  # (the first guide's rows kept, as read)
    assert hard.cuts == ["play guide"] and "play guide: cut by the run's time limit" in trace[-1][0]
    rows = [r for r in unfinished.rows(build) if r["part"] == "play guide"]
    assert len(rows) == 1 and "moved state" in rows[0]["detail"]


def test_before_the_hard_end_or_with_the_switch_off_the_guide_reads_again_as_before(monkeypatch):
    monkeypatch.setattr(inner, "LATE_SKIPS", True)
    hard = inner.FinalizeClock(600.0)  # (the hard end ten minutes away)
    build, calls, trace, play = _guide(monkeypatch, hard, [-5.4120, -5.3613])
    assert calls == [None, False] and play == [{"var": "row2"}] and not hard.cuts
    monkeypatch.setattr(inner, "LATE_SKIPS", False)
    hard = _past()
    build, calls, trace, play = _guide(monkeypatch, hard, [-5.4120, -5.3613])
    assert calls == [None, False] and not hard.cuts
    build, calls, trace, play = _guide(monkeypatch, None, [-5.4120, -5.3613])  # (no clock: as before)
    assert calls == [None, False]


def test_past_the_hard_end_a_guide_that_moved_nothing_is_unchanged(monkeypatch):
    monkeypatch.setattr(inner, "LATE_SKIPS", True)
    hard = _past()
    build, calls, trace, play = _guide(monkeypatch, hard, [])
    assert calls == [None] and build.restores == 0 and not hard.cuts and not trace


def test_finalize_skips_the_final_choices_past_the_hard_end_and_still_runs_the_guards():
    src = inspect.getsource(inner.finalize_task)
    skip = src.index("if LATE_SKIPS and hard.past():  # (PERF190 row 2")
    assert src.index('hard.cut(build, "final choices"', skip) < src.index('own_clock(seen, "choices", search.final_choices)')
    assert "play, open_sockets = guide_on_delivered(search, trace, hard)" in src
    # (the guards after it: the finish passes, the budget guards, the reload check, never behind LATE_SKIPS)
    for guard in ("finish_to_rest(search, finished_pass", "search.gems.budget_guard()"):
        at = src.index(guard)
        assert "LATE_SKIPS" not in src[max(0, at - 300):at]
