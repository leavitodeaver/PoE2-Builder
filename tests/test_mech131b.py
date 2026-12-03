"""MECH131: the other groups' hits in the Incision chain (conditions.INCISION_OTHERS)."""
from __future__ import annotations

from builder.search import conditions
from builder.search.conditions import incision_state

MAIN = {"Speed": 2.0, "HitChance": 100.0, "_main_types": {"Attack"}, "BleedChancePerHit": 0.0}


def test_a_side_incision_skill_gives_the_main_stacks():
    """SYNERGY1's gap: a Bleed main beside a side Attack carrying Incision read 0 stacks."""
    side = [{"name": "Spear Throw", "hits": 1.0, "per_hit": 1, "attack": True, "bleed": 0.0}]
    assert incision_state([], dict(MAIN)) == (0.0, 0.0, "")
    avg, consumed, how = incision_state([], {**MAIN, "_incision_others": side})
    assert avg > 0.5 and consumed > 0 and "Spear Throw 1.00 hits/s adding 100% x 1" in how


def test_side_hits_that_bleed_remove_the_mains_stacks():
    own = {**MAIN, "_incision_per_hit": 1}
    alone, _, _ = incision_state([], own)
    bleeder = [{"name": "Rake", "hits": 4.0, "per_hit": 0, "attack": True, "bleed": 0.5}]
    shared, _, how = incision_state([], {**own, "_incision_others": bleeder})
    assert shared < alone and "Rake" in how


def test_attack_hit_lines_reach_side_attacks_only():
    lines = ["50% chance for Attack Hits to apply Incision"]
    spell = [{"name": "Spark", "hits": 3.0, "per_hit": 0, "attack": False, "bleed": 0.0}]
    attack = [{"name": "Spear Throw", "hits": 3.0, "per_hit": 0, "attack": True, "bleed": 0.0}]
    caster = {**MAIN, "_main_types": {"Spell"}}
    assert incision_state(lines, {**caster, "_incision_others": spell})[0] == 0.0
    assert incision_state(lines, {**caster, "_incision_others": attack})[0] > 1.0


def test_the_switch_off_is_the_main_alone(monkeypatch):
    own = {**MAIN, "_incision_per_hit": 1}
    side = [{"name": "Rake", "hits": 4.0, "per_hit": 2, "attack": True, "bleed": 0.5}]
    monkeypatch.setattr(conditions, "INCISION_OTHERS", False)
    assert incision_state([], {**own, "_incision_others": side}) == incision_state([], own)
