"""R10 MODEL16 (AUDIT82 A67-163, the manager 11 Dec 17:12): the Mana cost cap and objective.boss_recovery spend Mind
over Matter's Mana in ONE order (the drain first, the casts from what is left: the cap's), through the one shared
recovery.mom_mana_drain. Pure."""
from __future__ import annotations

import pytest

from builder.search import objective, recovery


@pytest.fixture(autouse=True)
def _defence_cadence(monkeypatch):
    """(R10 MODEL22) these figures are the drain's mechanics at the defence cadence (objective.boss_taken); the cap's
    headline landed hits (recovery.mom_hit_reading) are tests/test_model22_mom_headline_hits.py's."""
    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)


def _stats(**extra) -> dict:
    # no Energy Shield, MoM 100%: every landed hit is the drain (boss_taken's landed share of PhysicalTakenHit)
    stats = {"ManaRegenRecovery": 100.0, "ManaPerSecondCost": 95.0, "sharedMindOverMatter": 100.0,
             "enemySkillTime": 1.0, "PhysicalTakenHit": 50.0, "Life": 1000.0, "Mana": 2000.0, "EnergyShield": 0.0}
    stats.update(extra)
    return stats


def test_the_audits_example_the_cap_binds_and_survival_counts_the_whole_drain():
    stats = _stats()
    drain = recovery.mom_mana_drain(stats)[0]
    assert drain == pytest.approx(sum(objective.boss_taken(stats)[0].values()))
    # the cap (MoM first) lets the casts have 100 - drain of their 95: that share is published as COST_CAP_PAID
    paid_share = (100.0 - drain) / 95.0
    assert 0 < paid_share < 1
    part = objective.boss_recovery({**stats, objective.COST_CAP_PAID: paid_share}, rows=False)["parts"]["Mana"]
    assert part == pytest.approx(drain)  # (survival counts the whole drain covered: the casts got only what was left)
    # the old reading (no share published: the full cost first): Mana covers only 100 - 95 of the drain
    old = objective.boss_recovery(stats, rows=False)["parts"]["Mana"]
    assert old == pytest.approx(5.0) and old < part


def test_a_cap_of_zero_pays_no_cast_so_the_whole_income_meets_the_drain():
    stats = _stats(PhysicalTakenHit=500.0)  # (the drain past the whole income: the cap lets no cast through)
    part = objective.boss_recovery({**stats, objective.COST_CAP_PAID: 0.0}, rows=False)["parts"]["Mana"]
    assert part == pytest.approx(100.0)


def test_cost_paid_takes_the_totem_share_placing_and_the_cap():
    stats = {"ManaPerSecondCost": 60.0, objective.MAIN_COST_SHARE: 0.5, objective.TOTEM_PLACING_MANA: 10.0,
             objective.COST_CAP_PAID: 0.5, "LifePerSecondCost": 20.0}
    assert objective.cost_paid(stats, "Mana") == pytest.approx((60.0 * 0.5 + 10.0) * 0.5)
    assert objective.cost_paid(stats, "Life") == pytest.approx(20.0 * 0.5 * 0.5)
    assert objective.cost_paid({"ManaPerSecondCost": 60.0}, "Mana") == 60.0  # (nothing published: the full cost)
    assert objective.cost_paid(stats, "EnergyShield") == 0.0


def test_the_drain_holds_the_degen_as_survival_reads_it():
    stats = _stats(TotalBuildDegen=30.0)
    drain = recovery.mom_mana_drain(stats)[0]
    assert drain == pytest.approx(sum(objective.boss_taken(stats)[0].values()) + 30.0)
    part = objective.boss_recovery({**stats, objective.COST_CAP_PAID: 0.0}, rows=False)["parts"]["Mana"]
    assert part == pytest.approx(min(drain, 100.0))


def test_the_cap_publishes_its_paid_share_and_survival_then_counts_the_whole_drain():
    """End to end (pure): Assumptions.mana_cap's cut (MoM first) is published as build.cost_cap_paid (Build.added_stats:
    COST_CAP_PAID), and boss_recovery with it covers the whole drain, as the cap paid it."""
    from types import SimpleNamespace

    from builder.search import models
    from builder.search.assumptions import Assumptions

    stats = {"ManaPerSecondCost": 1000.0, "ManaRegenRecovery": 1500.0, "sharedMindOverMatter": 100.0,
             "enemySkillTime": 1.0, "PhysicalTakenHit": 2500.0, "Life": 1000.0, "Mana": 2000.0}
    build = SimpleNamespace(stats=stats, call=lambda method, **kw: {"lines": []})
    main = models.Skill("Comet", group=1, spell=True, triggered=True)
    mods, _ = Assumptions.mana_cap(SimpleNamespace(build=build), main, {})
    scale = 1 + mods[0]["value"] / 100
    assert 0 < scale < 1 and build.cost_cap_paid == pytest.approx(scale, abs=1e-3)  # (the mod rounds)
    drain = recovery.mom_mana_drain(stats)[0]
    part = objective.boss_recovery({**stats, objective.COST_CAP_PAID: build.cost_cap_paid}, rows=False)["parts"]["Mana"]
    assert part == pytest.approx(drain, rel=1e-3)
    assert objective.boss_recovery(stats, rows=False)["parts"]["Mana"] < part  # (the old order: the cost first)
