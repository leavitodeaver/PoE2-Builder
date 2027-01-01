"""(U514) Bonestorm's 20 spikes come down spread over 4 m, and a boss is 0.6 to 2 m wide: only some spikes and blasts reach him."""
import random

import pytest

from builder.search import models

SETS = [{"label": "Projectile", "TotalDPS": 2000.0, "AreaOfEffectRadius": 0}, {"label": "Explosion", "TotalDPS": 1000.0, "AreaOfEffectRadius": 5}]


def factor(sets=SETS, scored="Projectile", spikes=20.0, radius=0.3):
    lands = models.bonestorm_on_boss(spikes, radius, sets)
    mods, notes = models.multi_set_model("Bonestorm", scored, sets, lands=lands)
    return 1 + mods[0]["value"] / 100, mods[0][models.HIT_CUT_PER_USE], notes[0]


@pytest.mark.parametrize("radius", [0.3, 0.6, 1.0])
def test_the_shares_are_what_scattered_spikes_give(radius):
    """60,000 spikes laid anywhere along the 4 m centred on the boss, counted one by one."""
    dice = random.Random(6)
    at = [dice.uniform(-2, 2) for _ in range(60000)]
    lands = models.bonestorm_on_boss(20, radius, SETS)
    assert lands["Projectile"] == pytest.approx(sum(abs(x) <= radius for x in at) / 60000, abs=0.01)
    assert lands["Explosion"] == pytest.approx(sum(abs(x) <= radius + 0.5 for x in at) / 60000, abs=0.01)


def test_the_use_counts_what_reaches_the_boss():
    times, hits, note = factor()
    assert times == pytest.approx((2000 * 0.15 + 1000 * 0.40) / 2000)
    assert hits == pytest.approx(0.55)  # (hits a spike, for the hit readers: 11 a release of 20)
    assert "15%" in note["basis"] and "x1.500" in note["basis"]  # (the old reading stands as a row)
    assert factor(scored="Explosion")[0] == pytest.approx(0.7)


def test_more_area_lets_more_blasts_reach_him():
    wide = [SETS[0], {**SETS[1], "AreaOfEffectRadius": 12}]
    assert factor(wide)[0] == pytest.approx((2000 * 0.15 + 1000 * 0.75) / 2000)
    assert factor(wide)[0] > factor()[0]


def test_a_wide_boss_takes_every_spike():
    assert factor(radius=2.0)[0] == pytest.approx(1.5) and factor(radius=2.0)[1] == pytest.approx(2.0)


def test_pierce_takes_the_blast_off_him():
    times, hits, note = factor([{**s, "PierceCount": 1} for s in SETS])
    assert times == pytest.approx(0.15) and hits == pytest.approx(0.15) and "Pierce" in note["basis"]


def test_one_spike_a_release_is_aimed_at_him():
    """Spells in a circle: one spike a release, as before."""
    assert models.bonestorm_on_boss(1, 0.3, SETS) is None


def test_switched_off_every_spike_counts(monkeypatch):
    monkeypatch.setattr(models, "BONESTORM_SPREAD", False)
    times, hits, _ = factor()
    assert times == pytest.approx(1.5) and hits == 2
