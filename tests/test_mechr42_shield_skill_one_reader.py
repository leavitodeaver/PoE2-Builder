"""MECHR42: "N% increased Damage with Shield Skills" on the TREE is rewritten by the ledger (tread3-shield-skill-damage:
"if:TreadShieldSkillMain N% increased Damage", passives only) while the main is a Shield Skill, so mechr1's MECHR31
reader leaves those tree lines to it then (a double model before); item lines and a non-Shield main stay read here."""
from builder import ledger
from builder.search import mechr1

TREE = "20% increased Damage with Shield Skills"
ITEM = "30% increased Damage with Shield Skills"


def test_the_tree_line_has_the_ledger_rewrite_and_items_do_not():
    got = ledger.translate(TREE, tree=True)
    assert got and got[0].id == "tread3-shield-skill-damage"
    assert not got[0].on_items  # (an `if:` line: never applied on items)


def test_a_shield_main_leaves_the_tree_line_to_the_ledger():
    mods, notes = mechr1.shield_skill_mods([TREE, ITEM], ["Shield Charge"], 0.0, tree_texts=[TREE], main="Shield Charge")
    assert [m["value"] for m in mods] == [30.0]  # (the item line only)
    mods, notes = mechr1.shield_skill_mods([TREE], ["Shield Charge"], 0.0, tree_texts=[TREE], main="Shield Charge")
    assert mods == [] and notes[0]["value"] == 0 and "tread3-shield-skill-damage" in notes[0]["basis"]


def test_a_non_shield_main_keeps_the_tree_line_for_its_side_shield_skill():
    mods, _ = mechr1.shield_skill_mods([TREE], ["Shield Charge"], 0.0, tree_texts=[TREE], main="Boneshatter")
    assert [m["value"] for m in mods] == [20.0]


def test_without_sources_it_reads_as_before():
    mods, _ = mechr1.shield_skill_mods([TREE, ITEM], ["Shield Charge"], 0.0)
    assert [m["value"] for m in mods] == [50.0]
