"""SEARCHB48 (THE MANAGER, 22 Dec 2026 22:16): a campaign reward of two or three lines is saved in a code as one Config
string with line breaks inside, and PoB reads it line by line. The code's Config text goes through the tool byte for byte,
and a code that lost the breaks on its way here (an XML tool turns them into spaces, or into "&#10;", which PoB's own
reader drops) gets PoB's own text back when it is loaded. The last test runs one PoB engine."""
import re
from pathlib import Path

import pytest

import builder
from builder.pob import codes, quest_rewards
from builder.search import play_state

CHARM = "30% increased Charm Charges Gained\n\t+1 Charm Slot"
TIME = "30% increased Charm Effect Duration\n\t+1 Charm Slot"
LESSON = ("+15% of Armour also applies to Elemental Damage\n\tGain Deflection Rating equal to 12% of Evasion Rating\n\t"
          "12% faster start of Energy Shield Recharge")
MEDALLION = "questAct 2Valley of the TitansMedallion"
CUSTOM = "10% increased Damage\n\n5% increased Attack Speed"  # (PoB's Custom Modifiers box: several lines in one string too)
INPUT = re.compile(r"<Input\b[^>]*>")
BLOCK = re.compile(r"<CustomModifierBlock\b[^>/]*>\s*(\S.*?)\s*</CustomModifierBlock>", re.S)


def tag(name, text):
    name = name.replace("'", "&apos;")
    return f'<Input name="{name}" string="{text}"/>'


def boxes(xml):
    """{Config box: its text as the code writes it}, every byte kept."""
    found = {}
    for one in INPUT.findall(xml):
        name, text = re.search(r'\bname="([^"]*)"', one), re.search(r'\bstring="([^"]*)"', one)
        if name and text:
            found[name.group(1).replace("&apos;", "'")] = text.group(1)
    # (POE2T37378: PoB moves the old customMods box into its own block when it loads a code, ConfigTab.lua "Migration check")
    if block := BLOCK.search(xml):
        found["customMods"] = block.group(1)
    return found


def test_the_config_text_goes_through_every_writer_of_a_code_byte_for_byte():
    """The play line, a note, the rewards as nodes and the user's own code each change their own part of the XML only."""
    config = "\n".join(['<Config activeConfigSet="1"><ConfigSet id="1">', tag(MEDALLION, CHARM), tag("questLesson", LESSON),
                        tag("customMods", CUSTOM), "</ConfigSet></Config>"])
    xml = ('<PathOfBuilding2>\n<Build className="Mercenary"/>\n<Tree activeSpec="1"><Spec treeVersion="1_0" nodes="1,2">'
           '</Spec></Tree>\n<Items><Item id="1">\nRarity: RARE\nA\nB\nLedgerMod:Life BASE 5\n</Item></Items>\n' + config
           + "\n<Notes>mine</Notes>\n</PathOfBuilding2>\n")
    play = {"press": {"a": 1.0}}
    out = {
        "code": codes.decode(codes.encode(xml)),
        "note": codes.with_note(xml, "a note"),
        "play": play_state.write(xml, play),
        "play again": play_state.write(play_state.write(xml, play), {"press": {}}),
        "no play": play_state.without(play_state.write(xml, play)),
        "rewards": quest_rewards.with_rewards(xml, [7], {8: 9}),
        "user": codes.decode(codes.user_code(xml, added=lambda *_: True)[0]),
    }
    for name, made in out.items():
        assert config in made, name
    assert all(out[name] != xml for name in ("note", "play", "rewards", "user"))


def test_custom_lines_are_read_from_the_block_pob_writes_them_to():
    own = '<ConfigSet id="1">\n\t<Input name="a" string="b"/>\n\t<CustomModifierBlock title="Default" enabled="true">\n\t\t%s\n\t</CustomModifierBlock>\n</ConfigSet>'
    assert boxes(own % CUSTOM) == {"a": "b", "customMods": CUSTOM}
    assert boxes(own % "") == {"a": "b"}


def test_no_builder_file_writes_xml_back_from_a_parser():
    """An XML parser turns a line break inside an attribute into a space: a build may be READ by one, not written by one.
    (Python files; PoB's own Lua writer keeps line breaks, the engine test below.)"""
    root = Path(builder.__file__).parent
    writers = re.compile(r"\b(?:ET|ElementTree|etree)\.(?:tostring|tostringlist|ElementTree\()|\bimport [^\n]*\btostring\b"
                         r"|\bminidom\b|\blxml\b")
    found = [str(path.relative_to(root)) for path in root.rglob("*.py") if writers.search(path.read_text(encoding="utf-8"))]
    assert found == []


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_real_code_keeps_and_gets_back_its_rewards_lines(engine):
    engine.call("newBuild")
    lines = {q["var"]: [o for o in q["options"] if "\n" in o] for q in engine.call("questOptions")["quests"]}
    lines = {var: several for var, several in lines.items() if several}
    # (the two this was written for, by name; how many more there are is PoB's data: three quests on 23 Dec 2026)
    assert lines[MEDALLION] == [CHARM, TIME] and [LESSON] in lines.values()
    bare = INPUT.sub("", engine.call("exportXml")["xml"])

    def loaded(texts):
        """A code whose Config has these strings, loaded: the boxes the engine writes back, and PoB's charm slots."""
        rows = "\n".join(tag(var, text) for var, text in texts.items())

        def fill(match):
            closed = match.group(0).endswith("/>")
            return f"{match.group(1)}>\n{rows}\n" + ("</ConfigSet>" if closed else "")

        xml, n = re.subn(r"(<ConfigSet\b[^>/]*)/?>", fill, bare, count=1)
        assert n == 1
        engine.call("loadXml", xml=xml)
        return boxes(engine.call("exportXml")["xml"]), slots()

    def slots():
        return engine.call("stats", fields=["CharmLimit"]).get("CharmLimit") or 0

    # every several-line option goes through, one of each quest a round (the first round has the Medallion's charm slot)
    for turn in range(max(len(several) for several in lines.values())):
        own = {"customMods": CUSTOM, **{var: several[turn % len(several)] for var, several in lines.items()}}
        kept, had = loaded(own)
        assert {var: kept.get(var) for var in own} == own
        for space in ("  ", " ", "", "&#10;&#9;", "&#xA;\t", "\n", "\r\n\t"):
            now, again = loaded({var: text if var == "customMods" else text.replace("\n\t", space) for var, text in own.items()})
            assert {var: now.get(var) for var in own} == own, repr(space)
            assert again == had, repr(space)
        if own[MEDALLION] == CHARM:
            with_charm = had
    # what the joined line costs: PoB given it as it is counts no charm slot from it
    engine.call("setConfig", vars={MEDALLION: CHARM.replace("\n\t", "  ")}, fields=["CharmLimit"])
    assert slots() == with_charm - 1
    # a text that is none of PoB's rewards stays as it was
    odd = {MEDALLION: "30% increased Charm Charges Gained  +2 Charm Slots"}
    assert loaded(odd)[0].get(MEDALLION) == odd[MEDALLION]
