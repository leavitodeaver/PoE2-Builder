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
