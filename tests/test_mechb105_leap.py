"""MECHB105 (TIME8's check 2, MECHB104's reading, an OVERCOUNT): a SIDE leap skill (Leap Slam, Molten Crash) takes the
distance-added attack time too (models.LEAP_SIDE, leap_side_skills), not only a main one; Devour keeps its own model."""
import pytest

from builder.search import models
from builder.search.models import Skill


def test_side_leap_skills_are_the_other_groups_leaps_once_a_name():
    main = Skill("Boneshatter", group=1)
    found = [main, Skill("Leap Slam", group=4), Skill("Leap Slam", group=7), Skill("Molten Crash", group=5),
             Skill("Devour", group=6), Skill("Molten Crash", group=8, triggered=True)]
    got = models.leap_side_skills(found, main)
    assert [(s.name, s.group) for s in got] == [("Leap Slam", 4), ("Molten Crash", 5)]


def test_a_main_leaps_own_name_is_left_to_the_main_model():
    main = Skill("Leap Slam", group=2)
    assert models.leap_side_skills([main, Skill("Leap Slam", group=4)], main) == []
    assert [s.name for s in models.leap_side_skills([Skill("Leap Slam", group=4)], None)] == ["Leap Slam"]


def test_the_switch_off_is_the_old_reading(monkeypatch):
    monkeypatch.setattr(models, "LEAP_SIDE", False)
    assert models.leap_side_skills([Skill("Leap Slam", group=4)], Skill("Boneshatter", group=1)) == []


def test_a_side_leap_beside_the_boss_takes_the_hops_time_on_its_own_name():
    side = Skill("Leap Slam", group=4)
    mods, notes = models.leap_time_model(side, 1.0, 1.5, 1.5)
    # beside the boss: the 0.5 m hop, 0.5 s x 0.5 / 3 = +0.083 s a use, tagged to Leap Slam
    assert len(mods) == 1 and mods[0]["name"] == "TotalAttackTime" and mods[0]["value"] == pytest.approx(0.5 / 6, abs=1e-3)
    assert "Leap Slam" in str(mods[0]) and notes[0]["entry"] == models.LEAP_ENTRY
