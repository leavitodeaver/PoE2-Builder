"""MECHB80 / MECHB81: Stampede's three stat sets in one use (models.stampede_counts / stampede_model via multi_set_model)."""
import pytest

from builder.search import models

SETS = [{"label": "Footsteps", "TotalDPS": 60000.0, "AreaOfEffectRadius": 13, "AreaOfEffectRadiusSecondary": 36},
        {"label": "Slam", "TotalDPS": 180000.0, "AreaOfEffectRadius": 36, "AreaOfEffectRadiusSecondary": 36},
        {"label": "Explosion", "TotalDPS": 16000.0, "AreaOfEffectRadius": 13, "AreaOfEffectRadiusSecondary": 36}]


def test_footsteps_within_reach_of_the_boss():
    # (MECHB81, R73-1: footsteps 2.33 m apart, the last one's gap uniform over a step: r / s expected within r)
    assert models.stampede_hits(1.3) == pytest.approx(1.3 / 2.33)
    assert models.stampede_hits(3.6) == pytest.approx(3.6 / 2.33)
    assert models.stampede_hits(3.6, step=3.0) == pytest.approx(1.2)
    assert models.stampede_hits(3.6, short=2.5) == pytest.approx(1.1 / 2.33) and models.stampede_hits(1.3, short=2.5) == 0
    counts, how = models.stampede_counts(SETS)  # the explosion's damage on the patch (1.3 m), the 3.6 m its chain reach
    assert counts == {"Slam": 1.0, "Footsteps": pytest.approx(1.3 / 2.33), "Explosion": pytest.approx(1.3 / 2.33)}
    assert "1.30 m" in how and "3.60 m chain reach" in how
    assert models.stampede_counts(SETS, wide=True)[0]["Explosion"] == pytest.approx(3.6 / 2.33)


def test_one_use_is_the_slam_plus_what_reaches_the_boss():
    mods, notes = models.multi_set_model("Stampede", "Slam", SETS)
    f = 1.3 / 2.33
    more = (180000 + f * 60000 + f * 16000) / 180000
    assert mods[0]["name"] == "DPS" and mods[0]["skill"] == "Stampede"
    assert mods[0]["value"] == pytest.approx(100 * (more - 1), abs=1e-3)
    assert notes[0]["value"] == f"x{more:.3f}" and notes[0]["confidence"].startswith("MEDIUM-LOW")
    basis = notes[0]["basis"]
    assert "no run-up" in basis and "x1.000" in basis and notes[0]["play"]
    assert f"x{(180000 + f * 60000 + 3.6 / 2.33 * 16000) / 180000:.3f}" in basis  # (the chain-reach row)
    assert f"x{(180000 + 60000 * 1.3 / 2.0 + 16000 * 1.3 / 2.0) / 180000:.3f}" in basis  # (the 2.0 m row)
    assert "2.5 m short of the boss (LOW) x1.000" in basis  # (1.3 m areas: nothing beyond the leap)
    # PoB scoring another set: the same use over that set
    mods, _ = models.multi_set_model("Stampede", "Footsteps", SETS)
    assert mods[0]["value"] == pytest.approx(100 * ((180000 + f * 76000) / 60000 - 1), abs=0.01)
    # no radius from PoB: the game's base radii (1.2 m patch) -> 1.2 / 2.33 each
    bare = [{k: v for k, v in s.items() if "Radius" not in k} for s in SETS]
    assert models.stampede_counts(bare)[0] == {"Slam": 1.0, "Footsteps": pytest.approx(1.2 / 2.33),
                                               "Explosion": pytest.approx(1.2 / 2.33)}
    # the scored set dealing nothing: no change
    assert models.multi_set_model("Stampede", "Slam", [dict(SETS[1], TotalDPS=0)]) == ([], [])
    # Rolling Slam unchanged
    pair = [{"label": "First Slam", "TotalDPS": 1.0}, {"label": "Second Slam", "TotalDPS": 2.0}]
    assert models.multi_set_model("Rolling Slam", "Second Slam", pair)[1][0]["value"] == "x1.500"


def test_falling_blades_at_the_buffs_uptime_and_the_projectile_hits():
    mods, notes = models.falling_blade_model([
        (4, 0.5, "its 5 s buff every 10 s Cooldown", 2.0, "Spear Throw 2.00/s", 0.3),   # hits under the cap
        (6, 0.5, "its 5 s buff every 10 s Cooldown", 9.0, "Barrage 9.00/s", 0.3),      # the 0.3 s Cooldown caps it
        (7, 0.5, "its 5 s buff every 10 s Cooldown", 0.0, "no Projectile Attack of the build hits the boss", 0.3),
        (8, 0.0, "Rain of Blades isn't used", 3.0, "Spear Throw 3.00/s", 0.0),
    ])
    rates = {m["group"]: m["value"] for m in mods if m.get("key") == "triggerRate"}
    assert rates[4] == pytest.approx(1.0)
    assert rates[6] == pytest.approx(0.5 / 0.3, rel=1e-3)
    assert rates[7] == 0 and rates[8] == 0  # (a rate on every group: PoB's own attack-rate count never stays)
    assert all(m["skill"] == models.FALLING_BLADE for m in mods)
    assert sum(1 for m in mods if m.get("key") == "triggered") == 4
    assert notes[0]["value"] == pytest.approx(1.0) and "Spear Throw" in notes[0]["basis"]
    assert notes[2]["value"] == 0 and "no Projectile Attack" in notes[2]["basis"]
    assert notes[3]["value"] == 0 and "isn't used" in notes[3]["basis"]
