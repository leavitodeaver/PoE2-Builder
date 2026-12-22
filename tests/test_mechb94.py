"""MECHB94: skills PoB scores on their own hit timer (one storm on the boss all fight) are up min(1, uses x Duration) of
the fight (AUDIT53 A53-4: a side Icestorm under Hourglass, 6.006 s storms on a 10.032 s cooldown, counted always up).
Pure."""
import pytest

from builder.search import models


def _icestorm(**more):
    # (POE2T5270's numbers: Hourglass' cooldown 10.032 s, Duration 6.006 s, HitTime 0.15 s)
    return {"index": 6, "name": "Icestorm", "speed": 1 / 10.032, "cooldown": 10.032, "castTime": 0.8, "time": 0.15,
            "duration": 6.006, "repeats": 1, **more}


def test_a_pressed_side_storm_under_a_cooldown_is_up_its_duration_over_its_cooldown():
    scales, notes = models.press_model([{"index": 1, "name": "Ice Nova", "speed": 1.2}, _icestorm()], 1, {6})
    assert scales["Icestorm"] == pytest.approx(6.006 / 10.032, rel=1e-3)
    assert "hit timer" in next(n for n in notes if n["label"].startswith("Icestorm"))["basis"]
    # pressed often enough to keep one up: x1 (overlap shares the per-target limit)
    fast = _icestorm(speed=0.5, cooldown=None, time=0.15)
    assert models.press_model([{"index": 1, "name": "Ice Nova", "speed": 1.2}, fast], 1, {6})[0]["Icestorm"] == \
        pytest.approx(1.0)


def test_a_row_pob_scored_by_its_casts_and_the_own_model_skills_are_left_alone():
    assert models.hit_timer_up("Icestorm", 10.032, 1 / 10.032, 6.006, 0.0997) is None  # (time x speed = 1)
    assert models.hit_timer_up("Frost Bomb", 0.15, 0.1, 6.0, 0.1) is None  # (not a hit-timer skill)
    assert models.hit_timer_up("Ball Lightning", 0.2, 1.0, 2.0, 0.1) is None  # (its own models)
    assert models.hit_timer_up("Volcano", 0.5, 0.1, 8.0, 0.1, main=True) is None  # (its main model)
    assert models.hit_timer_up("Volcano", 0.5, 0.1, 8.0, 0.1) == pytest.approx(0.8)  # (a side Volcano)


def test_a_main_storm_under_a_cooldown_takes_a_more_line_in_its_own_group():
    main = models.Skill("Thunderstorm", group=3)
    mods, notes = models.lingering_main_model(main, {"Speed": 0.1, "HitTime": 0.5, "Duration": 4.0}, {"Thunderstorm"})
    tick = 0.5 / 0.7  # (MECHR65: a bolt each 0.35 s, the boss hit once each 0.5 s: every second bolt, one hit each 0.7 s)
    assert mods and mods[0]["value"] == pytest.approx(100 * (0.4 * tick - 1), abs=1e-3) and mods[0].get("group") == 3
    assert notes[0]["value"] == "x0.400" and notes[1]["value"] == "x0.714"
    full, notes = models.lingering_main_model(main, {"Speed": 1.0, "HitTime": 0.5, "Duration": 4.0})
    assert full[0]["value"] == pytest.approx(100 * (tick - 1), abs=1e-3) and len(notes) == 1  # (up all fight: the bolts alone)
