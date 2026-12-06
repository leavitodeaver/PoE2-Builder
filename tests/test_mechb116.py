"""MECHB116: the one rule for placed areas on MECH-B's own models (AUDIT60 A60-100 / AUDIT61 A61-6): a storm, cloud or
ground effect reaches the boss only while it stays in reach (bosses.stay_share). Pure."""
import math

import pytest

from builder.search import bosses, models
from builder.search.models import Skill

TEMPEST = "Trigger Elemental Storm on Critical Hit with Spells"
BOSS = {"_boss": bosses.DEFAULT}


def test_a_storm_stays_on_the_boss_for_the_stay_share_of_its_life():
    stay, fixed, how = models.storm_stay(BOSS, 1.8, 5.0)
    want, _ = bosses.stay_share(BOSS, 1.8, 5.0)
    assert stay == pytest.approx(want) and 0 < stay < 1 and "5 s" in how
    assert fixed == pytest.approx(bosses.stay_share(BOSS, 1.8, 5.0, moves="fixed")[0])
    # no radius / duration read: the base 1.8 m and 5 s
    assert models.storm_stay(BOSS, 0.0, 0.0)[0] == pytest.approx(stay)
    # a wider storm keeps the boss longer
    assert models.storm_stay(BOSS, 4.0, 5.0)[0] > stay


def test_tempest_callers_storms_are_cut_by_the_boss_leaving_them():
    main = Skill("Spark", group=1, spell=True)
    storm = Skill("Elemental Storm", group=4, spell=True, triggered=True)
    stats = {"Speed": 1.4286, "HitChance": 100, "CritChance": 10}
    info = {"hit": 30.8, "cooldown": 3.003, "duration": 5.016, "element": "Lightning", "set": 3}
    still, _, _ = models.tempest_caller_model([TEMPEST], stats, [main, storm], main, info)
    mods, notes, groups = models.tempest_caller_model([TEMPEST], stats, [main, storm], main, info, (0.5, 0.4, "half"))
    rate = 1.4286 / (math.ceil(3.003 * 1.4286) + 10 - 1)
    up = rate * 5.016
    assert still[0]["value"] == pytest.approx(100 * (up - 1), rel=1e-3)  # (no stay given: the boss stays, x1)
    assert mods[0]["value"] == pytest.approx(100 * (up * 0.5 - 1), rel=1e-3) and groups == {4}
    basis = notes[0]["basis"]
    assert "50% of its life" in basis and f"standing still x{up:.3f}" in basis and f"x{up * 0.4:.3f}" in basis


def test_a_storm_main_is_cut_by_the_boss_leaving_its_storms():
    storm = Skill("Elemental Storm", 1, triggered=True, skill_id="ElementalStormPlayer")
    feeders = [{"name": "Frost Bomb", "uses": 1.0, "crit": 30.0, "how": "pressed", "types": {"Spell"}}]
    mods, notes = models.granted_main_model(storm, [TEMPEST], feeders, 1.0, 3.0, duration=5.0, stay=(0.6, 0.5, "x"))
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate")
    more = next(m for m in mods if m.get("kind") == "Raw")
    assert more["value"] == pytest.approx(100 * (rate * 5.0 * 0.6 - 1), abs=0.1)
    assert "60% of each storm's life" in notes[0]["basis"]
    # no stay: the old reading
    mods, _ = models.granted_main_model(storm, [TEMPEST], feeders, 1.0, 3.0, duration=5.0)
    assert next(m for m in mods if m.get("kind") == "Raw")["value"] == pytest.approx(100 * (rate * 5.0 - 1), abs=0.1)


def test_the_storms_hits_for_the_bars_read_the_stay():
    rate, up, hits, _ = models.storm_rate_entry(0.25, 5.0, "x", 0.5)
    assert up == pytest.approx(1.25) and hits == pytest.approx(1.25 * 0.5 / models.STORM_INTERVAL)
    assert models.storm_rate_entry(0.25, 5.0, "x")[2] == pytest.approx(1.25 / models.STORM_INTERVAL)


def test_the_storm_stay_switch_reads_the_old_reading(monkeypatch):
    monkeypatch.setattr(models, "STORM_STAY", False)
    assert models.storm_stay(BOSS, 1.8, 5.0)[:2] == (1.0, 1.0)
