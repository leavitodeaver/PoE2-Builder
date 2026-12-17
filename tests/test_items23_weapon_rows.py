"""ITEMS23 (17 Dec 2026; PARSE14's note): weapon_bases_10.json kept ONE row per base name, so the four 'Runemastered Vampiric
Longsword' rows (Cold 91-152, Physical 45-75 / 55-92 / 28-47) collapsed into the last. Every row is now kept under
"variants" by its BaseItemTypes id; "bases" keeps PoB's kept row (PoB scores items on it). The offered uniques whose upgraded
copy sits on such a base are named in items10.WEAPON_ROW_COPIES_10 (which row each recipe makes: RESEARCH). Pure."""
from __future__ import annotations

import json
import os
import re

import pytest

from builder.search import items10


def _variants() -> dict:
    return json.loads(items10.WEAPON_BASES_10_FILE.read_text(encoding="utf-8"))["variants"]


def test_every_vampiric_longsword_row_is_kept():
    rows = items10.weapon_rows_10("Runemastered Vampiric Longsword")
    assert set(rows) == {f"FourTwoHandSwordVerisium3{c}" for c in "abcd"}
    cold = rows["FourTwoHandSwordVerisium3a"]
    assert (cold["ColdMin"], cold["ColdMax"], cold["CritChanceBase"]) == (91, 152, 7.5)
    assert "Fangs of Agnar inflicts Bleeding" in rows["FourTwoHandSwordVerisium3b"]["implicit"]
    kept = items10.weapon_bases_10()["Runemastered Vampiric Longsword"]  # (PoB's kept row: the last block)
    assert (kept["PhysicalMin"], kept["PhysicalMax"]) == (28, 47)
    assert {k: v for k, v in rows["FourTwoHandSwordVerisium3d"].items() if k not in ("implicit", "recipe_unique")} == kept


def test_one_row_names_have_no_variants():
    assert items10.weapon_rows_10("Vampiric Longsword") == {}
    for name, rows in _variants().items():
        assert len(rows) >= 2 and len({repr(sorted(r.items())) for r in rows.values()}) == len(rows), name


def test_offered_copies_on_multi_row_bases_are_named():
    from builder.data import GameData

    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = "1.0"
    try:
        uniques = GameData().uniques
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before
    names = {n for n in _variants() if n.startswith(("Runeforged", "Runemastered"))}  # (the upgraded copies' bases)
    found = {}
    for u in uniques:
        for n in names:
            if re.search(r"(^|\})" + re.escape(n) + r"$", u["raw"], re.M):
                found[u["name"]] = n
    assert found == items10.WEAPON_ROW_COPIES_10


def test_olrovasara_is_not_scored_on_mjolners_row(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    rows = items10.weapon_rows_10("Runemastered Torment Club")
    assert list(rows.values())[-1]["recipe_unique"] == "Mjolner"  # (PoB's kept row: the last block, Physical 54-91)
    assert not items10.kept_row_is_its_own_10("Olrovasara", "Runemastered Torment Club")
    for unique, base in items10.WEAPON_ROW_COPIES_10.items():
        if unique != "Olrovasara":
            assert items10.kept_row_is_its_own_10(unique, base), unique
    assert items10.kept_row_is_its_own_10("Olrovasara", "Torment Club")  # (a one-row base)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.kept_row_is_its_own_10("Olrovasara", "Runemastered Torment Club")


def test_offered_copies_leave_out_the_wrong_row(monkeypatch):
    from builder.search.base_variants import offered_copies

    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = ("Olrovasara\nTorment Club\nBase Variant: Regular Base\nBase Variant: Runemastered\nSelected Base Variant: 1\n"
           "{base:1}Torment Club\n{base:2}Runemastered Torment Club\nImplicits: 0\nAdds 1 to 2 Lightning Damage")
    bases = {"Torment Club", "Runemastered Torment Club"}
    # (ITEMS24: each copy is now offered once per row its own recipes make, never on Mjolner's kept row)
    olro = offered_copies({"name": "Olrovasara", "raw": raw}, bases)
    assert [c["row_id"][-1] for c in olro] == ["1", "2", "3"] and all("LedgerWeaponBase" in c["raw"] for c in olro)
    mj = offered_copies({"name": "Mjolner", "raw": raw.replace("Olrovasara", "Mjolner", 1)}, bases)
    assert [c["base"] for c in mj] == ["Runemastered Torment Club"] * 3
