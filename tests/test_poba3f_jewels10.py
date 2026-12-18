"""POBA3F (the manager's 10 Dec 11:38 brief; 1.0.0 lines 1525-1528, in no R10 queue): the families 1.0 takes off the
jewel affix pool (items10.POOL_GROUPS_REMOVED_10), by mod group, on the jewel tags only; 0.5 unchanged."""
import pytest

from builder.search import items10


@pytest.fixture(scope="module")
def pools():
    from builder.data import GameData
    from builder.pob import data10

    global POOL_OVERLAY  # (FIXUP11) whether the pools were read over the 1.0 overlay (POE2_RULES=0.5 later turns it off)
    POOL_OVERLAY = data10.active()
    return {k: list(v) for k, v in GameData().mods.items()}


POOL_OVERLAY = False


def _weights(rows, mod_id):
    mod = next(m for m in rows if m["id"] == mod_id)
    return dict(zip(mod.get("weightKey") or (), mod.get("weightVal") or ()))


def _spawning(rows, tags):
    return {m["id"] for m in rows if any(k in tags and v > 0 for k, v in zip(m.get("weightKey") or (), m.get("weightVal") or ()))}


def _rolled_before(gone: set, spawning: set) -> bool:
    """(FIXUP11, the manager's 18 Dec 01:29 overlay-on decision) The raw pool is the PoB data in force (GameData follows
    builder.pob.data10): on PoB's own 0.5 data the families still roll; over the approved 1.0 overlay the pool is 1.0's
    already, so they are gone there too (the export agrees with items10's 1.0 rule). Read by the pools' own data
    (POOL_OVERLAY), not the rules a test sets afterwards."""
    return not gone & spawning if POOL_OVERLAY else gone <= spawning


def test_crit_chance_off_jewels(pools, monkeypatch):
    """1528: "Critical Hit Chance Modifiers can no longer roll on Jewels"."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    jewel = items10.mods_10(pools["Jewel"])
    gone = {"JewelCriticalChance", "JewelAttackCriticalChance", "JewelSpellCriticalChance"}
    assert not gone & _spawning(jewel, items10.JEWEL_TAGS_10)
    assert _rolled_before(gone, _spawning(pools["Jewel"], items10.JEWEL_TAGS_10))  # (0.5's data: they rolled)
    # (RECHECK1: the 1.0 export's Mods weights) the Time-Lost twins and the plain jewels' Minion crit chance are off
    # too; the Time-Lost Minion crit chance stays
    every = items10.JEWEL_TAGS_10 | items10.RADIUS_JEWEL_TAGS_10
    assert not {"JewelRadiusCriticalChance", "JewelRadiusSpellCriticalChance", "JewelRadiusAttackCriticalChance",
                "JewelMinionCriticalChance"} & _spawning(jewel, every)
    assert "JewelRadiusMinionCriticalChance" in _spawning(jewel, items10.RADIUS_JEWEL_TAGS_10)
    # an item row of the same group keeps its weight
    item = items10.mods_10(pools["Item"])
    assert _weights(item, "CriticalStrikeChance3")["helmet"] > 0
    # 0.5: as it is
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert _rolled_before(gone, _spawning(items10.mods_10(pools["Jewel"]), items10.JEWEL_TAGS_10))


def test_weapon_type_attack_speed_off_jewels(pools, monkeypatch):
    """1527: no weapon-type Attack Speed on Jewels; the generic increased Attack Speed stays."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    jewel = items10.mods_10(pools["Jewel"])
    gone = {"JewelBowSpeed", "JewelCrossbowSpeed", "JewelQuarterstaffSpeed", "JewelSpearAttackSpeed"}
    assert _rolled_before(gone, _spawning(pools["Jewel"], items10.JEWEL_TAGS_10))
    assert not gone & _spawning(jewel, items10.JEWEL_TAGS_10)
    assert "JewelAttackSpeed" in _spawning(jewel, items10.JEWEL_TAGS_10)
    # (RECHECK1: the 1.0 export) the Time-Lost weapon-type rows are off too
    assert not {"JewelRadiusBowSpeed", "JewelRadiusCrossbowSpeed", "JewelRadiusQuarterstaffSpeed"} & \
        _spawning(jewel, items10.RADIUS_JEWEL_TAGS_10)
    # the item pool's weapon-type rows untouched
    item = items10.mods_10(pools["Item"])
    spears = {m["id"] for m in pools["Item"] if m.get("group") == "SpearAttackSpeed"}
    weapon_tags = {k for m in pools["Item"] if m["id"] in spears for k in m.get("weightKey") or ()} - {"default"}
    assert spears & _spawning(pools["Item"], weapon_tags) == spears & _spawning(item, weapon_tags)


