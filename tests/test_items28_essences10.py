"""ITEMS28 (the manager 18 Dec, an OVERCOUNT): the Perfect Essence map is read from the Essence.lua PoB reads; under the
1.0 overlay Perfect Essence of Sorcery is the Prefix +2 (Wand) / +3 (Staff), not 0.5's Suffix +3 / +5."""
from __future__ import annotations

import pytest

from builder.search import essences
from builder.search.essences import ESSENCES, _essence_map_of, essence_entry, essence_map

LINES = (
    '\t["Metadata/Items/Currency/CurrencyPerfectEssenceCaster"] = { name = "Perfect Essence of Sorcery", type = "Caster", '
    'tierLevel = 72, mods = { ["Wand"] = "NewWand", ["Staff"] = "NewStaff", }, },\n'
    '\t["Metadata/Items/Currency/CurrencyPerfectEssenceAttribute"] = { name = "Perfect Essence of the Infinite", '
    'type = "Attribute", tierLevel = 72, mods = { ["Amulet"] = "EssenceDisplayAttributes5", }, },\n'
    '\t["Metadata/Items/Currency/CurrencyGreaterEssenceCaster"] = { name = "Greater Essence of Sorcery", '
    'mods = { ["Wand"] = "Lesser", }, },\n'
)


def test_the_map_is_read_from_the_file(tmp_path):
    path = tmp_path / "Essence.lua"
    path.write_text(LINES, encoding="utf-8")
    assert _essence_map_of(str(path)) == {"NewWand": ("Perfect Essence of Sorcery", ("Wand",)),
                                          "NewStaff": ("Perfect Essence of Sorcery", ("Staff",))}
    assert _essence_map_of(str(tmp_path / "missing.lua")) == {}


def test_0_5s_file_gives_0_5s_map(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    found = essence_map()
    assert {k: (e, set(c)) for k, (e, c) in found.items()} == {k: (e, set(c)) for k, (e, c) in ESSENCES.items()}


def test_1_0_sorcery_is_the_prefix_and_traptool_joins(monkeypatch):
    from builder.pob import data10

    monkeypatch.setenv("POE2_RULES", "1.0")
    if not data10.active():
        pytest.skip("no 1.0 overlay")
    found = essence_map()
    assert found["EssenceSpellSkillLevel1HPrefix1"] == ("Perfect Essence of Sorcery", ("Wand",))
    assert found["EssenceSpellSkillLevel2HPrefix1"] == ("Perfect Essence of Sorcery", ("Staff",))
    assert "EssenceSpellSkillLevel1H1" not in found and "EssenceSpellSkillLevel2H1" not in found
    assert "TrapTool" in found["EssenceAttackSkillLevel2H1"][1]
    wand = dict((e, row["id"]) for e, row in essences.rows_for({"type": "Wand"}, 82, {i: {"id": i, "level": 72}
                                                                                       for i in found}))
    assert wand["Perfect Essence of Sorcery"] == "EssenceSpellSkillLevel1HPrefix1"
    # legality still knows 0.5's suffix row (an existing item carries it)
    assert essence_entry("EssenceSpellSkillLevel1H1") == ("Perfect Essence of Sorcery", ("Wand",))
