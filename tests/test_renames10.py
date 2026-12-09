"""The 1.0 rename alias table (builder/renames10.py, builder/data/renames_1_0.yaml; R10 REL1)."""
import json
from pathlib import Path

from builder import renames10

ROOT = Path(__file__).resolve().parents[1]


def test_lookup_both_ways_and_current(monkeypatch):
    assert renames10.new_name("Mirage Archer") == "Projected Mirage"          # 1.0.0 line 1062
    assert renames10.old_name("Find Weakness") == "Ambush"                    # 1.0.0 line 1171
    assert renames10.new_name("ambush support") == "Find Weakness"            # case / " Support" ignored
    assert renames10.new_name("Aerisvane's Wings") == "Pledge of Absolution"  # 1.0.0 line 191 / 1885
    assert renames10.new_name("Legacy of A Worthy Foe") == "Legacy of Eyes of the Runefather"  # 0.5 runes.json's casing
    assert renames10.names("Overcharge") == {"Overcharge", "Overamplification"}
    assert renames10.same("Projected Mirage", "Mirage Archer") and renames10.same("Mirage Archer", "Projected Mirage")
    assert not renames10.same("Mirage Archer", "Ambush")
    assert renames10.names("Fireball") == {"Fireball"} and renames10.new_name("Fireball") is None
    # the crossbow ammo swap: each old name maps to the other's new name, never back to itself
    assert renames10.new_name("Galvanic Shards") == "Shockburst Shards"
    assert renames10.new_name("Shockburst Rounds") == "Galvanic Rounds"
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert renames10.current("Mirage Archer") == "Projected Mirage"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert renames10.current("Projected Mirage") == "Mirage Archer"
    assert renames10.current("Mirage Archer") == "Mirage Archer"


def test_table_is_consistent_and_its_old_names_exist_in_0_5():
    rows = renames10.entries()
    olds = {renames10._key(r["old"]) for r in rows}
    news = {renames10._key(r["new"]) for r in rows}
    assert not olds & news, "a name is both an old and a new name: the lookup would chain"
    assert all(isinstance(r["line"], int) for r in rows)
    # merged gems (Armour Break -> Break Endurance, line 1174) stay out of the rename lookup
    assert renames10.new_name("Armour Break I") is None and renames10.merged()[0]["into"] == "Break Endurance"
    # every 0.5 skill / support name in the table is a 0.5 gem (Empowered Sparks II: added by the tool, tool_gems.json)
    pob = ROOT / "data" / "pob-bb52d6b368"
    gems = {g["name"] for g in json.loads((pob / "gems.json").read_text(encoding="utf-8"))["gems"]}
    gems |= {"Empowered Sparks II"}
    for row in rows:
        if row["kind"] in ("skill", "support"):
            assert row["old"] in gems, row
    uniques = (pob / "uniques.json").read_text(encoding="utf-8")
    for row in rows:
        if row["kind"] == "unique":
            assert row["old"] in uniques, row
