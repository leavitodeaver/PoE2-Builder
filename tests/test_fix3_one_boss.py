"""U287: one boss at a time. What your skills cost is paid beside ONE real boss, its hits and its Ignites, and the worst of them counts
(recovery.worst_boss). Before, Life costs took the boss that hits most often with the Ignites of the worst case, which is no boss. Pure."""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from builder.search import boss_hits, models, objective, recovery
from builder.search.assumptions import Assumptions

QUEEN = "Atziri, the Red Queen"
STATS = {"LifePerSecondCost": 80.0, "LifeCost": 20.0, "LifeRegenRecovery": 400.0, "Life": 1874, "Mana": 767, "EnergyShield": 0,
         "enemySkillTime": 0.51, objective.BOSS_IGNITE_PER_SECOND: 900.0, objective.BOSS_IGNITED_SHARE: 0.88,
         **{f"{t}TakenHit": 300 for t in objective.RECOVERY_DAMAGE_TYPES}}


def _own_ignites(stats):
    """{boss: (its Ignites' damage a second, the share of the fight you burn)}, each at its own hits."""
    out = {}
    for name in recovery.mom_ignite_presets(stats):
        read = recovery.mom_hit_reading(stats, name)[0]
        got = boss_hits.boss_ailments_on_you(read)
        out[name] = (got["ignite"], got["ignited"])
    return out


def _left(stats, ignites, name, pool="Life", income=400.0, cost=20.0):
    """What the casts keep beside boss `name`, worked out whole."""
    read, uses, _, _, _ = recovery.mom_hit_reading(stats, name)
    read = {**read, objective.BOSS_IGNITE_PER_SECOND: ignites[name][0], objective.BOSS_IGNITED_SHARE: ignites[name][1]}
    hit, steady = (recovery.life_drain_parts if pool == "Life" else recovery.mom_drain_parts)(read)
    burn = objective.boss_ignite_taken(read)
    share = ignites[name][1]
    burst = (steady * burn / (burn + objective.own_nonhit_loss(read)), share) if burn > 0 and 0 < share < 1 and steady > 0 else None
    return income - recovery.mom_cost_drain(hit, income, cost, uses, steady, burst=burst)[0]


def test_the_worst_boss_is_worked_out_whole():
    ignites = _own_ignites(STATS)
    assert len(ignites) > 5 and len({round(v[1], 3) for v in ignites.values()}) > 2  # (each boss burns you its own share)
    left = {name: _left(STATS, ignites, name) for name in ignites}
    worst = recovery.worst_boss(STATS, ignites, "Life", 400.0, 20.0)
    assert left[worst] == pytest.approx(min(left.values()))
    # a boss that hits seldom but burns you to the bone is the worst one, if so it is
    slow = next(n for n in ignites if n != worst)
    assert recovery.worst_boss(STATS, {**ignites, slow: (5000.0, 1.0)}, "Life", 400.0, 20.0) == slow


def test_mana_takes_its_worst_boss_with_its_own_ignites_too():
    stats = {**STATS, "sharedMindOverMatter": 40}
    ignites = _own_ignites(stats)
    left = {name: _left(stats, ignites, name, "Mana", 300.0, 45.0) for name in ignites}
    assert left[recovery.worst_boss(stats, ignites, "Mana", 300.0, 45.0)] == pytest.approx(min(left.values()))


def test_one_boss_asked_for_or_the_switch_off(monkeypatch):
    assert recovery.worst_boss({**STATS, "_boss": "Olroth, Origin of the Fall"}, {}, "Life", 400.0, 20.0) is None
    monkeypatch.setattr(recovery, "ONE_BOSS", False)
    assert recovery.worst_boss(STATS, {}, "Life", 400.0, 20.0) is None


def _pace(stats, **build):
    made = SimpleNamespace(stats=stats, call=lambda method, **kw: {"lines": []}, **build)
    mods, notes = Assumptions.mana_cap(SimpleNamespace(build=made), models.Skill("Spark", group=1), {})
    return (1 + mods[0]["value"] / 100 if mods else 1.0), notes, made


def test_life_costs_pay_beside_one_boss(monkeypatch):
    ignites = _own_ignites(STATS)
    pace, notes, build = _pace(STATS, boss_ignite_headline=ignites)
    worst = recovery.worst_boss(STATS, ignites, "Life", 400.0, 20.0)
    assert build.pays_life and pace == pytest.approx(min(1.0, max(_left(STATS, ignites, worst), 0.0) / 80.0), abs=1e-3)
    assert pace == 1.0 or any(worst in str(n) for n in notes)
    monkeypatch.setattr(recovery, "ONE_BOSS", False)
    assert _pace(STATS)[0] < pace  # (before: the worst case's Ignites, 900 a second for 88 % of the fight, beside another boss's hits)


def test_it_costs_little_time():
    ignites = _own_ignites(STATS)
    began = time.perf_counter()
    for _ in range(20):
        recovery.worst_boss(STATS, ignites, "Life", 400.0, 20.0)
    assert (time.perf_counter() - began) / 20 < 0.05
