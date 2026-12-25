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


# --- U59: Volatile Sparks' and Volatile Ice's buildup ---


def test_the_hidden_hits_fill_the_bar_at_two_a_second():
    row = {"ElectrocuteBuildupAvg": 5.0, "FreezeBuildupAvg": 0.0}
    got = missing10.latch_fill("Chargedflame", row, 1.0, [(0.5, 2000.0)], 100000.0)
    assert got["Electrocute"] == pytest.approx(0.05 * (1 + 0.05 * 2))  # (2% of the threshold a second: 10% more)
    assert "Freeze" not in got and "2.00%" in got["how"]
    ice = missing10.latch_fill("Frostflame", {"FreezeBuildupAvg": 5.0}, 1.0, [(0.5, 0.0)], 100000.0)
    assert ice["Freeze"] == pytest.approx(0.05)


def test_no_ignite_no_hit_or_no_buildup_fills_nothing():
    row = {"ElectrocuteBuildupAvg": 5.0}
    assert missing10.latch_fill("Chargedflame", row, 1.0, [], 1000.0) == {}
    assert missing10.latch_fill("Chargedflame", row, 0.0, [(1.0, 10.0)], 1000.0) == {}
    assert missing10.latch_fill("Chargedflame", {}, 1.0, [(1.0, 10.0)], 1000.0) == {}
    assert missing10.latch_fill("Fireball", row, 1.0, [(1.0, 10.0)], 1000.0) == {}


def test_each_ignite_counts_by_how_often_it_lands():
    row = {"ElectrocuteBuildupAvg": 10.0}
    got = missing10.latch_fill("Chargedflame", row, 1.0, [(3.0, 1000.0), (1.0, 5000.0)], 100000.0)
    assert got["Electrocute"] == pytest.approx(0.1 * (1 + 0.05 * 2))  # ((3 x 1000 + 5000) / 4 = 2000 a second: 2%)


def test_the_latch_model_hands_the_fill_on():
    from types import SimpleNamespace

    from builder.search import r10_gemr1

    groups = [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": "Fireball"}]},
              {"index": 4, "enabled": True, "fullDPS": True, "skills": [{"name": "Chargedflame"}, {"name": "Volatile Sparks"}]}]

    def call(what, indices=(), actives=None, **kw):
        if what == "stats":
            return {"EnemyAilmentThreshold": 100000.0}
        if actives:
            return {"rates": [{"MainHand.AverageHit": 50.0, "HitChance": 100, "ElectrocuteBuildupAvg": 5.0}]}
        return {"rates": [{"index": 1, "name": "Fireball", "stackPotential": {"Ignite": 1.0}, "IgniteDPS": 2000.0}]}
    build = SimpleNamespace(call=call, groups=lambda: groups, main_group=lambda: groups[0],
                            objective=SimpleNamespace(press_scales={}), flammability_scale=None)
    notes = r10_gemr1.ignite_latch_for(SimpleNamespace(build=build), SimpleNamespace(name="Fireball"))[1]
    assert build.ignite_latch_fill["Electrocute"] == pytest.approx(2 * 0.5 * 0.05 * 1.1)  # (Ignited half the fight)
    assert "of the bar a hit" in notes[0]["basis"]
    groups.pop()
    r10_gemr1.ignite_latch_for(SimpleNamespace(build=build), SimpleNamespace(name="Fireball"))
    assert build.ignite_latch_fill is None


# --- U72: Thunderstorm's quality ---


def test_quality_makes_drenched_stronger_at_the_storms_own_share():
    from builder.search import models

    main = models.Skill("Spark", group=1, spell=True)
    row = {2: {"speed": 0.05, "duration": 10.0}}
    plain = models.drenched_model([main, models.Skill("Thunderstorm", group=2)], {}, main, row)
    storm = models.Skill("Thunderstorm", group=2, level_stats={missing10.DRENCHED_MAGNITUDE: 20})
    mods, notes = models.drenched_model([main, storm], {}, main, row)
    assert plain[0][0]["value"] == pytest.approx(-50) and mods[0]["value"] == pytest.approx(-40)  # (50% x 1.2 = 60%)
    assert notes[0]["value"] == "50% uptime, 20% stronger"  # (assumptions reads the leading "N%")
    mods, _ = models.drenched_model([main, storm], {}, main, {2: {"speed": 1.0, "duration": 10.0}})
    assert mods[0]["value"] == pytest.approx(20)
    assert missing10.drenched_stronger(None) == 0


# --- U63: Liberator's Chariot's Banner ---


def test_the_chariots_banner_counts_while_it_stands_with_you():
    mods, notes = missing10.chariot_banner({"uses": 0.05, "stands": 9.5, "charging": 0.5})
    assert {m["line"]: m["scale"] for m in mods} == {
        "1% increased Stun Buildup": 25, "1% increased Stun Threshold": 25, "1% increased Movement Speed": 5}
    assert notes[0]["value"] == "50% of the fight"
    assert missing10.chariot_banner(None) == ([], [])
    assert missing10.chariot_banner({"uses": 0.0, "stands": 10.0, "charging": 0.5})[0] == []
    assert missing10.chariot_banner({"uses": 5.0, "stands": 10.0, "charging": 0.5})[1][0]["value"] == "100% of the fight"


# --- U62: Dart Traps' Maim ---


def test_the_darts_maim_the_boss_for_four_seconds_each():
    (up, how), mods = missing10.dart_maim(0.1)
    assert up == pytest.approx(0.4) and mods == [] and "0.10 darts" in how
    assert missing10.dart_maim(0.0) == (None, [])
    (up, _), mods = missing10.dart_maim(1.0, 20.0)
    assert up == 1 and mods[0]["value"] == pytest.approx(-3) and mods[0]["enemy"]  # (15% reduced Evasion x 1.2 = 18%)
