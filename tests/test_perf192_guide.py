"""PERF192: the play guide's trials keep the delivered build's defence floors (POE2_GUIDE_DPS_ONLY=1; OFF by default)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner


class Stand:
    """What Search.follow_uptimes reads, with one part-time effect the last weighing knew."""

    def __init__(self):
        self.objective = SimpleNamespace(uptime_factor=1.0, flask_uptime_factor=1.0, floor_deltas=[{"Life": -5.0}],
                                         score=lambda stats: 1.0)
        self.build = SimpleNamespace(objective=self.objective, stats={}, score=0.0)
        self.uptime_cache, self.uptime_groups, self.floors = {"x": (0.5, {})}, {}, 0

    def floor_without(self, live, on_stats):
        self.floors += 1
        return [{"Life": -9.0}]


@pytest.mark.parametrize("held", [False, True])
def test_a_held_trial_weighs_the_dps_and_leaves_the_floors(monkeypatch, held):
    monkeypatch.setattr(inner, "_part_time", lambda search: {"x": (0.4, {})})
    s = Stand()
    s.floors_held = held
    inner.Search.follow_uptimes(s)
    assert s.objective.uptime_factor == pytest.approx(0.4 + 0.6 * 0.5)
    assert (s.floors, s.objective.floor_deltas) == ((0, [{"Life": -5.0}]) if held else (1, [{"Life": -9.0}]))


@pytest.mark.parametrize("switch", ["0", "1"])
def test_the_guide_holds_them_only_with_the_switch_and_lets_go_after(monkeypatch, switch):
    monkeypatch.setenv("POE2_GUIDE_DPS_ONLY", switch)
    s, seen = SimpleNamespace(), []

    def guide(search, fresh_base):
        seen.append(search.floors_held)
        raise RuntimeError("a trial failed")

    monkeypatch.setattr(inner.play_guide, "guide", guide)
    with pytest.raises(RuntimeError):
        inner._guide_rows(s)
    assert seen == [switch == "1"] and s.floors_held is False
