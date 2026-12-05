"""MECHB105 (GEM65's held note, MECHB103's reading): snap_found reads the boss's ailments after every OTHER consumer's cut
(assumptions.SNAP_OWN_CUT) and, given Snap's uses a second, the chance each is back after Snap's own last consumption."""
import math

import pytest

from builder.search import assumptions


def _fake(monkeypatch, cut_up=0.5, bare_up=1.0, rate=0.5):
    def up(stats, ailment="Ignite"):
        return cut_up if "_side_consumes" in stats else bare_up
    monkeypatch.setattr(assumptions, "ailment_uptime", lambda stats, ailment: up(stats) if ailment == "Ignite" else 0.0)
    monkeypatch.setattr(assumptions, "shock_share", lambda stats: 0.0)
    monkeypatch.setattr(assumptions.models, "immobilised_share", lambda stats, ailment: (0.0, ""))
    monkeypatch.setattr(assumptions, "snap_reapply_rates", lambda stats: {"Ignited": rate, "Shocked": 0.0, "Frozen": 0.0})
    return {"_side_consumes": {"Ignite": (1.0, "Living Bomb", "MEDIUM")}}


def test_the_other_consumers_cut_is_read_and_the_bare_reading_is_a_row(monkeypatch):
    stats = _fake(monkeypatch)
    found, how = assumptions.snap_found(stats)
    assert found == pytest.approx(0.5) and "row, no cut (the old reading): 100%" in how


def test_the_switch_off_is_the_old_uncut_reading(monkeypatch):
    stats = _fake(monkeypatch)
    monkeypatch.setattr(assumptions, "SNAP_OWN_CUT", False)
    assert assumptions.snap_found(stats, 2.0)[0] == pytest.approx(1.0)


def test_snaps_own_interval_lets_the_ailment_come_back(monkeypatch):
    stats = _fake(monkeypatch, cut_up=1.0, rate=0.5)
    found, how = assumptions.snap_found(stats, 0.5)
    # one ailment, always up but for Snap: f = 1 - f x exp(-0.5 x (1 / (0.5 f) - 1))
    assert found == pytest.approx(1 - found * math.exp(-0.5 * (1 / (0.5 * found) - 1.0)), abs=1e-6)
    assert 0.0 < found < 1.0 and "Snap's own last consumption" in how
    assert assumptions.snap_found(stats, 2.0)[0] < found  # (cast more often: less time to come back)
    faster = _fake(monkeypatch, cut_up=1.0, rate=3.0)
    assert assumptions.snap_found(faster, 0.5)[0] > found  # (the build reapplies faster)


class _Build:
    """(MECHB106) the least a build needs for snap_stats: no main group (so no main / side cut of its own)."""
    def __init__(self, consume_stats=None):
        if consume_stats is not None:
            self.consume_stats = consume_stats

    def call(self, name, **kw):
        return {"Speed": 2.0, "HitChance": 100.0, "ShockChancePerHit": 50.0, "ShockDuration": 4.0}

    def main_group(self):
        return None


def test_snap_stats_reads_the_published_grounds_but_not_the_published_cuts():
    # (MECHB106: MECH-A's build.consume_stats, 5681d0b1: the grounds are taken, its _consumes / _side_consumes (which hold
    # Snap's own consumption) are not)
    published = {"_shocked_ground": (0.4, "your Shocked Ground"), "_consume_reapply": {"Shock": 0.2},
                 "_consumes": {"Shock": "Snap"}, "_side_consumes": {"Shock": (1.5, "Snap (1.50 uses/s)", "MEDIUM")}}
    stats = assumptions.snap_stats(_Build(published))
    assert stats["_shocked_ground"] == (0.4, "your Shocked Ground") and stats["_consume_reapply"] == {"Shock": 0.2}
    assert "_consumes" not in stats and "_side_consumes" not in stats


def test_snap_stats_works_without_the_published_field():
    stats = assumptions.snap_stats(_Build())
    assert "_shocked_ground" not in stats and stats["Speed"] == 2.0
    assert assumptions.snap_stats(_Build({}))["Speed"] == 2.0


def test_a_published_shocked_ground_raises_the_find_chance(monkeypatch):
    monkeypatch.setattr(assumptions, "SNAP_OWN_CUT", True)
    bare = assumptions.snap_found(assumptions.snap_stats(_Build()))[0]
    grounded = assumptions.snap_found(assumptions.snap_stats(_Build({"_shocked_ground": (0.6, "your Shocked Ground")})))[0]
    assert grounded > bare
