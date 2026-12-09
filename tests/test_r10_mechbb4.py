"""R10 MECHBB4 (MECH-B2), engine-free. (TRAIN171: only the tests of the MECHBB4 fixes this train takes; its other
tests, of MECHBB4 commits not in this train, come with those commits.)"""
import pytest


# ---- TRAIN171's Flammability under 1.0 (probes POE2T14335 / 14336: Rolling Slam + 20-30 added Fire) ----
def test_flammability_stacks_on_pobs_own_hit_chance():
    from builder.search import conditions

    def read(speed, potential):
        return conditions.flammability_ignite_scale({"Speed": speed, "HitChance": 76, "IgniteDuration": 4,
                                                     "IgniteChancePerHit": 0.019798325456152,
                                                     "IgniteStackPotential": potential})[0]
    ten, five = read(0.3924375, 0.00083318139890495), read(0.45943902439024, 0.00097543188164482)
    assert ten > 1.0 and five > 1.0  # (a raise under both: was x0.96 / x1.08, the non-crit chance against PoB's)
    assert ten == pytest.approx(3.385, rel=0.01) and five == pytest.approx(3.791, rel=0.01)
    assert ten < five  # (1.0's Rolling Slam is slower: less stacking)
