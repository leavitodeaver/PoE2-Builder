"""U608: stored Spectral Projectiles fire once none was made for the wait (the game's own sentence), so uses closer
together than the wait hold them back; U609: the engine is asked for Staggershot's and Twinshot's numbers (pure)."""
import pytest

from builder.search import models, r10_gemr1

OWN, MORE = models.SPECTRAL_OWN_STAT, models.SPECTRAL_MORE_STAT


def _volley(speed, projectiles=1):
    bow = models.Skill("Lightning Arrow", 1, attack=True, support_stats={OWN: 0, MORE: -20})
    mods, notes = models.spectral_volley_model(bow, ["Spectral Volley"], {"Speed": speed, "TotalDPS": 100.0 * speed,
                                                                          "ProjectileCount": projectiles})
    return 1 + mods[0]["value"] / 100, notes[0], models.hits_per_use_of(mods, skill="Lightning Arrow")


def test_uses_slower_than_the_wait_fire_one_each():
    factor, note, hits = _volley(0.25)
    assert factor == pytest.approx(1.8) and hits == pytest.approx(2.0) and "fires before the next" in note["basis"]


@pytest.mark.parametrize("speed", [1.0, 1.5, 2.0])
def test_faster_uses_fill_the_store_first(speed):
    """Five uses, 3 s without a new one, four gaps of 0.1 s: at 1 / 1.5 / 2 uses a second x1.48 / x1.38 / x1.34, where a
    volley every 3 s gave x1.80 / x1.80 / x1.67."""
    factor, note, hits = _volley(speed)
    rate = 5 / (5 / speed + 3 + 0.4)
    assert factor == pytest.approx(1 + 0.8 * rate / speed, abs=1e-3) and hits == pytest.approx(1 + rate / speed)
    assert factor < 1 + 0.8 * min(5, 3 * speed) / 3 / speed
    assert "Rows:" in note["basis"] and "UNVERIFIED" in note["basis"]


def test_the_best_pattern_of_pauses_when_nothing_fires_while_you_attack():
    """Five uses at 1 a second then 3 s: nine hits' worth less a fifth in 7 s; at 3 a second no pause pays."""
    assert models.spectral_pauses(1.0, 5, 3.0, 0.8) == pytest.approx(9 / 7)
    assert models.spectral_pauses(3.0, 5, 3.0, 0.8) == 1.0
    assert models.spectral_pauses(0.25, 5, 3.0, 0.8) == pytest.approx(1.8)


def test_the_older_reading_is_a_switch(monkeypatch):
    monkeypatch.setattr(models, "SPECTRAL_STORE", False)
    assert _volley(2.0)[0] == pytest.approx(1 + 0.8 * 5 / 3 / 2, abs=1e-3)


def test_twinshot_and_staggershot_follow_the_same_sentence():
    rate, _ = r10_gemr1.spectral_family_rate(0.59, 1, 0.35, 0.1)
    assert rate == pytest.approx(0.59)
    assert r10_gemr1.spectral_family_rate(2.8, 1, 0.35, 0.1)[0] == pytest.approx(2.8)
    assert r10_gemr1.spectral_family_rate(4.0, 1, 0.35, 0.1)[0] == pytest.approx(1 / 0.6)
    assert r10_gemr1.spectral_family_rate(0.75, 10, 2.0, 0.75)[0] == pytest.approx(10 / (10 / 0.75 + 2 + 6.75))


def test_the_engine_is_asked_for_the_stores_numbers():
    asked = models.gem_stat_support_stats()
    assert set(models.SPECTRAL_FAMILY_STATS) <= set(asked)
    assert r10_gemr1.SPECTRAL_FAMILY_STATS == models.SPECTRAL_FAMILY_STATS
