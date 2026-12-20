"""PERF190 row 1: settle_still on a build whose state drifts (THE USER's 19 Dec build, POE2T35447 / 35448): rounds that
move only numbers within noise (SETTLE_NOISE_STOP) stop the rounds, and the calculated skill is chosen once after them
(SETTLE_CHOOSE_ONCE), again only when that choice moved the state. Stand-ins: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.inner import Search
from builder.search.state import EPSILON


class Fake:
    """A Search stand-in: each settle applies the next step of `moves` (score delta, shape) and says "changed" while
    any are left; `choice_moves` are the score deltas the choices make (0: the choice moves nothing)."""

    SETTLE_ROUNDS = 10

    def __init__(self, moves, choice_moves=(), shape="A"):
        self.moves, self.choice_moves = list(moves), list(choice_moves)
        self.shape, self.settles, self.chosen = shape, 0, 0
        self.build = SimpleNamespace(score=1.0, stats={}, main_group=lambda: {}, objective=SimpleNamespace(dps=lambda stats: self._dps()))
        self.gems = SimpleNamespace(scouting=False, settled_choice=False, choose_active_skill=self._choose)
        self.cycles = []

    def _dps(self):
        import math
        return math.exp(self.build.score)

    def settle(self):
        if not self.moves:
            return False
        delta, shape = self.moves.pop(0)
        self.settles += 1
        self.build.score += delta
        self.shape = shape or self.shape
        return True

    def _choose(self):
        assert self.gems.settled_choice  # (as resolve chooses: the build just settled for the skill chosen now)
        self.chosen += 1
        if self.choice_moves:
            self.build.score += self.choice_moves.pop(0)

    def settle_shape(self):
        return self.shape

    def settle_print(self):
        return f"{self.shape}:{self.build.score!r}"

    def settle_cycle(self, period):
        self.cycles.append(period)

    def settle_still(self):
        return Search.settle_still(self)

    def _settle_still_rounds(self, printer, seen):
        return Search._settle_still_rounds(self, printer, seen)


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setattr(inner, "SETTLE_NOISE_STOP", True)
    monkeypatch.setattr(inner, "SETTLE_CHOOSE_ONCE", True)
    monkeypatch.setattr(inner, "SETTLE_CYCLES", True)


def test_a_drift_within_noise_stops_the_rounds_and_the_skill_is_chosen_once():
    # (POE2T35448's shape: a real move, a smaller one, then values creeping by under EPSILON a round, forever)
    fake = Fake([(-8.6e-3, None), (2.2e-4, None), (-3.9e-5, None)] + [(-8e-7, None)] * 20)
    assert fake.settle_still() == 4  # (round 4 moved the score by under EPSILON with the same shape: at rest in noise)
    assert fake.chosen == 1  # (one choice after the rounds, not one a round)
    assert fake.settle_still_log[-1] == {"rounds": 4, "choices": 1, "end": "noise"}


def test_a_shape_change_is_never_noise_however_small_its_score_move():
    fake = Fake([(1e-9, "B"), (1e-9, "C"), (1e-9, None)])
    assert fake.settle_still() == 3  # (B and C are new shapes: rounds go on; the third is noise)
    assert fake.settle_still_log[-1]["end"] == "noise"


def test_a_move_at_epsilon_is_not_noise():
    fake = Fake([(EPSILON, None)] * 3)
    assert fake.settle_still() == 3
    assert fake.settle_still_log[-1]["end"] == "rest"


def test_a_choice_that_moves_the_state_starts_the_rounds_again_and_is_made_again_after():
    fake = Fake([(1e-2, None), (1e-9, None), (1e-2, None), (1e-9, None)], choice_moves=[5e-3, 0.0])
    assert fake.settle_still() == 4
    assert fake.chosen == 2  # (the first moved the state: two more rounds, then the second, which moved nothing)


def test_no_round_moved_no_choice():
    fake = Fake([])
    assert fake.settle_still() == 0
    assert fake.chosen == 0  # (as resolve: a settle that changed nothing chooses nothing)


def test_the_cap_still_bounds_a_drift_above_noise():
    fake = Fake([(1e-3, None)] * 30)
    assert fake.settle_still() == Fake.SETTLE_ROUNDS
    assert fake.chosen == 1
    assert fake.settle_still_log[-1]["end"] == "cap"


def test_a_state_seen_again_is_a_cycle_as_before():
    fake = Fake([(0.5, "B"), (-0.5, "A"), (0.5, "B")])  # (exact in binary: the print comes back)
    fake.build.score = 1.0
    assert fake.settle_still() == 2  # (round 2 came back to the start's print: SETTLE1's cycle)
    assert fake.cycles == [2]
    assert fake.settle_still_log[-1]["end"] == "cycle"


def test_both_switches_off_resolve_every_round_as_before(monkeypatch):
    monkeypatch.setattr(inner, "SETTLE_NOISE_STOP", False)
    monkeypatch.setattr(inner, "SETTLE_CHOOSE_ONCE", False)
    calls = []
    fake = Fake([(-8e-7, None)] * 3)
    fake.resolve = lambda: (calls.append(1), Search.resolve(fake))[1]
    assert fake.settle_still() == 3
    assert len(calls) == 4 and fake.chosen == 3  # (resolve chose after each changed round)


def test_choose_once_off_with_the_noise_stop_on_chooses_each_round():
    inner.SETTLE_CHOOSE_ONCE = False  # (the fixture puts it back)
    fake = Fake([(1e-2, None)] + [(-8e-7, None)] * 10)
    assert fake.settle_still() == 2
    assert fake.chosen == 2


class Settler:
    """A stand-in for Search.settle's own parts: `step` (score delta, shape, conditions changed, assumptions changed,
    pressed) is what the next settle does."""

    settle = Search.settle
    _noise_reading = Search._noise_reading
    _within_noise = Search._within_noise

    def __init__(self, step):
        import math

        self.step, self.shape = step, "A"
        self.build = SimpleNamespace(score=1.0, stats={}, main_group=lambda: {}, objective=SimpleNamespace(
            dps=lambda stats: math.exp(self.build.score), score=lambda stats: self.build.score))
        self.conditions = SimpleNamespace(resolve=lambda: self.step[2])
        self.assumptions = SimpleNamespace(apply=self._apply)

    def _apply(self):
        delta, shape = self.step[0], self.step[1]
        self.build.score += delta
        self.shape = shape or self.shape
        return self.step[3]

    def press_sync(self):
        return self.step[4]

    def follow_uptimes(self):
        pass

    def settle_shape(self):
        return self.shape


def test_settle_reports_a_move_of_numbers_within_noise_as_no_change(monkeypatch):
    monkeypatch.setattr(inner, "SETTLE_NOISE_CHANGED", True)
    monkeypatch.setattr(inner, "WEIGHED_SETTLE", False)
    s = Settler((-8e-7, None, False, True, False))  # (POE2T35448 from round 4: the mods' values creep, nothing else)
    assert s.settle() is False and s.settle_noise == 1
    assert abs(s.build.score - (1.0 - 8e-7)) < 1e-12  # (the moved numbers stay installed)
    for step in ((-8e-7, "B", False, True, False),  # (a new mod shape)
                 (-1e-3, None, False, True, False),  # (a move over EPSILON)
                 (-8e-7, None, False, True, True)):  # (a press choice moved)
        assert Settler(step).settle() is True
    assert Settler((0.0, None, False, False, False)).settle() is False  # (nothing changed: as before)
    monkeypatch.setattr(inner, "SETTLE_NOISE_CHANGED", False)
    assert Settler((-8e-7, None, False, True, False)).settle() is True  # (the switch off: as before)
