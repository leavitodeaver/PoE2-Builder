"""PBEXPORT10 (the manager 18 Dec 03:51): the PoB code handed to the user leaves out the item lines only this tool reads
("LedgerMod:<Name> <TYPE> <value>", builder/ledger; "LedgerWeaponBase:<Field> <value>", items-17's anvil row), which
real PoB can't parse, and keeps the item's real text (codes.user_xml / user_code, result["pob_code"]); the tool's own
code (result["code"]: the reload check, rescoring, continuing a search) keeps them. Both ways are tested, the stripped
code also on real PoB."""
from __future__ import annotations

import re

import pytest

from builder.pob import codes

# The <Item> as real PoB exports it (POE2T29560, scratch/pbexport10/ledger_xml_probe.py): positional ModRange ids over
# every mod line, the ledger lines included; ranged lines also carry "{range:x}" inline
ITEM = """<Item id="1">
\t\t\tRarity: RARE
Storm Knot
Gold Amulet
Item Level: 80
LevelReq: 35
Implicits: 2
{range:0.5}(12-20)% increased Rarity of Items found
LedgerMod:Life BASE 7
{range:0.25}+(80-100) to maximum Life
LedgerMod:Mana BASE 9
+20 to Strength
\t\t\t<ModRange id="1" range="0.5"/>
\t\t\t<ModRange id="2" range="0.5"/>
\t\t\t<ModRange id="3" range="0.25"/>
\t\t\t<ModRange id="4" range="0.5"/>
\t\t\t<ModRange id="5" range="0.5"/>
\t\t</Item>"""
XML = ('<?xml version="1.0" encoding="UTF-8"?>\n<PathOfBuilding2>\n<Items activeItemSet="1">\n' + ITEM
       + '\n<ItemSet id="1"><Slot itemId="1" itemPbURL="" name="Amulet"/></ItemSet>\n</Items>\n<Notes>my notes</Notes>\n'
       + '</PathOfBuilding2>')


def item_text(xml: str) -> str:
    return re.search(r"<Item\b[^>]*>(.*?)</Item>", xml, re.S).group(1)


def test_the_users_xml_leaves_out_the_tool_only_lines_and_keeps_the_real_text():
    out, removed = codes.user_xml(XML)
    text = item_text(out)
    assert "Ledger" not in out
    assert removed == [("Amulet", "LedgerMod:Life BASE 7"), ("Amulet", "LedgerMod:Mana BASE 9")]
    # one removed line was an implicit: the count follows; the real lines stay, ranges inline
    assert "Implicits: 1\n{range:0.5}(12-20)% increased Rarity of Items found\n{range:0.25}+(80-100) to maximum Life" in text
    assert "+20 to Strength" in text and "Rarity: RARE" in text and "Gold Amulet" in text
    # ModRange ids would shift onto the wrong lines: the item's are dropped (its inline ranges hold the same values)
    assert "ModRange" not in out
    # everything outside the items is as it was
    assert out.replace(item_text(out), "") == XML.replace(item_text(XML), "")


def test_an_xml_without_tool_only_lines_is_untouched():
    plain = XML.replace("LedgerMod:Life BASE 7\n", "").replace("LedgerMod:Mana BASE 9\n", "")
    assert codes.user_xml(plain) == (plain, [])
    code = codes.encode(plain)
    assert codes.user_code(plain) == (code, [])


def test_weapon_base_rows_and_tagged_lines_are_left_out_too():
    xml = XML.replace("+20 to Strength", "{crafted}LedgerMod:Str BASE 3\nLedgerWeaponBase:AttackRateBase 1.65\n+20 to Strength")
    out, removed = codes.user_xml(xml)
    assert "Ledger" not in out and "+20 to Strength" in out and "Implicits: 1" in out
    assert ("Amulet", "LedgerMod:Str BASE 3") in removed and ("Amulet", "LedgerWeaponBase:AttackRateBase 1.65") in removed
    # a line that merely MENTIONS a ledger word is a real line: kept
    keep = XML.replace("+20 to Strength", "+20 to Strength (LedgerMod: not at the start)")
    assert "(LedgerMod: not at the start)" in codes.user_xml(keep)[0]


def test_the_users_code_names_what_it_left_out_in_the_notes_and_the_tools_code_keeps_it():
    internal = codes.encode(XML)
    user, removed = codes.user_code(XML)
    shown = codes.decode(user)
    notes = re.search(r"<Notes>(.*?)</Notes>", shown, re.S).group(1)
    assert "leaves out 2 correction line(s)" in notes and "Amulet: LedgerMod:Life BASE 7" in notes
    assert notes.endswith("my notes")  # the build's own notes kept below
    assert "Ledger" not in item_text(shown)
    assert codes.decode(internal) == XML  # the tool's code: every line, as PoB wrote it


def test_the_result_pages_item_lines_come_from_the_users_code():
    from builder.search.run import fill_item_lines

    user, _ = codes.user_code(XML)
    gear = {"Amulet": {"name": "Storm Knot", "affixes": []}}
    filled = fill_item_lines({k: dict(v) for k, v in gear.items()}, user)
    shown = " | ".join(str(v) for v in filled["Amulet"].values())
    assert "Strength" in shown and "Ledger" not in shown


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_real_pob_reads_the_users_code_as_the_item_without_the_corrections(engine):
    """Real PoB: the tool's code reloads with the corrections (+7 Life, +9 Mana); the user's code reloads as the same item
    without them (the plain item's numbers), its real lines and ranges intact, nothing unparsed left."""
    ledger = ("Rarity: Rare\nStorm Knot\nGold Amulet\nItem Level: 80\nImplicits: 2\n"
              "{range:0.5}(12-20)% increased Rarity of Items found\nLedgerMod:Life BASE 7\n"
              "{range:0.25}+(80-100) to maximum Life\nLedgerMod:Mana BASE 9\n+20 to Strength")
    plain = ledger.replace("Implicits: 2", "Implicits: 1").replace("LedgerMod:Life BASE 7\n", "").replace(
        "LedgerMod:Mana BASE 9\n", "")
    fields = ["Life", "Mana", "Str"]
    engine.call("newBuild")
    engine.call("equip", slot="Amulet", raw=plain, fields=[])
    want = engine.call("stats", fields=fields)
    engine.call("newBuild")
    engine.call("equip", slot="Amulet", raw=ledger, fields=[])
    xml = engine.call("exportXml")["xml"]
    corrected = engine.call("stats", fields=fields)
    user, removed = codes.user_xml(xml)
    assert len(removed) == 2

    engine.call("loadXml", xml=user)
    got = engine.call("stats", fields=fields)
    again = item_text(engine.call("exportXml")["xml"])
    engine.call("loadXml", xml=xml)
    internal = engine.call("stats", fields=fields)
    print("PROBE", want, corrected, got, internal)
    assert got == want  # the user's PoB: the plain item
    assert internal == corrected  # the tool's code: still with its corrections
    # the corrections are real modifiers (BASE, so the build's increases scale them: POE2T29562 196 -> 204 Life, 50 -> 60
    # Mana for +7 / +9)
    assert float(corrected["Life"]) >= float(want["Life"]) + 7
    assert float(corrected["Mana"]) >= float(want["Mana"]) + 9
    assert "Ledger" not in again and "Implicits: 1" in again
    assert "{range:0.25}+(80-100) to maximum Life" in again and "{range:0.5}(12-20)% increased Rarity" in again
