"""GEM75: AUDIT63 A63-16 on GEM74's Ice Crystal explosions (models.crystal_explosions_a_use): only the crystals within
an explosion's reach of the boss explode on him (a wall is longer, not denser, with a length support; a Fortress ring
round the target), and the build's breakers break crystals at their own rates (CLAUDE.md's no-flat-rate rule)."""
import math

import pytest

from builder.search import models


def test_a_long_wall_adds_crystals_out_of_reach():
    # A63-16's numbers: Frost Wall's 2.0 m explosion + a 0.3 m boss = 2.3 m reach, 0.8 m apart: 2 x 2 + 1 = 5 of 7
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 1.0, True, reach=2.3)[0] == pytest.approx(5.0)
    # Ahn's Citadel (+65%, a line): ~11.6 crystals, still 5 in reach
    assert models.crystal_explosions_a_use("Frost Wall", 65.0, 1.0, True, reach=2.3)[0] == pytest.approx(5.0)
    # the row with the boss at a wall's end: 2 + 1
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 1.0, True, reach=2.3, end=True)[0] == pytest.approx(3.0)
    # GEM74's reading (the reach not read) stays the upper row
    assert models.crystal_explosions_a_use("Frost Wall", 65.0, 1.0, True)[0] == pytest.approx(7.0 * 1.65)


def test_a_fortress_ring_round_the_boss_is_all_in_reach():
    # Fortress (+100%, a circle): 14 crystals x 0.8 m = 11.2 m round, 1.78 m radius, inside 2.3 m: all 14
    got, how = models.crystal_explosions_a_use("Frost Wall", 100.0, 1.0, True, reach=2.3, circle=True)
    assert got == pytest.approx(14.0) and "ring" in how
    # a ring wider than the reach (Glacial Bolt +100%: 16 x 0.8 / 2 pi = 2.04 m against 1.5 m): the boss at the ring
    assert models.crystal_explosions_a_use("Glacial Bolt", 100.0, 1.0, True, reach=1.5, circle=True)[0] == \
        pytest.approx(2 * 3.0)


def test_a_segment_break_takes_no_more_than_lies_in_reach():
    # Gelid Palm ~4 a wall line, both of Glacial Bolt's walls, reach 1.0 m: 2 x 1 + 1 = 3 a wall in reach
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 4.0, False, reach=1.0)[0] == pytest.approx(6.0)


def test_a_whole_wall_breaker_catches_crystals_at_its_rate():
    # a Warcry every 10 s against 8 s crystals: 1 - e^-0.8 of the 5 in reach; the main's own one is the floor
    got, how = models.crystal_explosions_a_use("Frost Wall", 0.0, 7.0, True, reach=2.3,
                                               breakers=[(7.0, 0.1, True)], uses=1.0, seconds=8.0)
    assert got == pytest.approx(5.0 * (1 - math.exp(-0.8)))
    assert "0.10 uses/s" in how
    # a fast Warcry catches them all
    assert models.crystal_explosions_a_use("Frost Wall", 0.0, 7.0, True, reach=2.3, breakers=[(7.0, 5.0, True)],
                                           uses=1.0, seconds=8.0)[0] == pytest.approx(5.0, rel=1e-6)


def test_a_slow_segment_breaker_breaks_its_segments_a_use_only():
    # Gelid Palm once in 5 s, Glacial Bolt twice a second: 0.2 x 8 / 2 = 0.8 a use, under the main's own one
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 4.0, False, reach=2.3, breakers=[(4.0, 0.2, False)],
                                           uses=2.0, seconds=8.0)[0] == pytest.approx(1.0)
    # Gelid Palm as often as the bolt: 8 a use (4 on each wall line), capped by what stands within reach and its life
    got = models.crystal_explosions_a_use("Glacial Bolt", 0.0, 4.0, False, reach=2.3, breakers=[(4.0, 2.0, False)],
                                          uses=2.0, seconds=8.0)[0]
    assert got == pytest.approx(8.0)


def test_no_breaker_keeps_pobs_one_and_the_stay_cut():
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 1.0, False, stay=0.7, reach=2.3, breakers=[],
                                           uses=1.0, seconds=8.0)[0] == pytest.approx(0.7)
    # a breaker with no uses (no source: 0) adds nothing
    assert models.crystal_explosions_a_use("Glacial Bolt", 0.0, 7.0, True, reach=2.3, breakers=[(7.0, 0.0, True)],
                                           uses=1.0, seconds=8.0)[0] == pytest.approx(1.0)


def test_one_crystal_makers_are_unchanged():
    assert models.crystal_explosions_a_use("Frozen Locus", 0.0, 7.0, True, stay=0.8, reach=1.0,
                                           breakers=[(7.0, 1.0, True)], uses=1.0, seconds=8.0)[0] == pytest.approx(0.8)


