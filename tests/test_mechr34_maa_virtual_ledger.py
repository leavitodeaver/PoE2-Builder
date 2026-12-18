"""MECHR34: a virtual (tree 0_5) Master at Arms line PoB can't parse goes through the ledger's tree rewrite, as PoB's own
1_0 node line does (before, only the text models read it: The Storm Lord's Lightning hits kept Shocking)."""
from builder.preview import master_at_arms as maa


def _names(mods):
    return [(m.get("name"), m.get("type"), m.get("value"), m.get("line")) for m in mods]


def test_storm_lord_line_sends_lightning_cannot_shock():
    mods = maa.virtual_ledger_mods("Lightning Damage from Hits does not contribute to Shock Chance")
    assert len(mods) == 1
    assert mods[0].get("kind") == "Raw" or mods[0].get("name") == "LightningCannotShock", mods
    assert "LightningCannotShock" in repr(mods[0])
    assert "MasterAtArms" in repr(mods[0])


def test_text_rewrites_go_as_lines():
    mods = maa.virtual_ledger_mods("30% less effects of Rage")
    assert [m.get("line") for m in mods] == ["30% less Rage Effect"]


def test_model_only_and_unknown_lines_add_nothing():
    # model-only entries (no replace: read from sourceLines by their text models) and lines no entry covers
    assert maa.virtual_ledger_mods("Repeatable Attacks have 20% chance to Repeat an additional time") == []
    assert maa.virtual_ledger_mods("Hits from your Sand Disks inflict 1 Wind Blade") == []


def test_every_virtual_storm_lord_line_routed_once():
    texts = [t for t, parsed in maa.FAN_LINES["The Storm Lord"] if not parsed]
    sent = [m for t in texts for m in maa.virtual_ledger_mods(t)]
    assert sum("LightningCannotShock" in repr(m) for m in sent) == 1
