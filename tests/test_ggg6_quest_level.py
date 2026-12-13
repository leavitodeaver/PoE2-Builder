"""GGG6 (AFTER_LAUNCH "quest rewards by request level", the manager 12 Dec 06:08 item 3): a quest reward counts once the
character's level reaches the quest (engine/bridge.lua BRIDGE_QUEST: PoB's AreaLevel; the endgame Expedition Boons and
Olroth's point from level 65, a labelled assumption). Before, every reward counted at any level. POE2_QUEST_BY_LEVEL=0:
as before. The pure tests run anywhere; the real-PoB one is booked through the probe server."""
from __future__ import annotations

import faulthandler

import pytest

from builder.search.conditions import Conditions


def test_olroths_point_waits_for_the_endgame_level(monkeypatch):
    from builder.request.schema import QUEST_ENDGAME_LEVEL, BuildRequest, weapon_set_points

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_QUEST_BY_LEVEL", raising=False)
    assert QUEST_ENDGAME_LEVEL == 65
    assert weapon_set_points(BuildRequest(level=64)) == 0 and weapon_set_points(BuildRequest(level=65)) == 1
    assert weapon_set_points(BuildRequest()) == 1  # (the default level, 95)
    assert weapon_set_points(BuildRequest(level=30, extra_weapon_set_points=1)) == 1  # (the request's own value wins)
    monkeypatch.setenv("POE2_QUEST_BY_LEVEL", "0")
    assert weapon_set_points(BuildRequest(level=30)) == 1
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert weapon_set_points(BuildRequest(level=90)) == 0


class FakeBuild:
    def __init__(self, got):
        self.got, self.config = got, {}

    def call(self, name):
        if name == "questOptions":
            return self.got
        assert name == "getConfig"
        return {"input": dict(self.config)}

    def set_config(self, values):
        self.config.update(values)


GOT = {
    "level": 20, "byLevel": True, "endgameLevel": 65, "boons": [],
    "quests": [{"var": "questAct 2Valley of the TitansMedallion", "label": "Act 2: Valley of the Titans (Medallion)",
                "info": "Medallion", "options": ["+1 Charm Slot"], "current": "+1 Charm Slot", "areaLevel": 25,
                "reached": False}],
    "fixed": [{"var": "questAct 1ClearfellBeira", "label": "Act 1: Clearfell (Beira)", "stat": "+10% to Cold Resistance",
               "areaLevel": 2, "reached": True, "ticked": True},
              {"var": "questAct 2Sisters", "label": "Act 2: Sisters (Sisters of Garukhan Shrine)",
               "stat": "+10% to Lightning Resistance", "areaLevel": 30, "reached": False, "ticked": True}],
}