def test_blind_daze_incision_on_hit_off_jewels(pools, monkeypatch):
    """1526: chance to Blind / Daze / inflict Incision on Hit no longer roll on Jewels; Blind Effect and the crafted
    Melancholy Blind line aren't "on Hit" chance rows and stay."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    jewel = items10.mods_10(pools["Jewel"])
    gone = {"JewelBlindonHit", "JewelDazeBuildup", "JewelIncisionChance"}
    assert _rolled_before(gone, _spawning(pools["Jewel"], items10.JEWEL_TAGS_10))
    assert not gone & _spawning(jewel, items10.JEWEL_TAGS_10)
    assert "JewelBlindEffect" in _spawning(jewel, items10.JEWEL_TAGS_10)
    assert any(m["id"] == "CraftedJewelBlindOnHitWhileRubySapphireSocketed" for m in jewel)
    # (RECHECK1: the 1.0 export) the Time-Lost twins are off too; the Desecrated gloves' Daze row is ITEMS1's (1549)
    assert not {"JewelRadiusBlindonHit", "JewelRadiusDazeBuildup", "JewelRadiusIncisionChance"} & \
        _spawning(jewel, items10.RADIUS_JEWEL_TAGS_10)


def test_bleed_chance_off_jewels_radius_jewels_and_mace_corruption(pools, monkeypatch):
    """1525: Chance to inflict Bleeding on Hit no longer rolls on Jewels, Radius Jewels and Mace Corruption Outcomes
    (rares.corruption_enchants); a sword's corruption still can; "increased Magnitude of Bleeding" stays."""
    from types import SimpleNamespace

    from builder.data import GameData
    from builder.search import rares

    monkeypatch.delenv("POE2_RULES", raising=False)
    jewel = items10.mods_10(pools["Jewel"])
    gone = {"JewelBleedingChance", "JewelRadiusBleedingChance"}
    every = items10.JEWEL_TAGS_10 | items10.RADIUS_JEWEL_TAGS_10
    assert _rolled_before(gone, _spawning(pools["Jewel"], every))
    assert not gone & _spawning(jewel, every)
    assert {"JewelBleedingEffect", "JewelRadiusBleedingEffect"} <= _spawning(jewel, every)
    data = GameData()
    ctx = SimpleNamespace(data=data)
    by_type = {}
    for base in data.bases:
        by_type.setdefault(base.get("type"), base)
    bleed = "CorruptionLocalChanceToBleed1"
    mace, sword = by_type["One Hand Mace"], by_type["One Hand Sword"]
    assert bleed not in {m["id"] for m in rares.corruption_enchants(ctx, mace)}
    # (RECHECK1: the 1.0 export) CorruptionLocalChanceToBleed1 reads 0 on mace, sword, axe and flail alike
    assert bleed not in {m["id"] for m in rares.corruption_enchants(ctx, sword)}
    monkeypatch.setenv("POE2_RULES", "0.5")
    # (FIXUP11: read over the 1.0 overlay, the Corruption pool is 1.0's: 0 there too)
    assert (bleed in {m["id"] for m in rares.corruption_enchants(ctx, mace)}) is not POOL_OVERLAY
    assert _rolled_before(gone, _spawning(items10.mods_10(pools["Jewel"]), every))


