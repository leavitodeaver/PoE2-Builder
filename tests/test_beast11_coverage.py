"""BEAST11 (6 Dec 2026): coverage closures in BEAST's ground (ledger/entries/models-beast11.yaml). Engine-free."""
import math

import pytest

from builder.search import models

SLOW_LINE = "40% increased Duration of Poisons you inflict against Slowed Enemies"


def test_herald_hinder_lone_boss_is_zero():
    mods, notes = models.herald_hinder_mods({"AddKillsPerSecond": 0, "PoisonChancePerHit": 100}, 20.0, [])
    assert mods == [] and notes[0]["value"] == "0" and notes[0]["confidence"] == "HIGH"


def test_herald_hinder_no_quality_no_note():
    assert models.herald_hinder_mods({"AddKillsPerSecond": 1, "PoisonChancePerHit": 100}, 0.0, []) == ([], [])


def test_herald_hinder_share_from_spreads():
    rate, up = models.herald_hinder_share(0.5, 0.8, 20.0)
    assert rate == pytest.approx(0.08)
    assert up == pytest.approx(1 - math.exp(-0.08 * 4.0))
    _, longer = models.herald_hinder_share(0.5, 0.8, 20.0, scale=1.5)
    assert longer > up


def test_herald_hinder_mods_slow_and_take_back():
    stats = {"AddKillsPerSecond": 0.5, "PoisonChancePerHit": 80}
    mods, notes = models.herald_hinder_mods(stats, 20.0, [SLOW_LINE])
    up = 1 - math.exp(-0.08 * 4.0)
    move = next(m for m in mods if m["name"] == "MovementSpeed")
    assert move["value"] == pytest.approx(-15.0 * up, abs=1e-3)
    back = next(m for m in mods if m["name"] == "EnemyPoisonDuration")
    assert back["value"] == pytest.approx(-40.0 * (1 - up), abs=1e-3)
    assert notes[0]["entry"] == models.HERALD_HINDER_ENTRY and "Hindered box" in notes[0]["basis"]


def test_herald_hinder_forbidden():
    stats = {"AddKillsPerSecond": 0.5, "PoisonChancePerHit": 80}
    assert models.herald_hinder_mods(stats, 20.0, [], {models.HERALD_HINDER_ENTRY}) == ([], [])
