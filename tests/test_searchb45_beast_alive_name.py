"""SEARCHB45, an OVERCOUNT: a tamed beast the tool picked read alive all fight. PoB names a Companion skill after the monster it
holds; the choice keeps the name from before its monster was set, and Build.minion_alive is keyed by the name after it.
POE2T35595 (Crushing Earth): 41,609 DPS delivered for 34,505 with the beast alive 13% of the fight."""
from __future__ import annotations

import pytest

from builder.search import models

ALIVE = {("Companion: Fungal Artillery", 7): 0.13, ("Skeletal Sniper", 7): 0.9, ("Companion: Quadrilla", 3): 0.6,
         "Skeletal Arsonist": 0.5}


@pytest.mark.parametrize("name", ["Companion: Fungal Artillery", "Companion: Starlit Harvester", "Companion: {0}"])
def test_the_beasts_own_group_gives_its_share_whatever_monster_its_name_holds(name):
    assert models.beast_alive(ALIVE, name, 7)[0] == 0.13
    assert models.beast_alive(ALIVE, name, 3)[0] == 0.6


def test_another_groups_companion_or_another_minion_is_never_read():
    assert models.beast_alive({("Skeletal Sniper", 7): 0.9}, "Companion: Quadrilla", 7)[0] == 1.0
    assert models.beast_alive({("Companion: Crag Leaper", 2): 0.4}, "Companion: Quadrilla", 7)[0] == 1.0
    assert models.beast_alive({("Companion: Quadrilla", 2): 0.4, ("Companion: Crag Leaper", 7): 0.2}, "Companion: Quadrilla", 7)[0] == 0.2
    assert models.beast_alive({}, "Companion: Quadrilla", 7)[0] == models.beast_alive(None, None, None)[0] == 1.0


def test_the_name_alone_still_reads_as_before():
    """TRAIN 166's reading: with no group the plain name, else its first copy; a group's own copy first."""
    assert models.beast_alive(ALIVE, "Skeletal Arsonist", 5)[0] == 0.5
    assert models.beast_alive(ALIVE, "Companion: Quadrilla")[0] == 0.6
