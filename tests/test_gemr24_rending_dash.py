"""GEMR24 row 3 (GEMR23's screen of MECHR18 rank 82, an UNDERCOUNT): Rending Dash consumes the boss's Blood Loss (all
Physical damage over time it takes) as Life Loss at sword_dash_%_consumed_blood_loss_to_deal_as_life_loss (375% at 20;
1.0 RendingDashPlayer). r10_gemr1.rending_dash_for. Pure: a stand-in build."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import r10_gemr1


def test_loss_is_the_pct_of_all_the_blood_loss_when_the_build_dashes():
    assert r10_gemr1.rending_dash_loss(375, 100, 1000.0, 0.2) == pytest.approx(3750.0)
    assert r10_gemr1.rending_dash_loss(375, 50, 1000.0, 0.2) == pytest.approx(1875.0)
    assert r10_gemr1.rending_dash_loss(375, 100, 1000.0, 0.0) == 0.0  # (no dash: 0, no flat rate)
    assert r10_gemr1.rending_dash_loss(375, 100, 0.0, 0.2) == 0.0  # (no Blood Loss)


class FakeBuild:
    def __init__(self, *, dash=True, bleed=400.0, best=None, cooldown=4.1, level=None):
        gems = [{"name": "Rending Dash", "enabled": True, "support": False}] if dash else []
        self._groups = [{"index": 1, "enabled": True, "gems": [{"name": "Main Strike", "support": False}]},
                        {"index": 2, "enabled": True, "gems": gems}]
        self.stats = {"SkillDPS": [{"name": "Best Bleed DPS", "dps": best}] if best else []}
        self._bleed, self._cooldown = bleed, cooldown
        self._level = {"sword_dash_%_consumed_blood_loss_to_deal_as_life_loss": 375,
                       "sword_dash_consume_%_of_blood_loss": 100} if level is None else level

    def call(self, what, **kw):
        if what == "groups":
            return {"groups": self._groups}
        if what == "stats":
            return {"Speed": 2.0, "HitChance": 100.0, "PhysicalHitAverage": 500.0, "BleedDPS": self._bleed}
        if what == "useRates":
            return {"rates": [{"name": "Rending Dash", "cooldown": self._cooldown, "speed": 1.2}]}
        if what == "activeSkills":
            return {"skills": [{"name": "Rending Dash", "levelStats": self._level}]}
        raise AssertionError(what)


@pytest.fixture(autouse=True)
def _rates(monkeypatch):
    from builder.search import conditions, models

    monkeypatch.setattr(models, "press_choices", lambda build: {})
    monkeypatch.setattr(conditions, "skill_use_rate",
                        lambda rate, choices: ((1 / rate["cooldown"], "its cooldown", False) if rate.get("cooldown")
                                               else (0.0, "no source", True)))


def test_a_side_dash_turns_the_mains_bleed_into_life_loss():
    main = SimpleNamespace(name="Main Strike")
    mods, notes = r10_gemr1.rending_dash_for(FakeBuild(), main, [])
    assert len(mods) == 1 and notes[0]["entry"] == r10_gemr1.RENDING_ENTRY
    assert "1,500 DPS" == notes[0]["value"]  # 375% of 400 Bleed a second
    # PoB's Best Bleed DPS (another Full DPS skill's) comes first
    _, notes = r10_gemr1.rending_dash_for(FakeBuild(best=1000.0), main, [])
    assert notes[0]["value"] == "3,750 DPS"


def test_blood_loss_lines_on_hits_add_to_it():
    main = SimpleNamespace(name="Main Strike")
    texts = ["10% of Physical damage dealt by your Hits causes Blood Loss"]
    _, notes = r10_gemr1.rending_dash_for(FakeBuild(bleed=0.0), main, texts)
    assert notes[0]["value"] == "375 DPS"  # 10% of 500 x 2 hits a second = 100 a second, x 3.75


def test_no_dash_or_no_bleed_is_zero_or_nothing():
    main = SimpleNamespace(name="Main Strike")
    assert r10_gemr1.rending_dash_for(FakeBuild(dash=False), main, []) == ([], [])
    mods, notes = r10_gemr1.rending_dash_for(FakeBuild(bleed=0.0), main, [])
    assert mods == [] and notes[0]["value"] == "0 DPS" and "No Bleed" in notes[0]["basis"]
    mods, notes = r10_gemr1.rending_dash_for(FakeBuild(cooldown=0), main, [])
    assert mods == [] and "No dash" in notes[0]["basis"]


def test_as_the_main_it_reads_other_skills_bleed_only():
    main = SimpleNamespace(name="Rending Dash")
    build = FakeBuild()  # (its own BleedDPS is ignored: it "cannot cause bleeding")
    mods, notes = r10_gemr1.rending_dash_for(build, main, [])
    assert mods == [] and notes[0]["value"] == "0 DPS"
    mods, notes = r10_gemr1.rending_dash_for(FakeBuild(best=200.0), main, [])
    assert notes[0]["value"] == "750 DPS"


def test_another_skills_row_is_never_read_as_the_dash():
    main = SimpleNamespace(name="Main Strike")
    build = FakeBuild()
    real = build.call

    def call(what, **kw):
        if what == "useRates":  # (POE2T31368: PoB resolved the group as Punch)
            return {"rates": [{"name": "Punch", "speed": 0.97}]}
        return real(what, **kw)

    build.call = call
    mods, notes = r10_gemr1.rending_dash_for(build, main, [])
    assert mods == [] and "no use row" in notes[0]["basis"] and "Punch" in notes[0]["basis"]
