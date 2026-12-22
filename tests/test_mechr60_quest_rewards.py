"""(MECHR60, FRESH_AUDIT B7) The user's code names the quest rewards and the endgame Boons as tree nodes, where PoB v0.27.0
reads them (it has no Configuration boxes for them any more); the tool's own code doesn't change, and the user's code
pasted back here counts every reward once."""
from __future__ import annotations

import faulthandler
import os
import re

import pytest

from builder.pob import codes, quest_rewards

# What PoB v0.27.0's 1.0 tree says each node / effect gives (its first line, or the one that names the choice)
NODES = {34570: "+10% to Cold Resistance", 46213: "+30 to Spirit", 17386: "+20 to maximum Life",
         49308: "+10% to Lightning Resistance", 14354: "+30 to Spirit", 49123: "+10% to Fire Resistance",
         9654: "5% increased maximum Mana", 48343: "5% increased maximum Life", 55625: "+40 to Spirit",
         44745: "+5% to all Elemental Resistances", 7753: "+10 to Spirit", 57906: "5% increased maximum Life"}
EFFECTS = {59392: "30% increased Charm Charges gained", 53229: "30% increased Charm Effect Duration",
           51539: "25% increased Stun Threshold", 1322: "30% increased Elemental Ailment Threshold",
           23584: "25% increased Mana Regeneration Rate", 53541: "30% increased Armour, Evasion and Energy Shield",
           28333: "Gain Deflection Rating equal to 12% of Evasion Rating", 27836: "+5 to Dexterity",
           24890: "+5% to Lightning Resistance", 29191: "+5 to Intelligence", 37405: "+5% to Cold Resistance",
           28411: "+5 to Strength", 47471: "+5% to Fire Resistance", 37114: "30% increased Life Recovery from Flasks",
           57480: "30% increased Mana Recovery from Flasks"}
SPEC = '<Spec ascendClassId="1" classId="2" nodes="{}" treeVersion="{}">{}</Spec>'


def pob_rewards() -> list[dict]:
    """The pinned PoB's own reward list (Data/QuestRewards.lua): the rewards with a Configuration box."""
    from builder.ledger.coverage import POB_SRC

    file = POB_SRC / "Data" / "QuestRewards.lua"
    rows = []
    for block in re.findall(r"\n\t\{(.*?)\n\t\}", file.read_text(encoding="utf-8"), re.S):
        if '["useConfig"] = false' in block:
            continue
        options = re.search(r'\["Options"\] = \{(.*?)\n\t\t\}', block, re.S)
        rows.append({"info": re.search(r'\["Info"\] = "([^"]*)"', block).group(1),
                     "stat": (re.search(r'\["Stat"\] = "([^"]*)"', block) or [None, None])[1],
                     "options": re.findall(r'"([^"]*)"', options.group(1)) if options else []})
    return rows


def same(a: str, b: str) -> bool:
    return b.lower() in a.lower().replace("global ", "").replace("\\n\\t", "\n")


def test_every_reward_pob_has_a_box_for_has_its_node():
    rows = pob_rewards()
    fixed = {r["info"]: r["stat"] for r in rows if r["stat"]}
    assert set(fixed) == set(quest_rewards.FIXED)
    for name, stat in fixed.items():
        assert same(stat, NODES[quest_rewards.FIXED[name]]), name
    choices = {r["info"]: r["options"] for r in rows if r["options"]}
    assert set(choices) - set(quest_rewards.CHOICES) == {"Seven Pillars"}  # (gone in 1.0)
    for name, (node, _) in quest_rewards.CHOICES.items():
        seen = set()
        for option in choices[name]:
            nodes, taken = quest_rewards.picks({"quests": [{"info": name, "var": "v"}]}, {"v": option})
            assert nodes == [node] and same(option, EFFECTS[taken[node]]), (name, option)
            seen.add(taken[node])
        assert len(seen) == len(choices[name])  # each option its own effect
    assert set(quest_rewards.BOONS.values()) == set(NODES) - set(quest_rewards.FIXED.values())


OPTIONS = {"fixed": [{"label": "Act 1: Freythorn (King In The Mists)", "ticked": True, "reached": True},
                     {"label": "Act 1: Clearfell (Beira)", "ticked": False, "reached": True},
                     {"label": "Interlude 3: Kriar Peaks (Lythara)", "ticked": True, "reached": False},
                     {"label": "Act 9: Nowhere (Something New)", "ticked": True, "reached": True}],
           "quests": [{"info": "Venom Draught", "var": "draught", "reached": True},
                      {"info": "Medallion", "var": "charms", "reached": True},
                      {"info": "Tawhoa's Test", "var": "tawhoa", "reached": False},
                      {"info": "Seven Pillars", "var": "pillars", "reached": True}],
           "boons": [{"name": "Uhtred's Boon"}, {"name": "A Boon with no node"}]}
