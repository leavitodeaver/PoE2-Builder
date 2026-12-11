"""POBAFIX4 (the manager, 10 Dec 20:48): the PoB-audit's remaining wrong readings (scratch/manager/pobaudit/OPEN_10DEC.tsv)."""

from __future__ import annotations

import pytest

from builder.search import recovery


def test_lose_life_on_kill_counts_once_and_doesnt_net_a_gain_down():
    """POBA4 rank 449 (an OVERCOUNT before): "Lose N% of maximum Life on Kill" is PoB's NEGATIVE LifeOnKill (ModCache
    8519 / 8524), which on_kill clamped at 0, so the loss counted 0 (and netted a positive gain down). Now the gain is
    PoB's sum with the loss added back, and the loss is its own NEGATIVE field, LifeLostOnKill, at all the build's Kills."""
    line = "Lose 2% of maximum Life on Kill"
    adds = (0.25, 0.25, "adds")
    # a loss alone: PoB's LifeOnKill -2% of 3000 = -60
    income = recovery.Income()
    stats = {"Life": 3000.0, "LifeOnKill": -60.0, "Mana": 500.0, "ManaOnKill": 0.0}
    recovery.on_kill(income, stats, [line], adds[0])
    rows = recovery.kill_loss_income(income, [line], 500.0, 0.0, adds, life=3000.0)
    assert income.rates["LifeOnKillRecovery"] == 0.0
    assert income.rates["LifeLostOnKill"] == pytest.approx(-60.0 * 0.25)
    assert "LifeLostOnKill" in recovery.FIELDS["Life"] and "LifeLostOnKill" in recovery.NEGATIVE_FIELDS
    assert income.pool("Life") == 0.0  # (a loss, not event income)
    assert len(rows) == 1 and "Life sustain" in rows[0]["basis"]
    # with a gain beside it ("Recover 3% of maximum Life on Kill" = +90): PoB nets 30; ours 90 gained, 60 lost
    both = recovery.Income()
    recovery.on_kill(both, {**stats, "LifeOnKill": 30.0}, [line, "Recover 3% of maximum Life on Kill"], adds[0])
    recovery.kill_loss_income(both, [line], 500.0, 0.0, adds, life=3000.0)
    assert both.rates["LifeOnKillRecovery"] == pytest.approx(90.0 * 0.25)
    assert both.rates["LifeOnKillRecovery"] + both.rates["LifeLostOnKill"] == pytest.approx(30.0 * 0.25)
    # the Mana twin is unchanged (PoB's ManaOnKill doesn't hold it: ModCache 8520 is a Mana BASE)
    mana = recovery.Income()
    recovery.on_kill(mana, {**stats, "LifeOnKill": 0.0, "ManaOnKill": 20.0}, ["Lose 1% of maximum Mana on Kill"], 0.25)
    assert mana.rates["ManaOnKillRecovery"] == pytest.approx(5.0)
    # no Kills: 0
    none = recovery.Income()
    recovery.kill_loss_income(none, [line], 500.0, 0.0, (0.0, 0.0, ""), life=3000.0)
    assert none.rates["LifeLostOnKill"] == 0.0
