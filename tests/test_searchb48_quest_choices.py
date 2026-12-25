"""SEARCHB48 (THE MANAGER, 22 Dec 2026 20:14 and 23:10): a pasted code's campaign rewards stay as its character has them,
unless the game lets a character swap them (the Clan Relics, the Goddess of Justice); a change is named; a reward still to
be taken is said to be permanent where it is.
Pure: a fake build with PoB's quest list. The last test runs one PoB engine."""
from types import SimpleNamespace

import pytest

from builder.pob import codes, quest_rewards
from builder.search import outside_part, quest_choices
from builder.search.conditions import Conditions

CHARM, TIME = "30% increased Charm Charges Gained\n\t+1 Charm Slot", "30% increased Charm Effect Duration\n\t+1 Charm Slot"
DEX, LIGHT = "+5 to Dexterity", "+5% to Lightning Resistance"
STONE, CLEAR = "25% increased Stun Threshold", "25% increased Mana Regeneration Rate"
QUESTS = [
    {"var": "questAct 2Valley of the TitansMedallion", "label": "Act 2: Valley of the Titans (Medallion)", "info": "Medallion",
     "options": [CHARM, TIME]},
    {"var": "questAct 3Venom CryptsVenom Draught", "label": "Act 3: Venom Crypts (Venom Draught)", "info": "Venom Draught",
     "options": [STONE, CLEAR]},
    {"var": "questAct 4Halls Of The DeadTawhoa's Test", "label": "Act 4: Halls Of The Dead (Tawhoa's Test)",
     "info": "Tawhoa's Test", "options": [DEX, LIGHT]},
]
RELICS, DRAUGHT, TAWHOA = (q["var"] for q in QUESTS)
WORTH = {TIME: 0.02, CLEAR: 0.01, DEX: 0.05}  # (what each option adds to the score; the rest nothing)


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


def code(boxes=None, nodes=None, cls="Mercenary"):
    """A PoB code: its Configuration boxes, and the reward nodes PoB v0.27 saves instead ({node: effect})."""
    rows = "".join(f'<Input name="{var}" string="{text}"/>'.replace("\n\t", "&#10;&#9;") for var, text in (boxes or {}).items())
    picks = "".join(f'<VariantOverride effectId="{e}" nodeId="{n}"/>' for n, e in (nodes or {}).items())
    held = ",".join(["1", *map(str, nodes or {})])
    return codes.encode(f'<PathOfBuilding2><Build className="{cls}"/><Tree activeSpec="1"><Spec treeVersion="1_0" nodes="{held}">'
                        f'<Overrides>{picks}</Overrides></Spec></Tree><Config activeConfigSet="1"><ConfigSet id="1">{rows}'
                        "</ConfigSet></Config></PathOfBuilding2>")


class FakeBuild:
    def __init__(self, seed=None, config=None, cls="Mercenary", worth=WORTH):
        self.config, self.cls, self.worth = dict(config or {}), cls, worth
        self.ctx = SimpleNamespace(request=SimpleNamespace(seed_code=seed))
        self.objective, self.stats = SimpleNamespace(dps=lambda stats: 1000.0 * self.score), {}

    @property
    def score(self):
        return 1.0 + sum(self.worth.get(v, 0.0) for v in self.config.values())

    def set_config(self, values):
        self.config.update(values)

    def call(self, name, **_):
        if name == "facts":
            return {"className": self.cls}
        if name == "questOptions":
            return {"quests": [{**q, "current": self.config.get(q["var"])} for q in QUESTS]}
        assert name == "getConfig"
        return {"input": dict(self.config)}


def chosen(build, **how):
    c = object.__new__(Conditions)
    c.build = build
    c.choose_quests(**how)
    return build.config


OWN = {RELICS: CHARM, DRAUGHT: STONE, TAWHOA: LIGHT}


def test_a_pasted_codes_choices_stay_and_the_swappable_one_is_chosen():
    assert chosen(FakeBuild(code(OWN), OWN)) == {RELICS: TIME, DRAUGHT: STONE, TAWHOA: LIGHT}


def test_a_fresh_setup_of_the_same_request_has_them_too():
    """The same character: a setup built from nothing under a pasted code's request starts with no choice made."""
    assert chosen(FakeBuild(code(OWN))) == {RELICS: TIME, DRAUGHT: STONE, TAWHOA: LIGHT}


def test_a_code_from_current_pob_holds_them_as_tree_nodes():
    picks = {}
    for reward, phrase in (("Medallion", "Charm Charges"), ("Venom Draught", "Stun Threshold"), ("Tawhoa's Test", "Lightning Resistance")):
        node, effects = quest_rewards.CHOICES[reward]
        picks[node] = dict(effects)[phrase]
    seed = code(nodes=picks)
    assert chosen(FakeBuild(seed)) == {RELICS: TIME, DRAUGHT: STONE, TAWHOA: LIGHT}
    assert chosen(FakeBuild(seed), keep=True) == OWN  # (a one-part run: every choice, none left at "None")
    was, now = outside_part.read(seed), outside_part.read(code(OWN))
    assert was["tree"] == {1} and outside_part.changes(was, now, {"kind": "slot", "slot": "Ring 1"}) == []


