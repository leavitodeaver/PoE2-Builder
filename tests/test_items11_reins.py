"""ITEMS11: Reins of the Lord's Corrupted Blood -> Petrified Blood cycle from the build's own Life loss (boss_hits'
Reins of the Lord note; objective.reins_taken, assumptions.reins_petrified)."""
import pytest

from builder import ledger
from builder.search import boss_hits, objective

TEXTS = ["Losing Life causes you to gain that much Corrupted Blood",
         "25% reduced additional Life Loss from Corrupted Blood",
         "When Corrupted Blood reaches half your maximum Life, remove it to gain Petrified Blood"]


def test_the_lines_publish_their_fields():
    out = boss_hits.blood_lines(TEXTS)
    assert out == {boss_hits.CB_LESS_FIELD: 25.0, boss_hits.CB_GAIN_FIELD: 1.0, boss_hits.PETRIFY_FIELD: 1.0}
    assert boss_hits.blood_lines(TEXTS[1:2]) == {boss_hits.CB_LESS_FIELD: 25.0}


def test_growth_removes_as_much_as_damage_adds():
    # (damage x (1 - reduced) + Life costs - excess recovery; 100% reduced and no cost: never grows)
    assert boss_hits.reins_growth(0.25, 1000.0, 50.0, 0.0) == pytest.approx(800.0)
    assert boss_hits.reins_growth(1.0, 1000.0, 0.0, 0.0) == 0.0
    assert boss_hits.reins_growth(0.25, 1000.0, 0.0, 2000.0) == 0.0


def test_uptime_over_the_fight_skips_the_first_cycle():
    # (4,000 Life: half is 2,000; 200 a second: one every 10 s)
    assert boss_hits.reins_petrified_uptime(4000.0, 200.0, 100.0) == pytest.approx((0.9, 10.0))
    assert boss_hits.reins_petrified_uptime(4000.0, 200.0, 0.0) == pytest.approx((1.0, 10.0))
    up, cycle = boss_hits.reins_petrified_uptime(4000.0, 50.0, 100.0)  # (one every 40 s: at 40 and 80)
    assert cycle == pytest.approx(40.0) and up == pytest.approx(20 / 100)
    assert boss_hits.reins_petrified_uptime(4000.0, 10.0, 100.0)[0] == 0.0  # (200 s: past the fight)
    assert boss_hits.reins_petrified_uptime(4000.0, 0.0, 100.0)[0] == 0.0


def test_the_harm_doubles_damage_at_its_worst():
    stats = {boss_hits.CB_GAIN_FIELD: 1, boss_hits.CB_LESS_FIELD: 25}
    assert boss_hits.reins_extra_loss(stats, 1000.0, 800.0, 0.0)[0] == pytest.approx(750.0)
    assert boss_hits.reins_extra_loss(stats, 1000.0, 800.0, 100.0)[0] == pytest.approx(650.0)  # (one pool)
    up = {**stats, boss_hits.PETRIFY_FIELD: 1, boss_hits.PETRIFY_UP_FIELD: 0.5}
    extra, how = boss_hits.reins_extra_loss(up, 1000.0, 800.0, 0.0)
    assert extra == pytest.approx(750.0 + 800 * 0.2 * 0.5 * 0.5) and "Petrified Blood up 50%" in how
    assert boss_hits.reins_extra_loss({boss_hits.CB_LESS_FIELD: 25}, 1000.0, 800.0, 0.0) == (0.0, "")


def test_the_recovery_reading_counts_it_without_energy_shield():
    stats = {"Life": 5000, boss_hits.CB_GAIN_FIELD: 1}
    extra, how = objective.reins_taken(stats, {"Physical": 600.0, "Fire": 400.0}, 100.0, 0.0)
    assert extra == pytest.approx(1100.0) and "Reins of the Lord" in how
    assert objective.reins_taken({"Life": 5000}, {"Physical": 600.0}, 0.0, 0.0) == (0.0, "")


def test_the_lines_are_ledger_models():
    for text in (TEXTS[0], TEXTS[2], "(25-100)% reduced additional Life Loss from Corrupted Blood"):
        entry = ledger.model_entry(text)
        assert entry is not None and entry.raw["model"] == "reins_corrupted_blood", text
