"""MECHB81 (a small loan of MECH-D's bosses.py Kills rows, RESEARCH74 R74-1): the King in the Mists' totems, two a summon,
standing where they spawn; Atziri's acolyte rate relabelled."""
import pytest

from builder.search import bosses


def test_the_kings_totems_two_a_summon_standing_off_the_king():
    king = bosses.PRESETS["The King in the Mists"].kills[0]
    assert (king.every, king.wave, king.share) == (25.0, 2, 0.43) and "R74-1" in king.near_how
    assert bosses.kills_per_second("The King in the Mists")[0] == pytest.approx(2 * 0.43 / 25)
    # nothing within 2 m (Combust's 1.6 m + the King's 0.4 m hit radius: 0), a quarter within 3 m, half within 5 m
    assert bosses.adds_near("The King in the Mists", 2.0)[1] == 0.0
    assert bosses.adds_near("The King in the Mists", 3.0)[1] == 0.25
    rate, share, how = bosses.adds_near("The King in the Mists", 5.5)
    assert share == 0.5 and rate == pytest.approx(0.5 * 2 * 0.43 / 25) and "R74-1" in how
    assert "Mystic Fetishes are fixed arena pillars" in king.what
    atziri = bosses.PRESETS["Atziri, the Red Queen"].kills[0]
    assert (atziri.every, atziri.wave) == (45.0, 1) and "likely HIGH" in atziri.what and atziri.near == ()
