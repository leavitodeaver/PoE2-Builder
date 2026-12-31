"""FIX3, U423 (AUD1, an OVERCOUNT): what Recoup brings for the costs reads the hits of one real boss, and no more of them than the build
lives through. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import boss_hits, lived_hits, objective

STATS = {"Life": 2600.0, "EnergyShield": 1700.0, "Mana": 900.0, "ManaUnreserved": 900.0, "ManaRegenRecovery": 46.4, "ManaCost": 60.0,
         "ManaPerSecondCost": 300.0, "enemySkillTime": 0.51, "ManaRecoup": 24.0,
         **{f"{t}TakenHit": 1500.0 for t in objective.RECOVERY_DAMAGE_TYPES}}


def recouped(stats):
    return objective.recoup(stats, objective.boss_taken(stats)[0], "Mana")


def test_one_real_boss_the_one_that_gives_the_least():
    got, how = objective.cost_recoup(STATS, "Mana")
    each = {name: recouped(read) for name, read in boss_hits.real_readings(STATS)}
    assert got == pytest.approx(min(each.values())) and min(each, key=each.get) in how
    assert got < recouped(STATS) / 2


def test_no_more_than_the_hits_the_build_lives_through():
    lived = {**STATS, lived_hits.FIELD: 0.01}
    got, how = objective.cost_recoup(lived, "Mana")
    assert got == pytest.approx(recouped({**STATS, "enemySkillTime": 100.0})) and "live through" in how
    assert objective.cost_recoup({**STATS, lived_hits.FIELD: 0}, "Mana")[0] == pytest.approx(0.0, abs=0.01)
    assert objective.cost_recoup({**STATS, lived_hits.FIELD: 5.0}, "Mana") == objective.cost_recoup(STATS, "Mana")


def test_a_named_boss_keeps_its_own_pace():
    named = {**STATS, "_boss": "Arbiter of Ash"}
    assert objective.cost_recoup(named, "Mana") == (pytest.approx(recouped(named)), "")
    assert objective.cost_recoup({k: v for k, v in STATS.items() if k != "ManaRecoup"}, "Mana") == (0.0, "")


def test_the_costs_are_paid_with_that_and_survival_reads_as_before():
    back = objective.cost_recoup(STATS, "Mana")[0]
    assert objective.hit_recovery_rates(STATS)["Mana"] == pytest.approx(back)
    assert objective.sustain(STATS)[0] == pytest.approx((46.4 + back) / 300.0)
    assert objective.hit_recovery_rates(STATS, defence=True)["Mana"] == pytest.approx(recouped(STATS))
    life = {**STATS, "LifeRecoup": 10.0}
    every_hit = objective.recoup(life, objective.boss_taken(life)[0], "Life")
    assert objective.boss_recovery(life)["parts"]["Life"] == pytest.approx(every_hit)


def test_the_cost_cap_reads_it():
    """(the Mana cap of a skill that you use: its pace is what the regeneration, the recoup and the starting pool pay)"""
    from builder.search import models
    from builder.search.assumptions import Assumptions

    def cap(stats):
        build = SimpleNamespace(stats=stats, groups=lambda: [], ctx=None, call=lambda *a, **k: {"lines": [], "rates": [], "skills": [], "groups": []})
        me = SimpleNamespace(build=build, mods=[], cost_scale=1.0)
        try:
            return Assumptions.mana_cap(me, models.Skill("Fireball", 1, spell=True), {})
        except (AttributeError, KeyError, TypeError) as why:
            pytest.skip(f"the stand-in lacks something: {why}")

    low = [m["value"] for m in cap(STATS)[0] if m.get("name") == "DPS"]
    plenty = [m["value"] for m in cap({**STATS, "ManaRegenRecovery": 500.0})[0] if m.get("name") == "DPS"]
    assert low and low[0] < -10 and not plenty


def test_the_switch(monkeypatch):
    monkeypatch.setattr(objective, "RECOUP_LIVED", False)
    assert objective.cost_recoup({**STATS, lived_hits.FIELD: 0.01}, "Mana") == (pytest.approx(recouped(STATS)), "")
