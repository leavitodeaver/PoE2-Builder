"""U438: what the boss's hits fill reads one real boss's own size, share and pace, a map its monsters' own hit.
U439: the Guided Freezing and Tempest Shrines hit the boss by how far you stand from it."""
import pytest

from builder.search import boss_hits, bosses, models, packs, recovery

WARD = models.Skill("Iron Ward", group=1, cast_time=1.0, level_stats={models.STORE_CAP: 22886, models.STORE_GAIN: 480})


def worst(armour=0.0, flat=0.0, **more):
    hit = boss_hits.mean_hits(bosses.DEFAULT)["Physical"]
    cut = min(100 * armour / (armour + 10 * hit) + flat, 90.0)
    return {"_boss": bosses.DEFAULT, "enemySkillTime": bosses.defence_hit_every(bosses.DEFAULT), "PhysicalEnemyDamage": hit, "Armour": armour,
            "PhysicalDamageReduction": cut, "PhysicalDamageReductionMax": 90.0, "BasePhysicalDamageReductionWhenHit": flat, **more}


def own_fill(name, stats, armour):
    """What `name` alone fills a second, from its own tables."""
    hit = boss_hits.mean_hits(name)["Physical"]
    read = next(s for n, s in boss_hits.real_readings(stats) if n == name)
    return 4.8 * hit * armour / (armour + 10 * hit) * boss_hits.type_shares(name)["Physical"] * boss_hits.gain_hits(read)[0]


def test_iron_ward_on_the_worst_case_fills_as_the_slowest_real_boss_fills_it():
    stats = worst(armour=10000.0)
    store = models.iron_ward_store(WARD, stats)
    fills = {n: own_fill(n, stats, 10000.0) for n in bosses.REAL}
    assert store.fill == pytest.approx(min(fills.values()), rel=1e-6) and store.who == min(fills, key=fills.get)
    assert store.hit == pytest.approx(boss_hits.mean_hits(store.who)["Physical"])
    # before: the Vessel's hit and the average share at the slowest boss's pace, over twice as much
    mixed = 4.8 * stats["PhysicalEnemyDamage"] * stats["PhysicalDamageReduction"] / 100 * boss_hits.type_shares(bosses.DEFAULT)["Physical"]
    assert mixed * boss_hits.gain_hits(stats)[0] > 2 * store.fill
    _, notes = models.iron_ward_model([WARD], stats)
    assert store.who in notes[0]["basis"] and "fill it slowest" in notes[0]["basis"]


def test_iron_wards_lines_follow_the_armour_at_that_bosss_hit():
    stats = worst(armour=10000.0)
    mods, _ = models.iron_ward_model([WARD], stats)
    by_stat = {m["stat"]: m for m in mods if m.get("stat")}
    more = by_stat["Armour"]
    factor = 1 + (more["scale"] * 10200.0 + more["base"]) / 100
    assert factor == pytest.approx(models.iron_ward_store(WARD, worst(armour=10200.0)).fill / models.iron_ward_store(WARD, stats).fill, rel=2e-3)


def test_a_named_boss_reads_as_before_and_the_switch(monkeypatch):
    named = {**worst(armour=10000.0), "_boss": "Arbiter of Ash"}
    now = models.iron_ward_store(WARD, named)
    general = models.iron_ward_store(WARD, worst(armour=10000.0))
    monkeypatch.setattr(boss_hits, "GAIN_HIT_SIZES", False)
    assert now.fill == pytest.approx(models.iron_ward_store(WARD, named).fill)
    assert models.iron_ward_store(WARD, worst(armour=10000.0)).fill > 2 * general.fill


def test_armour_does_more_against_a_smaller_hit_and_flat_reduction_the_same():
    stats = worst(armour=10000.0, flat=5.0)
    hit = stats["PhysicalEnemyDamage"]
    assert boss_hits.physical_prevented(stats) == pytest.approx(stats["PhysicalDamageReduction"] / 100)
    for ratio in (0.2, 0.58, 1.5):
        assert boss_hits.physical_prevented(stats, ratio) == pytest.approx(10000 / (10000 + 10 * hit * ratio) + 0.05)
    assert boss_hits.physical_prevented(worst(armour=1e6), 0.2) == pytest.approx(0.9)  # (the cap)
    assert boss_hits.physical_prevented(worst(), 0.2) == 0.0


def test_a_maps_packs_hit_for_their_own_size():
    stats = {**worst(armour=2000.0), recovery.MAPPING_KEY: 82, "_map_hit_every": 0.5}
    size = packs.map_hit_sizes(stats)["Physical"]
    assert 50 < size < 300  # (a level 82 monster's part, not a pinnacle boss's 1,477)
    (who, ratio, share, landed), = boss_hits.gain_rows(stats, "Physical")
    assert who == "a map monster" and share == 1.0 and ratio == pytest.approx(size / stats["PhysicalEnemyDamage"])
    store = models.iron_ward_store(WARD, stats)
    assert store.hit == pytest.approx(size) and store.hits == pytest.approx(landed)
    assert store.reduction == pytest.approx(100 * 2000 / (2000 + 10 * size))
    assert packs.map_hit_sizes(worst()) == {}


def test_prevented_damage_is_the_least_a_real_boss_gives():
    stats = worst(armour=10000.0)
    rate, how = boss_hits.prevented_rate(stats, "Physical", lambda r: 1477.0 * r * boss_hits.physical_prevented(stats, r))
    assert 4.8 * rate == pytest.approx(models.iron_ward_store(WARD, stats).fill, rel=1e-3) and "worst case" in how
    # a boss with no Fire hit gives a Fire gain nothing (AUDIT29 A29-1: a gain counts the lowest real boss)
    assert boss_hits.prevented_rate(stats, "Fire", lambda r: 1000.0 * r)[0] == 0.0
    ash = {**stats, "_boss": "Arbiter of Ash"}
    rate, how = boss_hits.prevented_rate(ash, "Fire", lambda r: 1000.0 * r)
    assert rate == pytest.approx(1000.0 * boss_hits.type_shares("Arbiter of Ash")["Fire"] * boss_hits.gain_hits(ash)[0]) and "worst" not in how


FREEZING, TEMPEST = ["Grants effect of Guided Freezing Shrine"], ["Grants effect of Guided Tempest Shrine"]


def dps(texts, metres):
    return models.added_total(models.guided_tempest_freezing_model(texts, 90, {"Cold": 0.0, "Lightning": 0.0}, metres=metres)[0])


def test_the_guided_shrines_reach_the_boss_by_your_distance(monkeypatch):
    shard, bolt = models.shrine_hit(models.FREEZING_EFFECTIVENESS, 90), models.shrine_hit(models.TEMPEST_EFFECTIVENESS, 90)
    for metres, shards, bolts in ((None, 2.0, 1.0), (1.5, 2.0, 1.0), (2.0, 2.0, 1.0), (4.0, 1.0, 0.65), (5.0, 0.8, 0.52)):
        assert dps(FREEZING, metres) == pytest.approx(shard * shards, abs=0.02)
        assert dps(TEMPEST, metres) == pytest.approx(bolt * bolts, abs=0.02)
    _, notes = models.guided_tempest_freezing_model(FREEZING, 90, None, metres=5.0)
    assert "from 5 m away (2 in melee)" in notes[0]["basis"] and "in melee range" in notes[0]["play"]
    monkeypatch.setattr(models, "SHRINE_DISTANCE", False)
    assert dps(FREEZING, 5.0) == pytest.approx(shard * 2.0, abs=0.02)
