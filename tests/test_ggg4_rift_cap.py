"""GGG4 (the manager 10:12; bt10 probes POE2T20474 / 20475): Temporal Rift's reset gives back at most one full pool a use.
bt10 (Chronomancer Comet, Mind over Matter 100%): the boss's hits drained ~3,111 Mana/s from a 1,405 Mana pool and the
model refunded 78% of the net 3,189/s (2,494 Mana/s, 2,501 ES/s) on a 5.12 s cooldown, lifting Comet's Mana cap (DPS
851 -> 2,330). Pure."""
from __future__ import annotations

import pytest

from builder.search import boss_hits, objective, recovery


def _bt10(monkeypatch):
    monkeypatch.setattr(recovery, "life_flows", lambda stats: (0.0, 0.0, 0.0, 0.0, []))  # (CI: no Life flows)
    hits = {t: 0.0 for t in objective.RECOVERY_DAMAGE_TYPES} | {"Fire": 3111.2}  # (every type: recoup reads each)
    monkeypatch.setattr(objective, "boss_taken", lambda stats: (hits, 0.5, 0.0))
    monkeypatch.setattr(recovery, "refill_rate", lambda stats, pool="Mana": (43.6, "") if pool == "Mana" else (0.0, ""))
    monkeypatch.setattr(objective, "es_recharge", lambda stats, hits: (0.0, 0.0))


def test_a_use_gives_back_at_most_the_whole_pool(monkeypatch):
    _bt10(monkeypatch)
    uses = 1 / 5.12
    stats = {"ManaPerSecondCost": 121.6, "sharedMindOverMatter": 100, "Mana": 1405, "ManaUnreserved": 1405,
             "EnergyShield": 1749, "Life": 1}
    income = recovery.Income()
    recovery.rift_income(income, stats, uses, "on its 5.12 s cooldown")
    assert income.rates["ManaRiftRecovery"] == pytest.approx(uses * 1405)  # (274/s, not 0.78 x 3,189 = 2,494)
    assert income.rates["EnergyShieldRiftRecovery"] == pytest.approx(uses * 1749)  # (342/s, not 2,501)


def test_a_drain_within_the_pool_is_not_capped(monkeypatch):
    """A drain the pool can hold over the 4 s window keeps the old share (the cap only binds beyond the pool)."""
    _bt10(monkeypatch)
    monkeypatch.setattr(objective, "boss_taken", lambda stats: ({"Fire": 0.0}, 0.5, 0.0))
    uses = 1 / 5.12
    income = recovery.Income()
    recovery.rift_income(income, {"ManaPerSecondCost": 121.6, "Mana": 1405, "EnergyShield": 0}, uses, "cooldown")
    assert income.rates["ManaRiftRecovery"] == pytest.approx(min(1.0, 4 * uses) * (121.6 - 43.6))  # (61/s, as before)


def test_no_pool_size_read_means_no_ceiling(monkeypatch):
    _bt10(monkeypatch)
    income = recovery.Income()
    recovery.rift_income(income, {"ManaPerSecondCost": 121.6, "sharedMindOverMatter": 100}, 0.2, "pressed")
    assert income.rates["ManaRiftRecovery"] == pytest.approx(0.8 * (121.6 + 3111.2 - 43.6))  # (as before the cap)


def test_mind_over_matter_drains_only_what_passes_energy_shield(monkeypatch):
    """(GGG5; MODEL14's note via the manager 11:12) the refund's Mana drain reads recovery.mom_mana_drain: Mind over
    Matter takes Mana only from the hits past Energy Shield. An Energy Shield whose recovery refills every hit leaves no
    MoM drain, so only the costs' net loss comes back (before: MoM x all 3,111/s of hits, capped at the pool)."""
    _bt10(monkeypatch)
    uses = 1 / 5.12
    es_fields, _ = objective.RECOVERY_POOLS["EnergyShield"]
    stats = {"ManaPerSecondCost": 121.6, "sharedMindOverMatter": 100, "Mana": 1405, "ManaUnreserved": 1405,
             "EnergyShield": 1749, "Life": 1, es_fields[0]: 5000.0}
    # (MISSING8, U100) each hit takes at most the pool off Energy Shield: 1,749 of it doesn't hold these hits, whatever its
    # recovery, and the rest goes on to Mana (before: 0, as if a full Energy Shield could be refilled past its maximum)
    held = 0.5 * boss_hits.taken_weights(stats)["Fire"] * 1749
    assert recovery.mom_mana_drain(stats)[0] == pytest.approx(3111.2 - held)
    stats["EnergyShield"] = 30000  # (a pool that holds a whole hit, refilled between hits)
    assert recovery.mom_mana_drain(stats)[0] == pytest.approx(0.0)
    income = recovery.Income()
    recovery.rift_income(income, stats, uses, "on its 5.12 s cooldown")
    assert income.rates["ManaRiftRecovery"] == pytest.approx(min(1.0, 4 * uses) * (121.6 - 43.6))
    # (half the hits bypass Energy Shield: MoM takes those, the same reading Assumptions.mana_cap uses on model10)
    stats["FireEnergyShieldBypass"] = 50
    assert recovery.mom_mana_drain(stats)[0] == pytest.approx(3111.2 / 2)