# (GEM75, the one rule) a main Icestorm's bolts land over its disc and the boss walks out of the storm

def ice_sets(impact: float = 6.0, storm: float = 22.0, duration: float = 6.0) -> list[dict]:
    return [{"label": "Storm", "TotalDPS": 100.0, "AreaOfEffectRadius": impact, "AreaOfEffectRadiusSecondary": storm,
             "Duration": duration}, {"label": "Improved Bolt", "TotalDPS": 300.0}]


def test_icestorm_main_bolts_land_over_the_disc_and_the_boss_walks_out():
    from builder.search import bosses
    ice = models.Skill("Icestorm", group=1, spell=True)
    still = {"_boss": bosses.DEFAULT, "_held": None}
    mods, notes = models.icestorm_reach_model(ice, "Storm", ice_sets(), 1.0, 0.5, still)
    assert mods and notes
    factor = mods[0][models.HIT_CUT_PER_USE]
    p = models.firestorm_landing(0.6, 2.2, 0.5)
    stay = bosses.stay_share(still, 2.2, 3.0)[0]  # (life: min(6 s, 3 storms / 1 cast a second))
    # (GEM76, A64-18) 3 storms up (min(Limit 3, 6 s x 1 cast a second)), their bolts under one shared 0.15 s limit
    landing = models.limited_landings(3 * stay / 0.15, p, 0.15) / (1 / 0.15)
    assert factor == pytest.approx(landing, rel=1e-6)
    assert 1 + mods[0]["value"] / 100 == pytest.approx(factor, rel=1e-4)  # (raw_mod rounds)
    assert "standing still" in notes[0]["basis"] and "3.00 storms are up" in notes[0]["basis"]


def test_icestorm_reach_counts_the_live_storms_a64_18():
    # (GEM76, AUDIT64 A64-18: an UNDERCOUNT of GEM75's b2) Icestorm keeps up to its Limit of storms at once: a build
    # casting once a second with a 6 s Duration has 3 up, not 1; one cast every 6 s has 1; the build's Limit is read
    from builder.search import bosses
    ice = models.Skill("Icestorm", group=1, spell=True)
    still = {"_boss": bosses.DEFAULT, "_held": None}
    p = models.firestorm_landing(0.6, 2.2, 0.5)
    one = models.limited_landings(1 / 0.15, p, 0.15) / (1 / 0.15)
    three = models.icestorm_reach_model(ice, "Storm", ice_sets(), 1.0, 0.5, still)[0][0][models.HIT_CUT_PER_USE]
    lone = models.icestorm_reach_model(ice, "Storm", ice_sets(), 1 / 6, 0.5, still)[0][0][models.HIT_CUT_PER_USE]
    stay_one = bosses.stay_share(still, 2.2, 6.0)[0]
    assert lone == pytest.approx(one * stay_one, rel=1e-6)  # (one storm up: GEM75's reading)
    assert three > 1.8 * one * bosses.stay_share(still, 2.2, 3.0)[0]  # (the example: x0.21 -> about x0.43)
    assert 0.35 < three < 0.6
    four = models.icestorm_reach_model(ice, "Storm", ice_sets(), 1.0, 0.5, still, limit=4)[0][0][models.HIT_CUT_PER_USE]
    assert four > three  # (a "+1 to Limit" build keeps 4 up, each living 4 s)
    # never above PoB's one storm at the shared limit
    wide = models.icestorm_reach_model(ice, "Storm", ice_sets(), 3.0, 3.0, still)
    assert not wide[0] or wide[0][0][models.HIT_CUT_PER_USE] <= 1.0


def test_icestorm_reach_leaves_other_skills_and_unread_sets_alone():
    ice = models.Skill("Icestorm", group=1, spell=True)
    assert models.icestorm_reach_model(models.Skill("Firestorm", group=1), "Storm", ice_sets(), 1.0, 0.5, {}) == ([], [])
    assert models.icestorm_reach_model(ice, "Storm", [{"label": "Storm"}], 1.0, 0.5, {}) == ([], [])
    # a boss as wide as the storm: every bolt lands; the cut left is the boss walking out only
    from builder.search import bosses
    still = {"_boss": bosses.DEFAULT, "_held": None}
    mods, _ = models.icestorm_reach_model(ice, "Storm", ice_sets(), 1.0, 3.0, still)
    stay = bosses.stay_share(still, 2.2, 3.0)[0]
    assert (mods[0][models.HIT_CUT_PER_USE] if mods else 1.0) == pytest.approx(stay, rel=1e-6)


# (GEM75, the one rule) Magnetic Salvo's explosions are at arrows lodged where the boss stood up to one Salvo before

