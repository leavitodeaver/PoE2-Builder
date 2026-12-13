"""R10 NEWD3: Soul Extraction (1.0 preview, coverage row 972): the gem row and the Decay model (builder/preview/soul.py)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import gem_rows, soul


def test_the_gem_row_from_the_card():
    row = next(r for r in gem_rows() if r["name"] == "Soul Extraction")
    m = row["model"]
    assert row["gemType"] == "Spell" and "Channel" in row["skillTypes"] and "DamageOverTime" in row["skillTypes"]
    assert m["shown_level"] == 9 and m["dot_per_minute"] == pytest.approx(18.1 * 60, abs=0.5)
    assert m["stats"][0] == "base_chaos_damage_to_deal_per_minute" and m["cost_per_second"]
    assert soul.level_ratio(9) == 1.0 and soul.level_ratio(20) == pytest.approx(5635 / 991)


class _Build(SimpleNamespace):
    def main_group(self):
        return {"index": 1, "gems": [{"name": "Soul Extraction", "level": 9}]}

    def groups(self):
        return [self.main_group(), {"index": 2, "enabled": True, "skills": [{"name": "Contagion"}],
                                    "gems": [{"name": "Contagion", "level": 20}]}]

    def call(self, method, **kwargs):
        assert method == "useRates"
        return {"rates": [{"duration": 5.0, "speed": 1.0}]}


def test_the_decay_bonus_from_the_builds_own_sources(monkeypatch):
    from builder.search import conditions

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices=None: (0.2, "once a duration", False))
    build = _Build(decay_sources=[("Herald of Chayula", 20.0, 1.0)], objective=None)
    main = SimpleNamespace(name="Soul Extraction")
    mods, notes, added = soul.soul_model(build, main, {})
    # Contagion level 20: 2,817 / 60 Decay/s, up 0.2 x 5 s = 100%; Herald 20/s; against the 1.0 data's level-9 removal
    # 18,516 / 60 = 308.6 a second (RECHECK4; poe2db's card said 334.5); the bonus 10x the base (14,028 / 1,403)
    share = (2817 / 60 + 20.0) / (18516 / 60)
    more = next(m for m in mods if m.get("name") == "Damage")
    assert more["type"] == "MORE" and more["value"] == pytest.approx(100 * 10 * share, rel=1e-3)
    assert soul.soul_per_second_10(20) == pytest.approx((9096 / 60, 90958 / 60, 160087 / 60))
    assert "poe2db's level-9 card" in notes[0]["basis"]
    assert added == 0 and "Rows" in notes[0]["basis"] and "without Decay x1.00" in notes[0]["play"]
    # no source: no bonus
    bare = _Build(decay_sources=[], objective=None, groups=lambda: [_Build.main_group(None)])
    assert soul.soul_model(bare, main, {})[0] == []
    # another main skill: nothing
    assert soul.soul_model(build, SimpleNamespace(name="Fireball"), {}) == ([], [], 0.0)


def test_essence_drain_is_a_decay_source(monkeypatch):
    """(RECHECK4, AUDIT80 A80-11) decay_sources reads the 1.0 table (models.DECAY_PER_MINUTE_LEVELS_10), so Essence Drain
    (EssenceDrainDotPlayer: 13,644 a minute at 20) counts; Profane Decay stays MECH's (support_dots)."""
    from builder.search import conditions, models

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices=None: (0.2, "once a duration", False))
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    groups = [{"index": 1, "gems": [{"name": "Soul Extraction", "level": 9}]},
              {"index": 2, "enabled": True, "skills": [{"name": "Essence Drain"}, {"name": models.PROFANE_DECAY}],
               "gems": [{"name": "Essence Drain", "level": 20}]}]
    build = _Build(decay_sources=[], objective=None, groups=lambda: groups)
    out, how = soul.decay_sources(build)
    assert out == [("Essence Drain", pytest.approx(13644 / 60), 1.0)], how
