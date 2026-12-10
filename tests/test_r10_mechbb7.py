"""MECHBB7 (R10 MECH-B2 lane) pure tests."""
import pytest

from builder.search import bosses, models

SOLARIS = "Spear of Solaris"
SETS = [{"label": "Impact", "AreaOfEffectRadius": 20}, {"label": "Pulse", "AreaOfEffectRadius": 20}]
BOSS = {"_boss": bosses.DEFAULT}


# ---- AUDIT70 A67-85: a MAIN Spear of Solaris on its Pulse part (no PoB Duration) ----
def test_one_constant_for_the_beams_four_seconds():
    assert models.SOLARIS_PULSE_SECONDS == 4.0
    assert models.GLORY_INSTANCE[SOLARIS] == models.SOLARIS_PULSE_SECONDS
    assert models.LINGER_STAY_PARTS[SOLARIS][0][2] == models.SOLARIS_PULSE_SECONDS
    assert models.linger_seconds(SOLARIS, 0) == 4.0 and models.linger_seconds(SOLARIS, 6.5) == 6.5
    assert models.linger_seconds("Storm Lance", 0) == 0.0  # (its parts take PoB's Duration)


def test_main_pulse_part_takes_the_uptime_and_the_stay():
    main = models.Skill(SOLARIS, group=2)
    stats = {"Speed": 0.05, "HitTime": 0.2, "Duration": 0, **BOSS}
    mods, notes = models.lingering_main_model(main, stats, set(), SETS)
    stay = bosses.stay_share(BOSS, 2.0, 4.0)[0]
    assert stay < 1.0
    assert mods and mods[0]["value"] == pytest.approx(100 * (0.2 * stay - 1), abs=1e-3)
    assert notes[0]["value"] == "x0.200" and "no Duration" in notes[0]["basis"]
    assert notes[1]["value"] == f"x{stay:.3f}" and "the main skill" in notes[1]["label"]


def test_main_uptime_alone_without_sets_and_full_uptime_keeps_the_stay():
    main = models.Skill(SOLARIS, group=2)
    mods, _ = models.lingering_main_model(main, {"Speed": 0.05, "HitTime": 0.2, **BOSS})
    assert mods[0]["value"] == pytest.approx(100 * (0.2 - 1))
    mods, notes = models.lingering_main_model(main, {"Speed": 0.5, "HitTime": 0.2, **BOSS}, set(), SETS)
    stay = bosses.stay_share(BOSS, 2.0, 4.0)[0]
    assert mods[0]["value"] == pytest.approx(100 * (stay - 1), abs=1e-3) and len(notes) == 2


def test_impact_part_scored_by_its_uses_is_left_alone():
    main = models.Skill(SOLARIS, group=2)
    assert models.lingering_main_model(main, {"Speed": 0.05, "HitTime": 20.0, **BOSS}, set(), SETS) == ([], [])


def test_other_mains_are_unchanged():
    storm = models.Skill("Thunderstorm", group=3)
    mods, notes = models.lingering_main_model(storm, {"Speed": 0.1, "HitTime": 0.35, "Duration": 4.0, **BOSS},
                                              set(), SETS)
    assert mods[0]["value"] == pytest.approx(100 * (0.4 - 1)) and len(notes) == 1  # (placed_skills' stay, not here)
    lance = models.Skill("Storm Lance", group=3)
    assert models.lingering_main_model(lance, {"Speed": 0.1, "HitTime": 0.3, **BOSS}, set(), SETS) == ([], [])


def test_a_side_solaris_takes_the_beams_uptime_too():
    assert models.hit_timer_up(SOLARIS, 0.2, 1.0, 0, 0.05) == pytest.approx(0.2)
    assert models.hit_timer_up(SOLARIS, 0.2, 1.0, 0, 0.5) == pytest.approx(1.0)
