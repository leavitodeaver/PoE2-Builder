"""GGG5 (the manager 11 Dec 10:43): the Kalguuran Expedition's endgame Boons (Vorana's +5% all Elemental Resistances,
Uhtred's +10 Spirit, Medved's 5% increased maximum Life and Mana) under the 1.0 rules (engine/bridge.lua
BRIDGE_R10.addEndgameBoons; PoB has none of them), and the result's quest list under 1.0 names
(conditions.quest_label_10). The pure tests run anywhere; the real-PoB one is booked through the probe server."""
from __future__ import annotations

import faulthandler

import pytest

from builder.search.conditions import QUEST_NAMES_10, Conditions, quest_label_10

QUESTS = [
    {"var": "questAct 2Valley of the TitansMedallion", "label": "Act 2: Valley of the Titans (Medallion)",
     "info": "Medallion", "options": ["30% increased Charm Charges Gained\n\t+1 Charm Slot"]},
    {"var": "questInterlude 2QimahSeven Pillars", "label": "Interlude 2: Qimah (Seven Pillars)",
     "info": "Seven Pillars", "options": ["+5 to all Attributes"]},
]
BOONS = [{"name": "Vorana's Boon", "text": "+5% to all Elemental Resistances"},
         {"name": "Medved's Boon", "text": "5% increased maximum Life\n\t5% increased maximum Mana"}]


class FakeBuild:
    def __init__(self, boons):
        self.boons = boons

    def call(self, name):
        if name == "questOptions":
            return {"quests": QUESTS, "boons": self.boons}
        assert name == "getConfig"
        return {"input": {QUESTS[0]["var"]: QUESTS[0]["options"][0]}}


def _quests(boons):
    c = object.__new__(Conditions)
    c.build = FakeBuild(boons)
    return c.quests()


def test_at_10_the_result_names_rewards_as_1_0_does_and_lists_the_boons(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert _quests(BOONS) == {
        "Clan Relics (PoB: Act 2: Valley of the Titans (Medallion))": QUESTS[0]["options"][0],
        "Vorana's Boon (endgame Expedition)": "+5% to all Elemental Resistances",
        "Medved's Boon (endgame Expedition)": "5% increased maximum Life\n\t5% increased maximum Mana"}


def test_at_05_the_labels_are_pobs_and_the_seven_pillars_stays(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert _quests([]) == {"Act 2: Valley of the Titans (Medallion)": QUESTS[0]["options"][0],
                           "Interlude 2: Qimah (Seven Pillars)": "None"}


def test_a_label_without_info_is_read_from_its_brackets_and_an_unknown_one_stays():
    assert quest_label_10({"label": "Act 4: Halls Of The Dead (Tasalio's Test)"}) == \
        "Tattoo of Tasalio (PoB: Act 4: Halls Of The Dead (Tasalio's Test))"
    assert quest_label_10({"label": "Act 9: Nowhere (Something New)"}) == "Act 9: Nowhere (Something New)"
    assert len(QUEST_NAMES_10) == 7  # PoB 0.5's choice rewards but the Seven Pillars


@pytest.fixture(scope="module")
def engine():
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


def test_the_boons_reach_pob_under_1_0_only(engine, monkeypatch):
    """One build, 0.5 then 1.0 rules: +10 Spirit, +5 to each elemental resistance, more Life and Mana; then Vorana's
    Boon dropped through its config input: the resistances fall back, the others stay."""
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    payload = make_payload(BuildRequest(main_skill="Leap Slam", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Leap Slam"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    fields = ["Spirit", "Life", "Mana", "FireResist", "ColdResist", "LightningResist", "ChaosResist"]

    def read(skip=False):
        # (MISSING13: "stats" gives the last calculation, and a change of the rules makes none by itself: on the live tree both readings
        # were the setup's own, POE2T39412. A config input does)
        build.set_config({"questEndgameSkipVorana's Boon": skip})
        got = build.call("stats", fields=fields)
        return {f: models.number(got.get(f)) for f in fields}

    monkeypatch.setenv("POE2_RULES", "0.5")
    old = read()
    assert build.call("questOptions").get("boons") in ([], {}, None)
    monkeypatch.delenv("POE2_RULES", raising=False)
    new = read()
    assert [b["name"] for b in build.call("questOptions")["boons"]] == ["Vorana's Boon", "Uhtred's Boon", "Medved's Boon"]
    assert new["Spirit"] - old["Spirit"] >= 10, (old, new)
    for element in ("Fire", "Cold", "Lightning"):
        assert new[element + "Resist"] - old[element + "Resist"] == pytest.approx(5), (element, old, new)
    assert new["ChaosResist"] == pytest.approx(old["ChaosResist"])
    assert new["Life"] > old["Life"] and new["Mana"] > old["Mana"], (old, new)
    # a second read under 1.0 adds nothing more (the boons go in once per modDB)
    assert read() == new
    off = read(skip=True)
    for element in ("Fire", "Cold", "Lightning"):
        assert off[element + "Resist"] == pytest.approx(old[element + "Resist"]), (element, old, off)
    assert off["Spirit"] == pytest.approx(new["Spirit"]) and off["Life"] == pytest.approx(new["Life"])


def test_olroths_boon_point_is_counted_by_default_under_1_0_only(monkeypatch):
    """(GGG5, the manager's ruling 11 Dec 12:14) Olroth's Boon's Weapon Set point, modelled as the other Boons: by default
    1 under the 1.0 rules, 0 under 0.5; a request's own value always wins; the page starts its box from the rules."""
    from builder import data as game_data
    from builder.request.schema import BuildRequest, weapon_set_points

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert BuildRequest().extra_weapon_set_points is None and weapon_set_points(BuildRequest()) == 1
    assert weapon_set_points(BuildRequest(extra_weapon_set_points=0)) == 0
    assert weapon_set_points(BuildRequest(extra_weapon_set_points=2)) == 2
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert weapon_set_points(BuildRequest()) == 0
    assert weapon_set_points(BuildRequest(extra_weapon_set_points=1)) == 1
    static = game_data.ROOT / "builder" / "web" / "static" / "app.js"
    assert "request.extra_weapon_set_points ?? (options && options.rules_1_0 ? 1 : 0)" in static.read_text(encoding="utf-8")
    for rel in ("builder/search/inner.py", "builder/search/run.py"):
        text = (game_data.ROOT / rel).read_text(encoding="utf-8")
        assert "weapon_set_points(" in text and "request.extra_weapon_set_points)" not in text, rel
