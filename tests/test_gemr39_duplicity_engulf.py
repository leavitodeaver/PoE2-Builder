"""(GEMR39, RESEARCH130 Q4) A pressed Duplicity deals no hit of its own: its triggers are the baited boss hits, its one
damage line the Shade's retaliation, and Grasp of Darkness's explosion (at Duplicity's gem level, not a fixed 94%) needs
an Immobilise / kill / Consume. Pure."""
from types import SimpleNamespace

import pytest

from builder.preview import duplicity as dup


def test_grasp_of_darkness_follows_the_gem_level():
    assert dup.engulf_pct(9)[0] == pytest.approx(48.0)  # (poe2db: 48% at 9; the fixed 94% read x1.96)
    pct, how = dup.engulf_pct(20)
    assert pct == pytest.approx(102.0) and "gem level 20" in how
    assert dup.engulf_pct(45)[0] == pytest.approx(452.0)  # (clamped to the table's 40)
    assert dup.engulf_pct(0)[0] == pytest.approx(dup.ENGULF_PCT)  # (no level read: the old 94%)
    assert len(dup.GRASP_MULT) == len(dup.DUPLICITY_MULT) == 40


def test_the_trigger_rate_is_the_baited_hits_never_the_presses(monkeypatch):
    # pressed 2/s but the boss lands 0.25 hits/s: 0.25 triggers (no hit of its own on a press); no boss hit: 0
    from builder.search import conditions, models
    monkeypatch.setattr(dup, "_group", lambda build, name: {"index": 3})
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (2.0, "pressed", True))
    build = SimpleNamespace(call=lambda what, **kw: {"rates": [{"name": "Duplicity"}]})
    monkeypatch.setattr(dup, "boss_hit_rate", lambda stats: (0.25, 0.4, "boss"))
    assert dup.duplicity_rate(build, {})[0] == pytest.approx(0.25)
    monkeypatch.setattr(dup, "boss_hit_rate", lambda stats: (0.0, 0.0, "no boss cadence read"))
    assert dup.duplicity_rate(build, {})[0] == 0.0
    # one retaliation a trigger, scaled by the gem level's multiplier only there
    assert dup.retaliation(100.0, 141.0, 0.25, dup.retaliation_pct(20)[0]) == pytest.approx(0.25 * 100 * 265 / 141)


def test_duplicitys_own_pob_entry_is_zero_and_a_disabled_gem_left_alone():
    # (real PoB POE2T35077: PoB's Full DPS listed "Duplicity" 29.1 DPS beside a Viper Strike, a hit the game doesn't deal)
    from builder.preview import skills as preview_skills

    class B:
        def __init__(self, groups):
            self.groups = groups

        def call(self, what, **_):
            return {"groups": self.groups}
    g = {"index": 3, "enabled": True, "gems": [{"name": "Duplicity", "enabled": True}], "skills": [{"name": "Duplicity"}]}
    notes = preview_skills.helper_side_notes(B([g]), {})
    assert [n["full_dps"] for n in notes] == [{"Duplicity": 0.0}] and "RESEARCH130 Q4" in notes[0]["basis"]
    off = {**g, "gems": [{"name": "Duplicity", "enabled": False}]}
    assert preview_skills.helper_side_notes(B([off]), {}) == []


def test_blade_of_nights_engulf_follows_its_gem_level():
    # (GEMR39: the 1.0 data, poe2db agrees: Grasp 48 / 76 / 102%, Blade of Night 100 / 141 / 172% at 9 / 16 / 20)
    from builder.preview import skills as preview_skills
    assert preview_skills.blade_of_night_engulf(20)[:2] == pytest.approx((102.0, 172.0))
    assert preview_skills.blade_of_night_engulf(16)[:2] == pytest.approx((76.0, 141.0))
    assert preview_skills.blade_of_night_engulf(9)[:2] == pytest.approx((48.0, 100.0))
    assert preview_skills.blade_of_night_engulf(0)[:2] == (94.0, 144.0)  # (no level read: the cards' pair)
    assert len(preview_skills.BLADE_OF_NIGHT_MULT) == 40
