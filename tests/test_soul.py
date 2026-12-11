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
    # Contagion level 20: 47 Decay/s, up 0.2 x 5 s = 100%; Herald 20/s: 67 against 13.2 x 18.1 = 238.9 removed at level 9
    # (RECHECK2: the installed 1.0's SoulExtractionPlayer floats: bonus 10x the base, removal 13.2x at level 9)
    share = (47.0 + 20.0) / (13.2 * 18.1)
    more = next(m for m in mods if m.get("name") == "Damage")
    assert more["type"] == "MORE" and more["value"] == pytest.approx(100 * 10 * share, rel=1e-3)
    assert added == 0 and "Rows" in notes[0]["basis"] and "without Decay x1.00" in notes[0]["play"]
    # no source: no bonus
    bare = _Build(decay_sources=[], objective=None, groups=lambda: [_Build.main_group(None)])
    assert soul.soul_model(bare, main, {})[0] == []
    # another main skill: nothing
    assert soul.soul_model(build, SimpleNamespace(name="Fireball"), {}) == ([], [], 0.0)


def test_the_1_0_files_ratios():
    """(RECHECK2) SoulExtractionPlayer per level: bonus 10x the base at every level; removal 10x at 1, 13.2x at 9, 17.6x
    at 20, 19.6x from 30 (GrantedEffectStatSetsPerLevel, 27312575)."""
    assert soul.DECAY_BONUS_RATIO == 10.0
    assert [soul.removed_ratio(lv) for lv in (1, 9, 15, 20, 21, 30, 40)] == [10.0, 13.2, 15.6, 17.6, 17.8, 19.6, 19.6]
