"""REFBUILD2 row 2: Sandblast's Sand Disk hits Ignite / Bleed the boss too (refbuild2.disk_ailment_model). Pure."""
import pytest

from builder.search import refbuild2

ROW = {"label": "Sand Disk", "Speed": 0.5, "IgniteDPS": 2000.0, "IgniteStackPotential": 0.2, "IgniteStacksMax": 1,
       "BleedDPS": 300.0, "BleedStackPotential": 0.1, "BleedStacksMax": 1}


def test_no_hits_no_ailments():
    assert refbuild2.disk_ailment_model(ROW, 0.0, {}) == (0.0, None)


def test_a_non_stacking_ailment_adds_only_what_it_beats_the_builds_own_by():
    # 6.67 hits/s = 13.3x PoB's 0.5 uses: Ignite instance 2000 / 0.2 = 10,000, up min(1, 0.2 x 13.3) = 100%
    added, note = refbuild2.disk_ailment_model(ROW, 1 / 0.15, {"Ignite": 4000.0, "Bleed": 0.0})
    ign = 1.0 * (10000.0 - 4000.0)
    bleed = 1.0 * 3000.0  # 300 / 0.1, up min(1, 0.1 x 13.3) = 100%
    assert added == pytest.approx(ign + bleed, rel=1e-6)
    assert "only the strongest counts" in note["basis"]


def test_a_weaker_disk_ailment_adds_nothing():
    added, _ = refbuild2.disk_ailment_model({**ROW, "BleedDPS": 0}, 1 / 0.15, {"Ignite": 50000.0})
    assert added == 0.0


def test_partial_uptime_follows_the_disk_hits():
    # 1 hit/s = 2x PoB's uses: Ignite up 0.4
    added, _ = refbuild2.disk_ailment_model({**ROW, "BleedDPS": 0}, 1.0, {"Ignite": 0.0})
    assert added == pytest.approx(0.4 * 10000.0)


def test_a_stacking_ailment_counts_every_active_stack():
    row = {"Speed": 0.5, "BleedDPS": 600.0, "BleedStackPotential": 0.1, "BleedStacksMax": 3}
    # instance = 600 / min(0.3, 3) = 2000; active = min(0.1 x 2 x 3, 3) = 0.6 at 1 hit/s
    added, note = refbuild2.disk_ailment_model(row, 1.0, {"Bleed": 1e9})
    assert added == pytest.approx(1200.0)
    assert "stacking" in note["basis"]
