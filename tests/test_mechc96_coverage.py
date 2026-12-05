"""MECHC96's coverage models (pure: no PoB engine)."""
from __future__ import annotations

import math

import pytest

from builder.search import boss_hits, recovery


# --- Sorcery Ward (recovery.aegis_*) ---

def test_aegis_delay_by_level():
    assert recovery.aegis_delay(1) == pytest.approx(8.0)
    assert recovery.aegis_delay(20) == pytest.approx(6.1)
    assert recovery.aegis_delay(40) == pytest.approx(4.6)
    assert recovery.aegis_delay(None) == pytest.approx(6.1)


def test_aegis_refills_on_schedule_every_hit():
    # hits 10 s apart, delay 6.1: the barrier is full for every hit; a 500 barrier against 1,000 hits takes half
    assert recovery.aegis_absorbed_share(500, 6.1, 0.1, 1000, "even") == pytest.approx(0.5)
    assert recovery.aegis_absorbed_share(5000, 6.1, 0.1, 1000, "even") == pytest.approx(1.0)


def test_aegis_even_depletes_then_waits_delay():
    # 3,000 barrier, 1,000 hits every 2 s: 3 hits drain it (4 s), it refills 6.1 s later, next hit at the 8 s slot: 12 s
    assert recovery.aegis_absorbed_share(3000, 6.1, 0.5, 1000, "even") == pytest.approx(3000 / (12 * 500))


def test_aegis_never_refills_in_the_fight():
    assert recovery.aegis_absorbed_share(3000, 6.1, 0.5, 1000, "never", fight=60) == pytest.approx(3000 / (500 * 60))


def test_aegis_random_between_bounds_and_limits():
    rnd = recovery.aegis_absorbed_share(3000, 6.1, 0.5, 1000)
    assert recovery.aegis_absorbed_share(3000, 6.1, 0.5, 1000, "never") < rnd < 1
    # very rare hits: nearly every hit meets a full barrier
    assert recovery.aegis_absorbed_share(500, 6.1, 0.001, 1000) == pytest.approx(0.5, rel=1e-2)
    # very frequent hits: one barrier a (drain + delay) cycle
    fast = recovery.aegis_absorbed_share(3000, 6.1, 50, 1000)
    assert fast == pytest.approx(3000 / ((3 / 50 + 6.1) * 50 * 1000), rel=2e-2)
    assert recovery.aegis_absorbed_share(0, 6.1, 0.5, 1000) == 0.0


def _taken():
    return {"Physical": 100.0, "Fire": 200.0, "Cold": 100.0, "Lightning": 100.0, "Chaos": 50.0}


def test_aegis_taken_unchanged_without_barrier():
    assert recovery.aegis_taken({}, _taken(), 1.0) == _taken()


def test_aegis_taken_lowers_only_elements():
    out = recovery.aegis_taken({"sharedElementalAegis": 2000}, _taken(), 1.0)
    assert out["Physical"] == 100 and out["Chaos"] == 50
    weights = boss_hits.type_shares(boss_hits.boss_name({}))
    if sum(weights[t] for t in recovery.AEGIS_ELEMENTS) > 0:
        assert out["Fire"] < 200 and out["Fire"] / 200 == pytest.approx(out["Cold"] / 100)


def test_aegis_taken_ceremonial_ablution_covers_all():
    out = recovery.aegis_taken({"sharedAegis": 2000}, _taken(), 1.0)
    assert out["Physical"] < 100 and out["Chaos"] < 50
