"""MECHC87: Demon Form at the fight's start counts only the walk-in time after the non-Spell plays (a non-Spell skill
reverts the form: assumptions.DEMON_WALK_ROOM's note)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import fight_ramp
from builder.search.assumptions import demon_walk_room

SKILLS = [{"name": "Infernal Cry", "spell": False}, {"name": "Frost Wall", "spell": True},
          {"name": "Explosive Grenade", "spell": False}]


def build(*plays):
    return SimpleNamespace(gap_plays={"t": list(plays)}, gap_first=())


def test_no_non_spell_play_leaves_the_whole_gap():
    room, how = demon_walk_room(build(fight_ramp.GapPlay("zone:Frost Wall", "zone", 1.0)), SKILLS, 5.0)
    assert room == 5.0 and how == ""


def test_an_early_warcry_goes_first_and_the_form_gets_the_rest():
    room, how = demon_walk_room(build(fight_ramp.GapPlay("press:Infernal Cry", "cry", 1.2)), SKILLS, 5.0)
    assert room == pytest.approx(3.8) and "Infernal Cry" in how


def test_a_late_non_spell_fuse_leaves_only_the_time_after_it():
    fuse = fight_ramp.GapPlay("fuse:Explosive Grenade", "fuse", 0.8, after=1.5, early=False)
    plan = fight_ramp.gap_plan(build(fuse), 5.0)
    room, _ = demon_walk_room(build(fuse), SKILLS, 5.0)
    assert room == pytest.approx(min(5.0, plan.after[fuse.key])) and room < 5.0


def test_a_main_play_or_an_unknown_name_never_cuts_it():
    room, _ = demon_walk_room(build(fight_ramp.GapPlay("main:first use", "main", 1.0),
                                    fight_ramp.GapPlay("sigil:1", "sigil", 0.5)), SKILLS, 5.0)
    assert room == 5.0
