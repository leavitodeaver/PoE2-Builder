"""ITEMS14 (13 Dec 2026; AUDIT92 A67-251): Reins of the Lord's Petrified Blood Armour at the lower reading (after
increases) and at its average REDUCTION over the uptime (assumptions.petrified_armour_base's note)."""
import pytest

from builder.search import assumptions


def dr(a: float, hit: float) -> float:
    return 100 * a / (a + 10 * hit)


def test_the_auditors_case_averages_the_reduction():
    # (15% of 5,000 Armour against a 1,000 hit: the average Armour (750) read ~7%, the average reduction ~5%)
    base, r = assumptions.petrified_armour_base(0.0, 5000.0, 0.15, 1000.0, 1.0)
    assert r == pytest.approx(0.15 * dr(5000, 1000))
    assert dr(base, 1000) == pytest.approx(r)
    assert r == pytest.approx(5.0, abs=0.01) and dr(750, 1000) == pytest.approx(6.98, abs=0.01)


def test_full_uptime_is_exact_and_after_increases_divides_by_the_multiplier():
    base, r = assumptions.petrified_armour_base(2000.0, 3000.0, 1.0, 1000.0, 2.5)
    assert base * 2.5 == pytest.approx(3000.0)
    assert r == pytest.approx(dr(5000, 1000))


def test_on_existing_armour_and_edges():
    base, r = assumptions.petrified_armour_base(4000.0, 3000.0, 0.5, 800.0, 1.0)
    assert dr(4000 + base, 800) == pytest.approx(0.5 * dr(4000, 800) + 0.5 * dr(7000, 800))
    assert base < 0.5 * 3000  # (concave: less than the average Armour)
    assert assumptions.petrified_armour_base(1000.0, 0.0, 0.5, 800.0, 1.0) == (0.0, 0.0)
    assert assumptions.petrified_armour_base(1000.0, 3000.0, 0.0, 800.0, 1.0) == (0.0, 0.0)
    assert assumptions.petrified_armour_base(1000.0, 3000.0, 0.5, 0.0, 2.0) == (pytest.approx(750.0), 0.0)
    base, r = assumptions.petrified_armour_base(1e7, 3000.0, 0.5, 100.0, 1.0)  # (at the 90% cap: the Armour as it is)
    assert r == pytest.approx(90.0) and base == pytest.approx(3000.0)
