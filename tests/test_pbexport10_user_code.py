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
    assert removed == [("Amulet", "LedgerMod:Life BASE 7", "left out"), ("Amulet", "LedgerMod:Mana BASE 9", "left out")]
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
    assert ("Amulet", "LedgerMod:Str BASE 3", "left out") in removed
    assert ("Amulet", "LedgerWeaponBase:AttackRateBase 1.65", "left out") in removed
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


# ---- (the manager 18 Dec 06:01) LedgerShare: / LedgerBonded: ----

def item_xml(text: str, slot: str) -> str:
    """A one-item build XML as PoB writes it (item text, escaped as PoB escapes it: POE2T29565 saw "Flask&apos;s",
    then ModRange children, then the slot)."""
    text = text.replace("'", "&apos;")
    return (f'<PathOfBuilding2>\n<Items activeItemSet="1">\n<Item id="1">\n\t\t\t{text}\n\t\t\t<ModRange id="1" range="0.5"/>\n'
            f'\t\t</Item>\n<ItemSet id="1"><Slot itemId="1" itemPbURL="" name="{slot}"/></ItemSet>\n</Items>\n'
            '</PathOfBuilding2>')


@pytest.fixture(scope="module")
def lethal_draw():
    """The Lethal Draw's text before and after the ledger's corrections (its `share:` entry REPLACES the flask-charge line
    in place: ledger.wrong, wrong-lethal-draw-flask-charge-cost), from the game data as the search builds it."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    ctx = Context(make_payload(BuildRequest(main_skill="Lightning Arrow")))
    unique = next(u for u in ctx.data.uniques if u["name"] == "The Lethal Draw")
    return unique["raw"], ctx.corrected_raw(unique["name"], unique["raw"])


def test_a_share_line_that_replaced_a_real_line_is_put_back_to_it(lethal_draw):
    from builder import ledger

    raw, corrected = lethal_draw
    share = [line for line in corrected.split("\n") if "LedgerShare:" in line]
    assert len(share) == 2  # both versions' lines (variant tags kept)
    xml = item_xml("Rarity: UNIQUE\n" + corrected, "Quiver")
    out, changes = codes.user_xml(xml, ledger.replaced_line, ledger.added_beside)
    text = item_text(out)
    assert "Ledger" not in text
    for line in raw.split("\n"):  # every real line of the unique, as the game data has it, its variant tags included
        if "Life Flask Charges" in line:
            assert line.replace("'", "&apos;") in text
    restored = [c for c in changes if c[2].startswith("restored")]
    assert len(restored) == 2 and all(c[0] == "Quiver" for c in restored)
    assert "Implicits: 1" in text  # an explicit line put back: the count stays
    # without the carried line it is never dropped on a guess: kept as it is, and listed
    kept_out, kept = codes.user_xml(xml)
    assert kept_out == xml and [c[2] for c in kept] == ["kept", "kept"]


@pytest.mark.parametrize("base, rune, standins", [
    ("Acrid Wand", "Adept Rune", ["LedgerBonded:Rune -80 to Evasion Rating", "LedgerBonded:Rune +80 to Global Evasion Rating"]),
    ("Adherent Bow", "Warding Rune of Armature", ["LedgerBonded:Rune LedgerShare:RunicWardMissing 5% increased Attack Speed"]),
])
def test_bonded_standins_are_left_out_and_the_rune_stays(base, rune, standins):
    """A Bonded stand-in is always ADDED beside the item's "Rune:" line (ledger/items.corrected_item); PoB rebuilds the
    rune's own lines (its Bonded ones included) from that name, so the item's real text is the Rune: line."""
    from builder import ledger
    from builder.ledger import items as ledger_items

    raw = f"Rarity: Rare\nTest Item\n{base}\nItem Level: 80\nSockets: S\nRune: {rune}\nImplicits: 0\n+10 to Strength"
    corrected = ledger_items.corrected_item(raw)
    assert all(standin in corrected for standin in standins)  # (the examples still hold in the ledger)
    out, changes = codes.user_xml(item_xml(corrected, "Weapon 1"), ledger.replaced_line, ledger.added_beside)
    text = item_text(out)
    assert "Ledger" not in text and f"Rune: {rune}" in text and "+10 to Strength" in text and "Implicits: 0" in text
    assert sorted(c[1] for c in changes) == sorted(standins) and {c[2] for c in changes} == {"left out"}


def test_a_share_line_added_beside_its_real_line_is_left_out():
    """A `pob_gap` entry's share stand-in is ADDED beside the line it translates (ledger.item_lines): the real line is
    already in the item, so putting the stand-in's line back would show it twice."""
    from builder import ledger

    standin = ledger.item_lines(["share:SomeCondition 10% increased Attack Speed"])[0]
    assert standin == "LedgerShare:SomeCondition 10% increased Attack Speed" and ledger.added_standin(standin)
    xml = item_xml("Rarity: RARE\nX\nGold Amulet\nImplicits: 0\nSome real line PoB can't read\n" + standin, "Amulet")
    out, changes = codes.user_xml(xml, ledger.replaced_line, ledger.added_beside)
    assert "Ledger" not in out and "Some real line PoB can&apos;t read" in out
    assert changes == [("Amulet", standin, "left out")]


