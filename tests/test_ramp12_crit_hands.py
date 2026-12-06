"""RAMP12 (MECHB101's note): a shield attack's crits feed Cast on Critical. PoB runs a shieldAttack skill (Resonating
Shield) on the off hand only (CalcActiveSkill: weapon2Attack alone), so its crit averages are OffHand.<Type>CritAverage;
models.energy_gain read the top level, then MainHand., and found 0. Engine-free."""
import pytest

from builder.search import models

BASE = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0, "EnemyAilmentThreshold": 10_000.0, "_boss_power": (20.0, "")}


@pytest.fixture(autouse=True)
def _old_energy_basis(monkeypatch):
    """(MECHB114, after the TRAIN 168 rebase) these tests pin the HAND choice on the post-mitigation averages, k = 1
    and the live threshold: MECHB107's k / pre-mitigation / base-threshold readings are test_mechb107_energy_k's."""
    monkeypatch.setattr(models, "META_ENERGY_K", "1")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)


def gain(stats):
    return models.energy_gain("Cast on Critical", stats, "Resonating Shield")


def test_offhand_only_attack_crit_feeds(monkeypatch):
    monkeypatch.setattr(models, "MAIN_CRIT_HANDS", True)
    stats = dict(BASE, **{"OffHand.PhysicalHitAverage": 2_000.0, "OffHand.PhysicalCritAverage": 5_000.0})
    energy, how = gain(stats)
    # 1 crit a second (2 hits x 50%) x Power 20 x 5,000 / 10,000 of the Ailment Threshold
    assert energy == pytest.approx(1.0 * 20 * 0.5)
    assert "a 5,000 critical hit" in how


def test_offhand_only_old_reading_was_zero(monkeypatch):
    monkeypatch.setattr(models, "MAIN_CRIT_HANDS", False)
    stats = dict(BASE, **{"OffHand.PhysicalHitAverage": 2_000.0, "OffHand.PhysicalCritAverage": 5_000.0})
    assert gain(stats)[0] == 0.0


@pytest.mark.parametrize("switch", [True, False])
def test_spell_and_main_hand_unchanged(monkeypatch, switch):
    monkeypatch.setattr(models, "MAIN_CRIT_HANDS", switch)
    spell = dict(BASE, **{"ColdHitAverage": 1_000.0, "ColdCritAverage": 3_000.0})
    assert gain(spell)[0] == pytest.approx(1.0 * 20 * 0.3)
    attack = dict(BASE, **{"MainHand.FireHitAverage": 1_000.0, "MainHand.FireCritAverage": 4_000.0})
    assert gain(attack)[0] == pytest.approx(1.0 * 20 * 0.4)
