"""REFBUILD2 row 1: Tear Through Reality's Readied uses slash the Tear (builder/search/refbuild2.py). Pure (no PoB).
The shape is real PoB's on a private build (probe POE2T35210, the supported TTR group, the tool's item corrections in,
before the tool's models), the numbers round ones: the Dash's Ignite is the stronger instance at a low stack potential, the
Tear's the weaker one at a potential over 1; the Tear's TotalDPS is a hit the game says never lands."""
import pytest

from builder.search import refbuild2

DASH = {"label": "Dash", "Speed": 0.4, "TotalDPS": 10_000.0, "IgniteDPS": 15_000.0, "IgniteStackPotential": 0.3}
TEAR = {"label": "Tear", "Speed": 0.4, "TotalDPS": 11_000.0, "IgniteDPS": 30_000.0, "IgniteStackPotential": 1.8,
        "Duration": 9.5}


def test_no_readied_use_changes_nothing():
    added, note = refbuild2.tear_model(0.0, 1.0, DASH, TEAR, ignite_seconds=5)
    assert added == 0.0
    assert note["value"].startswith("0 ") and note["set_never"] == ["Tear"]


def test_every_use_readied_swaps_the_dash_for_the_tears_ignite_only():
    added, note = refbuild2.tear_model(1.0, 1.0, DASH, TEAR, ignite_seconds=5)
    # all uses Tears: the Dash's hit and Ignite are gone, the Tear's Ignite (one instance, up 100%) is the whole value;
    # the Tear's phantom hit (11,000) is never counted
    assert added == pytest.approx(30_000 - 10_000 - 15_000, rel=1e-4)
    assert "Ignites as though Hitting" in note["basis"]


def test_the_stronger_ignite_burns_first():
    # half Readied: the Dash's instance (15,000 / 0.3 = 50,000) is up 15%, the Tear's (30,000) up 90% of what's left
    i_d, i_t = 50_000.0, 30_000.0
    u_d, u_t = 0.3 * 0.5, min(1.0, 1.8 * 0.5)
    want = i_d * u_d + i_t * u_t * (1 - u_d) - 15_000 - 0.5 * 10_000
    added, _ = refbuild2.tear_model(0.5, 1.0, DASH, TEAR, ignite_seconds=5)
    assert added == pytest.approx(want, rel=1e-4)


def test_a_flammability_lift_is_divided_out_and_read_as_the_dashs_uptime():
    # the tool's x3 more Ignite magnitude on the main skill sits in both sets' IgniteDPS; it is uptime, not magnitude
    lift = 3.0
    dash = {**DASH, "IgniteDPS": DASH["IgniteDPS"] * lift}
    tear = {**TEAR, "IgniteDPS": TEAR["IgniteDPS"] * lift}
    added, note = refbuild2.tear_model(1.0, 1.0, dash, tear, lift=lift, ignite_seconds=5)
    i_d = 50_000.0
    old = i_d * min(1.0, 0.3 * lift)
    assert added == pytest.approx(30_000 - 10_000 - old, rel=1e-4)
    assert "x3.00" in note["basis"]


def test_a_partly_counted_skill_scales_by_its_share():
    # a side TTR pressed at x0.4 of its rate: the counted hit and Ignite are at that share, the Tear's uptime too
    added, _ = refbuild2.tear_model(1.0, 0.4, DASH, TEAR, ignite_seconds=5)
    want = 30_000 * min(1.0, 1.8 * 0.4) - 0.4 * 10_000 - 50_000 * 0.3 * 0.4
    assert added == pytest.approx(want, rel=1e-4)
    assert refbuild2.tear_model(1.0, 0.0, DASH, TEAR)[1] is None


def test_the_higher_reading_is_named_in_the_note():
    _, note = refbuild2.tear_model(0.2, 1.0, DASH, TEAR, ignite_seconds=5)
    assert "UNVERIFIED" in note["basis"] and "9.5 s" in note["basis"]


def test_strongest_is_order_free():
    assert refbuild2.strongest((10.0, 0.5), (20.0, 0.5)) == refbuild2.strongest((20.0, 0.5), (10.0, 0.5)) == 12.5
