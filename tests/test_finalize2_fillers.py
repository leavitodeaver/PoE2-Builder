"""(FINALIZE2; UIBREAK3's F41) The filler pass's scored trials get a window (max(FILLERS_MIN_SECONDS, finalize's seconds x
FILLERS_RATIO)); slots past it skip the trials and get bare_fill's best affordable item: never left empty (pure)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import gear as gear_mod
from builder.search.gear import Gear


class Clock:
    def __init__(self):
        self.t = 1000.0

    def now(self):
        return self.t


class FakeObjective:
    def deficits(self, stats):
        return []

    def _weight(self, deficits):
        return 0.0

    def dps(self, stats):
        return stats.get("dps", 100.0)


def make(clock, put_seconds=15.0):
    build = SimpleNamespace(equipped={}, locked_slots=set(), score=1.0, stats={"dps": 100.0}, spent=lambda: 0.0)
    build.objective = FakeObjective()
    puts = []
    options = [SimpleNamespace(name="Gold Ring", score=1.1, price=1.0, raw="Gold Ring",
                               stats={"dps": 100.0, "Life": 20.0})]

    def put(slot, option):
        clock.t += put_seconds  # (each trial's put, settle and re-weighing take time)
        puts.append((slot, option and option.name))
        if option is None:
            build.equipped.pop(slot, None)
            build.score = 1.0
        else:
            build.equipped[slot] = option
            build.score = option.score

    g = SimpleNamespace(build=build, slots=["Ring 1", "Ring 2", "Amulet"], ctx=SimpleNamespace(budget=10.0),
                        late_rows=[], FILLER_GAINS=Gear.FILLER_GAINS, late_fill=lambda *a, **k: None,
                        restriction=lambda slot: None, candidates=lambda slot: list(options),
                        allowed=lambda slot, o: True, left_for=lambda slot: 10.0,
                        deltas=lambda slot, raws: [(o.score, o.stats) for o in options],
                        adjusted=lambda score, o: score, put=put, settle=lambda: None)
    g.bare_fill = lambda reweigh=None, short=False: Gear.bare_fill(g, reweigh, short)  # (FINALIZE3: its short list)
    g.flask_fill = lambda reweigh=None, stop=None: []  # (SEARCHB29: gear.FLASK_FILL, its own tests in test_searchb29_flask_fill)
    g.light_gear = lambda reweigh=None, skip=frozenset(): []  # (FINALIZE11: gear.LIGHT_GEAR, its own test in test_finalize11)
    g.white_slots = lambda: []  # (FINALIZE12: gear.TRADE_DOWN, its own test in test_finalize12)
    g.white_flask_slots = lambda: []  # (FINALIZE12: gear.LIGHT_FLASKS / SPEND_LEFTOVER, their own tests in test_finalize12)
    g.light_slots = lambda: []
    return g, puts


def test_slots_past_the_window_get_the_bare_fill(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(gear_mod, "clock", clock)
    g, _ = make(clock)
    rows = Gear.fill_empty(g, seconds=5.0)  # (window max(20, 5) = 20 s; each trial 15 s)
    assert g.fillers_cut == ["Amulet"]
    assert set(g.build.equipped) == {"Ring 1", "Ring 2", "Amulet"}  # (never empty)
    assert [r.get("bare", False) for r in rows] == [False, False, True]


def test_a_long_finalize_gets_its_own_seconds(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(gear_mod, "clock", clock)
    g, _ = make(clock)
    rows = Gear.fill_empty(g, seconds=60.0)
    assert g.fillers_cut == [] and not any(r.get("bare") for r in rows)


@pytest.mark.parametrize("seconds", [None, 5.0])
def test_no_window_without_seconds_or_with_the_switch_off(monkeypatch, seconds):
    clock = Clock()
    monkeypatch.setattr(gear_mod, "clock", clock)
    if seconds is not None:
        monkeypatch.setattr(gear_mod, "FILLERS_BOUND", False)
    g, _ = make(clock)
    rows = Gear.fill_empty(g, seconds=seconds)
    assert g.fillers_cut == [] and not any(r.get("bare") for r in rows) and len(rows) == 3
