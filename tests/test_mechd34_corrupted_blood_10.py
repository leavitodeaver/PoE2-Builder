"""(MECHD34) 1.0's Corrupted Blood on you (1.0.0 line 544): a pool that doubles Life lost, not 0.5's damage over time
(boss_hits.corrupted_blood_loss_10, objective.corrupted_blood_taken)."""
import pytest

from builder.search import boss_hits, objective

RED = "Atziri, the Red Queen"


def test_the_pool_doubles_life_lost_up_to_the_life_damage(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    share = boss_hits.corrupted_blood(RED)[0]
    stats = {"_boss": RED, "Life": 4000}
    # inflicted: share x 1 landed hit / s x 2000 (half Life); the Life damage caps it
    extra, how = boss_hits.corrupted_blood_loss_10(stats, 1.0, 10000.0)
    assert extra == pytest.approx(share * 2000) and "Corrupted Blood (1.0)" in how and "without it: 0" in how
    assert boss_hits.corrupted_blood_loss_10(stats, 1.0, 50.0)[0] == pytest.approx(50.0)
    # the reduced line and the removal line
    less = {**stats, boss_hits.CB_LESS_FIELD: 10}
    assert boss_hits.corrupted_blood_loss_10(less, 1.0, 10000.0)[0] == pytest.approx(share * 2000 * 0.9)
    gone = {**stats, boss_hits.CB_REMOVE_FIELD: 2}
    assert boss_hits.corrupted_blood_loss_10(gone, 1.0, 10000.0)[0] == pytest.approx(max(share * 2000 - 80, 0))
    # a boss without it; no landed hit
    assert boss_hits.corrupted_blood_loss_10({**stats, "_boss": "Arbiter of Ash"}, 1.0, 10000.0) == (0.0, "")
    assert boss_hits.corrupted_blood_loss_10(stats, 0.0, 10000.0) == (0.0, "")


def test_under_05_nothing_changes(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    stats = {"_boss": RED, "Life": 4000}
    assert boss_hits.corrupted_blood_loss_10(stats, 1.0, 10000.0) == (0.0, "")
    assert objective.corrupted_blood_taken(stats, {"Physical": 1000.0}, 1.0) == (0.0, "")
    assert "Corrupted Blood" in [w for _, _, w in boss_hits.es_dot({**stats, "IgniteAvoidChance": 100})]


def test_the_lines_are_read():
    texts = ["10% reduced additional Life Loss from Corrupted Blood", "5% reduced additional Life Loss from Corrupted Blood",
             "Remove Corrupted Blood equal to 2% of your maximum Life per second", "Something else"]
    assert boss_hits.blood_lines(texts) == {boss_hits.CB_LESS_FIELD: 15.0, boss_hits.CB_REMOVE_FIELD: 2.0}


def test_life_damage_without_energy_shield_is_all_the_damage(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    stats = {"_boss": RED, "Life": 4000, "EnergyShield": 0}
    got, how = objective.corrupted_blood_taken(stats, {"Physical": 30.0, "Fire": 20.0}, 1.0)
    assert got == pytest.approx(50.0) and "50 Life damage" in how