def test_real_pob_loads_the_users_code_with_the_real_lines_back(engine, lethal_draw):
    """Real PoB: a bow with a Bonded stand-in rune (a share stand-in inside it) and The Lethal Draw quiver's corrected
    text. The user's code reloads with the Lethal Draw's real flask-charge line (PoB's own reading of it), the bow's
    Rune: line, and no
    stand-in; the tool's code still reloads with the stand-ins."""
    from builder import ledger
    from builder.ledger import items as ledger_items

    _, corrected = lethal_draw
    bow = ledger_items.corrected_item("Rarity: Rare\nTest Item\nAdherent Bow\nItem Level: 80\nSockets: S\n"
                                      "Rune: Warding Rune of Armature\nImplicits: 0\n+10 to Strength")
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=bow, fields=[])
    engine.call("equip", slot="Weapon 2", raw="Rarity: UNIQUE\n" + corrected, fields=[])
    xml = engine.call("exportXml")["xml"]
    assert xml.count("LedgerShare:") >= 1 and "LedgerBonded:" in xml
    user, changes = codes.user_xml(xml, ledger.replaced_line, ledger.added_beside)
    whats = sorted({c[2].split(":")[0] for c in changes})
    print("PROBE changes", changes)
    assert whats == ["left out", "restored"]
    engine.call("loadXml", xml=user)
    again = engine.call("exportXml")["xml"]
    assert "Ledger" not in again
    assert "Bow Attacks consume 10% of your maximum Life Flask Charges" in again and "Rune: Warding Rune of Armature" in again
    engine.call("loadXml", xml=xml)
    back = engine.call("exportXml")["xml"]
    assert "LedgerShare:" in back and "LedgerBonded:" in back  # the tool's own code: unchanged


# ---- (the manager 18 Dec 06:18) corrected in a pool worker, exported in the parent ----

WORKER = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.ledger import items as ledger_items
ctx = Context(make_payload(BuildRequest(main_skill="Lightning Arrow")))
out = {}
for name in ("The Lethal Draw", "Seed of Cataclysm"):
    unique = next(u for u in ctx.data.uniques if u["name"] == name)
    out[name] = [unique["raw"], ctx.corrected_raw(name, unique["raw"])]
rare = "Rarity: Rare\nTest Bow\nAdherent Bow\nItem Level: 80\nImplicits: 0\n12% increased Attack Speed while missing Runic Ward"
out["rare"] = [rare, ledger_items.corrected_item(rare)]
print(json.dumps(out))
"""


def test_items_corrected_in_another_process_get_their_real_lines_back(monkeypatch, tmp_path):
    """Real searches score on pool workers: the item text the parent exports was corrected in another process, whose
    record of each stand-in's origin the parent never sees. The parent re-derives it from the ledger and the item's own
    lines (ledger.replaced_line / added_beside): The Lethal Draw's and a rare's "while missing Runic Ward" affix
    (in-place share stand-ins) come back as their real lines; Seed of Cataclysm's added share stand-in is left out
    beside its real line."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    from builder import ledger

    root = Path(__file__).resolve().parents[1]
    script = tmp_path / "worker.py"
    script.write_text(WORKER, encoding="utf-8")
    done = subprocess.run([sys.executable, str(script), str(root)], capture_output=True, text=True, cwd=root, timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    texts = json.loads(done.stdout.strip().splitlines()[-1])
    # the parent knows nothing of the worker's corrections
    monkeypatch.setattr(ledger, "STANDINS_REPLACED", {})
    monkeypatch.setattr(ledger, "STANDINS_ADDED", set())

    lethal_raw, lethal = texts["The Lethal Draw"]
    out, changes = codes.user_xml(item_xml("Rarity: UNIQUE\n" + lethal, "Weapon 2"), ledger.replaced_line,
                                  ledger.added_beside)
    text = item_text(out)
    assert "Ledger" not in text and [c[2].split(":")[0] for c in changes] == ["restored", "restored"]
    for line in lethal_raw.split("\n"):
        if "Life Flask Charges" in line:
            assert line.replace("'", "&apos;") in text  # each version's real line, variant tag and all

    rare_raw, rare = texts["rare"]
    assert "LedgerShare:RunicWardMissing 12% increased Attack Speed" in rare  # (replaced in place in the worker)
    out, changes = codes.user_xml(item_xml(rare, "Weapon 1"), ledger.replaced_line, ledger.added_beside)
    assert "Ledger" not in out and "\n12% increased Attack Speed while missing Runic Ward" in item_text(out)
    assert changes == [("Weapon 1", "LedgerShare:RunicWardMissing 12% increased Attack Speed",
                        "restored: 12% increased Attack Speed while missing Runic Ward")]

    seed_raw, seed = texts["Seed of Cataclysm"]
    share = [line for line in seed.split("\n") if "LedgerShare:" in line]
    assert share  # (an added stand-in: the real line stays in the item)
    out, changes = codes.user_xml(item_xml("Rarity: UNIQUE\n" + seed, "Weapon 1"), ledger.replaced_line,
                                  ledger.added_beside)
    assert "Ledger" not in item_text(out) and {c[2] for c in changes} == {"left out"}
    real = [line for line in seed_raw.split("\n") if "Critical Spell Damage Bonus" in line]
    assert real and all(line.replace("'", "&apos;") in item_text(out) for line in real)
