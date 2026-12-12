"""R10 MAP1 (THE USER's 12 Dec card: mapping requests read monster PACKS at the build's own clear speed, for everything,
the defence floors included): builder/search/packs.py. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.request import constraints
from builder.search import boss_hits, bosses, objective, packs, recovery

TYPES = objective.RECOVERY_DAMAGE_TYPES
BASE = {recovery.MAPPING_KEY: 80.0, "enemySkillTime": 0.51, "AreaOfEffectRadius": 25, "Speed": 2.0,
        "EffectiveMovementSpeedMod": 1.3, "Life": 3000, **{f"{t}TakenHit": 1500.0 for t in TYPES}}


def with_dps(dps: float, **more) -> dict:
    return packs.with_map_packs({**BASE, "CombinedDPS": float(dps), **more})


def test_the_constants_are_the_1_0_exports():
    assert packs.RARITY_LIFE == {"Normal": 1.0, "Magic": 2.48, "Rare": 8.0}  # (Mods MonsterMagic2 / MonsterRare2)
    assert sum(packs.RARITY_SHARES.values()) == pytest.approx(1.0)
    assert packs.PACK_MONSTERS == 5.0 and packs.MONSTER_HIT_EVERY == 1.44
    shares = packs.mix()[0]  # (the default juice: a tier-15 Waystone + 3 tablets)
    mix = sum(shares[r] * packs.RARITY_LIFE[r] for r in shares)
    assert packs.monster_life(80) == pytest.approx(packs._life_table(str(
        __import__("builder.pob.data10", fromlist=["x"]).pob_data_file("Misc.lua")))[79] * 1.20 * mix)
    assert packs.monster_life(95) == packs.monster_life(80)  # (the level cap: 1.0's top map level)


def test_not_a_mapping_request_or_no_damage_is_unchanged():
    plain = {k: v for k, v in BASE.items() if k != recovery.MAPPING_KEY}
    assert packs.with_map_packs({**plain, "CombinedDPS": 1e5}) == {**plain, "CombinedDPS": 1e5}
    assert packs.APPLIED not in packs.with_map_packs(dict(BASE))  # (no damage: no clear to read)
    once = with_dps(1e5)
    assert packs.with_map_packs(once) is once  # (applied once)


def test_every_type_in_one_hit_and_boss_taken_reads_the_packs():
    read = with_dps(1e5)
    reading = read[packs.APPLIED]
    taken, landed, _ = objective.boss_taken(read)
    assert landed == pytest.approx(reading["landed"])
    given = boss_hits.mean_hits(boss_hits.boss_name(read))
    hits = {k: v * packs.JUICE[packs.DEFAULT_JUICE][3] for k, v in recovery.mapping_hits(80).items()}  # (juice damage)
    weights = boss_hits.taken_weights(read)
    shares = boss_hits.type_shares(boss_hits.boss_name(read))
    # (AUDIT91 A67-232: the whole hit is the SUM of the types, never their average)
    whole = sum(1500.0 * hits[t] / given[t] * weights[t] / shares[t] for t in TYPES if shares[t] > 0 and given[t] > 0)
    assert sum(taken.values()) / landed == pytest.approx(whole, rel=1e-6)
    assert boss_hits.shares(read) == (0.0, 0.0)  # (no unavoidable share read for map monsters)


def test_faster_clear_fewer_hits_more_kills():
    slow, fast = with_dps(2e4)[packs.APPLIED], with_dps(2e6)[packs.APPLIED]
    assert fast["kills"] > slow["kills"] > 0
    assert fast["landed"] < slow["landed"]
    assert fast["fight"] < slow["fight"]
    # (a pack: (N + reached) / 2 monsters on you while it lives, each at its own pace, none between packs)
    r = with_dps(2e5)[packs.APPLIED]
    share = r["fight"] / (r["fight"] + r["travel"])
    assert r["raw"] == pytest.approx(r["on_you"] / packs.MONSTER_HIT_EVERY * share)
    whole = packs.exposure(r["size"], r["targets"], r["fight"], 0.0)
    late = packs.exposure(r["size"], r["targets"], r["fight"], packs.APPROACH_S)
    assert r["on_you"] == pytest.approx((packs.RANGED_SHARE * whole + (1 - packs.RANGED_SHARE) * late) / r["fight"])
    assert r["on_you"] < r["size"]  # (only a share of the pack hits at once: THE USER, 12 Dec)


def test_evade_and_block_roll_as_pob_and_the_floors_see_it():
    open_, guarded = with_dps(1e5), with_dps(1e5, EvadeChance=50, EffectiveBlockChance=50)
    assert guarded[packs.APPLIED]["landed"] == pytest.approx(open_[packs.APPLIED]["landed"] * 0.25)
    assert objective.boss_taken(guarded)[1] == pytest.approx(guarded[packs.APPLIED]["landed"])
    prepared = objective.Objective.prepare({**BASE, "CombinedDPS": 1e5})  # (every score and floor reads the packs)
    assert packs.APPLIED in prepared and "BossRecoveryPercent" in prepared


def test_mind_over_matter_reads_the_same_packs():
    stats = {**BASE, "CombinedDPS": 1e5, "sharedMindOverMatter": 30}
    read, landed, defence, how, preset = recovery.mom_hit_reading(stats)
    assert preset == recovery.MAPPING_PRESET and how.startswith("map packs")
    assert landed == defence == pytest.approx(packs.with_map_packs(stats)[packs.APPLIED]["landed"])
    prepared = packs.with_map_packs(stats)
    assert recovery.mom_hit_reading(prepared)[1] == pytest.approx(landed)  # (already rewritten: read as it is)


def test_one_monster_profile_reads_the_whole_hit(monkeypatch):
    monkeypatch.setattr(packs, "MAP_PACKS", False)
    stats = {**BASE, "CombinedDPS": 1e5}
    read, landed, _, how = recovery.mapping_hit_reading(stats)
    assert "MAPPING profile" in how
    taken = objective.boss_taken(read)[0]
    given = boss_hits.mean_hits(boss_hits.boss_name(stats))
    shares = boss_hits.type_shares(boss_hits.boss_name(stats))
    weights = boss_hits.taken_weights(read)
    hits = recovery.mapping_hits(80)
    whole = sum(1500.0 * hits[t] / given[t] * weights[t] / shares[t] for t in TYPES if shares[t] > 0 and given[t] > 0)
    assert sum(taken.values()) / objective.boss_taken(read)[1] == pytest.approx(whole, rel=1e-6)  # (was a fifth)


def test_the_survive_floor_is_one_map_monsters_hit():
    mapping = SimpleNamespace(boss=None, objective="mapping", level=90)
    boss = SimpleNamespace(boss=None, objective="boss", level=90)
    floors = constraints.survive_floors(mapping)
    whole = sum(v for t, v in recovery.mapping_hits(80).items() if t != "Chaos")
    n = packs.burst_count()
    burst = (packs.RARE_HIT_MULT + n - 1) * whole * packs.JUICE[packs.DEFAULT_JUICE][3]
    assert n >= 2  # (THE USER: "Several hits + Rare mods")
    assert floors[constraints.DamageType("fire")] == round(burst)
    assert floors[constraints.DamageType("chaos")] == round(burst / 2.5)
    plain = constraints.survive_floors(SimpleNamespace(boss=None, objective="mapping", level=90, map_juice="plain"))
    assert plain[constraints.DamageType("fire")] < floors[constraints.DamageType("fire")]
    assert constraints.survive_floors(boss) == {constraints.DamageType(t.lower()): round(h)
                                                for t, h in boss_hits.hit_sizes(bosses.DEFAULT).items() if h > 0}
    assert constraints.survive_label(mapping, "fire") == "Survives a map monster's Fire hit"
    assert constraints.survive_label(boss, "fire") == "Survives the boss's Fire hit"
    named = SimpleNamespace(boss="The Bodach", objective="mapping", level=90)
    assert not constraints.mapping_packs(named)


class FakeBuild:
    def __init__(self, mapping: bool, dps: float):
        self.boss_stats = {recovery.MAPPING_KEY: 80.0} if mapping else {}
        self.dps = dps
        self.calls = 0

    def call(self, name, fields=None):
        self.calls += 1
        return {"CombinedDPS": self.dps, "AreaOfEffectRadius": 25, "Speed": 2.0, "EffectiveMovementSpeedMod": 1.3}


def test_kill_stats_reads_the_build_clear_for_mapping_only():
    boss_preset = bosses.kill_stats(bosses.DEFAULT)
    plain = FakeBuild(False, 1e5)
    assert packs.kill_stats(plain, None) == boss_preset and plain.calls == 0
    slow, fast = FakeBuild(True, 2e4), FakeBuild(True, 2e6)
    k_slow, k_fast = packs.kill_stats(slow, None, fresh=True), packs.kill_stats(fast, None, fresh=True)
    assert k_fast[bosses.KILLS_STAT] > k_slow[bosses.KILLS_STAT] > 0
    assert k_fast[bosses.CULLS_STAT] == k_fast[bosses.KILLS_STAT]
    assert k_fast[bosses.ADD_LIFE_STAT] == pytest.approx(packs.monster_life(80))
    calls = fast.calls
    assert packs.kill_stats(fast, None) == k_fast and fast.calls == calls  # (cached until fresh)
    from builder.search import models

    kills = models.kill_rate(k_fast)
    assert kills[0] == pytest.approx(k_fast[bosses.KILLS_STAT]) and kills[2].startswith("map packs")
    assert models.kills_note(kills)[0]["label"] == "Kills while mapping"
    note = packs.note(fast)
    assert note and note["label"].startswith("Mapping") and packs.note(plain) is None


def test_juice_adds_density_and_rarity():
    plain_shares, plain_size, plain_density = packs.mix({packs.JUICE_KEY: "plain"})
    shares, size, density = packs.mix({packs.JUICE_KEY: "t15_3_tablets"})
    assert plain_shares == pytest.approx(packs.RARITY_SHARES) and plain_size == packs.PACK_MONSTERS and plain_density == 1
    assert size > plain_size and density > 1 and shares["Rare"] > plain_shares["Rare"]
    assert packs.juice(None)[0] == packs.DEFAULT_JUICE and packs.juice("nonsense")[0] == packs.DEFAULT_JUICE
    plain = with_dps(2e5, **{packs.JUICE_KEY: "plain"})[packs.APPLIED]
    juiced = with_dps(2e5)[packs.APPLIED]
    assert juiced["size"] > plain["size"] and juiced["travel"] < plain["travel"]
    from builder.request.schema import BuildRequest
    from builder.search import inner

    req = BuildRequest(objective="mapping", level=90)
    assert req.map_juice == "t15_3_tablets"
    assert inner.boss_stats(req)[packs.JUICE_KEY] == "t15_3_tablets"


def test_a_fast_clear_takes_no_melee_hits():
    # (a pack dead before the melee members reach you: only the ranged share's hits)
    r = with_dps(5e7, AreaOfEffectRadius=80, Speed=10.0)[packs.APPLIED]
    assert r["fight"] < packs.APPROACH_S
    assert r["on_you"] == pytest.approx(packs.RANGED_SHARE * packs.exposure(r["size"], r["targets"], r["fight"], 0)
                                        / r["fight"])
