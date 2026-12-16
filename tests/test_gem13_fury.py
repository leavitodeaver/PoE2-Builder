"""R10 GEM13 (16 Dec 2026): Overpowering Fury: 50% less Stun buildup on the supported skill, and 25% of Damage as
Physical for 5 s on each Heavy Stun it lands (r10_gem13)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import r10_gem13

MAIN = SimpleNamespace(name="Boneshatter", group=1)


def test_uptime_from_the_stuns_it_lands():
    assert r10_gem13.fury_uptime(0.0, 5.0) == 0.0
    assert r10_gem13.fury_uptime(0.1, 5.0) == pytest.approx(0.5)
    assert r10_gem13.fury_uptime(0.5, 5.0) == 1.0


def test_mods_less_stun_and_the_buff_at_its_uptime():
    mods, notes = r10_gem13.fury_10(MAIN, 0.08, 0.5, "", (25.0, 5000.0, -50.0))
    stun = next(m for m in mods if m["name"] == "EnemyHeavyStunBuildup")
    gain = next(m for m in mods if m["name"] == "DamageGainAsPhysical")
    assert stun["type"] == "MORE" and stun["value"] == -50
    assert gain["type"] == "BASE" and gain["value"] == pytest.approx(25 * 0.2) and "skill" not in gain
    assert "x 50% landed by Boneshatter" in notes[0]["basis"]
    mods, notes = r10_gem13.fury_10(MAIN, 0.0, 1.0, "", (25.0, 5000.0, -50.0))
    assert [m["name"] for m in mods] == ["EnemyHeavyStunBuildup"] and notes[0]["value"] == "+0% as Physical"
