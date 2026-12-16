"""R10 GEM13 (16 Dec 2026): Prolonged Electrocution's 25% more Electrocution duration and its Jolt (1 a second while
Electrocuted, at most 6, lasting the Electrocution's length after it; +5% Lightning Damage taken each) (r10_gem13)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import r10_gem13

MAIN = SimpleNamespace(name="Lightning Arrow", group=1)


def test_jolt_stacks_over_the_electrocute_cycle():
    assert r10_gem13.jolt_stacks(0.0, 5.0) == 0.0
    assert r10_gem13.jolt_stacks(0.5, 5.0) == 6.0  # gaps of 5 s <= 5 s: they carry over, at the cap
    # every 25 s: 0+1+2+3+4 stack-seconds while Electrocuted, then 5 stacks for 5 s
    assert r10_gem13.jolt_stacks(0.2, 5.0) == pytest.approx(35 / 25)
    # 6.25 s Electrocutions every 62.5 s: 0..5 for a second each, 6 for 0.25 s, then 6 for 6.25 s
    assert r10_gem13.jolt_stacks(0.1, 6.25) == pytest.approx((15 + 1.5 + 37.5) / 62.5)


def test_mods_duration_more_and_lightning_taken_at_the_own_share():
    mods, notes = r10_gem13.prolonged_10(MAIN, 0.2, 5.0, 0.5, "", (25.0, 5.0))
    dur = next(m for m in mods if m["name"] == "EnemyElectrocuteDuration")
    taken = next(m for m in mods if m["name"] == "LightningDamageTaken")
    assert dur["type"] == "MORE" and dur["value"] == 25
    assert taken.get("enemy") and taken["value"] == pytest.approx(5 * 1.4 * 0.5)
    assert "50%" in notes[0]["basis"]
    mods, notes = r10_gem13.prolonged_10(MAIN, 0.0, 5.0, 1.0, "", (25.0, 5.0))
    assert [m["name"] for m in mods] == ["EnemyElectrocuteDuration"] and notes[0]["value"] == "+0% Lightning taken"
