"""MECHR39 (MECHPLAN1's OVER): a main that enters Ready Stance itself loses one Readied use to each other skill used
between its uses (KeywordPopups ReadyStance: Warcries and Marks keep it; Parry is a Skill), unless the Soaring Targe's
'Maintain Ready Stance when you Parry' (for Parries)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, r10_models10


def test_self_entering_main_loses_one_readied_use_per_break():
    r, used, how = r10_models10.readied_share("Bloodied Blade", 2.0, {}, (0.5, "Parry 0.50/s"))
    assert r == pytest.approx(0.75) and used == pytest.approx(1.5)
    assert "break it" in how and "with none of them: 100%" in how


def test_no_breaks_keeps_the_old_reading_and_caps_at_zero():
    assert r10_models10.readied_share("Sand Scour", 2.0, {})[:2] == (1.0, 2.0)
    assert r10_models10.readied_share("Sand Scour", 2.0, {}, (0.0, "x"))[:2] == (1.0, 2.0)
    assert r10_models10.readied_share("Sand Scour", 1.0, {}, (3.0, "x"))[:2] == (0.0, 0.0)


def test_other_mains_ignore_breaks():
    r = r10_models10.readied_share("Whirling Slash", 2.0, {"Sand Scour": (1.0, "x")}, (5.0, "x"))[0]
    assert r == pytest.approx(0.5)


class Fake:
    def __init__(self, texts, scales, types):
        self.texts, self.types = texts, types
        self.objective = SimpleNamespace(press_scales=scales)
        self.ctx = SimpleNamespace(gems={n: {"skillTypes": t} for n, t in types.items()})

    def call(self, name, **kw):
        assert name == "sourceLines"
        return {"lines": [{"text": t} for t in self.texts]}


def _breaks(monkeypatch, texts, scales, types, parries):
    monkeypatch.setattr(assumptions, "stun_bar_plan",
                        lambda build, found, main: models.ParryPlan(0.2, 0.1, "x", parries=parries))
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: ctx.gems.get(name, {}).get("skillTypes", []))
    return assumptions.ready_stance_breaks(Fake(texts, scales, types), SimpleNamespace(name="Bloodied Blade"), [])


def test_breaks_from_parries_and_pressed_skills_not_warcries_marks_or_enterers(monkeypatch):
    t = models.TIME_USES
    scales = {t + "Infernal Cry": 0.2, t + "Sniper's Mark": 0.1, t + "Sand Scour": 0.3, t + "Bloodied Blade": 2.0,
              t + "Parry": 0.4, t + "Shield Wall": 0.15, "Shield Wall": 1.0}
    types = {"Infernal Cry": ["Warcry"], "Sniper's Mark": ["Mark"], "Shield Wall": ["Attack"]}
    b, how = _breaks(monkeypatch, [], scales, types, 0.4)
    assert b == pytest.approx(0.55)  # (0.4 Parries + Shield Wall 0.15; Parry not counted twice)
    assert "Shield Wall" in how and "Parries" in how


def test_soaring_targe_keeps_the_stance_on_parry(monkeypatch):
    b, how = _breaks(monkeypatch, ["Maintain Ready Stance when you Parry", "Grants Skill: Parry"], {}, {}, 0.4)
    assert b == 0.0 and "kept" in how


def test_other_mains_get_no_breaks():
    assert assumptions.ready_stance_breaks(object(), SimpleNamespace(name="Whirling Slash"), []) == (0.0, "")


def test_a_press_outside_full_dps_counts_at_its_chosen_rate(monkeypatch):
    t = models.TIME_USES
    fake_scales = {t + "Shield Wall": 0.15}
    monkeypatch.setattr(models, "press_choices", lambda build: {"Fireball": 0.25, "Shield Wall": 0.5,
                                                                "_bypass_cut": 0.5, "_parry_play": 1.0})
    b, how = _breaks(monkeypatch, [], fake_scales, {"Fireball": ["Spell"], "Shield Wall": ["Attack"]}, 0.0)
    assert b == pytest.approx(0.40)  # (Fireball's chosen 0.25 + Shield Wall's GRANTED 0.15, not its chosen 0.5)
    assert "Fireball 0.25/s" in how
