"""MECHB104 (POE2T12128, an OVERCOUNT on THE USER's Spirit Walker): a pressed Ward-cost skill stays held to the Ward
plan's share after every press round (Assumptions.ward_hold_presses), and ward_paid reads its ASKED rate back and
re-holds without holding twice."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions

WB = "Wardbound Minions"


class FakeBuild(SimpleNamespace):
    def groups(self):
        return [{"index": 13, "skills": [{"name": WB}], "fullDPS": True, "enabled": True},
                {"index": 1, "skills": [{"name": "Main"}], "fullDPS": True, "enabled": True}]

    def main_group(self):
        return {"index": 1}

    def call(self, name, **kw):
        assert name == "useRates"
        return {"rates": [{"index": 13, "active": 1, "name": WB, "wardCost": 50.0, "speed": 1.0}]}


def _assumptions(scales, told=None):
    a = Assumptions.__new__(Assumptions)
    a.build = FakeBuild(objective=SimpleNamespace(press_scales=scales), ward_paid_told=told or {})
    return a


def test_held_right_after_the_ledger():
    scales = {WB: 1.0, f"Ignite from {WB}": 1.0, "Main": 1.0}
    a = _assumptions(scales, {WB: 0.088})
    a.ward_hold_presses()
    assert scales[WB] == pytest.approx(0.088) and scales[f"Ignite from {WB}"] == pytest.approx(0.088)
    assert scales["Main"] == 1.0 and a.build.ward_held == (scales, {WB: 0.088, f"Ignite from {WB}": 0.088})


def test_switch_off_or_nothing_told_holds_nothing(monkeypatch):
    scales = {WB: 1.0}
    _assumptions(scales, {}).ward_hold_presses()
    assert scales[WB] == 1.0
    monkeypatch.setattr(models, "WARD_PRESS_TIME", False)
    _assumptions(scales, {WB: 0.088}).ward_hold_presses()
    assert scales[WB] == 1.0


def test_ward_paid_reads_the_asked_rate_and_never_holds_twice(monkeypatch):
    seen = {}

    def plan(uses, income, pool, parts, unread):
        seen["rate"] = [u.rate for u in uses]
        return 0.05, [{"label": "Ward", "basis": "b"}]
    monkeypatch.setattr(models, "ward_plan", plan)
    monkeypatch.setattr(Assumptions, "_ward_income", lambda self, skills, mods, main, uses: (2.5, [], [], 0.0))
    monkeypatch.setattr(Assumptions, "ward_freed_time", lambda self, *a: [])
    scales = {WB: 1.0, "Main": 1.0}
    a = _assumptions(scales, {WB: 0.088})
    a.ward_hold_presses()  # (rate_presses: held at last round's 0.088)
    skills = [{"name": WB, "wardCost": 50.0, "disabled": False, "group": 13}]
    a.ward_paid(skills, [], "Main")
    assert seen["rate"] == [pytest.approx(1.0)]  # the asked use rate, not the held 0.088
    assert scales[WB] == pytest.approx(0.05)  # re-held at this round's share, not 0.088 x 0.05
    a.ward_paid(skills, [], "Main")  # (called again on the same dict: still 0.05)
    assert seen["rate"] == [pytest.approx(1.0)] and scales[WB] == pytest.approx(0.05)


def test_hold_comes_off_when_ward_pays_for_every_use(monkeypatch):
    monkeypatch.setattr(models, "ward_plan", lambda *a: (1.0, []))
    monkeypatch.setattr(Assumptions, "_ward_income", lambda self, skills, mods, main, uses: (99.0, [], [], 0.0))
    scales = {WB: 1.0}
    a = _assumptions(scales, {WB: 0.088})
    a.ward_hold_presses()
    a.ward_paid([{"name": WB, "wardCost": 50.0, "disabled": False, "group": 13}], [], "Main")
    assert scales[WB] == pytest.approx(1.0) and a.build.ward_held[1] == {}
