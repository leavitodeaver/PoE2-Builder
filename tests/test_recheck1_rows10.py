"""RECHECK1 (11 Dec): the 1.0 export's real rows (builder/data/mods_rows_10.json, data/snapshot-27312575 Mods) replace
items10's guesses for two-hand added damage, maximum Life, martial crit, the belt Flask-charge prefix and the caster
MORE prefixes; 0.5 keeps PoB's pool."""
from __future__ import annotations

import pytest

from builder.search import items10


@pytest.fixture(scope="module")
def item_pool():
    from builder.data import GameData

    try:
        return GameData().mods["Item"]
    except FileNotFoundError:
        pytest.skip("no game-data dump")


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
    monkeypatch.delenv("POE2_RULES", raising=False)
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
    assert "BeltFlaskChargeGeneration1" not in _by_id(item_pool)


def test_overlay_is_idempotent_and_leaves_other_pools(item_pool, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    once = items10.mods_10(item_pool)
    twice = items10.mods_10(once)
    assert [r["id"] for r in once] == [r["id"] for r in twice]
    other = [{"id": "SomeJewelRow1", "1": "x"}]
    assert items10.export_rows_overlay_10(other) is other