def test_weapon_and_skill_type_crit_damage_off_jewels(pools, monkeypatch):
    """1509: weapon- and skill-type-specific critical damage bonus no longer on jewels; the generic one and the items'
    "for Attack Damage" rows (quivers) stay; the radius rows are kept (UNVERIFIED)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    gone = {"JewelSpearCriticalDamage", "JewelAttackCriticalDamage"}
    assert _rolled_before(gone, _spawning(pools["Jewel"], items10.JEWEL_TAGS_10))
    jewel = items10.mods_10(pools["Jewel"])
    assert not gone & _spawning(jewel, items10.JEWEL_TAGS_10)
    assert "JewelCriticalDamage" in _spawning(jewel, items10.JEWEL_TAGS_10)
    # (RECHECK1: the 1.0 export) the radius twins are off too
    assert not {"JewelRadiusSpearCriticalDamage", "JewelRadiusAttackCriticalDamage"} & \
        _spawning(jewel, items10.RADIUS_JEWEL_TAGS_10)
    assert _weights(items10.mods_10(pools["Item"]), "AttackCriticalStrikeMultiplier6")["quiver"] > 0


def test_poison_chance_off_jewels_and_corruption(pools, monkeypatch):
    """1513: Poison Chance no longer from Corruption Implicit Modifiers or Jewels: the jewel row and the weapons' Vaal
    outcome on every tag (rares.corruption_enchants); "Magnitude of Poison" stays; the radius row kept (UNVERIFIED)."""
    from types import SimpleNamespace

    from builder.data import GameData
    from builder.search import rares

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert _rolled_before({"JewelPoisonChance"}, _spawning(pools["Jewel"], items10.JEWEL_TAGS_10))
    jewel = items10.mods_10(pools["Jewel"])
    assert "JewelPoisonChance" not in _spawning(jewel, items10.JEWEL_TAGS_10)
    assert "JewelRadiusPoisonChance" not in _spawning(jewel, items10.RADIUS_JEWEL_TAGS_10)  # (RECHECK1: 1.0 export)
    assert not any(v for v in _weights(items10.pool_groups_10(pools["Corruption"]), "CorruptionLocalChanceToPoison1").values())
    data = GameData()
    ctx = SimpleNamespace(data=data)
    spear = next(b for b in data.bases if b.get("type") == "Spear")
    poison = "CorruptionLocalChanceToPoison1"
    assert poison not in {m["id"] for m in rares.corruption_enchants(ctx, spear)}
    monkeypatch.setenv("POE2_RULES", "0.5")
    # (FIXUP11: read over the 1.0 overlay, the Corruption pool is 1.0's: 0 there too)
    assert (poison in {m["id"] for m in rares.corruption_enchants(ctx, spear)}) is not POOL_OVERLAY


def test_crit_damage_and_crit_ailment_effect_on_all_jewel_types(pools, monkeypatch):
    """1510: increased Critical Damage Bonus and Critical-Hit Ailment effect roll on every plain jewel type (0.5: Sapphire
    only / Emerald + Sapphire); the radius twins as they are (UNVERIFIED)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    jewel = items10.mods_10(pools["Jewel"])
    for mod_id in ("JewelCriticalDamage", "JewelCriticalAilmentEffect"):
        # (FIXUP11) PoB's own 0.5 pool: not on Ruby; over the 1.0 overlay the pool is 1.0's already (Ruby too)
        assert (_weights(pools["Jewel"], mod_id).get("strjewel", 0) > 0) is POOL_OVERLAY
        assert all(_weights(jewel, mod_id)[t] > 0 for t in items10.JEWEL_TAGS_10)
    # (RECHECK1: the 1.0 export) the radius twins roll on every radius jewel type too
    for mod_id in ("JewelRadiusCriticalDamage", "JewelRadiusCriticalAilmentEffect"):
        assert all(_weights(jewel, mod_id).get(t, 0) > 0 for t in items10.RADIUS_JEWEL_TAGS_10)
    monkeypatch.setenv("POE2_RULES", "0.5")
    # (FIXUP11: 0.5's rules leave the pool as read: PoB's own 0.5 pool has no Ruby weight, the 1.0 overlay's has)
    assert (_weights(items10.mods_10(pools["Jewel"]), "JewelCriticalDamage").get("strjewel", 0) > 0) is POOL_OVERLAY
