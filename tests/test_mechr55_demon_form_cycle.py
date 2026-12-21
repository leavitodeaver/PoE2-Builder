"""MECHR55 row 3 (an OVERCOUNT of Demon Form's uses): its cooldown doesn't recover in the form, so
conditions.skill_use_rate's cycle is its cooldown + the stint Assumptions.demon_form_state works out (models.FORM_WAITS).
Pure, no PoB."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models

ROW = {"index": 4, "name": "Demon Form", "speed": 2.0, "castRate": 2.0, "cooldown": 15.0, "repeats": 1}


def test_the_cycle_is_the_cooldown_plus_the_stint():
    choices = models.PressChoices({}, waits={"Demon Form": 9.0})
    each, why, low = conditions.skill_use_rate(dict(ROW), choices)
    assert each == pytest.approx(1 / 24.0) and not low
    assert "9.00 s in the form" in why
    assert conditions.skill_use_rate(dict(ROW), {})[0] == pytest.approx(1 / 15.0)  # (no wait: as before)


def test_a_stint_of_the_whole_fight_is_one_entry():
    choices = models.PressChoices({}, waits={"Demon Form": math.inf})
    assert conditions.skill_use_rate(dict(ROW), choices)[0] == 0.0


def test_another_skill_is_untouched():
    choices = models.PressChoices({}, waits={"Demon Form": 9.0})
    other = dict(ROW, name="Frost Bomb", cooldown=6.0)
    assert conditions.skill_use_rate(other, choices)[0] == pytest.approx(1 / 6.0)


def _build(waits):
    return SimpleNamespace(objective=SimpleNamespace(), **{models.FORM_WAITS: waits})


def test_press_choices_carries_the_waits(monkeypatch):
    for granted in (True, False):
        monkeypatch.setattr(models, "LEDGER_GRANTED_READS", granted)
        assert getattr(models.press_choices(_build({"Demon Form": 9.0})), "waits", {}) == {"Demon Form": 9.0}
    monkeypatch.setattr(models, "FORM_WAIT", False)
    assert getattr(models.press_choices(_build({"Demon Form": 9.0})), "waits", {}) == {}


@pytest.mark.parametrize("share, stint, want", [(0.4, 10.0, {"Demon Form": 10.0}), (0.0, 0.0, {}),
                                                 (1.0, math.inf, {"Demon Form": math.inf})])
def test_the_assumption_sets_the_stint_on_the_build(monkeypatch, share, stint, want):
    state = {"share": share, "stacks": 3.0, "pob": 10.0, "how": "h", "basis": "b", "start": 0.0, "stint": stint,
             "cooldown": 15.0}
    monkeypatch.setattr(assumptions, "demon_form_state", lambda build, skills, main: state)
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = SimpleNamespace()
    a.demon_form([], "Spark")
    assert getattr(a.build, models.FORM_WAITS) == want
    monkeypatch.setattr(assumptions, "demon_form_state", lambda build, skills, main: None)
    a.demon_form([], "Spark")
    assert getattr(a.build, models.FORM_WAITS) == {}
