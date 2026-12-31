"""ITEMS24 (17 Dec 2026): a unique's upgraded copy on a weapon base name the 1.0 game holds as several rows is offered once
per row its own recipes make (base_variants.weapon_row_copies), each carrying the whole row as LedgerWeaponBase lines that
the bridge (installLedgerWeaponBase) turns into the item's own base row. Before, PoB scored every copy on its kept (last)
row: Mjolner's Lightning 85-403 row was never offered (an UNDERCOUNT). Pure."""
from __future__ import annotations

import re

import pytest

from builder.search import base_variants, items10

TORMENT = ("Mjolner\nTorment Club\nBase Variant: Regular Base\nBase Variant: Runemastered\nSelected Base Variant: 1\n"
           "{base:2}Runemastered Torment Club\n{base:1}Torment Club\nImplicits: 1\n"
           "{range:0.5}Grants Skill: Level (1-20) Thundergod's Wrath\n{range:0.5}(250-350)% increased Physical Damage")
BASES = {"Torment Club", "Runemastered Torment Club"}


def _weapon_lines(raw: str) -> dict:
    return {m.group(1): float(m.group(2)) for m in re.finditer(r"^LedgerWeaponBase:(\w+) ([\d.]+)$", raw, re.M)}


def test_every_mjolner_row_is_offered(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    copies = base_variants.offered_copies({"name": "Mjolner", "raw": TORMENT}, BASES)
    assert [c["row_id"] for c in copies] == [f"FourOneHandMace13VerisiumUnique{i}" for i in (4, 5, 6)]
    lightning, chain, kept = copies
    assert _weapon_lines(lightning["raw"]) == {"LightningMin": 85, "LightningMax": 403, "CritChanceBase": 5,
                                               "AttackRateBase": 1.45, "Range": 13}
    assert "Implicits: 2\n{range:0.5}(40-60)% increased Lightning Damage\n" in lightning["raw"]
    assert "(50-100)% chance for Lightning Skills to Chain an additional time" in chain["raw"]
    assert _weapon_lines(chain["raw"])["PhysicalMax"] == 73
    assert kept["raw"].endswith("(250-350)% increased Physical Damage")  # (PoB's kept row: the text as it is)
    assert "Implicits: 1\n" in kept["raw"] and "LedgerWeaponBase" not in kept["raw"]
    assert all(c["anvil"] and "at random" in c["price_note"] for c in copies)  # (FIX1, U329: not the player's pick)
    assert lightning["row"].startswith("Lightning 85-403")


def test_olrovasara_gets_its_own_rows_not_mjolners(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = TORMENT.replace("Mjolner", "Olrovasara", 1).replace("Implicits: 1\n{range:0.5}Grants Skill: Level (1-20) "
                                                              "Thundergod's Wrath\n", "Implicits: 0\n")
    copies = base_variants.offered_copies({"name": "Olrovasara", "raw": raw}, BASES)
    assert [c["row_id"] for c in copies] == [f"FourOneHandMace13VerisiumUnique{i}" for i in (1, 2, 3)]
    assert _weapon_lines(copies[0]["raw"])["ColdMax"] == 209
    assert "Implicits: 1\n100% of Lightning Damage Converted to Cold Damage\n" in copies[0]["raw"]


def test_a_kept_implicit_the_row_lacks_is_removed(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = ("Quill Rain\nShortbow\nBase Variant: Regular Base\nBase Variant: Runeforged\nSelected Base Variant: 1\n"
           "{base:1}Shortbow\n{base:2}Runeforged Shortbow\nImplicits: 1\n"
           "{base:2}Projectiles have 50% chance for an additional Projectile when Forking\n100% increased Attack Speed")
    plain, forking = base_variants.offered_copies({"name": "Quill Rain", "raw": raw}, {"Shortbow", "Runeforged Shortbow"})
    assert "Implicits: 0\n100% increased Attack Speed" in plain["raw"] and "Forking" not in plain["raw"]
    assert _weapon_lines(plain["raw"]) == {"PhysicalMin": 30, "PhysicalMax": 56, "CritChanceBase": 5,
                                           "AttackRateBase": 1.25, "Range": 120}
    assert forking["raw"] == base_variants.select(raw, 2)


def test_under_0_5_nothing_changes(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    copies = base_variants.offered_copies({"name": "Mjolner", "raw": TORMENT}, BASES)
    assert len(copies) == 1 and "row" not in copies[0]


def test_every_named_copy_offers_each_of_its_rows(monkeypatch):
    """Each WEAPON_ROW_COPIES_10 unique gets exactly the rows whose recipe_unique names it."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    for unique, base in items10.WEAPON_ROW_COPIES_10.items():
        rows = items10.weapon_rows_10(base)
        mine = [i for i, r in rows.items() if r.get("recipe_unique") == unique]
        assert mine, unique
        raw = (f"{unique}\nX\nBase Variant: Regular Base\nBase Variant: Runemastered\nSelected Base Variant: 1\n"
               f"{{base:2}}{base}\nImplicits: 0\nfoo")
        copies = base_variants.offered_copies({"name": unique, "raw": raw}, {base})
        assert [c["row_id"] for c in copies] == mine, unique


def test_the_bridge_reads_the_lines():
    from pathlib import Path

    lua = (Path(base_variants.__file__).resolve().parents[2] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert "function bridge.installLedgerWeaponBase()" in lua
    assert "bridge.installLedgerWeaponBase()  --" in lua
    assert '"^LedgerWeaponBase:(%u%a+)%s+(%-?[%d%.]+)$"' in lua


def test_master_at_arms_reads_the_rows_own_rate():
    from types import SimpleNamespace

    from builder.preview import master_at_arms

    item = SimpleNamespace(base="Runemastered Aberrant Sledge", raw="x\nLedgerWeaponBase:AttackRateBase 1\nfoo")
    assert master_at_arms.weapon_base_rate(SimpleNamespace(equipped={"Weapon 1": item})) == 1.0


def test_item_text_shows_the_rows_numbers(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    from builder.data import GameData
    from builder.request.itemtext import parse

    try:
        data = GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    raw = ("Rarity: UNIQUE\nMjolner\nRunemastered Torment Club\nImplicits: 1\n(40-60)% increased Lightning Damage\n"
           "(10-20)% increased Attack Speed\nLedgerWeaponBase:LightningMin 85\nLedgerWeaponBase:LightningMax 403\n"
           "LedgerWeaponBase:CritChanceBase 5\nLedgerWeaponBase:AttackRateBase 1.45\nLedgerWeaponBase:Range 13")
    item = parse(raw, data)
    props = {p["name"]: p["value"] for p in item.properties}
    assert props.get("Lightning Damage (base)") == "85-403" and "Physical Damage" not in props
    assert props.get("Attacks per Second") == "1.45"
    assert not any("LedgerWeaponBase" in m.text for m in item.mods if hasattr(m, "text"))
