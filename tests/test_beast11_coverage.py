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


# --- the beasts' helper monsters' damage at the beast's level (models.beast_level_scale) ---

def test_level_scale_matches_magma_barrier_rows():
    """Magma Barrier's own six level rows follow the effectiveness curve the single-row sets are grown by."""
    catalog = models.beast_catalog()
    daemon = next(d for d in catalog["mods"]["MonsterMagmaBarrier1"]["daemon"]
                  if d["skill"] == "MonsterModMagmaBarrierPlayer")
    base = daemon["levels"][0]["hit"]["Fire"][0]
    for row in daemon["levels"]:
        factor, _ = models.beast_level_scale(daemon["growth"], row["actor"])
        assert row["hit"]["Fire"][0] == pytest.approx(base * factor, rel=0.01), row["actor"]
    assert models.beast_level_scale(daemon["growth"], 80)[0] == pytest.approx(35.0, rel=0.01)


def test_level_scale_without_level_is_level_one():
    assert models.beast_level_scale([0.1, 0.0175, 1], None)[0] == 1.0
    assert models.beast_level_scale(None, 80) == (1.0, "")


def test_every_damaging_burst_and_ground_carries_growth():
    catalog = models.beast_catalog()
    for mod_id, m in catalog["mods"].items():
        body = m.get("burst") or m.get("ground")
        if body and (body.get("hit") or body.get("dot")):
            assert body.get("growth"), mod_id


def test_beast_grounds_scaled_to_level():
    one = models.beast_grounds([{"mods": ["MonsterFlameBeacons1"], "group": 1}])
    at80 = models.beast_grounds([{"mods": ["MonsterFlameBeacons1"], "group": 1, "level": 80}])
    lo1, hi1 = one[0]["hit"]["Fire"]
    lo80, hi80 = at80[0]["hit"]["Fire"]
    factor = models.beast_level_scale(one[0]["growth"], 80)[0]
    assert (lo80, hi80) == (pytest.approx(lo1 * factor), pytest.approx(hi1 * factor))
    assert "level 80" in at80[0]["level_how"] and "level-1" in one[0]["level_how"]
