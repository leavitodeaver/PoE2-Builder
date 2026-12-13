"""R10 MAP3 (the manager 12 Dec 17:20 (1)): the Culling models on a mapping request read the MAP MONSTERS (packs.cull_target:
the map's Life-weighted threshold, one Life bar, an average monster's Life: each monster its own Cull window), not the
pinnacle's last bar. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, boss_hits, bosses, conditions, packs, recovery

MAPPING = {recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"}


def fake_build(stats):
    return SimpleNamespace(boss_stats=dict(stats), objective=SimpleNamespace(whole_scales={}, cull_scale=1.0,
                                                                             whole=lambda: 1.0),
                           ctx=SimpleNamespace(request=SimpleNamespace(boss=None), gems={}))


def test_the_target_is_the_map_monster_on_mapping_only(monkeypatch):
    got = packs.cull_target(fake_build(MAPPING))
    assert got["threshold"] == pytest.approx(packs.map_cull("t15_3_tablets") / 100)
    assert got["bars"] == 1.0 and got["pool"] == pytest.approx(packs.monster_life(80, MAPPING)) and got["pool"] > 0
    assert got["hit_every"] == packs.MONSTER_HIT_EVERY and "map monsters" in got["how"]
    assert got["pool"] < conditions.boss_pool(bosses.DEFAULT) / 100  # (a map monster, not a pinnacle)
    assert packs.cull_target(fake_build({"_boss": bosses.DEFAULT})) is None
    monkeypatch.setattr(packs, "MAP_ENEMY", False)
    assert packs.cull_target(fake_build(MAPPING)) is None


def test_murderous_intent_reads_each_monsters_window(monkeypatch):
    """On a map, a build that kills a monster in less than one Empowered gap saves little (the monster's fight is short);
    a slow one saves the map's large threshold. Either way it is the map monster's numbers, not the pinnacle's."""
    build = fake_build(MAPPING)
    a = assumptions.Assumptions(build)
    target = packs.cull_target(build)
    for dps in (target["pool"] * 0.2, target["pool"] * 20):
        build.objective.whole_scales.clear()
        monkeypatch.setattr(a, "empowered_uses", lambda stats: (0.5, "two-second gap"))
        rows = a.empowered_cull(bosses.DEFAULT, {}, dps, 0.0, {"inc": 1.0})
        share, _ = conditions.empowered_cull_saving(target["threshold"], target["pool"], dps, 0.5)
        want = share / (1 - share)
        assert "map monsters" in rows[0]["label"] and "fight per monster" in rows[0]["basis"]
        assert build.objective.whole_scales.get(assumptions.models.MURDEROUS_INTENT, 1.0) == pytest.approx(
            1 + want if want > 0 else 1.0)
    boss = fake_build({"_boss": bosses.DEFAULT})
    b = assumptions.Assumptions(boss)
    monkeypatch.setattr(b, "empowered_uses", lambda stats: (0.5, "two-second gap"))
    rows = b.empowered_cull(bosses.DEFAULT, {}, 10_000.0, 0.0, {"inc": 1.0})
    assert bosses.DEFAULT in rows[0]["label"] and "map monsters" not in rows[0]["basis"]


def test_block_cull_waits_on_the_blocked_monsters_own_hits(monkeypatch):
    build = fake_build(MAPPING)
    a = assumptions.Assumptions(build)
    monkeypatch.setattr(boss_hits, "block_share", lambda stats: 0.5)
    target = packs.cull_target(build)
    dps = target["pool"] / 4.0  # (a 4 s monster fight)
    rows = a.cull_on_block(bosses.DEFAULT, {"_boss": bosses.DEFAULT}, dps, 0.0, {"inc": 1.0}, False)
    share, _ = conditions.block_cull_saving(target["threshold"], target["pool"], dps, 0.5 / packs.MONSTER_HIT_EVERY)
    assert share > 0 and "map monsters" in rows[0]["label"] and "map monster's own pace" in rows[0]["basis"]
    assert build.objective.whole_scales["Enemies are Culled on Block"] == pytest.approx(1 + share / (1 - share))


def test_lightning_warps_ground_window_is_the_map_threshold():
    build = fake_build(MAPPING)
    c = conditions.Conditions(build, "Lightning Warp")
    got = c.ground_feed([], {}, set())
    assert got["share"] == pytest.approx(packs.map_cull("t15_3_tablets") / 100) and "map monster" in got["how"]
    boss = conditions.Conditions(fake_build({"_boss": bosses.DEFAULT}), "Lightning Warp").ground_feed([], {}, set())
    assert boss["share"] == pytest.approx(bosses.cull_threshold(bosses.DEFAULT) / 100)


# --- Frozen Spite on a mapping request: kills beside a living pack member (packs.near_kills)
class KillBuild:
    def __init__(self, stats, cached):
        self.boss_stats = dict(stats)
        setattr(self, packs.KILLS_CACHE, cached)


def test_frozen_spite_reads_kills_beside_a_living_pack_member():
    cached = {bosses.KILLS_STAT: 2.0, bosses.ADD_LIFE_STAT: 5000.0, "_map_kills_how": "x", "_map_targets": 2.0,
              "_map_size": 8.0}
    rate, life, how = packs.near_kills(KillBuild(MAPPING, cached))
    assert rate == pytest.approx(2.0 * (1 - 2 / 8)) and life == 5000.0 and how.startswith("map packs")
    whole = {**cached, "_map_targets": 8.0}
    assert packs.near_kills(KillBuild(MAPPING, whole))[0] == 0.0  # (one use reaches the whole pack: no one beside)
    assert packs.near_kills(KillBuild({"_boss": bosses.DEFAULT}, cached)) is None
    rows = assumptions.models.frozen_spite_model(rate, life, 0.5, how, 20.0)
    assert "map monsters" in rows[0]["label"]
    assert assumptions.models.frozen_spite_dps(rate, life, 0.5, 20.0) == pytest.approx(1.5 * 500 * 0.5 * 0.8)
    zero = assumptions.models.frozen_spite_model(0.0, life, 0.5, how)
    assert zero[0]["value"] == "0" and "whole pack" in zero[0]["basis"]


# --- Stun / Freeze / Electrocute / Pin buildup against map monsters (packs.poise_scale through bosses.threshold_scale)
def test_the_buildup_scale_reads_the_map_monsters_poise(monkeypatch):
    plain, juiced = packs.map_poise("plain"), packs.map_poise("t15_3_tablets")
    assert packs.POISE_COLUMN < plain < juiced < packs.POISE_COLUMN * packs.POISE_RARITY["Rare"]
    assert bosses.threshold_scale(MAPPING) == pytest.approx(100 / juiced)
    assert bosses.threshold_scale({"_boss": bosses.DEFAULT}) == pytest.approx(
        bosses.POB_POISE / bosses.of({"_boss": bosses.DEFAULT}).poise)  # (a boss request: unchanged)
    monkeypatch.setattr(packs, "MAP_ENEMY", False)
    assert bosses.threshold_scale(MAPPING) == pytest.approx(bosses.threshold_scale({}))


def test_dazed_stats_carry_the_mapping_keys(monkeypatch):
    class B:
        boss_stats = dict(MAPPING)
        daze_magnitude = 0.0

        def call(self, name, **kw):
            return {"input": {}}
    monkeypatch.setattr(assumptions.models, "main_stun_set", lambda build: False)
    monkeypatch.setattr(assumptions.models, "dazed_share", lambda build: 0.0)
    got = assumptions.models.dazed_stats(B())
    assert got[recovery.MAPPING_KEY] == 80.0 and got[packs.JUICE_KEY] == "t15_3_tablets"
    B.boss_stats = {"_boss": bosses.DEFAULT}
    assert recovery.MAPPING_KEY not in assumptions.models.dazed_stats(B())


# --- (the manager 17:20 (2)) "when hit" reads on mapping requests: the packs' pace
from tests.test_map2_enemy import SEEN  # noqa: E402


def test_benefit_time_reads_the_packs_when_the_stats_carry_the_mapping_key():
    mapped = {**SEEN, **MAPPING}
    want = packs.with_map_packs(mapped)["enemySkillTime"]
    assert bosses.benefit_skill_time(mapped) == pytest.approx(want) and want != SEEN["enemySkillTime"]
    assert bosses.benefit_skill_time(dict(SEEN)) >= SEEN["enemySkillTime"]  # (no key: the pinnacle's, as before)


def test_when_hit_view_drops_the_requests_default_boss_on_mapping():
    class B:
        boss_stats = dict(MAPPING)

        def call(self, *_a, **_k):
            return {}
    got = packs.when_hit_view(B(), {**SEEN, "_boss": bosses.DEFAULT})
    assert got.get(packs.APPLIED) and "_boss" not in got
    B.boss_stats = {"_boss": bosses.DEFAULT}
    same = {**SEEN, "_boss": bosses.DEFAULT}
    assert packs.when_hit_view(B(), same) is same


# --- (the manager 17:43) the map Heavy Stun OVERCOUNT: each map monster its own bar, a map monster's stun length
STUN = {"HeavyStunBuildupAvg": 2.0, "Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "PhysicalHitAverage": 100.0}


def test_a_map_monster_that_dies_before_its_bar_fills_is_never_heavy_stunned():
    from builder.search import models

    slow = models.heavy_stun_rate({**STUN, **MAPPING, packs.ALIVE_KEY: 1000.0})
    fast = models.heavy_stun_rate({**STUN, **MAPPING, packs.ALIVE_KEY: 0.5})
    boss = models.heavy_stun_rate(dict(STUN))
    assert fast[0] == 0.0 and "dies first" in fast[1]
    assert slow[0] > 0 and "MAP MONSTERS" in slow[1]
    assert boss[0] > 0 and "MAP MONSTERS" not in boss[1]  # (a boss request: unchanged)
    # (no alive time read: the long-bar reading, as before, at the map's buildup and stun length)
    assert models.heavy_stun_rate({**STUN, **MAPPING})[0] > 0


def test_stun_cycles_and_the_map_stun_length():
    assert packs.stun_cycles(1.0, 2.0, 2.5, 5.0) == 0.0
    assert packs.stun_cycles(3.0, 1.0, 2.5, 5.0) == 1.0
    assert packs.stun_cycles(20.0, 1.0, 2.5, 5.0) == pytest.approx(1 + 16.5 / 5)
    each, how = bosses.heavy_stun_seconds(dict(MAPPING))
    assert each == pytest.approx(packs.MAP_HEAVY_STUN_S) and "map monster" in how
    assert bosses.heavy_stun_seconds({})[0] == bosses.of({}).heavy_stun_s  # (the boss's, unchanged)
    assert bosses.heavy_stun_base(MAPPING) == packs.MAP_HEAVY_STUN_S
    assert 0.40 < packs.map_primed("t15_3_tablets") < 0.60


def test_the_heavy_stunned_share_reads_the_monsters_life():
    from builder.search import models

    share, how = models.heavy_stunned_share({**STUN, **MAPPING, packs.ALIVE_KEY: 300.0})
    rate = models.heavy_stun_rate({**STUN, **MAPPING, packs.ALIVE_KEY: 300.0})[0]
    assert share == pytest.approx(min(1.0, packs.MAP_HEAVY_STUN_S * rate)) and 0 < share < 1
    assert models.heavy_stunned_share({**STUN, **MAPPING, packs.ALIVE_KEY: 0.2})[0] == 0.0


def test_monster_alive_reads_the_builds_damage():
    class B:
        boss_stats = dict(MAPPING)
        stats = {"CombinedDPS": 50_000.0}
    alive = packs.monster_alive(B())
    assert alive == pytest.approx(packs.monster_life(80, MAPPING) / 50_000.0)
    B.boss_stats = {"_boss": bosses.DEFAULT}
    assert packs.monster_alive(B()) is None


# --- the same per-monster window for Freeze / Electrocute / Pin, and the keys the Conditions resolver now carries
FREEZE = {"FreezeBuildupAvg": 10.0, "Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0}


def test_a_map_monster_that_dies_before_its_freeze_bar_fills_is_never_frozen():
    from builder.search import models

    boss = models._immobilised_share(dict(FREEZE), "Freeze")
    long = models._immobilised_share({**FREEZE, **MAPPING, packs.ALIVE_KEY: 1000.0}, "Freeze")
    short = models._immobilised_share({**FREEZE, **MAPPING, packs.ALIVE_KEY: 0.3}, "Freeze")
    assert boss[0] > 0 and "MAP MONSTERS" not in boss[1]
    assert short[0] == 0.0 and "dies first" in short[1]
    assert 0 < long[0] <= 1 and "MAP MONSTERS" in long[1]


def test_map_keys_carry_the_level_juice_and_life():
    class B:
        boss_stats = dict(MAPPING)
        stats = {"CombinedDPS": 50_000.0}
    got = assumptions.models.map_keys(B())
    assert got[recovery.MAPPING_KEY] == 80.0 and got[packs.JUICE_KEY] == "t15_3_tablets"
    assert got[packs.ALIVE_KEY] == pytest.approx(packs.monster_alive(B()))
    B.boss_stats = {"_boss": bosses.DEFAULT}
    assert assumptions.models.map_keys(B()) == {}


def test_a_magic_monsters_one_mod_is_a_suffix_only_part_of_the_time(monkeypatch):
    """(the manager 18:08 (b)) 40 prefixes / 29 suffixes in the 1.0 monster pool, one draw: a suffix 29 / 69."""
    assert packs.MAGIC_SUFFIX_SHARE == pytest.approx(29 / 69)
    now = packs.map_resists(80, "plain")
    monkeypatch.setattr(packs, "MAGIC_SUFFIX_SHARE", 1.0)  # (MAP2's reading: always a suffix)
    always = packs.map_resists(80, "plain")
    for typ in ("Fire", "Cold", "Lightning"):
        assert now[typ] < always[typ]
