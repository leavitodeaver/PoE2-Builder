"""MECHR1 (16 Dec 2026): 1.0 mechanics nothing read before (builder/search/mechr1.py). Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.search import mechr1
from builder.search.models import Skill

BOW_LINE = ["Bow Rain Skills fire 50% increased number of Projectiles"]


def test_bow_rain_increased_projectiles_on_a_bow_rain_main_skill():
    roa = Skill("Rain of Arrows", 1, attack=True)
    mods, notes = mechr1.bow_rain_projectiles(BOW_LINE, roa, {"Attack", "Rain", "Bow", "ProjectileNumber"})
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("ProjectileCount", "MORE", 50)]
    assert notes[0]["value"] == "x1.5"
    # two lines add (increased stats sum); reduced subtracts
    mods = mechr1.bow_rain_projectiles(BOW_LINE * 2 + ["Bow Rain Skills fire 20% reduced number of Projectiles"],
                                       roa, {"Rain", "Bow"})[0]
    assert mods[0]["value"] == pytest.approx(80)


def test_bow_rain_line_skips_other_main_skills_and_the_crossbow_line():
    # a crossbow Rain skill (no Bow type) and a bow non-Rain skill get a 0 note
    for types in ({"Rain", "CrossbowSkill"}, {"Bow", "Projectile"}):
        mods, notes = mechr1.bow_rain_projectiles(BOW_LINE, Skill("X", 1, attack=True), types)
        assert mods == [] and notes[0]["value"] == 0
    # the crossbows' "additional Projectile" line is r10_mechb3's, not this reader's
    assert mechr1.bow_rain_projectiles(["Rain Skills fire an additional Projectile"], Skill("Rain of Arrows", 1),
                                       {"Rain", "Bow"}) == ([], [])


def test_bow_rain_is_off_under_the_0_5_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mechr1.bow_rain_projectiles(BOW_LINE, Skill("Rain of Arrows", 1), {"Rain", "Bow"}) == ([], [])
