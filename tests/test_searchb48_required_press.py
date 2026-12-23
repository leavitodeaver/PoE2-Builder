"""SEARCHB48 row 2: a changed press rate is kept only if it still wins at rest (PRESS_CONFIRM), and a required damage skill
nothing uses is pressed at its best rate above 0, its time paid first (REQUIRED_PRESS). Fake engine, no PoB."""
from __future__ import annotations

import pytest

from builder.search import inner

from tests.test_press_round import MARK, FakeBuild, fake_search


class LagBuild(FakeBuild):
    """What POE2T37281 showed: a trial's first settle still holds part of the trial before it. Pressing the Mark costs its time
    and pays nothing at rest, but the first settle after a change reads +40%."""
    last = None

    def recalc(self):
        rate = self.objective.press_choices.get(MARK, 0.0)
        fresh, self.last = rate != self.last, rate
        self.stats = {"CombinedDPS": 140.0 if fresh and rate > 0 else 100.0}


def test_a_press_that_only_its_first_settle_likes_is_not_kept(monkeypatch):
    build = LagBuild()
    search = fake_search(build)
    search.press_round(float("inf"))
    assert build.objective.press_choices == {} and build.objective.dps(build.stats) == pytest.approx(100.0)
    assert search.press_rows[MARK]["unconfirmed"][0.0] == 100.0
    monkeypatch.setattr(inner, "PRESS_CONFIRM", False)
    build = LagBuild()
    fake_search(build).press_round(float("inf"))
    assert build.objective.press_choices.get(MARK)  # (before: kept, and the build lost its presses' time for nothing)


class Required(FakeBuild):
    """The Mark is asked for and only costs time. `needs_first`: the ledger grants it nothing unless it is paid first."""
    snapshot_state = True
    needs_first = True

    def snapshot(self):
        return dict(self.objective.press_choices), self.objective.press_busy, getattr(self, "ledger_first", None), dict(self.stats), self.score

    def restore(self, snap):
        choices, self.objective.press_busy, self.ledger_first, stats, self.score = snap
        self.objective.press_choices, self.stats = dict(choices), dict(stats)

    def used(self):
        return self.objective.press_choices.get(MARK, 0.0) > 0 and (not self.needs_first or MARK in (self.ledger_first or ()))


def required_search(build):
    search = fake_search(build)
    search.required_reading = lambda: {"unused": {} if build.used() else {MARK: "never pressed"}, "idle": {}}
    return search


def test_a_required_skill_that_only_costs_is_pressed_at_the_rate_that_costs_least(monkeypatch):
    monkeypatch.setattr(inner, "charge_fed_rate", lambda *a: (0.0, ""))
    build = Required(gain=0.0)
    search = required_search(build)
    search.press_round(float("inf"))
    assert build.objective.press_choices == {MARK: 0.25} and build.ledger_first == [MARK]  # (0.25 of 10 uses a second: 2.5%)
    row, = search.press_guide_rows()
    assert row["dps_without"] == pytest.approx(100.0) and row["dps_with"] == pytest.approx(97.5)
    assert "your request asks for this skill" in row["play"]
    search.press_round(float("inf"))  # (a later round doesn't take it back to 0)
    assert build.objective.press_choices == {MARK: 0.25}


def test_a_required_skill_the_round_presses_is_left_alone(monkeypatch):
    monkeypatch.setattr(inner, "charge_fed_rate", lambda *a: (0.0, ""))
    build = Required()
    build.needs_first = False
    search = required_search(build)
    search.press_round(float("inf"))
    assert build.objective.press_choices == {MARK: 1.0} and not getattr(build, "ledger_first", None)


def test_one_nothing_can_press_leaves_the_build_as_it_was(monkeypatch):
    monkeypatch.setattr(inner, "charge_fed_rate", lambda *a: (0.0, ""))
    build = Required(gain=0.0)
    build.used = lambda: False
    search = required_search(build)
    search.press_round(float("inf"))
    assert build.objective.press_choices == {} and not build.ledger_first
    monkeypatch.setattr(inner, "REQUIRED_PRESS", False)
    build = Required(gain=0.0)
    required_search(build).press_round(float("inf"))
    assert build.objective.press_choices == {}


def test_the_choice_travels_with_the_build():
    assert "ledger_first" in inner.Search.BUILD_FIELDS
