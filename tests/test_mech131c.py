"""MECH131: a main hit-timer storm cast less than once per its Duration hits for its Duration only (AUDIT54 A54-9)."""
from __future__ import annotations

from builder.search import conditions


def test_a_cooldown_limited_main_storm_hits_for_its_duration_only():
    # Icestorm under a 10 s cooldown: 0.1 casts/s, a 4 s storm, PoB's timer 4 hits/s (HitTime 0.25 s)
    slow = {"Speed": 0.1, "HitSpeed": 4.0, "HitTime": 0.25, "Duration": 4.0}
    assert abs(conditions.timed_hits_per_use("Icestorm", slow, None) - 16.0) < 1e-9  # (not 40)
    assert abs(conditions.timed_main_up(slow) - 0.4) < 1e-9


def test_a_storm_kept_up_or_scored_by_its_casts_is_unchanged():
    kept = {"Speed": 0.5, "HitSpeed": 4.0, "HitTime": 0.25, "Duration": 4.0}
    assert conditions.timed_hits_per_use("Icestorm", kept, None) == 8.0
    by_casts = {"Speed": 2.0, "HitSpeed": 2.0, "HitTime": 0.5, "Duration": 0.2}  # (HitTime x Speed = 1)
    assert conditions.timed_main_up(by_casts) == 1.0
    assert conditions.timed_main_up({"Speed": 0.1, "HitSpeed": 4.0}) == 1.0  # (no Duration read: as before)
