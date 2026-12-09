"""COV81 (9 Dec 2026): coverage templates closed on TRAIN172's tree (scratch/manager/r10/coverage172_open.tsv)."""
from __future__ import annotations

import pytest

from builder.search import bosses, models

PLACE = {"melee": True, "range": 10.0}


def _kills(shield):
    return models.minion_boss_kills({}, 3000.0, 0.0, PLACE, "Skeletal Warrior", bosses.DEFAULT, player=1.5,
                                    shield=shield)


def test_bone_offering_quality_after_loss_read_under_0_5(monkeypatch):
    """0.5: the quality stat "Shielded Minions take {0}% more Damage for 1 second after Shield is lost" (-30 at 20
    quality) rides as the shield's 5th part; no quality: MECHB109's 4 parts, unchanged."""
    monkeypatch.setenv("POE2_RULES", "0.5")
    stats = {models.BONE_OFFERING_TAKEN: -25, models.BONE_OFFERING_THRESHOLD: 25}
    assert models.bone_offering_shield(stats, 3000.0, 8.0) == (1.0, 0.75, 750.0, 8.0)
    assert models.bone_offering_shield({**stats, models.BONE_OFFERING_AFTER_LOSS: -30}, 3000.0, 8.0) == \
        pytest.approx((1.0, 0.75, 750.0, 8.0, 0.7))


def test_bone_offering_1_0_threshold_and_after_loss(monkeypatch):
    """1.0.0 line 976: the first hit over 5% of the minion's Life absorbed, and 30% less for 1 s after the loss on
    every gem (the 0.5 quality stat not added on top)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    stats = {models.BONE_OFFERING_TAKEN: -25, models.BONE_OFFERING_THRESHOLD: 25, models.BONE_OFFERING_AFTER_LOSS: -30}
    assert models.bone_offering_shield(stats, 3000.0, 8.0) == pytest.approx((1.0, 0.75, 150.0, 8.0, 0.7))
    assert models.bone_offering_shield({models.BONE_OFFERING_TAKEN: -25}, 3000.0, 8.0)[4] == pytest.approx(0.7)


def test_the_second_after_a_lost_shield_moves_deaths_by_its_multiplier():
    """Each absorbed big hit loses the shield; the 1 s after is walked at the after-loss multiplier with nothing
    absorbed: immune then (x0) dies no more than without the window, x5 no less; the how says so."""
    plain = _kills((1.0, 0.75, 150.0, 8.0))[0]
    assert models._SHIELD_LOSSES[0] >= 0
    safe, how = _kills((1.0, 0.75, 150.0, 8.0, 0.0))
    worse = _kills((1.0, 0.75, 150.0, 8.0, 5.0))[0]
    if models._SHIELD_LOSSES[0] > 0:  # (the default preset has hits over 150)
        assert safe <= plain <= worse and "shields lost a second" in how
    else:
        assert safe == pytest.approx(plain) == pytest.approx(worse)
    assert models._SHIELD_NOW == [1.0, 0.0, 0.0]


def test_window_share_is_losses_times_one_second():
    """A shield lasting T s absorbs at most one hit, so the window share is at most 1 / T."""
    _kills((1.0, 0.75, 1.0, 8.0, 0.7))  # (every hit is over 1 Life: big hits come often)
    assert 0 < models._SHIELD_LOSSES[0] <= 1 / 8.0 + 1e-9
