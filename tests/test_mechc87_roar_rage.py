"""MECHC87: a Ferocious Roar is a Rage source in MECH-C's Rage model (conditions.ROAR_RAGE's note), so its Rage meets
the build's spenders, and models.roar_model's damage line reads that count."""
from __future__ import annotations

import pytest

from builder.search import conditions as c
from builder.search import models as m

BASE = {"MaximumRage": 30, "_main_types": {"Melee", "Attack"}, "_main_skill": "Furious Slam", "Speed": 1.0,
        "HitChance": 100}
ROAR = [("Ferocious Roar", 1 / 8, 40.0, "40 Rage a roar")]


def held(spend: dict) -> tuple[float, dict | None, str]:
    stats = {**BASE, "_roar_rage": ROAR, "_rage_spend": spend}
    got = c.rage_held([], stats)
    return got[0], stats.get("_rage_paid"), got[1]


def test_the_roar_alone_is_held_with_the_boss_hits_pausing_its_loss():
    alone, paid, how = held({})
    # (roar_model's own reading, the loss never paused: 25.0; the boss's landed hits pause it here)
    assert alone > m.rage_average(40, 30, 8.0) and alone <= 30 and paid is None
    assert "Ferocious Roar" in how and "30 of it kept under the maximum" in how


def test_spenders_take_the_roars_rage_and_pay_only_what_comes():
    alone = held({})[0]
    some, paid, _ = held({"Furious Slam": 2.0})
    assert some < alone and paid["share"] == pytest.approx(1.0)
    # (asking 10/s against 30 Rage every 8 s: 3.75/s paid, none held)
    none, paid, _ = held({"Furious Slam": 10.0})
    assert none == 0 and paid["share"] == pytest.approx(3.75 / 10) and paid["paid"] == pytest.approx(3.75)


def test_roar_model_reads_the_rage_models_count_where_it_is_published():
    roar = m.Skill(m.FEROCIOUS_ROAR, group=1, cast_time=1.0, cooldown=8.0, level_stats={m.ROAR_RAGE_STAT: 200})
    main = m.Skill("Furious Slam", group=2, attack=True, melee=True)
    old, _ = m.roar_model([roar, main], {"Rage": 0, "MaximumRage": 0, "_texts": []}, main)
    new, notes = m.roar_model([roar, main], {"Rage": 0, "MaximumRage": 0, "_texts": [], "_rage_held": (13.0, "b")},
                              main)
    assert new[0]["line"] == "1% more Attack Damage" and new[0]["scale"] == 13.0
    # (no count published: the roar alone; MECHR59: once a cast + cooldown, 1.0 line 854)
    assert old[0]["scale"] == pytest.approx(m.rage_average(40, 30, 9.0), abs=0.01)
    assert "MECHC87" in notes[0]["basis"]
    # (0 when the spenders take it all: still the model's count, not the roar alone)
    zero, _ = m.roar_model([roar, main], {"Rage": 0, "MaximumRage": 0, "_texts": [], "_rage_held": (0.0, "b")}, main)
    assert zero[0]["scale"] == 0


def test_a_roar_whose_talisman_is_on_the_weapon_swap_is_used_from_it():
    # (MECHC89: ea626b4bac wears its Talisman on Weapon 1 Swap; the bridge marks the roar wrongWeapon (active set only))
    roar = m.Skill(m.FEROCIOUS_ROAR, group=1, cast_time=1.1, cooldown=8.0, wrong_weapon=True)
    slam = m.Skill("Supercharged Slam", group=2, attack=True, melee=True)
    assert m.roar([roar, slam]) == (None, False)  # (the old reading, kept for callers that pass no swap)
    assert m.roar([roar, slam], {"Two Hand Mace"}) == (None, False)  # (no Talisman on the swap: none)
    assert m.roar([roar, slam], {m.ROAR_WEAPON}) == (roar, False)
