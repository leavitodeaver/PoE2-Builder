"""R10 GEM11 (16 Dec 2026; AUDIT94 A67-305): renames that changed what the gem does are flagged behaviour: changed, and
Sin's Lament (0.5's Freezefork) gets its 1.0 note (0 on a lone boss, the forking hit's reading as a row). Pure."""
from __future__ import annotations

from builder import renames10, rules10
from builder.search import models, r10_gem11
from builder.search.conditions import MARK_BREAK_TAKEN_10

CHANGED = {"Freezefork": "Sin's Lament", "Flamepierce": "Innocence's Ambition", "Mark for Death": "Mark for Death I",
           "Practical Magic I": "Practical Magic", "Projectile Acceleration I": "Projectile Acceleration",
           "Projectile Acceleration III": "Ballistics", "Fresh Clip I": "Fresh Clip", "Fresh Clip II": "Rapid Clip"}


def test_the_a67_305_renames_are_flagged_and_still_renames():
    for old, new in CHANGED.items():
        assert renames10.new_name(old) == new and renames10.behaviour_changed(new)
        assert not renames10.same(old, new) and renames10.same(old, new, behaviour=False)


def test_their_behaviour_tables_hold_both_names_themselves():
    # (the flag stops the merge: each model that keys on the name lists the 1.0 name itself)
    assert {"Spiraling Conspiracy", "Spiralling Conspiracy"} <= set(models.RAVEN_SKILLS)
    assert {"Mark for Death", "Mark for Death I"} <= set(MARK_BREAK_TAKEN_10)


class _Build:
    def __init__(self, rows):
        self.rows = rows

    def call(self, what, **_):
        assert what == "activeSkills"
        return {"skills": self.rows}


def test_sins_lament_is_zero_on_a_lone_boss_with_a_row(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    stat = "freezefork_minimum_added_cold_damage_if_forked_from_frozen_enemy"
    mods, notes = r10_gem11.sins_lament_10(_Build([{"name": "Lightning Arrow", "supportStats": {stat: 40}},
                                                   {"name": "Ice Shot", "supportStats": {}}]))
    assert mods == [] and len(notes) == 1
    assert notes[0]["value"].startswith("Lightning Arrow: 0 against a lone boss")
    assert "+40 to 60 added Cold" in notes[0]["basis"] and "UNVERIFIED" in notes[0]["basis"]
    assert r10_gem11.sins_lament_10(_Build([{"name": "Ice Shot", "supportStats": {}}])) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert r10_gem11.sins_lament_10(_Build([{"name": "Lightning Arrow", "supportStats": {stat: 40}}])) == ([], [])


class _GroupsBuild:
    def __init__(self, rows, main=1):
        self.rows, self.main = rows, main

    def call(self, what, **_):
        return {"mainSocketGroup": self.main} if what == "groups" else {"skills": self.rows}


def test_sitting_duck_is_an_enemy_mod_while_pinned_on_the_main_skill_only():
    stat = r10_gem11.SITTING_DUCK_STAT
    rows = [{"name": "Rapid Shot", "group": 1, "supportStats": {stat: 20}},
            {"name": "Spark", "group": 2, "supportStats": {stat: 20}}]
    mods, notes = r10_gem11.sitting_duck_10(_GroupsBuild(rows))
    assert len(mods) == 1 and mods[0]["name"] == "PhysicalDamageTaken" and mods[0]["type"] == "INC"
    assert mods[0]["value"] == 20 and mods[0]["enemy"] and mods[0]["enemyCondition"] == "Pinned"
    assert "Spark (not the main skill): 0" in notes[0]["basis"]
    mods, notes = r10_gem11.sitting_duck_10(_GroupsBuild([{"name": "Spark", "group": 2, "supportStats": {stat: 20}}]))
    assert mods == [] and notes[0]["value"] == "+0"
    assert r10_gem11.sitting_duck_10(_GroupsBuild([{"name": "Spark", "group": 1, "supportStats": {}}])) == ([], [])
