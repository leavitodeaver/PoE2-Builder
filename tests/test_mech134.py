"""MECH134: Armour Broken below 0 (Warbringer's Imploding Impacts): PoB's deepest overbreak scaled to the build's own
depth over the Fully Broken time (conditions.overbreak_factor / _overbreak, models.overbreak_mods). Engine-free."""
import pytest

from builder.search import conditions as c
from builder.search import models


def test_fast_breaker_reaches_the_cap_at_once():
    # 1,000,000 Armour broken/s against 10,000: the cap in 0.01 s of a 12 s stint, so PoB's deepest reading stands
    assert c.overbreak_factor(1e6, 10_000, 12.0, 0.0, 0.0, [(1.0, 1_000.0)]) == pytest.approx(1.0, abs=2e-3)


def test_slow_breaker_ramps_through_the_stint():
    # the cap reached only at the stint's end: the depth is linear, so the mean multiplier is well under PoB's
    raw, armour = 1_000.0, 10_000.0
    factor = c.overbreak_factor(armour / 12.0, armour, 12.0, 0.0, 0.0, [(1.0, raw)])
    k = raw * c.ARMOUR_RATIO
    pob = 1 + armour / (armour + k)
    import math
    exact = (1 + 1 - k / armour * math.log((armour + k) / k)) / pob  # mean of 1 + d/(d+k), d linear 0..A
    assert factor == pytest.approx(exact, rel=2e-3)
    assert factor < 0.9


def test_consumes_and_sunder_cut_the_depth():
    plain = c.overbreak_factor(2_000.0, 10_000, 12.0, 0.0, 0.0, [(1.0, 1_000.0)])
    eaten = c.overbreak_factor(2_000.0, 10_000, 12.0, 1.0, 0.0, [(1.0, 1_000.0)])
    frozen = c.overbreak_factor(2_000.0, 10_000, 12.0, 0.0, 2.0, [(1.0, 1_000.0)])
    assert eaten < plain and frozen < plain
    assert c.overbreak_factor(0.0, 10_000, 12.0, 0.0, 0.0, [(1.0, 1_000.0)]) == 1.0
    # (R89-9) Riven Armour freezes it as Sundered does; both together freeze it earlier still
    riven = c.overbreak_factor(2_000.0, 10_000, 12.0, 0.0, 0.0, [(1.0, 1_000.0)], riven_uses=2.0)
    both = c.overbreak_factor(2_000.0, 10_000, 12.0, 0.0, 2.0, [(1.0, 1_000.0)], riven_uses=2.0)
    assert riven == pytest.approx(frozen, rel=1e-6) and both < frozen


def test_no_line_no_reading_and_the_line_reads():
    stats = {"PhysicalHitAverage": 1_000.0, "PhysicalCritAverage": 2_000.0, "CritChance": 20}
    assert c._overbreak(["Break Armour equal to 10% of Hit Damage dealt"], dict(stats), 800.0, 10_000, 12.5, 12.0) is None
    got = c._overbreak(["You can Break Enemy Armour to below 0"], dict(stats), 800.0, 10_000, 12.5, 12.0)
    assert got is not None and 0.5 < got[0] < 1.0 and "Imploding Impacts" in got[1]


def test_mod_goes_on_the_fully_broken_boss_for_hits_only():
    mods, notes = models.overbreak_mods((0.9, "how"))
    assert mods == [{"kind": "Raw", "name": "PhysicalDamageTaken", "type": "MORE", "value": pytest.approx(-10.0),
                     "enemy": True, "enemyCondition": "ArmourFullyBroken", "hitOnly": True}]
    assert notes[0]["confidence"].startswith("MEDIUM") and "UNVERIFIED" in notes[0]["confidence"]
    assert models.overbreak_mods(None) == ([], [])
    assert models.overbreak_mods((1.0, "how"))[0] == []
