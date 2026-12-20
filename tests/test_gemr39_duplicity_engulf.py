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
