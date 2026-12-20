"""MECHR48 row (A) (the manager 19 Dec 21:47; REFBUILD2's suspect OVERCOUNT): the stacked-Flammability lift raised the main
skill's Ignited uptime but kept PoB's crit-weighted INSTANCE, though the extra Ignites from live Flammability come from
crits and non-crits in their hit shares. Now the strongest (a crit's) Ignite is up while a crit Ignited within the
duration, a hit's the rest (conditions.flammability_crit_split). Pure."""
from __future__ import annotations

import pytest

from builder.search import conditions


def _stats(**kw):
    base = {"Speed": 0.27, "HitChance": 100.0, "IgniteChancePerHit": 24.0, "IgniteDuration": 5.0,
            "IgniteStackPotential": 0.324, "CritChance": 30.0, "IgniteChanceOnHit": 4.3, "IgniteChanceOnCrit": 70.0,
            "FireHitAverage": 10000.0, "FireCritAverage": 25000.0}
    base.update(kw)
    return base


def test_the_split_cuts_the_lift_of_a_crit_made_ignite():
    old_on = conditions.FLAMMABILITY_CRIT_SPLIT
    try:
        conditions.FLAMMABILITY_CRIT_SPLIT = False
        old, _ = conditions.flammability_ignite_scale(_stats())
        conditions.FLAMMABILITY_CRIT_SPLIT = True
        new, how = conditions.flammability_ignite_scale(_stats())
    finally:
        conditions.FLAMMABILITY_CRIT_SPLIT = old_on
    assert old > 1.0 and 1.0 < new < old  # (still a lift, smaller: the extra Ignites are mostly a hit's size)
    assert "crit-made" in how


def test_no_crit_difference_keeps_the_old_lift():
    """A crit no bigger than a hit: the instance doesn't depend on who made it, so the lift is the uptime's alone."""
    old_on = conditions.FLAMMABILITY_CRIT_SPLIT
    stats = _stats(FireCritAverage=10000.0)
    try:
        conditions.FLAMMABILITY_CRIT_SPLIT = False
        old, _ = conditions.flammability_ignite_scale(stats)
        conditions.FLAMMABILITY_CRIT_SPLIT = True
        new, _ = conditions.flammability_ignite_scale(stats)
    finally:
        conditions.FLAMMABILITY_CRIT_SPLIT = old_on
    assert new == pytest.approx(old, rel=1e-9)


def test_a_hit_made_ignite_is_not_cut():
    """Ignites made as often by hits as by crits (OnHit = OnCrit): PoB's instance is already the hit-share mix, so the
    split leaves the lift at least where the crit-made share grows with the strongest-applies rule."""
    stats = _stats(IgniteChanceOnHit=24.0, IgniteChanceOnCrit=24.0)
    old_on = conditions.FLAMMABILITY_CRIT_SPLIT
    try:
        conditions.FLAMMABILITY_CRIT_SPLIT = False
        old, _ = conditions.flammability_ignite_scale(stats)
        conditions.FLAMMABILITY_CRIT_SPLIT = True
        new, _ = conditions.flammability_ignite_scale(stats)
    finally:
        conditions.FLAMMABILITY_CRIT_SPLIT = old_on
    assert new >= old * (1 - 1e-9)


def test_the_split_by_hand_numbers():
    """The split's arithmetic on one case (no roll points, no other Ignite sources)."""
    k, oh, oc, m = 0.3, 0.043, 0.7, 2.5
    pob, final, live, potential, raise_ = 0.32, 0.9, 0.5, 0.32, 3.0
    got, _ = conditions.flammability_crit_split(
        {"CritChance": 30.0, "IgniteChanceOnHit": 4.3, "IgniteChanceOnCrit": 70.0, "FireHitAverage": 1.0,
         "FireCritAverage": 2.5}, live, pob, final, potential, raise_)
    f0 = oc * k / (oc * k + oh * (1 - k))
    f1 = min(1, oc + live) * k / (min(1, oc + live) * k + min(1, oh + live) * (1 - k))
    import math
    crit_up = min(final, max(1 - math.exp(-potential * raise_ * f1), pob * f0))
    want = (crit_up * m + final - crit_up) / (pob * ((1 - f0) + f0 * m))
    assert got == pytest.approx(want)
    assert conditions.flammability_crit_split({}, live, pob, final, potential, raise_) is None  # (no fields: the old lift)
