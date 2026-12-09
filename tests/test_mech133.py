"""MECH133: Sundered Armour lives inside one Fully Broken stint (conditions.sundered_share; AUDIT55 A55-5)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models
from builder.search.conditions import _armour_broken, sundered_share

BASE = {"_enemy_armour": 1000.0, "_final_break": (100.0, "a Break source")}  # (10 s of Breaking a Full Break)


def test_sundered_starts_at_sunders_first_hit_and_ends_with_the_stint(monkeypatch):
    # each hit renewing it (the headline, R89-4): only the first wait (avg 2 s) is off: 10 of 12 s
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    assert sundered_share(0.25, 12.0, 0.0, 6.0) == pytest.approx(10 / 12, abs=0.01)
    # not renewed while up (the row): every 4 s, 6 s each: 2 of each 8 s off after the first hit: 8 of 12 s
    assert sundered_share(0.25, 12.0, 0.0, 6.0, renewed=False) == pytest.approx(2 / 3, abs=0.01)
    # a consumer ending each stint about half a second in leaves Sunder little time (MECH97 read min(1, 0.25 x 6) = 1)
    assert sundered_share(0.25, 12.0, 1.0, 6.0) < 0.1
    assert sundered_share(0.0, 12.0, 0.0, 6.0) == 0.0


def test_the_cycle_publishes_its_stint(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    plain = dict(BASE)
    _armour_broken([], plain)
    assert plain["_broken_stint"] == (12.0, 0.0)
    eaten = {**BASE, "_fba_consumers": (0.0, 2.0, "Leap Slam")}
    _armour_broken([], eaten)
    assert eaten["_broken_stint"] == (12.0, 0.5)


def test_sundered_blocks_full_break_events_while_up(monkeypatch):
    """A Full Break event (a Heavy Stun's) can't renew the stint while the boss is Sundered."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: the 0.5 Full Break / ailment / Sunder numbers; tests/test_mech146.py the 1.0)
    monkeypatch.setattr(conditions, "_armour_break_source", lambda text, stats: (0.0, 0.0, 0.05, "events"))
    monkeypatch.setattr(conditions, "qualifies", lambda text, types: True)
    lines = ["Fully Break Armour on Heavy Stun"]
    without, _ = _armour_broken(lines, {"_enemy_armour": 1000.0})
    stats = {"_enemy_armour": 1000.0, "_sunder_uses": 0.5}
    with_, how = _armour_broken(lines, stats)
    assert with_ < without and "can't renew the stint" in how


class _Build:
    def __init__(self, stint):
        self.broken_stint = stint

    def groups(self):
        return []


def test_sunder_main_reads_its_stint():
    main = SimpleNamespace(name=models.SUNDER)
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = _Build((12.0, 0.0))
    share, how = a.sunder_share(main, 0.5)
    assert share == pytest.approx(sundered_share(0.5, 12.0, 0.0, 6.0)) and "stint" in how
    a.build = _Build((12.0, 0.7))  # (a consumer every 0.7 s: rarely Sundered)
    assert a.sunder_share(main, 0.5)[0] < 0.2
    a.build = _Build(None)  # (no cycle read this round: the old reading, labelled)
    assert a.sunder_share(main, 0.5)[0] == 1.0
