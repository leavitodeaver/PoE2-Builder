"""GEMR17 (the manager 16 Dec 21:58): the three undercounts of the multi-part screen."""
import pytest

from builder.search import models
from builder.search.models import Skill


def _fsets(**dps):
    return [{"label": k.replace("_", " "), "DPS": v, "TotalDPS": v, "AverageDamage": v} for k, v in dps.items()]


def _gc(wave, burst):
    gc = Skill("Glacial Cascade", 1, attack=True, melee=True)
    level = {models.FISSURE_BASE_STAT: 1}
    return models.fissure_count_model(gc, "Wave", _fsets(Wave=wave, Final_Burst=burst), level, {}, [], 0.5)


def test_glacial_cascade_takes_the_better_of_its_two_plays():
    # a spike 3x a burst (the base multipliers 3.74 / 1.25): the boss beside you, 6 bursts, beats spike + 1 burst (4)
    mods, notes = _gc(100.0, 300.0)
    assert mods[0]["value"] == pytest.approx(500.0, abs=0.01)  # x6
    assert "the cascade's end on the boss, its Final Burst (300.0 DPS) + 1 burst: x4.000" in notes[0]["basis"]
    assert "with 3 bursts there (UNVERIFIED): x6.000" in notes[0]["basis"]
    # a Frozen boss: the spike's bonus (here 6x a burst) makes the spike play the better one: spike + 1 = x7
    mods, notes = _gc(100.0, 600.0)
    assert mods[0]["value"] == pytest.approx(600.0, abs=0.01)
    assert "the boss beside you, 6 of its 8 bursts: x6.000" in notes[0]["basis"]
    assert models.HIT_CUT_PER_USE not in mods[0] or mods[0][models.HIT_CUT_PER_USE] == pytest.approx(2.0)


def test_other_fissure_skills_unchanged():
    vf = Skill("Volcanic Fissure", 1, attack=True, melee=True)
    level = {models.FISSURE_BASE_STAT: 1, "number_of_branching_fissures": 2}
    mods, _ = models.fissure_count_model(vf, "Volcanic Fissure", _fsets(Volcanic_Fissure=100.0), level, {}, [], 1.0)
    assert mods[0]["value"] == pytest.approx(200.0, abs=0.01)


def _parts(**dps):
    return [{"label": k, "DPS": v, "TotalDPS": v, "AverageDamage": v} for k, v in dps.items()]


def test_liberators_chariot_main_counts_one_charge_hit_and_the_explosion():
    # the screen POE2T31318's Explosion 478.9 scored alone; a Charge hit of 200 on top: the cautious one hit a use
    lc = Skill("Liberator's Chariot", 1, attack=True, melee=True)
    sets = _parts(Charge=200.0, Explosion=478.9, Banners=0.0)
    mods, notes = models.both_parts_model(lc, "Explosion", sets)
    assert mods[0]["value"] == pytest.approx(100 * 200.0 / 478.9, abs=0.01)
    assert mods[0][models.HIT_CUT_PER_USE] == 2
    assert notes[0]["confidence"] == "MEDIUM-LOW"
    assert "ONE Charge hit a use" in notes[0]["basis"] and "the Explosion only (PoB's score) x1.000" in notes[0]["basis"]
    # the Charge set scored (the weaker part): the total x PART_STEER, so the search keeps the Explosion's set
    mods, notes = models.both_parts_model(lc, "Charge", sets)
    assert mods[0]["value"] == pytest.approx(100 * (678.9 / 200.0 * models.PART_STEER - 1), abs=0.01)
    assert "x2.39" in notes[0]["basis"]
    # Banners scored, or the Explosion read 0: nothing
    assert models.both_parts_model(lc, "Banners", sets) == ([], [])
    assert models.both_parts_model(lc, "Explosion", _parts(Charge=200.0, Explosion=0.0)) == ([], [])
    # forbidden
    assert models.both_parts_model(lc, "Explosion", sets, {"model-gemr17-liberators-chariot-charge"}) == ([], [])


def test_shield_charge_text_unchanged():
    sc = Skill("Shield Charge", 1, attack=True, melee=True)
    mods, notes = models.both_parts_model(sc, "Collision", _parts(**{"Area of Effect": 20.0, "Collision": 100.0}))
    assert notes[0]["confidence"] == "MEDIUM-HIGH" and "RESEARCH44 R44-10" in notes[0]["basis"]
    assert mods[0]["value"] == pytest.approx(20.0, abs=0.01)


def test_perfect_squall_small_squalls_are_rows_not_the_headline():
    ps = Skill("Perfect Squall", 1, attack=True)
    sets = _parts(Arrow=73.9, **{"Large Squall": 172.8, "Small Squall": 67.6})
    notes = models.squall_burst_note(ps, "Large Squall", sets)
    assert notes[0]["value"] == "x1.000 (not counted)" and notes[0]["confidence"] == "LOW"
    assert "one hit a release, x1.391" in notes[0]["basis"]  # 1 + 67.6 / 172.8
    assert "5 hits, x2.956" in notes[0]["basis"]  # 1 + 5 x 67.6 / 172.8 (int(3 / 0.66) + 1)
    assert "UNVERIFIED (RESEARCH)" in notes[0]["basis"]
    # no row unless the Large Squall is scored
    assert models.squall_burst_note(ps, "Arrow", sets) == []
    # the perfect-timing play note names the plain Arrow as the "without it" row
    pt = models.perfect_timing_note(ps, "Large Squall", sets)
    assert "every release imperfect (Arrow): 73.9 DPS, x0.428" in pt[0]["basis"]
