"""(GEMR21, MECHR18's unread attack_speed_cannot_be_modified) Supercharged Slam's own Attack time a stage, which
Attack Speed cannot modify: PoB's Time (the weapon x increased Attack Speed) only says what PoB counted."""
import pytest

from builder.search import models
from builder.search.models import Skill

SETS = [{"label": "Impact", "TotalDPS": 100.0}, {"label": "Aftershock", "TotalDPS": 100.0}]
LEVEL = {"channelled_slam_damage_+%_final_per_stage": 40, "channelled_slam_max_stages": 3,
         "channel_skill_end_animation_duration_override_ms": 1000, "base_minimum_channel_time_ms": 1000}


def _slam(own_ms):
    return Skill("Supercharged Slam", 1, attack=True, melee=True, stat_set="Impact", level_stats=dict(LEVEL),
                 base_attack_time=own_ms)


def _ours(pob_time, own_ms=850.0):
    """Our DPS for a PoB that reads `pob_time` a stage at stage 1 (PoB's DPS x(1 + s) x the stage's 1.4 / its hold)."""
    mods, notes = models.supercharged_slam_model(_slam(own_ms), "Impact", SETS, {"HitSpeed": 1.0, "Time": pob_time}, 1)
    stage = 1 + sum(m["value"] for m in mods if m["name"] == "Multiplier:SuperchargedSlamStage")
    more = 1 + sum(m["value"] for m in mods if m["name"] == "DPS") / 100
    pob_dps = (1 + stage) * (1 + 0.4 * stage) / max(stage * pob_time, 1.0)  # (PoB at that stage, X = 1)
    return pob_dps * more, stage, mods, notes


def test_attack_speed_moves_pobs_slam_time_but_not_ours():
    # the skeleton's PoB time 1.50 s, 1.00 s with +50% increased Attack Speed (POE2T31339), a fast build 0.5 s
    base, s1, _, _ = _ours(1.4995)
    fast, s2, mods, notes = _ours(0.99965)
    faster, s3, _, _ = _ours(0.5)
    assert s1 == s2 == s3 == 3
    assert fast == pytest.approx(base, rel=1e-4) and faster == pytest.approx(base, rel=1e-4)
    # the game's: (1 + 0.4 x 3) x (Impact + 3 Aftershocks) / (3 x 0.85 s + 1 s end)
    assert base == pytest.approx(2.2 * 4 / 3.55, rel=1e-4)
    assert "own Attack time" in notes[0]["basis"] and "1.00 s from the weapon" in notes[0]["basis"]
    hit_cut = next(m for m in mods if m["name"] == "DPS")["hit_cut"]  # (uses a second over PoB's)
    assert hit_cut == pytest.approx(max(3 * 0.99965, 1.0) / 3.55)


def test_without_an_own_attack_time_pobs_time_is_read_as_before():
    mods_none, notes_none = models.supercharged_slam_model(_slam(None), "Impact", SETS,
                                                          {"HitSpeed": 1.0, "Time": 0.85}, 1)
    mods_same, notes_same = models.supercharged_slam_model(_slam(850.0), "Impact", SETS,
                                                          {"HitSpeed": 1.0, "Time": 0.85}, 1)
    assert mods_none == mods_same and notes_none[0]["value"] == notes_same[0]["value"]
    assert "own Attack time" not in notes_same[0]["basis"]  # (equal times: nothing to undo, nothing said)
    assert mods_none[1]["value"] == pytest.approx(100 * (2.55 / 3.55 - 1), abs=0.01)
