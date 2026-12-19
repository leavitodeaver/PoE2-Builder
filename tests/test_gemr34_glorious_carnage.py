"""GEMR34 (the manager 18 Dec 04:03 FOR GEM, from MECHR34; an UNDERCOUNT, no reader): Glorious Carnage's "Supported
Skills generate 1 Glory when you kill an enemy" (SupportGloryOnKillPlayer, gain_X_glory_when_an_enemy_is_killed 1) feeds
ONLY the skill it supports (RESEARCH127 E6), at the enemies the build kills (models.GLORY_KILLS_KEY; a lone boss 0, said).
models.GLORY_KILL_SUPPORTED / Assumptions._glory_kill_supported. Pure: stand-ins."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import assumptions, models

NAMES = [n for n in models.GLORY_SKILLS if n not in models.GLORY_FROM_LIFE][:2]


def _plan(kills, supported):
    stats = {"Speed": 1.0, "TotalDPS": 100.0, "AverageHit": 100.0, models.GLORY_KILLS_KEY: (kills, "adds"),
             models.GLORY_KILL_SUPPORTED: supported}
    return models.glory_plan(NAMES, stats, None, [], [])


def test_the_supported_skill_alone_gains_a_glory_a_kill():
    base, _ = _plan(2.0, {})
    fed, how = _plan(2.0, {NAMES[0]: 1.0})
    assert fed.get(NAMES[0], (0.0, 0))[0] > base.get(NAMES[0], (0.0, 0))[0]
    assert fed.get(NAMES[1], (0.0, 0))[0] == base.get(NAMES[1], (0.0, 0))[0]  # (the other Glory skill: nothing)
    assert "its support's 'Supported Skills generate 1 Glory when you kill an enemy'" in how


def test_no_kill_no_glory_said():
    base, _ = _plan(0.0, {})
    plan, how = _plan(0.0, {NAMES[0]: 1.0})
    assert plan.get(NAMES[0], (0.0, 0))[0] == base.get(NAMES[0], (0.0, 0))[0]
    assert "Supported Skills generate 1 Glory when you kill an enemy'" in how and "0 (no enemy killed" in how


def test_the_map_comes_from_the_supports_group():
    groups = [{"index": 1, "gems": [{"name": "Hammer of the Gods"}, {"name": "Glorious Carnage", "support": True}]},
              {"index": 2, "gems": [{"name": "Rain of Steel"}]},
              {"index": 3, "enabled": False, "gems": [{"name": "Ancestral Cry"},
                                                      {"name": "Glorious Carnage", "support": True}]}]
    a = SimpleNamespace(build=SimpleNamespace(groups=lambda: groups))
    assert assumptions.Assumptions._glory_kill_supported(a) == {"Hammer of the Gods": 1.0}
    assert assumptions.Assumptions._glory_kill_supported(SimpleNamespace(build=SimpleNamespace())) == {}
