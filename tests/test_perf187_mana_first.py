"""PERF187 (the manager 19 Dec 13:19): finalize's "mana first" step (SEARCHB35) ends before the required steps still to
come (gem levels onward, their light forms: owed), not only at the hard end (inner.mana_first_end)."""
import inspect

from builder.search import inner


def _clock(monkeypatch, now=1000.0):
    monkeypatch.setattr(inner.clock, "now", lambda: now)


def test_the_window_leaves_the_required_steps_light_forms(monkeypatch):
    _clock(monkeypatch)
    monkeypatch.setattr(inner, "TAIL_LOOKAHEAD", True)
    hard = inner.FinalizeClock(100.0)  # (the hard end 100 s from now: 1100)
    light = {"gem levels": 2.0, "fillers": 5.0, "finish pass": 10.0, "export": 2.0}
    rest = 2.0 + inner.owed(light, "gem levels")  # (owed: the light forms after gem levels, the fillers' trials' minimum)
    assert 0 < rest < 60
    end = inner.mana_first_end(hard, light, 300.0)
    assert end == min(1060.0, 1100.0 - rest) and 1000.0 < end < hard.end


def test_no_room_left_is_now_and_no_costs_is_the_old_window(monkeypatch):
    _clock(monkeypatch)
    monkeypatch.setattr(inner, "TAIL_LOOKAHEAD", True)
    light = {"gem levels": 10.0, "fillers": 300.0, "finish pass": 400.0}
    assert inner.mana_first_end(inner.FinalizeClock(100.0), light, 300.0) == 1000.0
    assert inner.mana_first_end(inner.FinalizeClock(100.0), {}, 300.0) == 1060.0  # (min(60 s, seconds), the hard end)
    assert inner.mana_first_end(inner.FinalizeClock(30.0), {}, 300.0) == 1030.0
    assert inner.mana_first_end(inner.FinalizeClock(None), {}, 20.0) == 1020.0  # (no hard end: its own window)


def test_finalize_uses_it():
    assert "mana_first_end(hard, light, seconds)" in inspect.getsource(inner.finalize_task)
