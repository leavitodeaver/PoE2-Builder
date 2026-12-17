"""GEMR29 row 1 (AUDIT105 A67-435): the Armour Break box reads Beetle Swarm's Break from the build as it is NOW
(conditions runs before Assumptions.models in a settle step, so the attribute that models writes was the last build's).
Pure."""
from __future__ import annotations

import pytest

from builder.search import r10_gemr1 as g
from tests.test_gemr28_beetle_swarm import _A, _Build

SWARM = {"name": "Beetle Swarm", "gemLevel": 20, "cooldownRecovery": 1.0, "minionHitMore": 1.0}


def test_live_breaks_follow_the_build_not_the_last_step(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    off = _Build([{"name": "Spark"}])
    off.beetle_breaks = [("Beetle Swarm", 1229.5, "stale: Beetlebite was taken off")]
    assert g.beetle_breaks_live(off) == []  # (was an OVERCOUNT for one step)
    on = _Build([SWARM])  # (put on: nothing written yet by models)
    live = g.beetle_breaks_live(on)
    assert live and live[0][0] == "Beetle Swarm" and live[0][1] == pytest.approx(0.5 * 2459)  # (was an UNDERCOUNT)
    g.beetle_swarm_for(_A(on), None, {})
    assert on.beetle_breaks == live  # (models' record agrees with the live read)


def test_the_ban_and_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    b = _Build([SWARM])
    g.beetle_swarm_for(_A(b), None, {}, forbidden={g.BEETLE_ENTRY})
    assert g.beetle_breaks_live(b) == []
    g.beetle_swarm_for(_A(b), None, {})
    assert g.beetle_breaks_live(b)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert g.beetle_breaks_live(b) == []
    assert g.beetle_breaks_live(object()) == []  # (no call: a stand-in)
