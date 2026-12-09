"""MECHB107: the hidden meta-gem Energy factor k (RESEARCH91 R91-1 / R91-5; the manager's rulings 5 Dec 11:28 / 11:32):
k(level) = min(1.5 x base Ailment Threshold / base monster Life, 2.5) on Cast on Critical and Fire / Lightning Spell on Hit,
the hit's damage before the boss's mitigation, the base Ailment Threshold at the boss's level (models.META_ENERGY_K's note).
Engine-free."""
import pytest

from builder.search import models

BASE_82 = 71303.0  # (PoB's monsterAilmentThresholdTable at 82, R91-5's table)


@pytest.fixture(autouse=True)
def _headline(monkeypatch):
    monkeypatch.setattr(models, "META_ENERGY_K", "headline")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", True)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", True)
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", True)
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: k is 0.5's; 1.0 removes it, lines 867 / 1054)


def _old(monkeypatch):
    monkeypatch.setattr(models, "META_ENERGY_K", "1")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)


def _crit_stats(**extra):
    # a level-82 boss, Overwhelming Presence's -30% in PoB's threshold, a spell's crit: 3,565 after mitigation, 7,130.3
    # before (10% of the base threshold)
    return {"LedgerEnemyLevel": 82, "EnemyAilmentThreshold": BASE_82 * 0.7, "_boss_power": (20.0, ""), "Speed": 2.0,
            "HitChance": 100.0, "CritChance": 50.0, "FireCritAverage": 3565.15, "FireStoredCritAvg": 7130.3,
            "FireHitAverage": 1782.6, "FireStoredHitAvg": 3565.15, **extra}


def test_h2_follows_research91_table():
    assert models.energy_k_h2(45) == pytest.approx(1.95, abs=0.015)
    assert models.energy_k_h2(53) == pytest.approx(2.06, abs=0.015)
    assert models.energy_k_h2(82) == pytest.approx(3.25, abs=0.01)
    assert models.energy_k_h2(84) == pytest.approx(3.32, abs=0.02)


def test_the_headline_stops_at_2_5_and_the_rows_read_their_values():
    assert models.energy_k_reading(82) == pytest.approx(2.5)
    assert models.energy_k_reading(60) == pytest.approx(models.energy_k_h2(60))  # (below the cap: H2 itself)
    assert models.energy_k_reading(82, "h2") == pytest.approx(models.energy_k_h2(82))
    assert models.energy_k_reading(82, "2") == 2.0
    assert models.energy_k_reading(82, "1") == 1.0


def test_k_only_on_cast_on_critical_and_spell_on_hit_kinds():
    assert models.energy_k("crit", {"LedgerEnemyLevel": 82})[0] == pytest.approx(2.5)
    assert models.energy_k("melee hit", {"LedgerEnemyLevel": 82})[0] == pytest.approx(2.5)
    assert models.energy_k("ailment", {"LedgerEnemyLevel": 82}) == (1.0, "")
    words = models.energy_k("crit", {"LedgerEnemyLevel": 82})[1]
    assert "H2 uncapped" in words and "k = 1" in words and "k = 2.0" in words


def test_the_level_from_pob_then_the_base_threshold_then_82():
    assert models.energy_level({"LedgerEnemyLevel": 53})[0] == 53
    assert models.energy_level({"EnemyAilmentThreshold": 4247.0})[0] == 53
    level, how = models.energy_level({"EnemyAilmentThreshold": 1000.0})
    assert level == 82 and "assumed" in how


def test_the_base_threshold_with_overwhelming_presence_a_row(monkeypatch):
    threshold, how = models.energy_threshold("crit", _crit_stats())
    assert threshold == BASE_82 and "row" in how and "x1.429" in how  # (1 / 0.7: the lower threshold gives more)
    assert models.energy_threshold("ailment", _crit_stats())[0] == pytest.approx(BASE_82 * 0.7)  # (Ignite: as before)
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    assert models.energy_threshold("crit", _crit_stats())[0] == pytest.approx(BASE_82 * 0.7)


def test_pre_mitigation_averages_top_level_hands_and_fallback(monkeypatch):
    typed, read = models.premit_averages(_crit_stats())
    assert read and typed["Fire"] == (3565.15, 7130.3)
    hand = {"OffHand.PhysicalStoredHitAvg": 100.0, "OffHand.PhysicalStoredCritAvg": 300.0,
            "OffHand.PhysicalHitAverage": 50.0}
    typed, read = models.premit_averages(hand)
    assert read and typed["Physical"] == (100.0, 300.0)  # (a shield attack's off hand, RAMP12's case)
    typed, read = models.premit_averages({"FireCritAverage": 10.0, "FireHitAverage": 5.0})
    assert not read and typed["Fire"] == (5.0, 10.0)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)
    assert models.premit_averages(_crit_stats())[1] is False


def test_cast_on_critical_reads_k_the_pre_mitigation_crit_and_the_base_threshold():
    gain, how = models.energy_gain("Cast on Critical", _crit_stats(), "Fireball")
    # 1 crit/s x Power 20 x (7,130.3 / 71,303) x k 2.5
    assert gain == pytest.approx(1.0 * 20 * 0.1 * 2.5)
    assert "hidden Energy factor" in how and "before the boss's mitigation" in how and "x0.500" in how


def test_the_old_reading_comes_back_with_the_three_switches(monkeypatch):
    _old(monkeypatch)
    gain, _ = models.energy_gain("Cast on Critical", _crit_stats(), "Fireball")
    assert gain == pytest.approx(1.0 * 20 * 3565.15 / (BASE_82 * 0.7))


def test_spell_on_hit_takes_the_same_k():
    stats = _crit_stats(CritChance=0.0)
    gain, how = models.energy_gain("Thundergod's Wrath", stats, "Boneshatter", None)
    # 2 hits/s x 3 per Power x 20 x (3,565.15 / 71,303) x 2.5
    assert gain == pytest.approx(2 * 3 * 20 * 0.05 * 2.5)
    assert "hidden Energy factor" in how


def test_side_feeders_read_k_too():
    feeder = {"name": "Frost Darts", "uses": 1.0, "speed": 3.0, "why": "test", "final": 0.0,
              "row": {"HitChance": 100.0, "CritChance": 50.0, "ColdCritAverage": 1000.0, "ColdStoredCritAvg": 7130.3}}
    gain, crits, _ = models.side_feed("crit", [feeder], _crit_stats())
    assert (gain, crits) == pytest.approx((0.5 * 20 * 0.1 * 2.5, 0.5))


def test_the_ignite_metas_keep_their_reading_with_pattomans_rows(monkeypatch):
    stats = {"LedgerEnemyLevel": 82, "EnemyAilmentThreshold": BASE_82, "IgniteDPS": 1000.0, "IgniteDuration": 4.0,
             "IgniteEffMult": 0.5}
    share, how = models.ignite_energy_share(stats)
    assert share == pytest.approx(4000.0 / BASE_82)
    # Pattoman's: 1,000 / 0.5 / 0.2 = 10,000 over the threshold: x2.5 ours without k, x6.25 with k 2.5
    assert "Pattoman" in how and "x6.25" in how and "x2.50" in how
    _old(monkeypatch)
    assert models.ignite_energy_share(stats)[0] == pytest.approx(share)
