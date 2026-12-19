"""RECHECK1 (11 Dec): the 1.0 export's real rows (builder/data/mods_rows_10.json, data/snapshot-27312575 Mods) replace
items10's guesses for two-hand added damage, maximum Life, martial crit, the belt Flask-charge prefix and the caster
MORE prefixes; 0.5 keeps PoB's pool."""
from __future__ import annotations

import pytest

from builder.search import items10


@pytest.fixture(scope="module")
def item_pool():
    """(FIXUP11, the manager's 18 Dec 01:29 overlay-on decision) RECHECK1's rows replace items10's guesses over PoB's OWN
    0.5 pool (models.pob_data_05); over the approved 1.0 overlay the pool is the export's already and items10 stands
    down (right). So the pool is read under 0.5's rules (no overlay) and the 0.5-data path pinned (_pob_data_05)."""
    import os

    from builder.data import GameData

    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = "0.5"
    try:
        return GameData().mods["Item"]
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    from builder.search import models

    monkeypatch.setattr(models, "POB_DATA_05", True)


def _by_id(rows):
    return {r["id"]: r for r in rows}


def _w(row):
    return dict(zip(row.get("weightKey") or (), row.get("weightVal") or ()))


def test_belt_flask_charge_prefix_is_offered_under_1_0(item_pool, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    item = _by_id(items10.mods_10(item_pool))
    top = item["BeltFlaskChargeGeneration5"]
    assert top["1"] == "Flasks gain (0.57-0.62) charges per Second" and top["type"] == "Prefix" and top["level"] == 75
    assert _w(top)["belt"] == 1
    assert [item[f"BeltFlaskChargeGeneration{n}"]["level"] for n in range(1, 6)] == [1, 16, 32, 55, 75]


def test_caster_more_rows_replace_the_increased_ones(item_pool, monkeypatch):
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    # (MAINFIX1, AUDIT96 403p) RECHECK1's rows over PoB's 0.5 pool (mods_10 steps aside over the 1.0 data overlay, whose
    # rows are the export's own: there MoreSpellDamageOnWeapon1's PoB group is WandMoreSpellDamage, and the increased
    # rows it shares the game's WeaponCasterDamagePrefix family with have weight 0 on wands / staves / foci)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    item = _by_id(items10.mods_10(item_pool))
    assert item["MoreSpellDamageOnWeapon8"]["1"] == "(52-57)% more Spell Damage" and _w(item["MoreSpellDamageOnWeapon8"])["wand"] == 1
    assert item["MoreSpellDamageOnTwoHandWeapon8"]["1"] == "(88-99)% more Spell Damage"
    assert item["MoreSpellDamageOnFocus5"]["1"] == "(20-21)% more Spell Damage"
    hybrid = item["MoreSpellDamageAndManaOnWeapon1"]
    assert (hybrid["1"], hybrid["2"]) == ("(9-10)% more Spell Damage", "+(17-20) to maximum Mana")
    assert item["MoreSpellDamageOnWeapon1"]["group"] == item["SpellDamageOnWeapon1"]["group"]  # (PoB's group name)
    for old in ("SpellDamageOnWeapon6", "SpellDamageOnTwoHandWeapon8", "FireDamagePrefixOnWeapon1"):
        assert not any(item[old]["weightVal"]), old


def test_0_5_pool_untouched(item_pool, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.mods_10(item_pool) is item_pool
    # (FIXUP12, TRAIN187A's 19 Dec FIX REQUEST) the module's pool is read under POE2_RULES=0.5, which turns PoB's 1.0
    # data overlay off (data10.wanted() needs rules10.on()), so it is PoB's own 0.5 rows whatever the overlay setting:
    # no 1.0 belt prefix. (MAINFIX1's '== data10.active()' read the overlay state after the 0.5 fixture had restored
    # the rules, so on main b370a0ec7, where both changes merged, it expected the prefix in a 0.5 pool.)
    assert "BeltFlaskChargeGeneration1" not in _by_id(item_pool)


def test_overlay_is_idempotent_and_leaves_other_pools(item_pool, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    once = items10.mods_10(item_pool)
    twice = items10.mods_10(once)
    assert [r["id"] for r in once] == [r["id"] for r in twice]
    other = [{"id": "SomeJewelRow1", "1": "x"}]
    assert items10.export_rows_overlay_10(other) is other


@pytest.fixture(scope="module")
def all_pools():
    from builder.data import GameData

    try:
        return GameData().mods
    except FileNotFoundError:
        pytest.skip("no game-data dump")


def test_jewel_corruption_desecrated_rows_take_the_1_0_spawn_weights(all_pools, monkeypatch):
    """AUDIT80 A80-7: the rows the notes-based gate missed, by the 1.0 SpawnWeight itself."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    jewel = _by_id(items10.mods_10(all_pools["Jewel"]))
    for gone in ("JewelSpellCriticalDamage", "JewelRadiusSpellCriticalDamage", "JewelShapeshiftSpeed",
                 "JewelRadiusShapeshiftSpeed"):
        assert not any(jewel[gone]["weightVal"]), gone
    dagger = _w(jewel["JewelDaggerDamage"])
    assert dagger == {"intjewel": 1, "jewel": 0}  # (the export's "default" written as PoB's catch-all "jewel")
    assert _w(jewel["JewelCriticalDamage"])["strjewel"] == 1
    des = _by_id(items10.mods_10(all_pools["Desecrated"]))
    assert not any(des["AbyssModJewelPrefixPoisonChanceAndMagnitude"]["weightVal"])
    corr = _by_id(items10.pool_groups_10(all_pools["Corruption"]))
    assert not any(corr["CorruptionLocalChanceToBlind1"]["weightVal"])
    assert _w(corr["CorruptionJewelStrength1"]) == {"jewel": 1}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.pool_groups_10(all_pools["Jewel"]) is all_pools["Jewel"]


def test_tier_rescale_families_are_the_export_rows(item_pool, monkeypatch):
    """1.0.0 lines 1535-1547: the notes' top tiers match the export; the lower tiers are the export's, not x top/old."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    item = _by_id(items10.mods_10(item_pool))
    assert item["SpellDamage6"]["1"] == "(39-45)% increased Spell Damage"
    assert item["SpellDamage5"]["1"] == "(33-38)% increased Spell Damage"
    assert item["DamageWithBows6"]["1"] == "(41-45)% increased Damage with Bow Skills"


def test_crossbow_overrides_follow_the_1_0_weapontypes():
    """RECHECK1: 99 of BASE_OVERRIDES_10's 101 bases match the 1.0 export's WeaponTypes; the two that didn't now do
    (Gemini Crossbow reload 800 ms, the notes said 1.1 s; Runeforged Bombard Crossbow 645 ms = 1.55 APS, reload 750 ms)."""
    assert items10.BASE_OVERRIDES_10["Gemini Crossbow"][1]["ReloadTimeBase"] == 0.8
    assert items10.BASE_OVERRIDES_10["Runeforged Bombard Crossbow"][1] == {"AttackRateBase": 1.55, "ReloadTimeBase": 0.75}


def test_two_more_spell_damage_prefixes_on_one_item_are_summed_under_1_0(monkeypatch):
    """AUDIT81 A80-20: MoreSpellDamageOnWeapon + MoreSpellDamageAndManaOnWeapon both write one stat: the game adds them
    (57 + 28 = 85% more, one line), PoB would multiply two lines (x1.57 x 1.28 = x2.01): summed before PoB sees them."""
    import types

    from builder.search import rares

    monkeypatch.delenv("POE2_RULES", raising=False)
    lines = ["57% more Spell Damage", "28% more Spell Damage", "+45 to maximum Mana", "{crafted}10% more Fire Damage"]
    assert items10.merge_more_lines_10(lines) == ["85% more Spell Damage", "+45 to maximum Mana",
                                                  "{crafted}10% more Fire Damage"]
    assert items10.merge_more_lines_10(["57% more Spell Damage"]) == ["57% more Spell Damage"]
    base = {"name": "Attuned Wand", "implicit": ""}
    a = types.SimpleNamespace(id="MoreSpellDamageOnWeapon8", lines=("57% more Spell Damage",))
    b = types.SimpleNamespace(id="MoreSpellDamageAndManaOnWeapon7", lines=("28% more Spell Damage", "+45 to maximum Mana"))
    text = rares.rare_text("Weapon 1", base, 80, [a, b]).splitlines()
    assert "85% more Spell Damage" in text and sum("more Spell Damage" in x for x in text) == 1
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.merge_more_lines_10(lines) == lines