CONFIG = {"draught": "25% increased Mana Regeneration Rate", "charms": "None", "tawhoa": "+5 to Dexterity",
          "pillars": "+5 to all Attributes"}


def test_only_the_rewards_the_build_has_are_named():
    assert quest_rewards.picks(OPTIONS, CONFIG) == ([46213, 52660, 7753], {52660: 23584})
    assert quest_rewards.picks({"fixed": {}, "quests": [], "boons": {}}, {}) == ([], {})  # (an empty Lua table)


@pytest.mark.parametrize("body, want", [
    ("", '<Overrides>\n<VariantOverride effectId="23584" nodeId="52660"/>\n</Overrides>\n'),
    ("<Overrides/>", '<Overrides>\n<VariantOverride effectId="23584" nodeId="52660"/>\n</Overrides>'),
    ('<Overrides>\n<AttributeOverride strNodes="5"/></Overrides>',
     '<Overrides>\n<VariantOverride effectId="23584" nodeId="52660"/>\n<AttributeOverride strNodes="5"/></Overrides>')])
def test_the_nodes_and_the_choice_go_into_the_spec_once(body, want):
    out = quest_rewards.with_rewards(SPEC.format("5,46213", "1_0", body), [46213, 52660], {52660: 23584})
    assert out == SPEC.format("5,46213,52660", "1_0", want)
    assert quest_rewards.with_rewards(out, [46213, 52660], {52660: 23584}) == out


def test_an_empty_node_list_and_another_tree():
    assert 'nodes="7753"' in quest_rewards.with_rewards(SPEC.format("", "1_0", ""), [7753], {})
    old = SPEC.format("5", "0_5", "")
    assert quest_rewards.with_rewards(old, [7753], {}) == old
    assert quest_rewards.with_rewards(old + SPEC.format("5", "1_0", ""), [7753], {}) == old + SPEC.format("5,7753", "1_0", "")


def test_the_build_is_asked_only_for_a_code_on_the_1_0_tree():
    class Build:
        def call(self, name):
            return OPTIONS if name == "questOptions" else {"input": CONFIG}

    assert quest_rewards.for_user(None, SPEC.format("5", "0_5", "")) == SPEC.format("5", "0_5", "")
    user, removed = codes.user_code(quest_rewards.for_user(Build(), SPEC.format("5", "1_0", "")))
    assert 'nodes="5,46213,52660,7753"' in codes.decode(user) and removed == []


@pytest.fixture(scope="module")
def engine10():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob import tree10
    from builder.pob.engine import PobEngine

    if tree10.ensure() is None:
        pytest.skip("no 1.0 tree")
    old = os.environ.get("POE2_TREE")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    eng = None
    try:
        os.environ["POE2_TREE"] = "1.0"
        eng = PobEngine()
        yield eng
    finally:
        if eng is not None:
            eng.close()
        if old is None:
            os.environ.pop("POE2_TREE", None)
        else:
            os.environ["POE2_TREE"] = old
        if enabled:
            faulthandler.enable()


def test_the_users_code_pasted_back_counts_each_reward_once(engine10):
    """Real PoB: the user's code has all 9 fixed rewards, the choice taken and the three Boons as nodes, and loads here with
    the same stats and passive points as the tool's own code (the pinned PoB reads the boxes and skips the nodes)."""
    fields = ["Spirit", "Life", "Mana", "FireResist", "ColdResist", "LightningResist", "PassivePointsOver", "Dex"]
    assert engine10.call("newBuild")["treeVersion"] == "1_0"
    engine10.call("setLevel", level=90)
    engine10.call("setClass", className="Ranger", ascendancy="Pathfinder")
    engine10.call("allocate", add=[engine10.call("frontier", maxDistance=1)["nodes"][0]["id"]], fields=[])
    tawhoa = next(q for q in engine10.call("questOptions")["quests"] if q["info"] == "Tawhoa's Test")
    engine10.call("setConfig", vars={tawhoa["var"]: "+5 to Dexterity"})
    xml = engine10.call("exportXml")["xml"]
    user = quest_rewards.for_user(engine10, xml)
    listed = {int(n) for n in re.search(r'<Spec\b[^>]*\bnodes="([^"]*)"', user).group(1).split(",")}
    assert {*quest_rewards.FIXED.values(), *quest_rewards.BOONS.values(), 30762} <= listed
    assert '<VariantOverride effectId="27836" nodeId="30762"/>' in user

    def read(text):
        engine10.call("loadXml", xml=text)
        return engine10.call("stats", fields=fields), engine10.call("pointBudget")

    own, pasted = read(xml), read(user)
    print("PROBE", own, pasted)
    assert own == pasted
    assert float(own[0]["Spirit"]) >= 110  # (the campaign's 100 and Uhtred's 10: counted, once)
    assert float(own[0]["Spirit"]) < 200
