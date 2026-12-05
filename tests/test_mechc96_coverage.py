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


# --- Waistgate "either slot" (flasks.flask_pool / slot_pool / pool_slots / pool_slot) ---

from types import SimpleNamespace  # noqa: E402

from builder.search import flasks  # noqa: E402

LIFE = "Rarity: MAGIC\nConcentrated Life Flask of the Opportunist\n--------\nRecovers 10% of Life Flask charges"
MANA = "Rarity: UNIQUE\nLavianga's Spirits\nUltimate Mana Flask\n--------\nRecovery from your Life Flasks is doubled"
PLAIN_LIFE = "Rarity: NORMAL\nUltimate Life Flask"
CHARM = "Rarity: MAGIC\nRuby Charm of the Wild\n--------\nUsed when you take Fire damage from a Hit"


def test_flask_pool_reads_the_base_not_mod_lines():
    assert flasks.flask_pool(LIFE) == "Life"
    assert flasks.flask_pool(MANA) == "Mana"  # (its mod line names Life Flasks: not the base)
    assert flasks.flask_pool(PLAIN_LIFE) == "Life"
    assert flasks.flask_pool(CHARM) is None and flasks.flask_pool(None) is None and flasks.flask_pool("") is None


def _old_slot_pool(slot):
    return flasks.FLASK_SLOTS.get(slot)


def _old_pool_slot(pool):
    return next((k for k, v in flasks.FLASK_SLOTS.items() if v == pool), None)


@pytest.mark.parametrize("equipped", [
    {},
    {"Flask 1": SimpleNamespace(name="L", raw=LIFE)},
    {"Flask 2": SimpleNamespace(name="M", raw=MANA)},
    {"Flask 1": SimpleNamespace(name="L", raw=PLAIN_LIFE), "Flask 2": SimpleNamespace(name="M", raw=MANA),
     "Charm 1": SimpleNamespace(name="C", raw=CHARM)},
])
def test_without_waistgate_every_reader_gets_the_old_answer(equipped):
    # PoB lets only a Life flask into Flask 1 and a Mana flask into Flask 2: the base always agrees with the slot
    for slot in [*flasks.FLASK_SLOTS, *flasks.CHARM_SLOTS, "Belt"]:
        raw = getattr(equipped.get(slot), "raw", None)
        assert flasks.slot_pool(slot, raw) == _old_slot_pool(slot) == flasks.slot_pool(slot)
    for pool in ("Life", "Mana"):
        assert flasks.pool_slot(equipped, pool) == _old_pool_slot(pool)
        assert flasks.pool_slots(equipped, pool) == [_old_pool_slot(pool)]


def test_with_waistgate_two_life_flasks_and_a_mana_flask_in_flask_1():
    two_life = {"Flask 1": SimpleNamespace(name="A", raw=LIFE), "Flask 2": SimpleNamespace(name="B", raw=PLAIN_LIFE)}
    assert flasks.slot_pool("Flask 2", PLAIN_LIFE) == "Life"
    assert flasks.pool_slots(two_life, "Life") == ["Flask 1", "Flask 2"]
    assert flasks.pool_slots(two_life, "Mana") == ["Flask 2"]  # (no Mana flask: the default slot, which holds none of it)
    swapped = {"Flask 1": SimpleNamespace(name="M", raw=MANA), "Flask 2": SimpleNamespace(name="L", raw=LIFE)}
    assert flasks.pool_slot(swapped, "Mana") == "Flask 1" and flasks.pool_slot(swapped, "Life") == "Flask 2"
