"""(MISSING10) Pure tests of builder/search/missing10.py: no real Path of Building."""

from __future__ import annotations

import math

import pytest

from builder.search import bosses, conditions, missing10

# --- U56: Encroaching Ground ---

BOSS = {"_boss": "The Arbiter of Ash"}


def group(*names, support=(), **more):
    return {"gems": [{"name": n} for n in names] + [{"name": s, "support": True} for s in support], **more}


def test_the_growth_is_the_games():
    assert missing10.ground_growth() == (10.0, 50.0, "radius")  # (27643583; 1.0.0 line 1242)


def test_only_the_supported_skills_ground_grows():
    groups = [group("Ball Lightning", support=["Encroaching Ground"]), group("Incinerate"),
              group("Storm Lance", support=["Encroaching Ground"], enabled=False)]
    assert missing10.encroached(groups) == {"Ball Lightning"}
    assert missing10.encroached([]) == missing10.encroached(None) == set()
    assert missing10.growing(BOSS, False) is BOSS


def test_no_growth_is_the_old_reading():
    for moves in ("exponential", "fixed"):
        got = missing10.grown_stay(BOSS, 2.0, 6.0, (0.0, 0.0, "radius"), moves)[0]
        assert got == pytest.approx(bosses.stay_share(BOSS, 2.0, 6.0, moves=moves)[0], rel=1e-3)


def test_a_growing_ground_holds_the_boss_longer_and_at_most_as_its_widest():
    rate, metres, _ = bosses.relocations(BOSS, "headline", gain=False)
    assert rate > 0 and metres > 0  # (else this test says nothing)
    plain = conditions.ground_stay(BOSS, 2.0, 8.0, 0.05)[0]
    grown = conditions.ground_stay(missing10.growing(BOSS, True), 2.0, 8.0, 0.05)
    assert plain < grown[0] < conditions.ground_stay(BOSS, 3.0, 8.0, 0.05)[0]
    assert "Encroaching Ground" in grown[2]


def test_it_reaches_each_ground_the_supported_skill_makes():
    on, off = {**BOSS, "_encroached": {"Ball Lightning"}}, {**BOSS, "_encroached": {"Incinerate"}}
    makers = {"Ball Lightning": (0.2, "test")}
    assert conditions.ignited_ground(makers, [], on)[0] > conditions.ignited_ground(makers, [], off)[0] > 0
    side = [(2, "Lightning Warp", 0.1, 8.0, "test")]
    on = {**BOSS, "Speed": 1.0, "_sg_side": side, "_encroached": {"Lightning Warp"}}
    assert conditions.shocked_ground(on, [])[0] > conditions.shocked_ground({**on, "_encroached": set()}, [])[0] > 0
    stats = {**BOSS, "Speed": 0.1}
    with_it = conditions.jagged_ground("Stampede", {"Slam"}, {"Stampede", "Encroaching Ground"}, stats)[0]
    assert with_it > conditions.jagged_ground("Stampede", {"Slam"}, {"Stampede"}, stats)[0] > 0
    assert math.isfinite(with_it) and with_it <= 1
