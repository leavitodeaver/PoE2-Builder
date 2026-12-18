"""MECHR38 (MECHR37's named UNDER): the unique Rending Dash's "Recovers a Cooldown Use after causing a total of 50 Wind
Blades to activate" (UniqueRendingDashPlayer, gain_cooldown_charge_after_activating_x_wind_blades 50)."""
from __future__ import annotations

import pytest

from builder.search import mechr1

ROW = {"TotalDPS": 4000.0, "AverageHit": 1000.0, "CritChance": 0.0, "PhysicalHitAverage": 1000.0,
       "PhysicalCritAverage": 2000.0}


def test_refilled_uses_is_the_fixed_point_of_the_popped_blades():
    # 4 blades/s, a dash every 4 s pops 10: U = 0.25 + 10 U / 50 -> U = 0.3125
    assert mechr1.refilled_uses(4.0, 1, 0.25, 50, 1.0) == pytest.approx(0.3125, abs=1e-9)
    # the blades inflicted bind: 1 blade/s can't refill past 0.25 + 1/50
    assert mechr1.refilled_uses(1.0, 1, 0.25, 50, 1.0) == pytest.approx(0.25 + 1 / 50, abs=1e-9)
    # capped by the dash's own use rate; no refill: unchanged
    assert mechr1.refilled_uses(4.0, 1, 0.25, 50, 0.3) == pytest.approx(0.3)
    assert mechr1.refilled_uses(4.0, 1, 0.25, 0, 1.0) == 0.25


def test_slow_hits_pop_at_most_one_hits_blades_a_dash():
    # a hit every 2.5 s, 3 blades a hit: a dash right after a hit pops 3, at most one hit a dash
    assert mechr1.dash_popped(0.4, 3, 0.2) == pytest.approx(0.6)
    assert mechr1.dash_popped(0.4, 3, 1.0) == pytest.approx(1.2)


def test_the_unique_dash_sets_off_more_blades_and_says_so(monkeypatch):
    from builder import rules10
    monkeypatch.setattr(rules10, "on", lambda: True)
    gem = mechr1.wind_blade_model("Ice Strike", True, 1, [], ROW, [("Rending Dash", 0.25, 375.0, 0.0, 1.0)])
    unique = mechr1.wind_blade_model("Ice Strike", True, 1, [], ROW, [("Rending Dash", 0.25, 400.0, 50.0, 1.0)])
    plain400 = mechr1.wind_blade_model("Ice Strike", True, 1, [], ROW, [("Rending Dash", 0.25, 400.0)])
    want = mechr1.wind_blade_dash_dps(4.0, 1, 1000, 0.3125, 400.0)[0]
    assert unique[0][0]["value"] == pytest.approx(100 * want / 4000, abs=1e-6)
    assert unique[0][0]["value"] > plain400[0][0]["value"] > gem[0][0]["value"]
    basis = unique[1][0]["basis"]
    assert "Recovers a Cooldown Use" in basis and "0.250 -> 0.312" in basis
    assert "Recovers a Cooldown Use" not in gem[1][0]["basis"]


def test_the_refill_stat_sits_on_the_unique_skill_alone_in_the_overlay():
    from builder.pob import data10
    folder = data10.overlay_dir()
    if folder is None:
        pytest.skip("no 1.0 overlay")
    hits = []
    for path in (folder / "Data" / "Skills").glob("*.lua"):
        text = path.read_text(encoding="utf-8")
        for block in text.split('\nskills["')[1:]:
            if mechr1.WIND_BLADE_REFILL_STAT in block:
                hits.append(block.split('"', 1)[0])
    assert hits == ["UniqueRendingDashPlayer"]