def test_magnetic_salvo_explosions_wait_at_the_arrow():
    from builder.search import bosses
    ms = models.Skill("Magnetic Salvo", group=1)
    sets = [{"label": "Impact", "TotalDPS": 100.0}, {"label": "Explosion", "TotalDPS": 150.0, "AreaOfEffectRadius": 20}]
    still_mods, still_notes = models.magnetic_salvo_model(ms, "Explosion", sets, 0.5, 8, 2.0, 0.0, "Lightning Rod")
    boss = {"_boss": bosses.DEFAULT, "_held": None}
    mods, notes = models.magnetic_salvo_model(ms, "Explosion", sets, 0.5, 8, 2.0, 0.0, "Lightning Rod", stay_stats=boss)
    stay = bosses.stay_share(boss, 2.0, 2.0)[0]
    e = models.salvo_share(0.5, 8, 2.0)
    want = (100 * (1 - e) + 150 * e * 8 * stay) / 150
    assert float(notes[0]["value"][1:]) == pytest.approx(want, abs=1e-3)
    assert float(still_notes[0]["value"][1:]) == pytest.approx((100 * (1 - e) + 150 * e * 8) / 150, abs=1e-3)
    assert stay < 1 and "standing still" in notes[0]["basis"]
    # no arrows: nothing explodes, nothing to cut
    none = models.magnetic_salvo_model(ms, "Impact", sets, 0.5, 8, 0.0, 0.0, "none", stay_stats=boss)
    assert "standing still" not in (none[1][0]["basis"] if none[1] else "")


# (GEM75, the one rule) Vine Arrow's plant stands where it was dropped: its vines reach the boss only while he stays near

def test_vine_plant_vines_reach_only_while_the_boss_stays():
    clouds = [("Gas Arrow", 100.0, 1.0)]
    _, still = models.vine_plant_model(-50.0, 1.0, 0.5, 8.0, clouds)
    mods, notes = models.vine_plant_model(-50.0, 1.0, 0.5, 8.0, clouds, stay=(0.6, 0.5, "60% of 8 s"))
    assert models.added_total(mods) == pytest.approx(0.5 * 100.0 * 1.0 * 1.0 * 0.6)
    assert "standing still +50" in notes[0]["basis"] and "+25" in notes[0]["basis"]
    assert "standing still" not in still[0]["basis"]  # (no stay read: the reading before, unchanged)


# (GEM75, the one rule) Supercharged Slam's stage Aftershocks land 0.25 s after the Impact

def test_supercharged_slam_stage_aftershocks_wait_for_the_boss():
    from builder.search import bosses
    slam = models.Skill("Supercharged Slam", group=1, level_stats={})
    sets = [{"label": "Impact", "TotalDPS": 100.0}, {"label": "Aftershock", "TotalDPS": 80.0, "AreaOfEffectRadius": 15}]
    boss = {"HitSpeed": 1.0, "Time": 0.85, "_boss": bosses.DEFAULT, "_held": None}
    _, notes = models.supercharged_slam_model(slam, "Impact", sets, boss, 1)
    there = bosses.still_there(boss, 1.5, 0.25)[0]
    assert there < 1 and "0.25 s after the Impact" in notes[0]["basis"]
    # 3 stages: (1 + 0.4 x 3)(1 + 3 x 0.8 x there) / (3 x 0.85 + 1) against PoB's stage 1, (1.4 x 2) / 1
    assert float(notes[0]["value"][1:]) == pytest.approx(2.2 * (1 + 2.4 * there) / 3.55 / 2.8, abs=1e-3)


# (GEM75, the one rule) Frozen Locus's crystal stands where it was cast; its explosion finds the boss only if he stayed

def test_locus_there_over_the_wait_for_a_break():
    import math
    # breaks at 0.5 a second within 10 s, the boss leaving at 0.2 a second
    q = 1 - math.exp(-5.0)
    want = 0.5 * (1 - math.exp(-0.7 * 10)) / (q * 0.7)
    assert models.locus_there(0.5, 0.2, 10.0) == pytest.approx(want)
    assert models.locus_there(0.5, 0.0, 10.0) == 1.0 and models.locus_there(0.0, 0.2, 10.0) == 1.0
    # a fast breaker leaves the boss little time to walk off
    assert models.locus_there(20.0, 0.2, 10.0) > 0.99


def test_frozen_locus_explosions_cut_by_the_boss_leaving():
    locus = models.Skill("Frozen Locus", group=1, spell=True)
    sets = [{"label": "Explosion", "TotalDPS": 300.0, "Speed": 1.0}]
    still = models.frozen_locus_model(locus, "Explosion", sets, 1.0, 0.5, 0.0, "test")
    moved = models.frozen_locus_model(locus, "Explosion", sets, 1.0, 0.5, 0.0, "test", leave=(0.2, 0.25, "moves"))
    ratio = float(moved[1][0]["value"][1:]) / float(still[1][0]["value"][1:])
    assert ratio == pytest.approx(models.locus_there(0.5, 0.2), abs=2e-3)
    assert "standing boss" in moved[1][0]["basis"]
