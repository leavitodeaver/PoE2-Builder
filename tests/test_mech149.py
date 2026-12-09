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


def test_the_same_count_gives_the_models_own_stacked_uptime_and_the_cap_holds():
    # 8% a hit, 0.8 hits/s, 4 s Ignites: PoB's linear 25.6%; the hit's own chance with 51.2% live Flammability on top
    # Ignites the boss 94.0% of the time, which is the answer where PoB counts the same applications
    one = {"Speed": 0.8, "HitChance": 100, "IgniteDuration": 4, "IgniteChancePerHit": 8.0, "IgniteStackPotential": 0.256}
    k = scale(one)
    assert 0.256 * k == pytest.approx(0.940, abs=2e-3)
    # (A65-187 b) PoB's Ignite stacks 2 (potential / 2): the same raise (the back-solve read half the chance: x5.25)
    assert scale({**one, "IgniteStackPotential": 0.128}) == pytest.approx(k, rel=1e-9)
    # PoB counting 3x the applications (DpsMultiplier, totems the model doesn't count): only up to 100%
    s3, how = conditions.flammability_ignite_scale({**one, "IgniteStackPotential": 0.768})
    assert s3 == pytest.approx(1 / 0.768) and "100.0%" in how
    assert scale({**one, "IgniteStackPotential": 1.5}) == 1.0


def test_totems_counted_by_the_model_and_by_pob_are_counted_once():
    # (A65-187 a) Limit 3: the totems in the model's hits (_uses_raise) and in PoB's potential (x active totems): 47.3%
    # Ignited, the model's own stacked uptime for 0.9 hits/s at 2% (the back-solve: 90.8%, the totems twice)
    s = {"Speed": 0.3, "HitChance": 100, "IgniteDuration": 4, "IgniteChancePerHit": 2.0, "_uses_raise": 3,
         "IgniteStackPotential": 3 * 0.3 * 0.02 * 4}
    assert s["IgniteStackPotential"] * scale(s) == pytest.approx(0.473, abs=2e-3)


def test_no_chance_no_raise():
    assert scale({**SLAM, "IgniteChancePerHit": 0}) == 1.0
    assert scale({**SLAM, "Speed": 0}) == 1.0
