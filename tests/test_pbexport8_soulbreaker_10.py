"""PBEXPORT8 (the manager 16 Dec 05:26 (b)): Soulbreaker's nova, 10% of the boss's Energy Shield as Chaos when a
supported skill breaks it, once a fight (no preset regains ES), at the supported skills' share of the damage; it takes
its damage off the pool: added = DPS x nova / (pool - nova). 0 against a boss without ES. Pure."""
import pytest

from builder.search import bosses, models


def test_one_nova_a_fight_off_the_pool():
    added, notes = models.soulbreaker_model(1.0, 400_000, 5_000_000, 20.0, 10_000, "test")
    nova = 0.1 * 400_000 * 0.8
    assert added == pytest.approx(10_000 * nova / (5_000_000 - nova))
    assert notes[0]["entry"] == models.SOULBREAKER_ENTRY and notes[0]["confidence"] == "LOW"
    half, _ = models.soulbreaker_model(0.5, 400_000, 5_000_000, 20.0, 10_000, "test")
    assert half < added


def test_no_es_no_support_or_0_5_rules_give_nothing(monkeypatch):
    added, notes = models.soulbreaker_model(1.0, 0.0, 5_000_000, 0.0, 10_000, "Arbiter of Ash: no ES")
    assert added == 0.0 and "no Energy Shield" in notes[0]["basis"]
    assert models.soulbreaker_model(0.0, 400_000, 5_000_000, 0.0, 10_000, "x") == (0.0, [])
    assert models.soulbreaker_model(1.0, 400_000, 5_000_000, 0.0, 10_000, "x",
                                    forbidden={models.SOULBREAKER_ENTRY}) == (0.0, [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.soulbreaker_model(1.0, 400_000, 5_000_000, 0.0, 10_000, "x") == (0.0, [])


def test_the_presets_es_feeds_it():
    with_es = [n for n in bosses.REAL if bosses.pool(n)[1] > 0]
    assert with_es and all(bosses.pool(n)[1] == 0 for n in bosses.REAL if bosses.PRESETS[n].es_from_life == 0)
