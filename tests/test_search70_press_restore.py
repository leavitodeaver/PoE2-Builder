"""(SEARCH70; COV80's bt2 (g)) press_round never ends below its start: a bypass / upkeep / fit-trim settle that drops the
score (to the no-damage score in bt2's finalize) is taken back by the round's own snapshot. Pure: a stand-in build."""
from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.inner import Search


class Build:
    def __init__(self):
        self.score, self.objective, self.snapshot_state = 10.0, SimpleNamespace(press_choices={}), True
        self.restored = 0

    def snapshot(self):
        return {"score": self.score, "choices": copy.deepcopy(self.objective.press_choices)}

    def restore(self, snap):
        self.score, self.objective.press_choices = snap["score"], copy.deepcopy(snap["choices"])
        self.restored += 1


def search(build, upkeep, over=0.0):
    s = Search.__new__(Search)
    s.build, s.press_rows = build, {}
    s.fit_buttons = lambda: None
    s.press_candidates = lambda: {}
    s.press_sync = lambda: False
    s.bypass_round = lambda deadline=None: None
    s.parry_play_round = lambda deadline=None: False  # (TRAIN186: mech-r1 fbe883923's MECHR26 round, stubbed as the others)
    s.upkeep_round = upkeep
    s.press_fit_trim = lambda: []
    s.time_over = lambda: over
    return s


def wreck(build):
    def upkeep():
        build.score = -1_000_000.0  # (bt2: the no-damage score)
        build.objective.press_choices["Skill"] = 2.0
    return upkeep


def test_a_round_that_loses_puts_its_start_back(monkeypatch):
    monkeypatch.delenv(inner.PRESS_RESTORE_SWITCH, raising=False)
    build = Build()
    s = search(build, wreck(build))
    assert not s.press_round(float("inf"))
    assert build.score == 10.0 and build.objective.press_choices == {} and build.restored == 1
    assert s.press_restored == 1


def test_switch_off_keeps_the_old_round(monkeypatch):
    monkeypatch.setenv(inner.PRESS_RESTORE_SWITCH, "0")
    build = Build()
    s = search(build, wreck(build))
    s.press_round(float("inf"))
    assert build.score == -1_000_000.0 and build.restored == 0


def test_a_start_past_the_fight_is_not_restored(monkeypatch):
    """A start whose presses already pass the fight is an overcount press_fit_trim corrects: its loss stands."""
    monkeypatch.delenv(inner.PRESS_RESTORE_SWITCH, raising=False)
    build = Build()
    s = search(build, wreck(build), over=0.2)
    s.press_round(float("inf"))
    assert build.restored == 0 or not inner.PRESS_FIT


@pytest.mark.parametrize("gain", [0.0, 1.0])
def test_a_round_that_holds_or_gains_is_left_alone(monkeypatch, gain):
    monkeypatch.delenv(inner.PRESS_RESTORE_SWITCH, raising=False)
    build = Build()

    def upkeep():
        build.score += gain
    s = search(build, upkeep)
    s.press_round(float("inf"))
    assert build.score == 10.0 + gain and build.restored == 0