def test_unreached_rewards_are_unticked_or_none_and_the_result_says_why(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    c = object.__new__(Conditions)
    c.build = FakeBuild(GOT)
    assert c.choose_quests() is True
    assert c.build.config == {"questAct 2Sisters": False, "questAct 2Valley of the TitansMedallion": "None"}
    shown = c.quests()
    assert shown["Act 2: Sisters (Sisters of Garukhan Shrine)"].startswith("not counted (area level 30: not reached at level 20)")
    assert any(v.startswith("None (area level 25: not reached at level 20)") for v in shown.values())
    assert shown["Endgame Expedition Boons"].startswith("not counted before level 65")
    assert "Act 1: Clearfell (Beira)" not in shown  # (a reached fixed reward: as before, not listed)


def test_the_search_reads_the_levels_ascendancy_points_from_the_budget():
    from types import SimpleNamespace

    from builder.search.tree import ASCENDANCY_POINTS, level_ascendancy_points

    assert level_ascendancy_points(None) == ASCENDANCY_POINTS == 8
    assert level_ascendancy_points(SimpleNamespace(call=lambda name: {"ascendancy": 4})) == 4
    assert level_ascendancy_points(SimpleNamespace(call=lambda name: {})) == 8
    c = object.__new__(Conditions)
    c.build = FakeBuild({**GOT, "ascendancyPoints": 0, "ascendancySets": [22, 38, 55, 65]})
    assert c.quests()["Ascendancy points"].startswith("0 of 8 at level 20 (2 a trial; the 4 sets from area level 22, 38")
    # (the manager 12 Dec 09:56) a 1.0 book listed but not counted is shown as such
    c.build = FakeBuild({**GOT, "uncounted": [{"label": "Act 6: Oriana's Dream (Book)", "points": 2, "why": "no row"}]})
    assert c.quests()["Act 6: Oriana's Dream (Book)"] == "+2 quest passive points no row"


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


def test_a_level_20_character_gets_the_quests_it_has_reached(engine, monkeypatch):
    """One build at level 90, then 20: fewer quest points in both point readers, the Boons gone, and choose_quests unticks
    the Sisters of Garukhan's +10% Lightning Resistance (area level 30) but keeps Beira's +10% Cold (area level 2);
    POE2_QUEST_BY_LEVEL=0 gives the whole campaign's points back at level 20."""
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_QUEST_BY_LEVEL", raising=False)
    payload = make_payload(BuildRequest(main_skill="Leap Slam", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Leap Slam"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build

    def resist():
        got = build.call("stats", fields=["ColdResist", "LightningResist"])
        return models.number(got.get("ColdResist")), models.number(got.get("LightningResist"))

    full = build.call("questOptions")
    assert full["level"] == 90 and len(full["boons"]) == 3
    assert all(q["reached"] for q in full["quests"]) and all(r["reached"] for r in full["fixed"])
    budget90 = build.call("pointBudget")
    assert budget90["questPoints"] == full["questPoints"] > 0
    # (GGG6 turns 3-5) 1.0 moved the four Interlude books' points to Act 5 / 6 bosses (QuestStaticRewards / QuestFlags
    # 1001-1004, engine/bridge.lua BRIDGE_QUEST.GONE_10 / NEW_10): 24, as PoB's 24 under 0.5
    assert full["questPoints"] == 24
    # (the manager 12 Dec 10:44) the four Interlude rewards are listed, not counted
    assert sorted(b["label"].split("(")[-1].rstrip(")") for b in full["uncounted"]) == [
        "Abominable Yeti", "Clearing The Way", "Oswin", "Siege Of Oriath"]
    assert all(b["points"] == 2 and b["why"].startswith("not counted: Interlude removed in 1.0") for b in full["uncounted"])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert build.call("pointBudget")["questPoints"] == 24
    assert build.call("questOptions")["uncounted"] == []
    monkeypatch.delenv("POE2_RULES", raising=False)
    for level, points in ((55, 16), (56, 18), (58, 18), (59, 20), (62, 20), (63, 22), (64, 24)):  # (Acts 1-4: 16;
        build.call("setLevel", level=level)  # Thrax 56, Armando 59, Oriana 63, the Beast 64)
        assert build.call("pointBudget")["questPoints"] == points, level
    build.call("setLevel", level=90)
    cold90, light90 = resist()

    build.call("setLevel", level=20)
    low = build.call("questOptions")
    assert low["boons"] == [] and 0 < low["questPoints"] < full["questPoints"]
    assert build.call("pointBudget")["questPoints"] == low["questPoints"]
    by_info = {r["label"]: r for r in low["fixed"]}
    sisters = next(r for k, r in by_info.items() if "Sisters of Garukhan" in k)
    beira = next(r for k, r in by_info.items() if "Beira" in k)
    assert not sisters["reached"] and beira["reached"]
    search.conditions.choose_quests()
    cold20, light20 = resist()
    # (the Boons' +5% all elemental resistances went at level 20 too; Sisters' 10% only from Lightning)
    assert light90 - light20 == pytest.approx((cold90 - cold20) + 10), (cold90, light90, cold20, light20)
    assert not any(r["reached"] for r in build.call("questOptions")["fixed"] if r["areaLevel"] > 20)

    # (GGG6 turn 2) the ascendancy points by the 4 sets' area levels (22 / 38 / 55 / 65), in both point readers
    for level, points in ((20, 0), (22, 2), (37, 2), (38, 4), (54, 4), (55, 6), (64, 6), (65, 8), (90, 8)):
        build.call("setLevel", level=level)
        assert build.call("pointBudget")["ascendancy"] == points, level
        assert build.call("questOptions")["ascendancyPoints"] == points, level
    # (GGG6 turn 2) 1.0's own area levels where they differ from PoB 0.5's: Valley of the Titans 21 (PoB 26)
    medallion = next(q for q in build.call("questOptions")["quests"] if "Valley of the Titans" in q["label"])
    assert medallion["areaLevel"] == 21
    monkeypatch.setenv("POE2_RULES", "0.5")
    medallion = next(q for q in build.call("questOptions")["quests"] if "Valley of the Titans" in q["label"])
    assert medallion["areaLevel"] == 26
    monkeypatch.delenv("POE2_RULES", raising=False)
    build.call("setLevel", level=20)

    monkeypatch.setenv("POE2_QUEST_BY_LEVEL", "0")
    assert build.call("pointBudget")["questPoints"] == full["questPoints"]
    assert len(build.call("questOptions")["boons"]) == 3
    assert build.call("pointBudget")["ascendancy"] == 8
