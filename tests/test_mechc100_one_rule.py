"""MECHC100 (the one-rule sweep): Sacred Unity's Soaring Ground trail is stationary ground at your feet, so the fight's
moves take you off it. Pure: no PoB."""
import math

import pytest

from builder.search import conditions

LINES = ["Central Projectile of Owl Feather-Empowered Skills leaves a trail of Soaring Ground",
         "Gain a Primal Owl Feather every 4 seconds, up to a maximum of 3"]
STATS = {"_main_types": {"Projectile", "Attack"}, "Speed": 2.0, "_main_share": 1.0}


def test_soaring_ground_counts_the_moves_off_the_trail():
    old, how = conditions.sacred_unity_onslaught(LINES, STATS)
    assert old == pytest.approx(1.0)  # a feather every 4 s x 7 s: held all fight when you never move
    assert "the fight's moves not read" in how
    up, how = conditions.sacred_unity_onslaught(LINES, {**STATS, "_fight_moves": 0.3})
    stand = (1 - math.exp(-0.3 * 6.0)) / 0.3
    assert up == pytest.approx(0.25 * (stand + 1.0)) and up < old
    assert "18.0 moves a minute" in how and "never moved off it: 100%" in how
    assert conditions.sacred_unity_onslaught(["nothing"], STATS) is None


def test_fight_moves_are_read_only_for_a_build_with_the_line(monkeypatch):
    from builder.search import assumptions
    monkeypatch.setattr(assumptions, "fight_moves", lambda build, rolling=0.0: (0.3, {}, 0.0, "moves"))
    assert conditions._fight_moves_for(object(), LINES) == pytest.approx(0.3)
    assert conditions._fight_moves_for(object(), ["nothing"]) == 0.0

    def broken(build, rolling=0.0):
        raise RuntimeError("no engine")
    monkeypatch.setattr(assumptions, "fight_moves", broken)
    assert conditions._fight_moves_for(object(), LINES) == 0.0
