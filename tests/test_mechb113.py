"""MECHB113: Command: Mad Flight's Hits (models.mad_flight_model, mad_flight_presses; raven_flock_model's flight).
Pure: no PoB engine."""
import math

import pytest

from builder.search import models


def test_presses_wait_for_ravens_and_cooldown():
    # ravens join ~0.952 / s (level 20: 1050 ms): 10 ravens take 10.5 s, longer than the 10 s cooldown
    times, mean = models.mad_flight_presses(1000 / 1050, 10.0, 60.0)
    assert math.isclose(times[0], 10.5, rel_tol=1e-6)
    assert all(b - a >= 10.5 - 1e-6 for a, b in zip(times, times[1:]))
    assert len(times) == 5  # 10.5, 21, 31.5, 42, 52.5
    assert 0 < mean < models.RAVEN_COMMAND_COST  # (a sawtooth 0..10)
    # no joins, nothing carried in: never pressed
    assert models.mad_flight_presses(0.0, 10.0, 60.0) == ([], 0.0)
    # a full flock carried in, no joins: three presses at the cooldown
    assert models.mad_flight_presses(0.0, 10.0, 60.0, start=30.0)[0] == [0.0, 10.0, 20.0]
    # fast joins: the cooldown limits
    assert len(models.mad_flight_presses(5.0, 10.0, 60.0)[0]) == 6  # 2, 12, ..., 52


def test_saving_to_a_full_flock_keeps_more_ravens():
    joins = 1000 / 1050
    _, plain = models.mad_flight_presses(joins, 10.0, 300.0)
    times, saved = models.mad_flight_presses(joins, 10.0, 300.0, keep=20.0)
    assert saved > plain + 10
    assert math.isclose(times[0], 31.5, rel_tol=1e-6)


def test_mad_flight_hits_added():
    hit = {"AverageDamage": 1000.0, "Cooldown": 10.0, "Duration": 5.0}
    dps, mods, notes, flock = models.mad_flight_model(hit, 0.0, 1000 / 1050, 60.0, "60 s")
    # 5 presses x 41 hits x 1000 / 60 s (the last at 52.5 s: all 41 inside)
    assert math.isclose(dps, 5 * 41 * 1000 / 60, rel_tol=1e-6)
    assert any(m.get("fn") in models.ADDED_FNS for m in mods)
    assert notes[0]["entry"] == models.MAD_FLIGHT_ENTRY and "42 Hits" in notes[0]["basis"]
    assert math.isclose(flock["rate"], 5 / 60)
    # the Command's 1 s cast costs the main skill's DPS
    paid = models.mad_flight_model(hit, 600.0, 1000 / 1050, 60.0, "60 s")[0]
    assert math.isclose(paid, dps - 600.0 * 5 / 60, rel_tol=1e-6)
    # hits past the fight's end are dropped
    short = models.mad_flight_model(hit, 0.0, 1000 / 1050, 12.0, "12 s")[0]
    assert math.isclose(short, int(1.5 / 0.12) * 1000 / 12.0, rel_tol=1e-6)


def test_no_hit_or_no_ravens_scores_zero():
    assert models.mad_flight_model({}, 0.0, 1.0, 60.0, "60 s")[0] == 0.0
    dps, mods, notes, flock = models.mad_flight_model({"AverageDamage": 1000.0}, 0.0, 0.0, 60.0, "60 s")
    assert dps == 0.0 and mods == [] and flock == {}


def test_flock_mean_reads_the_presses():
    hit = {"AverageDamage": 1000.0}
    flock = models.mad_flight_model(hit, 0.0, 1000 / 1050, 120.0, "120 s")[3]
    mods, notes = models.raven_flock_model(1050, True, "in", 120.0, "120 s", flight=flock)
    plain = models.raven_flock_model(1050, True, "in", 120.0, "120 s")[0]
    assert mods[0]["value"] == round(flock["mean"], 3) < plain[0]["value"]
    assert "Mad Flight press" in notes[0]["basis"]


def _fsets(**dps):
    return [{"label": k.replace("_", " "), "DPS": v, "TotalDPS": v, "AverageDamage": v} for k, v in dps.items()]


def test_volcanic_fissure_branches_hit_a_melee_boss():
    from builder.search.models import Skill

    vf = Skill("Volcanic Fissure", 1, attack=True, melee=True)
    level = {models.FISSURE_BASE_STAT: 1, "number_of_branching_fissures": 2}
    mods, notes = models.fissure_count_model(vf, "Volcanic Fissure", _fsets(Volcanic_Fissure=100.0), level, {}, [], 1.0)
    assert mods[0]["value"] == pytest.approx(200.0, abs=0.01)  # 1 Fissure + 2 branches: x3
    assert "R93-8" in notes[0]["basis"] and "no branch at the boss" in notes[0]["basis"]
    # Branching Fissures I: +2 branches at 40% less damage
    mods, _ = models.fissure_count_model(vf, "Volcanic Fissure", _fsets(Volcanic_Fissure=100.0), level,
                                         {"number_of_branching_fissures": 2, "branching_fissure_damage_+%_final": -40},
                                         [], 1.0)
    assert mods[0]["value"] == pytest.approx(100 * (1 + 4 * 0.6 - 1), abs=0.01)
    # no branch stat: unchanged (one Fissure: no model)
    assert models.fissure_count_model(vf, "Volcanic Fissure", _fsets(Volcanic_Fissure=100.0),
                                      {models.FISSURE_BASE_STAT: 1}, {}, [], 1.0) == ([], [])
    # the arc / spiral layouts have no branches
    assert models.fissure_branches("arc", {"number_of_branching_fissures": 2}, {}) == (0.0, 1.0)
