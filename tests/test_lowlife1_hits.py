"""LOWLIFE1: part-of-fight Low Life from the boss's hits (lowlife.hit_shares: Cat O' Nine Tails, damage reserved
instead of lost), pure: the boss's damage stubbed."""

import math

import pytest

from builder.search import boss_hits, lowlife, objective

CAT = "Life Recovery other than Flasks cannot Recover Life to above Low Life"
DISSOLVE = "Life that would be lost by taking Damage is instead Reserved until you take no Damage to Life for 3 seconds"


@pytest.fixture
def boss(monkeypatch):
    monkeypatch.setattr(objective, "boss_taken", lambda stats, every=None: ({"Physical": 100.0}, 1.0, 1.0))
    monkeypatch.setattr(boss_hits, "landing_hits", lambda stats: 0.5)


def test_cat_goes_down_once_and_stays(boss):
    stats = {"Life": 1000.0, "LifeUnreserved": 1000.0, "EnergyShield": 0.0}
    (share, how), = lowlife.hit_shares([CAT], stats, 60.0)
    assert share == pytest.approx(1 - 6.5 / 60)  # 650 above 35% at 100/s: 6.5 s down
    (share, _), = lowlife.hit_shares([CAT], {**stats, "EnergyShield": 500.0}, 60.0)
    assert share == pytest.approx(1 - 11.5 / 60)  # Energy Shield taken first
    (share, _), = lowlife.hit_shares([CAT], {**stats, "LowLifePercentage": 75.0}, 60.0)
    assert share == pytest.approx(1 - 2.5 / 60)  # a raised threshold: sooner
    assert lowlife.hit_shares([CAT], stats, 5.0)[0][0] == 0.0  # the fight ends first


def test_dissolve_clears_after_quiet_gaps(boss):
    stats = {"Life": 1000.0, "LifeUnreserved": 1000.0, "EnergyShield": 0.0}
    (share, how), = lowlife.hit_shares([DISSOLVE], stats, 600.0)
    clears = math.exp(0.5 * 3) / 0.5  # ~9 s between clears at 0.5 hits/s
    assert share == pytest.approx(math.exp(-6.5 / clears))
    assert "Poisson" in how


def test_nothing_without_a_source_or_damage(monkeypatch):
    assert lowlife.hit_shares(["+10 to Strength"], {"Life": 1000.0}, 60.0) == []
    monkeypatch.setattr(objective, "boss_taken", lambda stats, every=None: ({"Physical": 0.0}, 0.0, 1.0))
    assert lowlife.hit_shares([CAT], {"Life": 1000.0}, 60.0)[0][0] == 0.0


def test_no_share_when_reserved_to_the_threshold(boss):
    # (LOWLIFE2, A67-75) reserved there: PoB's own Low Life all fight (LOWLIFE's side), never also POBA4's box
    assert lowlife.hit_shares([CAT, DISSOLVE], {"Life": 1000.0, "LifeUnreserved": 340.0}, 60.0) == []
    assert lowlife.hit_shares([CAT], {"Life": 1000.0, "LifeUnreserved": 700.0, "LowLifePercentage": 75.0}, 60.0) == []
    assert lowlife.hit_shares([CAT], {"Life": 1000.0, "LifeUnreserved": 400.0}, 60.0)[0][0] > 0.9
