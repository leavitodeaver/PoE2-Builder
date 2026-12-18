"""MECHR35 (row 1, the class of MECHR34's Storm Lord gap): a VIRTUAL (0.5-tree launcher) ascendancy line gets what PoB's
tree 1_0 gives the same node line: a `pob_wrong` entry's stand-in (passive_models.wrong_tree_lines) as well as the gap
rewrite. scratch/mechr35/virt_cov.py / virt_diff.py list every virtual line; two changed."""
from builder.preview import knight, master_at_arms as maa, shadow


def _lines(mods):
    return [m.get("line") for m in mods]


def test_storm_lord_electrocute_line_gets_its_stand_in():
    text = "Lightning damage from Hits Contributes to Electrocution Buildup"
    assert (text, False) in maa.FAN_LINES["The Storm Lord"]
    assert maa.virtual_ledger_mods(text) == []  # (the gap rewrite alone: what the virtual path sent before)
    assert _lines(maa.virtual_line_mods(text, False)) == [
        "Lightning Damage from Hits also Contributes to Electrocute Buildup"]


def test_mark_effect_small_gets_the_curse_effect_stand_in():
    smalls = [r[3] for r in shadow.PATH_SMALLS["Marked for Death"] if r[3]]
    assert "12% increased Effect of your Mark Skills" in smalls
    assert _lines(maa.virtual_line_mods("12% increased Effect of your Mark Skills", True, tag="Assassin")) == [
        "12% increased Curse Effect of Mark Skills"]


def test_plain_parsed_and_gap_lines_unchanged():
    assert _lines(maa.virtual_line_mods("Banner Skills have 25% increased Duration", True, tag="Knight")) == [
        "Banner Skills have 25% increased Duration"]
    assert _lines(maa.virtual_line_mods("30% less effects of Rage", False)) == ["30% less Rage Effect"]
    assert "LightningCannotShock" in repr(maa.virtual_line_mods(
        "Lightning Damage from Hits does not contribute to Shock Chance", False))


def test_knight_unparsed_lines_send_nothing_new():
    # the Glory lines' entry is model-only (sourceLines' text models read them); the Crusade's single-target lines
    # are modelled by knight_model on this path, so knight_model skips them before this call
    for _, (_, lines) in knight.NODES.items():
        for text, parsed in lines:
            if not parsed:
                assert maa.virtual_line_mods(text, False, tag="Knight") == [], text


def test_small_notes_say_which_unparsed_smalls_are_read():
    assert "Ambush / Stealth model" in shadow._small_unparsed_note("20% increased Damage with Ambushing Skills")
    assert "not scored" in shadow._small_unparsed_note("4% increased Movement Speed while in Stealth")
