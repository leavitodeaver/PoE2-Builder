"""R10 MODEL23 (AUDIT91 A67-241, an UNDERCOUNT: bt17's Ward share x0.064, not ~x0.183): ward_paid's main Ward use rate
reads only the RATE lines on the main (the press cap's and the Mana cost cap's DPS MORE, Assumptions.WARD_RATE_TAGS), not
a per-use damage model's DPS MORE (Whirling Slash's whirlwind stages, +185.41% on bt17)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models
from builder.search.assumptions import Assumptions

MAIN = "Whirling Slash"


class FakeBuild(SimpleNamespace):
    def groups(self):
        return [{"index": 1, "skills": [{"name": MAIN}], "fullDPS": True, "enabled": True}]

    def main_group(self):
        return {"index": 1}

    def call(self, name, **kw):
        assert name == "useRates"
        return {"rates": [{"index": 1, "active": 1, "name": MAIN, "wardCost": 563.0, "speed": 2.0}]}


def _rate(monkeypatch, mods):
    seen = {}

    def plan(uses, income, pool, parts, unread):
        seen["rate"] = [u.rate for u in uses if u.kind == "main"]
        return 1.0, []
    monkeypatch.setattr(models, "ward_plan", plan)
    monkeypatch.setattr(Assumptions, "_ward_income", lambda self, skills, mods, main, uses: (62.8, [], [], 0.0))
    a = Assumptions.__new__(Assumptions)
    a.build = FakeBuild(objective=SimpleNamespace(press_scales={}), ward_paid_told={})
    a.ward_paid([{"name": MAIN, "wardCost": 563.0, "disabled": False, "group": 1}], mods, MAIN)
    return seen["rate"]


def test_a_damage_model_line_is_not_a_use(monkeypatch):
    stages = models.raw_mod("DPS", "MORE", 185.41, MAIN)  # (untagged: a per-use damage model's line)
    assert _rate(monkeypatch, [stages]) == [pytest.approx(2.0)]


def test_the_press_and_cost_caps_are_uses(monkeypatch):
    press = models.raw_mod("DPS", "MORE", -50.0, MAIN, tag=assumptions.PRESS_CAP_TAG)
    cost = models.raw_mod("DPS", "MORE", -20.0, MAIN, tag=assumptions.MANA_CAP_TAG)
    other = models.raw_mod("DPS", "MORE", -50.0, "Another Skill", tag=assumptions.PRESS_CAP_TAG)
    stages = models.raw_mod("DPS", "MORE", 185.41, MAIN)
    assert _rate(monkeypatch, [press, cost, other, stages]) == [pytest.approx(2.0 * 0.5 * 0.8)]


def test_the_ward_cap_is_a_use_cut_for_the_main_s_readers():
    """(R10 MODEL23, AUDIT91 A67-242, an OVERCOUNT under a binding Ward cap) held_cost_cut (build.main_cost_cut,
    main_use_cut's readers: Acidic Concoction, Detonations, Living Lightning ...) reads the Ward cap's line too, times
    the Mana cost cap's; another skill's lines and untagged damage lines don't count."""
    held = Assumptions.held_cost_cut
    ward = models.raw_mod("DPS", "MORE", -81.7, MAIN, tag=assumptions.WARD_CAP_TAG)
    mana = models.raw_mod("DPS", "MORE", -40.0, MAIN, tag=assumptions.MANA_CAP_TAG)
    other = models.raw_mod("DPS", "MORE", -90.0, "Another Skill", tag=assumptions.WARD_CAP_TAG)
    stages = models.raw_mod("DPS", "MORE", 185.41, MAIN)
    assert held([ward], MAIN) == pytest.approx(0.183)
    assert held([ward, mana, other, stages], MAIN) == pytest.approx(0.183 * 0.6)
    assert held([other, stages], MAIN) == 1.0 and held([ward], None) == 1.0