def test_a_node_without_its_pick_and_a_text_no_option_has_name_nothing():
    node = quest_rewards.CHOICES["Tawhoa's Test"][0]
    build = FakeBuild(code({DRAUGHT: "an old line"}, nodes={node: 1}))
    assert quest_choices.held(build, QUESTS) == {}
    assert chosen(build) == {RELICS: TIME, DRAUGHT: CLEAR, TAWHOA: DEX}


@pytest.mark.parametrize("build", [FakeBuild(), FakeBuild(code(OWN), cls="Witch"), FakeBuild("not a code")])
def test_a_new_character_gets_the_best_ones_and_is_told_to_take_them(build):
    assert chosen(build) == {RELICS: TIME, DRAUGHT: CLEAR, TAWHOA: DEX}
    (note,) = quest_choices.notes(build)
    assert note == ('Take the campaign rewards listed under "Campaign reward choices": this build counts them. Permanent once '
                    "taken, so pick the option listed: Venom Draught and Tattoo of Tawhoa. You can change these later: Clan "
                    "Relics (at the altar in the Valley of the Titans).")


def test_every_change_is_named():
    build = FakeBuild(code({RELICS: CHARM, TAWHOA: LIGHT}), {RELICS: CHARM, TAWHOA: LIGHT})
    chosen(build)
    moved, opened = quest_choices.notes(build)
    assert moved == ('Campaign rewards changed from your code: Clan Relics, "30% increased Charm Charges Gained; +1 Charm Slot" '
                     '-> "30% increased Charm Effect Duration; +1 Charm Slot" (you can swap it at the altar in the Valley of '
                     "the Titans).")
    assert "doesn't say" in opened and 'Venom Draught, "25% increased Mana Regeneration Rate"' in opened and "Tawhoa" not in opened
    assert "Permanent once taken, so pick the option listed: Venom Draught. If your character has the other" in opened
    build.config[TAWHOA] = DEX  # (whatever a later step did: named)
    assert 'Tattoo of Tawhoa, "+5% to Lightning Resistance" -> "+5 to Dexterity"' in quest_choices.notes(build)[0]
    same = FakeBuild(code(OWN), OWN, worth={})
    chosen(same)
    assert quest_choices.notes(same) == []


def test_a_permanent_reward_already_taken_is_kept_and_no_advice_is_given():
    """The other option would score higher, and the character can't take it any more: nothing in the result asks for it."""
    from builder.search import inner

    build = FakeBuild(code(OWN), OWN)
    chosen(build)
    assert build.config[TAWHOA] == LIGHT and build.config[DRAUGHT] == STONE
    (moved,) = quest_choices.notes(build)
    assert "Clan Relics" in moved and "Tawhoa" not in moved and "Venom Draught" not in moved and "ermanent" not in moved
    assert "quest_choices" not in inner._guide_rows.__code__.co_names  # (no play guide row of these)


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob import tree10
    from builder.pob.engine import PobEngine

    if tree10.ensure() is None:
        pytest.skip("no 1.0 tree")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("POE2_TREE", "1.0")  # (the reward nodes are on the 1.0 tree)
        yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_real_code_keeps_its_choices_through_the_seed_and_a_fresh_setup(engine):
    """A code made by a real engine with the choices the score didn't take, pasted: a fresh setup of the same request holds
    them, and so does the code's own setup when it is as PoB v0.27 saves it, the rewards as nodes. (All four pairs of code
    and setup passed once, POE2T37302; two are kept, as each setup takes minutes.)"""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ask = dict(main_skill="Leap Slam", ascendancies=["Titan"], level=90, objective="boss")
    payload = make_payload(BuildRequest(**ask))
    skeleton = enumerate_skeletons(Context(payload), ["Leap Slam"])[0][0]
    first = Search(engine, None, payload, skeleton.as_dict(), 1)
    first.setup()
    quests = [q for q in engine.call("questOptions")["quests"] if quest_choices.info(q) in quest_rewards.CHOICES]
    assert len(quests) == 7
    free = {q["var"]: q["current"] for q in quests}
    own = {q["var"]: next(o for o in q["options"] if o != q["current"]) for q in quests}
    assert quest_choices.notes(first.build)[0].startswith("Take the campaign rewards")
    first.build.set_config(own)
    xml = engine.call("exportXml")["xml"]
    assert 'treeVersion="1_0"' in xml
    nodes_only = quest_rewards.for_user(first.build, xml)
    for var in own:  # (as PoB v0.27 saves it: no boxes)
        import re

        nodes_only = re.sub(r'<Input name="' + re.escape(var.replace("'", "&apos;")) + r'"[^>]*/>', "", nodes_only)
    assert nodes_only.count("<VariantOverride") >= 7 and 'name="questAct 3' not in nodes_only
    locked = {q["var"] for q in quests if not quest_choices.swappable(q)}
    assert len(locked) == 5 and all(own[v] != free[v] for v in locked)
    for text, how in ((nodes_only, "setup_seed"), (xml, "setup")):
        search = Search(engine, None, make_payload(BuildRequest(**ask, seed_code=codes.encode(text))), skeleton.as_dict(), 1)
        getattr(search, how)()
        now = search.build.call("getConfig")["input"]
        assert {v: now.get(v) for v in locked} == {v: own[v] for v in locked}, how
        assert not [n for n in quest_choices.notes(search.build) if "Tattoo" in n or "Lesson" in n or "Draught" in n], how
