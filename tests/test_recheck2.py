"""RECHECK2 (11 Dec 2026): pure tests for the 1.0 readings re-checked against the installed build 27312575."""
from __future__ import annotations

import pytest


def test_poison_on_you_lasts_4_seconds_under_1_0(monkeypatch):
    """KeywordPopups Poison "lasts 4 seconds by default" and GameConstants BasePoisonDuration 4 in 27312575 (0.5: 2 s in
    both). A Poison on you (an item's "+N% chance to be Poisoned" downside) lasts 4 s under the 1.0 rules, 2 s under 0.5's;
    the share a second (PoisonHitDamagePercentPerMinute 1200 = 20%) is unchanged."""
    from builder.search import boss_hits

    monkeypatch.setattr(boss_hits, "skill_hits", lambda name=None, adds=False: [])
    monkeypatch.setattr(boss_hits, "kind_hit", lambda stats, kind, name=None: (1.0 if kind == "Physical" else 0.0, 0.0))
    monkeypatch.setattr(boss_hits, "type_shares", lambda name: {"Physical": 1.0})
    monkeypatch.setattr(boss_hits, "mean_hits", lambda name: {"Physical": 1000.0})
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 1.0)
    monkeypatch.setattr(boss_hits, "deflect_kept", lambda stats, what: (1.0, ""))
    monkeypatch.setattr(boss_hits, "life_reach", lambda stats, kind="Physical": (1.0, 1.0, ""))
    texts, stats = ["+20% chance to be Poisoned"], {"enemySkillTime": 2.0}

    def length() -> float:
        notes = boss_hits.self_ailments(texts, stats)[3]
        return next(n[boss_hits.DOT_UPTIME_KEY][2] for n in notes if boss_hits.DOT_UPTIME_KEY in n)

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert boss_hits.poison_seconds() == 4.0 and length() == pytest.approx(4.0)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert boss_hits.poison_seconds() == 2.0 and length() == pytest.approx(2.0)
