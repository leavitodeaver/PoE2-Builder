"""MECHC88: Sanguine Revelry's Hateful Remnants are a Rage gain event in MECH-C's Rage model (conditions.SANGUINE_RAGE's
note; RESEARCH87 R87-1), and each one collected recovers Life per 5 Rage held (assumptions.SANGUINE_LIFE_STAT)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions as a
from builder.search import conditions as c

BASE = {"MaximumRage": 30, "_main_types": {"Melee", "Attack"}, "_main_skill": "Boneshatter", "Speed": 1.0,
        "HitChance": 100}


def held(pickups: float, amount: float = 9.0, **extra) -> tuple[float, str]:
    stats = {**BASE, "_sanguine_rage": [("Sanguine Revelry", pickups, amount, "its Remnants")], **extra}
    got = c.rage_held([], stats)
    return got[0], got[1]


def test_hateful_remnants_collected_are_rage_gains():
    some, how = held(0.4)
    assert 0 < some <= 30 and "Hateful Remnants (9 Rage each, 0.400 collected/s" in how
    more, _ = held(0.5)
    assert more >= some
    assert held(0.0)[0] == 0  # (none collected: no source, no Rage)
    capped, how = held(0.4, amount=45.0)
    assert "45 Rage" not in how and "30 Rage each" in how  # (one pickup no more than the maximum)


def test_a_no_rage_channel_counts_the_pickups_outside_it_only():
    full, _ = held(0.4)  # (a Remnant every 2.5 s: each pauses the loss 4 s, so the maximum is held)
    half, how = held(0.4, _main_channel_rage=True, _main_share=0.5)
    assert full == 30 and half < full and "0.200 collected/s outside the channel's 50% of the fight" in how


class FakeBuild:
    def __init__(self, level=None):
        self.level = level or {a.SANGUINE_RAGE_STAT: 9, a.SANGUINE_LIFE_STAT: 15000}

    def call(self, method, **kw):
        if method == "activeSkills":
            return {"skills": [{"name": "Sanguine Revelry", "levelStats": self.level}]}
        if method == "sourceLines":
            return {"lines": [{"text": "Remnants you create reappear once"}]}
        raise AssertionError(method)


def test_the_pickups_come_from_the_remnant_supply_with_the_builds_multiplier():
    asked = []

    def supply(skills, skip=(), chance=None, collect=True):
        asked.append(skip)
        return 0.3, ["Sanguine Revelry 0.30/s (hits on a Bleeding boss)"]

    me = SimpleNamespace(build=FakeBuild(), remnant_supply=supply)
    got = a.Assumptions.sanguine_pickups(me, [{"name": "Sanguine Revelry"}])
    assert got[0] == "Sanguine Revelry" and got[1] == pytest.approx(0.6) and got[2] == 9  # (reappearing: x2)
    assert "Sanguine Revelry" not in asked[0] and "Life Remnants" in asked[0]  # (its own Remnants alone)
    assert "R87-1" in got[3]
    assert a.Assumptions.sanguine_pickups(me, [{"name": "Boneshatter"}]) is None


def test_selfless_remnants_sends_them_to_allies():
    build = FakeBuild()
    build.groups = lambda: [{"index": 1, "enabled": True, "gems": [
        {"name": "Sanguine Revelry", "enabled": True}, {"name": "Selfless Remnants", "enabled": True}]}]
    me = SimpleNamespace(build=build, remnant_supply=lambda *x, **k: (0.3, []))
    got = a.Assumptions.sanguine_pickups(me, [{"name": "Sanguine Revelry"}])
    assert got[1] == 0.0 and "allies" in got[3]
