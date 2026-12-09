"""MECHD22 (R10): pure tests for MECH-D's 1.0 rows."""
from __future__ import annotations

import math

import pytest


def test_bleed_on_you_takes_the_1_0_magnitude(monkeypatch):
    """1.0.0 line 550: the base Magnitude of Bleeding is 30% of the hit's Physical damage a second (was 15%); the boss's
    Bleed on you (Coat of Red's downside, Olroth's ThrowBack) doubles under the 1.0 rules and stays at 15% under 0.5's.
    Its length on you stays 5 s (line 551 lengthens it on Monsters only)."""
    from builder.search import boss_hits

    monkeypatch.setattr(boss_hits, "type_shares", lambda name: {"Physical": 1.0})
    monkeypatch.setattr(boss_hits, "mean_hits", lambda name: {"Physical": 1000.0})
    monkeypatch.setattr(boss_hits, "hit_sizes", lambda name: {"Physical": 2000.0})
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 1.0)
    texts, stats = ["50% chance to be inflicted with Bleeding when Hit"], {"enemySkillTime": 2.0}
    bleeding = 1 - math.exp(-0.25 * 5)
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert boss_hits.bleed_share() == 0.30
    new, notes = boss_hits.self_bleed(texts, stats)
    assert new == pytest.approx(bleeding * 0.30 * 1000) and "30% of the boss's average Physical hit" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert boss_hits.bleed_share() == 0.15
    old, _ = boss_hits.self_bleed(texts, stats)
    assert old == pytest.approx(bleeding * 0.15 * 1000) and new == pytest.approx(2 * old)
    assert boss_hits.BLEED_SECONDS == 5.0
