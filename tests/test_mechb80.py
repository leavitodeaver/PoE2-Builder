"""MECHB80: Stampede's three stat sets in one use (models.stampede_counts / stampede_model via multi_set_model)."""
import pytest

from builder.search import models

SETS = [{"label": "Footsteps", "TotalDPS": 60000.0, "AreaOfEffectRadius": 13, "AreaOfEffectRadiusSecondary": 36},
        {"label": "Slam", "TotalDPS": 180000.0, "AreaOfEffectRadius": 36, "AreaOfEffectRadiusSecondary": 36},
        {"label": "Explosion", "TotalDPS": 16000.0, "AreaOfEffectRadius": 13, "AreaOfEffectRadiusSecondary": 36}]


def test_footsteps_within_reach_of_the_boss():
    assert models.stampede_hits(1.3) == 1  # (the last footstep 1 m off the edge, the next 2 m: out of a 1.3 m impact)
    assert models.stampede_hits(3.6) == 3  # (1, 2, 3 m)
    assert models.stampede_hits(0.9) == 0  # (no footstep within reach)
    assert models.stampede_hits(3.6, step=0.7) == 4 and models.stampede_hits(3.6, gap=0.5) == 4
    counts, how = models.stampede_counts(SETS)
    assert counts == {"Slam": 1.0, "Footsteps": 1.0, "Explosion": 3.0} and "3.60 m" in how


def test_one_use_is_the_slam_plus_what_reaches_the_boss():
    mods, notes = models.multi_set_model("Stampede", "Slam", SETS)
    more = (180000 + 60000 + 3 * 16000) / 180000
    assert mods[0]["name"] == "DPS" and mods[0]["skill"] == "Stampede"
    assert mods[0]["value"] == pytest.approx(100 * (more - 1), abs=1e-3)
    assert notes[0]["value"] == f"x{more:.3f}" and notes[0]["confidence"].startswith("LOW")
    assert "no run-up" in notes[0]["basis"] and notes[0]["play"]
    # PoB scoring another set: the same use over that set
    mods, _ = models.multi_set_model("Stampede", "Footsteps", SETS)
    assert mods[0]["value"] == pytest.approx(100 * ((180000 + 60000 + 48000) / 60000 - 1), abs=1e-3)
    # no radius from PoB: the game's base radii (1.2 / 3.2 m) -> 1 footstep, 3 explosions
    bare = [{k: v for k, v in s.items() if "Radius" not in k} for s in SETS]
    assert models.stampede_counts(bare)[0] == {"Slam": 1.0, "Footsteps": 1.0, "Explosion": 3.0}
    # the scored set dealing nothing: no change
    assert models.multi_set_model("Stampede", "Slam", [dict(SETS[1], TotalDPS=0)]) == ([], [])
    # Rolling Slam unchanged
    pair = [{"label": "First Slam", "TotalDPS": 1.0}, {"label": "Second Slam", "TotalDPS": 2.0}]
    assert models.multi_set_model("Rolling Slam", "Second Slam", pair)[1][0]["value"] == "x1.500"
