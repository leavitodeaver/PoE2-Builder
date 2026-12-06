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


def test_enraged_reaver_dies_on_its_own_life_loss():
    # 1% a second, 20% more each second (compounding): ln(1 + 0.2 / ... ) -> ~16.2 s; linear ~27.0 s
    assert models.reaver_enrage_seconds(0.0) == pytest.approx(math.log(1 + math.log(1.2) / 0.01) / math.log(1.2), rel=1e-6)
    assert models.reaver_enrage_seconds(0.0, "linear") == pytest.approx((-10 + math.sqrt(100 + 4000)) / 2, rel=1e-6)
    # regeneration delays it (its Life can't rise above full first); a press restarting the ramp: much later or never
    assert models.reaver_enrage_seconds(0.02) > models.reaver_enrage_seconds(0.0)
    assert models.reaver_enrage_seconds(0.02, reset=4.0) == math.inf
    assert models.reaver_enrage_seconds(0.0, reset=4.0) > 60
    # the boss's kills and the Life loss together: more deaths than either alone
    both = models.reaver_enrage_rate(0.01, 16.2, 2.0)
    assert both > 0.01 and both > 1 / (16.2 + 2.0)
    assert models.reaver_enrage_rate(0.0, 16.2, 2.0) == pytest.approx(1 / 18.2)
    assert models.reaver_enrage_rate(0.01, math.inf, 2.0) == 0.01


def test_reaver_enraged_reads_the_press_rate():
    from builder.search import assumptions
    from builder.search.models import Skill

    reaver = Skill("Skeletal Reaver Minion", group=2, summon={"limit": 3, "duration": 0, "persistent": True})
    got = assumptions.reaver_enraged([reaver], ("Skeletal Reaver Minion", 2), 0.0)
    assert got[2] == pytest.approx(4.0) and got[1] == pytest.approx(2.0)
    assert got[0] == pytest.approx(models.reaver_enrage_seconds(0.0, reset=4.0))  # (R95-17: a press restarts it)
    assert got[4] == pytest.approx(models.reaver_enrage_seconds(0.0))
    unpressed = Skill("Skeletal Reaver Minion", group=2, summon={"limit": 3, "duration": 0, "persistent": True,
                                                                 "pressRate": 0})
    assert assumptions.reaver_enraged([unpressed], ("Skeletal Reaver Minion", 2), 0.0) is None
    other = Skill("Skeletal Warrior Minion", group=1, summon={"limit": 3, "duration": 0, "persistent": True})
    assert assumptions.reaver_enraged([other], ("Skeletal Warrior Minion", 1), 0.0) is None


def test_mad_flight_takes_the_boss_stay_share():
    hit = {"AverageDamage": 1000.0, "Cooldown": 10.0, "Duration": 5.0}
    full = models.mad_flight_model(hit, 0.0, 1000 / 1050, 60.0, "60 s")[0]
    dps, _, notes, _ = models.mad_flight_model(hit, 0.0, 1000 / 1050, 60.0, "60 s", stay=(0.75, "moves"))
    assert dps == pytest.approx(0.75 * full) and "A61-8" in notes[0]["basis"]
