"""R10 MECH149 (MECH-A), engine-free: AUDIT65 A65-187, Flammability's stacking raise read in one convention.

The probe POE2T14201 (real PoB, Rolling Slam + 20-30 added Fire; the same with crit; Shockwave Totem): the bridge's
IgniteChancePerHit equals PoB's crit-weighted globalOutput.IgniteChancePerHit (0.0197983 at 3.8% crit, 0.0219727 at
7.6%); IgniteStackPotential's extra factor is PoB's DpsMultiplier (3.3147 / 3.3606 / 0.2468 x 2 totems)."""
import pytest

from builder.search import conditions

# (POE2T14201's real numbers)
SLAM = {"Speed": 0.39455851217391, "HitChance": 76, "IgniteDuration": 5, "IgniteChancePerHit": 0.019798325456152,
        "IgniteStackPotential": 0.0009839379271244}
SLAM_CRIT = {**SLAM, "IgniteChancePerHit": 0.0219727080207, "IgniteStackPotential": 0.0011071218490478}
SHOCKWAVE = {"Speed": 1.29, "HitChance": 76, "IgniteDuration": 5, "IgniteChancePerHit": 0.017335175238069,
             "IgniteStackPotential": 0.00041936842140532}


def scale(stats):
    return conditions.flammability_ignite_scale(stats)[0]


def test_the_raise_is_the_stacked_flammabilitys_alone_at_a_low_chance():
    # below the cap the raise is (c + 8 s x hits x c) / c = 1 + 8 x hits a second, whatever the chance or crit
    hits = SLAM["Speed"] * 0.76
    assert scale(SLAM) == pytest.approx(1 + 8 * hits, rel=2e-3)
    assert scale(SLAM_CRIT) == pytest.approx(1 + 8 * hits, rel=2e-3)
    assert scale(SHOCKWAVE) == pytest.approx(1 + 8 * 1.29 * 0.76, rel=5e-3)


def test_pobs_own_count_of_applications_is_not_read_as_a_hits_chance():
    # (A65-187 a / b / c) DpsMultiplier, the totem count, 1 / maxStacks or a cooldown in PoB's potential: the raise is
    # the same (it was x the factor with the back-solve); PoB's own uptime keeps PoB's count
    base = scale(SLAM)
    for factor in (3.0, 0.5, 1 / 3):
        assert scale({**SLAM, "IgniteStackPotential": SLAM["IgniteStackPotential"] * factor}) == pytest.approx(base,
                                                                                                             rel=1e-9)


def test_the_raise_stops_at_full_uptime():
    # 30% a hit at 1.52 hits/s: the stacked chance reaches 100% (Ignited all the time) against ~93% from the hit's own
    # chance, a x1.075 raise on PoB's uptime, which can only bring it to 100%
    near = {**SLAM, "IgniteChancePerHit": 30.0, "IgniteStackPotential": 0.9, "Speed": 2.0}
    assert scale(near) == pytest.approx(1.0724, rel=1e-3)  # (0.9 x 1.0724 = 96.5%: under the cap)
    s, how = conditions.flammability_ignite_scale({**near, "IgniteStackPotential": 0.95})
    assert s == pytest.approx(1 / 0.95) and "100.0%" in how
    assert scale({**near, "IgniteStackPotential": 1.5}) == 1.0


def test_no_chance_no_raise():
    assert scale({**SLAM, "IgniteChancePerHit": 0}) == 1.0
    assert scale({**SLAM, "Speed": 0}) == 1.0
