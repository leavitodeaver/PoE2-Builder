"""R10 MODEL13 (the manager 11 Dec 10:43, GGG4's trace POE2T20474-20476, an OVERCOUNT): the Mana cost cap takes the
boss's hits Mind over Matter puts on Mana off the Mana that pays costs (recovery.mom_mana_drain). Pure."""
from __future__ import annotations

import pytest

from builder.search import models, objective, recovery


@pytest.fixture(autouse=True)
def _defence_cadence(monkeypatch):
    """(R10 MODEL22) these figures are the drain's mechanics at the defence cadence (objective.boss_taken); the cap's
    headline landed hits (recovery.mom_hit_reading) are tests/test_model22_mom_headline_hits.py's."""
    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)


def _stats(mom: float, **extra) -> dict:
    stats = {"ManaPerSecondCost": 1000.0, "ManaRegenRecovery": 1500.0, "sharedMindOverMatter": mom,
             "enemySkillTime": 1.0, "PhysicalTakenHit": 400.0, "Life": 1000.0, "Mana": 2000.0}
    stats.update(extra)
    return stats


def test_the_drain_is_mind_over_matters_share_of_what_passes_energy_shield():
    stats = _stats(100)
    taken = sum(objective.boss_taken(stats)[0].values())
    drain, how = recovery.mom_mana_drain(stats)
    assert taken > 0 and drain == pytest.approx(taken) and "Mind over Matter" in how
    assert recovery.mom_mana_drain(_stats(40))[0] == pytest.approx(0.4 * taken)
    assert recovery.mom_mana_drain(_stats(0)) == (0.0, "")


def test_life_flows_reads_the_same_after_the_refactor():
    stats = _stats(40)
    back, hit_life, cost, steady, parts = recovery.life_flows(stats)
    to_life, spill = recovery.past_energy_shield(stats)
    assert hit_life == pytest.approx((to_life + spill) * 0.6)
    assert hit_life + recovery.mom_mana_drain(stats)[0] == pytest.approx(to_life + spill)


def test_the_cost_cap_counts_the_mana_the_hits_take():
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    def fake(stats):
        build = SimpleNamespace(stats=stats, call=lambda method, **kw: {"lines": []})
        return SimpleNamespace(build=build)

    main = models.Skill("Comet", group=1, spell=True, triggered=True)
    assert Assumptions.mana_cap(fake(_stats(0)), main, {})[0] == []  # (1500 regen pays 1000 of costs: no cut)
    assert Assumptions.mana_cap(fake(_stats(0, PhysicalTakenHit=2500.0)), main, {})[0] == []  # (no MoM: no cut)
    stats = _stats(100, PhysicalTakenHit=2500.0)
    drain = recovery.mom_mana_drain(stats)[0]
    assert 500 < drain < 1500, drain  # (the hits leave less than the 1000 of costs: the cap binds)
    mods, notes = Assumptions.mana_cap(fake(stats), main, {})
    assert mods, notes
    expected = (1500.0 - drain) / 1000.0
    assert 1 + mods[0]["value"] / 100 == pytest.approx(max(expected, 0.0), abs=1e-3), (mods, drain)
    assert any("Mind over Matter" in str(n) for n in notes)
