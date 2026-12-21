"""MECHR50 row 4 (REFBUILD3 U3, an UNDERCOUNT): a SIDE group's Shocked Ground skill (Blade Conduit beside a Tear
Through Reality main) laid ground no reader counted, so it was worth nothing and the time ledger gave it 0. Now
conditions.side_shocked_grounds reads it into shocked_ground, and assumptions.side_ground_pay records its worth at the
ASKED uses for the ledger's pay. Pure: stand-in builds."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models

BLADE = {"name": "Blade Conduit", "speed": 1.2, "cooldown": 4.0, "duration": 6.0, "HitChance": 100.0}


class B(SimpleNamespace):
    def call(self, method, **kw):
        if method == "useRates":
            return {"rates": [BLADE] if kw.get("indices") == [2] else [{"name": "Tear Through Reality"}]}
        if method == "groups":
            return {"groups": self.group_list, "mainSocketGroup": 1}
        return {}

    def groups(self):
        return self.group_list

    def main_group(self):
        return self.group_list[0]


def _build(fits=None, press=None):
    groups = [{"index": 1, "enabled": True, "skills": [{"name": "Tear Through Reality"}]},
              {"index": 2, "enabled": True, "skills": [{"name": "Blade Conduit"}]}]
    scales = {**(press or {}), **{models.PRESS_FIT + k: v for k, v in (fits or {}).items()}}
    obj = SimpleNamespace(busy=lambda: 0.0, press_scales=scales, dps=lambda stats: 100000.0)
    setattr(obj, models.PRESS_CHOICES, {})
    return B(group_list=groups, objective=obj, stats={})


def test_a_side_blade_conduit_lays_ground_at_its_use_rate():
    b = _build()
    got = conditions.side_shocked_grounds(b)
    assert [(g[0], g[1]) for g in got] == [(2, "Blade Conduit")]
    uses = got[0][2]
    assert uses > 0 and got[0][3] == pytest.approx(6.0)
    share, how = conditions.shocked_ground({"Speed": 0.3, "_sg_side": got}, [])
    assert share > 0 and "Blade Conduit's ground from its own group" in how


def test_the_switch_and_the_main_group_are_left_out(monkeypatch):
    b = _build()
    b.group_list[1]["skills"] = [{"name": "Cyclone"}]
    assert conditions.side_shocked_grounds(b) == []


def test_the_ledger_pay_reads_the_asked_uses_even_when_granted_nothing(monkeypatch):
    monkeypatch.setattr(models, "PLAYER_TIME", True)
    b = _build(fits={"Blade Conduit": 0.0}, press={"Blade Conduit": 0.0})
    granted = conditions.side_shocked_grounds(b)[0][2]
    asked = conditions.side_shocked_grounds(b, {})[0][2]
    assert asked > 0 and granted < asked
    assumptions.side_ground_pay(b, models.Skill("Tear Through Reality", 1))
    pay = b.press_adds_next[(2, "SideShockedGround")]
    assert pay == pytest.approx(100000.0 * 0.20 * conditions._covered(asked, 1.0, 6.0))


def test_the_pay_follows_the_boss_walking_out(monkeypatch):
    """POE2T35603: the ground covered the boss 82% (it walks out); the pay takes that share of the full cover."""
    monkeypatch.setattr(models, "PLAYER_TIME", True)
    b = _build(press={"Blade Conduit": 1.0})
    b.shocked_ground_up = (0.82, "")
    assumptions.side_ground_pay(b, models.Skill("Tear Through Reality", 1))
    asked = conditions.side_shocked_grounds(b, {})[0][2]
    full = conditions._covered(asked, 1.0, 6.0)
    assert full == pytest.approx(1.0)
    pay = b.press_adds_next[(2, "SideShockedGround")]
    assert pay == pytest.approx(100000.0 / (1 + 0.2 * 0.82) * 0.2 * 0.82)
