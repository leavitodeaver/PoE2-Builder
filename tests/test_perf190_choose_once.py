"""PERF190 round 3 row 1 (CONDITIONS_CHOOSE_ONCE): in finalize, a conditions round whose play choices moved chooses the
calculated skill once, not again after a settle that found nothing changed. Stand-ins: no PoB."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.inner import Search


class Round:
    _conditions_round = Search._conditions_round

    def __init__(self, play, dropped, resolved, once):
        self.calls: list[str] = []
        self.play, self.resolved = play, resolved
        self.choose_once_on = once
        self.gems = SimpleNamespace(choose_active_skill=lambda: self.calls.append("choose"),
                                    drop_unusable=lambda: dropped)

    def choose_play(self):
        self.calls.append("play")
        return self.play

    def resolve(self):
        self.calls.append("resolve")
        return self.resolved


@pytest.mark.parametrize("play, dropped, resolved, once, chooses", [
    (True, False, False, True, 1),  # (chosen after the play choices; the settle found nothing new: once)
    (True, False, False, False, 2),  # (the search's own rounds: as before)
    (False, False, False, True, 1),  # (no play choice moved: chosen once, after the settle, as before)
    (True, False, True, True, 1),  # (the settle changed: resolve chose again itself, as before)
    (True, True, False, True, 1),  # (something dropped: it resolved, as before)
])
def test_choices_per_round(monkeypatch, play, dropped, resolved, once, chooses):
    monkeypatch.setattr(inner, "CONDITIONS_CHOOSE_ONCE", True)
    r = Round(play, dropped, resolved, once)
    r._conditions_round()
    assert r.calls.count("choose") == chooses


def test_switch_off_is_as_before(monkeypatch):
    monkeypatch.setattr(inner, "CONDITIONS_CHOOSE_ONCE", False)
    r = Round(True, False, False, True)
    r._conditions_round()
    assert r.calls.count("choose") == 2


def test_only_finalize_turns_it_on():
    assert "search.choose_once_on = True" in inspect.getsource(inner.finalize_task)
