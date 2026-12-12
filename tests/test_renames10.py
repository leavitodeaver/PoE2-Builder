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
    # (ITEMS5) a rename the notes don't list carries not_in_notes and its evidence instead of a line
    assert all(isinstance(r["line"], int) or (r.get("not_in_notes") and r.get("note")) for r in rows)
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


def test_a65_7_behaviour_changed_renames_are_not_merged_for_behaviour_tables():
    """AUDIT65 A65-7: same() / names() are gem identity only with behaviour=False; a rename flagged behaviour: changed
    (here the crossbow pair, which swap behaviour with the names, 1.0.0 lines 916 / 925) is not merged by default, so a
    0.5 model keyed by the old name never reaches the 1.0 gem."""
    from builder.search import models

    assert not renames10.same("Galvanic Rounds", "Shockburst Rounds")
    assert renames10.same("Galvanic Rounds", "Shockburst Rounds", behaviour=False)
    assert renames10.names("Shockburst Shards") == {"Shockburst Shards"}
    assert renames10.names("Shockburst Shards", behaviour=False) == {"Shockburst Shards", "Galvanic Shards"}
    assert renames10.behaviour_changed("galvanic rounds")["line"] == 925
    assert renames10.behaviour_changed("Overcharge") is None and renames10.behaviour_changed("Fireball") is None
    # the Shockburst pulse / Electrocute model stays on its 0.5 name: it doesn't fire for 1.0's Galvanic Rounds
    assert "Shockburst Rounds" in models.SHOCK_SETS
    assert not any(renames10.same(key, "Galvanic Rounds") for key in models.SHOCK_SETS)
    # numbers-only renames still merge (their numbers come from the 1.0 data)
    assert renames10.same("Projected Mirage", "Mirage Archer")
    rows = renames10.entries()
    assert all(row.get("behaviour") in (None, "changed", "numbers") for row in rows)
    assert all(row.get("why") for row in rows if row.get("behaviour"))
    assert {r["old"] for r in rows if r.get("behaviour") == "changed"} >= {
        "Galvanic Shards", "Shockburst Rounds", "Ambush", "Blind I", "Blind II", "Thrill of the Kill", "Inhibitor"}


def test_a65_100_inferno_left_eternal_flames_category():
    """AUDIT65 A65-100's NIT (1.0.0 line 1243): Eternal Flame III -> Inferno also leaves Eternal Flame's support category:
    flagged for legality tables, still merged for models (its behaviour is unchanged)."""
    row = renames10.category_changed("Inferno Support")
    assert row and row["line"] == 1243 and renames10.category_changed("Eternal Flame III") is row
    assert renames10.category_changed("Eternal Flame I") is None and renames10.category_changed("Overcharge") is None
    assert renames10.same("Inferno", "Eternal Flame III") and renames10.behaviour_changed("Inferno") is None


def test_spirit_walker_goddess_names_swap_between_two_nodes():
    """1.0.0 line 741 (FROM MECH147): two Spirit Walker passives renamed; the goddess names swap, each node keeps its
    'Balance' / 'Guidance' (0.5 tree nodes 765 and 27773)."""
    assert renames10.new_name("The Catha's Balance") == "The M\u00f3rrigan's Balance"
    assert renames10.new_name("The M\u00f3rrigan's Guidance") == "The Catha's Guidance"
    assert renames10.same("The Catha's Guidance", "The M\u00f3rrigan's Guidance")
    assert not renames10.same("The Catha's Guidance", "The Catha's Balance")
    tree = (ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "TreeData" / "0_5" / "tree.json").read_text(encoding="utf-8")
    assert '"The Catha\'s Balance"' in tree and '"The M\u00f3rrigan\'s Guidance"' in tree
