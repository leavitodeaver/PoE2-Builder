"""GEMR28 row 1 (an UNDERCOUNT): Foul Eye's beams (The Watcher in the Dark's Lightless Stalker), from the 1.0 game data;
PoB has no Foul Eye minion. Pure tests (a fake build)."""
from __future__ import annotations

import pytest

from builder.search import r10_gemr1 as g


def test_the_beam_hit_matches_the_game_table_at_level_1():
    # (GrantedEffectStatSetsPerLevel 45214: BaseResolvedValues 3 / 5 at level 1)
    assert g.foul_eye_hit(1) == pytest.approx(4.0)
    assert g.foul_eye_hit(32) > g.foul_eye_hit(20) > g.foul_eye_hit(1)


def test_the_chain_fills_the_limit_and_no_hits_means_none():
    assert g.foul_eye_beams(0.0) == (0.0, 0.0, 0.0)
    assert g.foul_eye_beams(2.0, gaze=0.0) == (0.0, 0.0, 0.0)
    beams, eyes, life = g.foul_eye_beams(2.0 + g.FOUL_EYE_STALKER_HITS)
    assert eyes == pytest.approx(12.0)
    assert life < 10.0  # (replacing at the Limit shortens each eye's life)
    fail, _, fail_life = g.foul_eye_beams(2.0 + g.FOUL_EYE_STALKER_HITS, replace=False)
    assert fail_life == 10.0 and fail == pytest.approx(12 * 0.8 * 8.5 / 10)
    assert beams < fail  # (the headline is the lower reading)
    lone, lone_eyes, _ = g.foul_eye_beams(0.5, self_feed=False)
    assert lone_eyes == pytest.approx(0.2 * 0.5 * 10) and lone < beams


class _Build:
    def __init__(self, rows, armour_cfg=0.0):
        self.rows, self.cfg = rows, armour_cfg

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": self.rows}
        if name == "getConfig":
            return {"input": {"enemyPhysicalReduction": self.cfg}}
        return {}


class _Assumptions:
    def __init__(self, build):
        self.build = build


class _Main:
    name = "Spark"


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def test_the_model_adds_the_beams_only_with_the_stalker(rules10):
    stats = {"Speed": 2.0, "HitChance": 100}
    none = _Assumptions(_Build([{"name": "Spark"}]))
    assert g.foul_eye_for(none, _Main(), stats) == ([], [])
    rows = [{"name": "Lightless Stalker", "gemLevel": 16, "minionHitMore": 2.0},
            {"name": "Foul Eye", "gemLevel": 16, "minionHitMore": 2.0}]
    mods, notes = g.foul_eye_for(_Assumptions(_Build(rows)), _Main(), stats)
    assert mods and mods[0]["name"] == "Added" + g.FOUL_EYE_INPUT
    assert "minion level 32" in notes[0]["basis"] and notes[0]["entry"] == g.FOUL_EYE_ENTRY
    assert g.foul_eye_for(_Assumptions(_Build(rows)), _Main(), stats, forbidden={g.FOUL_EYE_ENTRY}) == ([], [])
    weak = [dict(r, minionHitMore=1.0) for r in rows]
    weak_mods, _ = g.foul_eye_for(_Assumptions(_Build(weak)), _Main(), stats)
    assert weak_mods[0]["value"] < mods[0]["value"]


def test_off_under_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    rows = [{"name": "Lightless Stalker", "gemLevel": 16}]
    assert g.foul_eye_for(_Assumptions(_Build(rows)), _Main(), {"Speed": 1}) == ([], [])
