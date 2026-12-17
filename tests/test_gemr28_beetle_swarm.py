"""GEMR28 row 4 (an UNDERCOUNT): Beetlebite's Beetle Swarm: a beetle each 2 s / Cooldown Recovery explodes on the boss
(the game's table) and Breaks its Armour (fed to the Armour Break box); PoB has no beetle for it. Pure."""
from __future__ import annotations

import pytest

from builder.search import r10_gemr1 as g


def test_the_table_at_gem_level_20_and_clamps():
    assert g.beetle_blast(20) == (367.0, 2459.0)
    assert g.beetle_blast(0) == g.beetle_blast(1) and g.beetle_blast(99) == g.beetle_blast(40)


class _Build:
    def __init__(self, rows):
        self.rows = rows

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": self.rows}
        if name == "getConfig":
            return {"input": {}}
        return {}


class _A:
    def __init__(self, build):
        self.build = build


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def test_the_model_reads_the_rate_and_feeds_the_break_box(rules10):
    b = _Build([{"name": "Beetle Swarm", "gemLevel": 20, "cooldownRecovery": 1.25, "minionHitMore": 2.0}])
    mods, notes = g.beetle_swarm_for(_A(b), None, {})
    assert mods[0]["name"] == "Added" + g.BEETLE_INPUT and notes[0]["entry"] == g.BEETLE_ENTRY
    rate = 1.25 / 2.0
    assert b.beetle_breaks[0][0] == "Beetle Swarm" and b.beetle_breaks[0][1] == pytest.approx(rate * 2459)
    assert "x1.5 against the Unique boss" in notes[0]["basis"]
    slow = _Build([{"name": "Beetle Swarm", "gemLevel": 20, "cooldownRecovery": 1.0, "minionHitMore": 2.0}])
    assert g.beetle_swarm_for(_A(slow), None, {})[0][0]["value"] < mods[0]["value"]


def test_none_without_the_skill_or_under_0_5(rules10, monkeypatch):
    b = _Build([{"name": "Spark"}])
    b.beetle_breaks = [("stale", 1.0, "")]
    assert g.beetle_swarm_for(_A(b), None, {}) == ([], []) and b.beetle_breaks == []
    b = _Build([{"name": "Beetle Swarm", "gemLevel": 20}])
    assert g.beetle_swarm_for(_A(b), None, {}, forbidden={g.BEETLE_ENTRY}) == ([], []) and b.beetle_breaks == []
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert g.beetle_swarm_for(_A(b), None, {}) == ([], [])
