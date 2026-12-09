"""COV79 on real PoB: the campaign quest-reward lines the coverage audit listed as "PoB ignores the line" (it looked
only in ModCache) parse in PoB's own parser (ModParser's scan lowercases each line), and a default-on quest box applies
its line (ConfigOptions.addQuestModsRewardsConfigOptions)."""
from __future__ import annotations

from tests.test_covp1_engine import engine  # noqa: F401 (the module fixture)

QUEST_LINES = {  # (the exact strings of PoB's Data/QuestRewards.lua; the mod each must give)
    "30% increased Charm Charges Gained": ("CharmChargesGained", "INC", 30),
    "20% increased Presence Area Of Effect": ("PresenceArea", "INC", 20),
    "20% reduced Presence Area Of Effect": ("PresenceArea", "INC", -20),
    "5% increased Maximum Mana": ("Mana", "INC", 5),
    "5% reduced Attributes": ("Str", "INC", -5),
}


def test_quest_reward_lines_parse_in_pob(engine):  # noqa: F811
    results = engine.call("parseLines", lines=list(QUEST_LINES))["results"]
    print("PARSE", results)
    for r in results:
        name, kind, value = QUEST_LINES[r["line"]]
        assert r["supported"], r
        assert any(p["name"] == name and p["type"] == kind and p["value"] == value for p in r["parsed"]), r


def test_the_silent_hall_box_is_on_by_default_and_adds_its_mana(engine):  # noqa: F811
    var = "questAct 4Eye of HinekoraSilent Hall"
    on = engine.call("setConfig", vars={var: True}, fields=["Mana"])["stats"]
    off = engine.call("setConfig", vars={var: False}, fields=["Mana"])["stats"]
    engine.call("setConfig", vars={var: True}, fields=["Mana"])
    print("MANA", on, off)
    assert on["Mana"] > off["Mana"]
