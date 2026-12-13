"""R10 MODEL22 (the manager 12 Dec 11:14 (a) / 11:56 (1)): a mapping request's Mind over Matter drain reads the MAPPING
damage profile (recovery.mapping_hit_reading: PoB's own non-boss enemy from the game's monster damage table at the
request's level, one monster at PoB's 0.7 s), never the pinnacle boss's hits. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner, objective, recovery

STATS = {"sharedMindOverMatter": 32, "Life": 1874, "Mana": 767, "ManaRegenRecovery": 41.4, "EnergyShield": 0,
         "enemySkillTime": 0.51, **{f"{t}TakenHit": 1500 for t in objective.RECOVERY_DAMAGE_TYPES}}


def test_the_profile_is_pobs_non_boss_enemy_from_the_monster_damage_table():
    hits = recovery.mapping_hits(80)
    assert hits["Physical"] == pytest.approx(333.78 * 1.5 / 4.40, rel=1e-4)  # (monsterDamageTable[80], PoB's "None")
    assert hits["Chaos"] == pytest.approx(hits["Fire"] / 2.5)
    assert recovery.mapping_hits(95) == recovery.mapping_hits(80)  # (1.0 MapTiers: tier 16 = area level 80)
    assert recovery.mapping_hits(60)["Cold"] < hits["Cold"]


def test_a_mapping_request_reads_the_profile_not_the_pinnacle():
    stats = {**STATS, recovery.MAPPING_KEY: 85.0}
    read, landed, defence, how, preset = recovery.mom_hit_reading(stats)
    assert preset == recovery.MAPPING_PRESET and "MAPPING" in how
    assert landed == pytest.approx(1 / 0.7, rel=1e-6)  # (no evade / block here, no Slows: one hit every 0.7 s)
    assert objective.boss_taken(read)[1] == pytest.approx(landed)
    assert recovery.mom_drain_parts(read)[0] < recovery.mom_drain_parts(STATS)[0] / 3
    assert recovery.mom_ignite_presets(stats) == [recovery.MAPPING_PRESET]
    assert 0 < recovery.mapping_ignite_scale(stats) < 1


def test_the_switch_and_the_request(monkeypatch):
    stats = {**STATS, recovery.MAPPING_KEY: 85.0}
    monkeypatch.setattr(recovery, "MOM_MAPPING_PROFILE", False)
    assert recovery.mom_hit_reading(stats)[4] != recovery.MAPPING_PRESET
    assert inner.boss_stats(SimpleNamespace(boss=None, objective="mapping", level=95)) == {}
    monkeypatch.setattr(recovery, "MOM_MAPPING_PROFILE", True)
    # (R10 MAP1 pass 2: the request's map juice rides beside the level, packs.JUICE_KEY)
    assert inner.boss_stats(SimpleNamespace(boss=None, objective="mapping", level=95))[recovery.MAPPING_KEY] == 80.0
    assert inner.boss_stats(SimpleNamespace(boss=None, objective="boss", level=95)) == {}
    assert inner.boss_stats(SimpleNamespace(boss="The Bodach", objective="mapping", level=95)) == {"_boss": "The Bodach"}


def test_a_mapping_hit_carries_all_five_types_at_once():
    """(R10 MODEL23, AUDIT91 A67-232, back on model10 through the mom21 port: map-1's fix) PoB's enemy hit carries every
    type at once (CalcDefence 2663), so the profile's hit is each type's whole size, never x 1 / the number of types:
    read at a fifth, a Mind over Matter build looked able to cast more than it can pay."""
    from builder.search import boss_hits

    stats = {**STATS, recovery.MAPPING_KEY: 80.0}
    read = recovery.mapping_hit_reading(stats)[0]
    hits = recovery.mapping_hits(80)
    name = boss_hits.boss_name(stats)
    given, shares = boss_hits.mean_hits(name), boss_hits.type_shares(name)
    for t in objective.RECOVERY_DAMAGE_TYPES:
        if given.get(t, 0) > 0 and shares.get(t, 0) > 0:
            assert read[f"{t}TakenHit"] == pytest.approx(1500 * hits[t] / given[t] / shares[t])
