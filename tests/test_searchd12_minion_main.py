"""(SEARCHD12; THE USER's ruling 9 Dec ~12:00) 'minions required' with no named main = a minion-damage main (pure)."""
from __future__ import annotations

from builder.request.constraints import MINION_MECHANIC, minion_damage_main
from builder.search import screen_rank

CARRIERS = {"Skeletal Warrior": {"minion", "persistent"}, "Pain Offering": {"minion", "buff"}, "Spark": {"spell"}}


def facts(main, minion_dps, player_dps):
    gems = [{"name": main, "enabled": True, "support": False}, {"name": "Pain Offering", "enabled": True, "support": False}]
    return {"skillGroups": [{"main": True, "enabled": True, "gems": gems}],
            "stats": {"Minion.CombinedDPS": minion_dps, "CombinedDPS": player_dps}}


def test_minion_damage_main():
    assert MINION_MECHANIC == "minion"
    assert minion_damage_main(facts("Skeletal Warrior", 5000.0, 0.0), CARRIERS)
    assert not minion_damage_main(facts("Pain Offering", 0.0, 0.0), CARRIERS)  # a utility minion: no minion damage
    assert not minion_damage_main(facts("Spark", 0.0, 9000.0), CARRIERS)  # a token minion beside a non-minion main
    assert not minion_damage_main(facts("Skeletal Warrior", 100.0, 900.0), CARRIERS)  # the player's damage leads


class _Req:
    def __init__(self, main=None, mechanics=()):
        self.main_skill = main
        self.require = type("Choices", (), {"mechanics": list(mechanics)})()


def test_minion_main_wanted():
    assert screen_rank.minion_main_wanted(_Req(mechanics=["Minion"]))
    assert not screen_rank.minion_main_wanted(_Req(main="Spark", mechanics=["minion"]))  # a named main decides
    assert not screen_rank.minion_main_wanted(_Req(mechanics=["fire"]))


def test_minion_carrier_and_rank():
    ctx = type("Ctx", (), {"gems": {"Skeletal Warrior": {"tags": ["minion"], "skillTypes": ["Persistent"]},
                                    "Spark": {"tags": ["spell"], "skillTypes": ["Spell"]}}})()
    assert screen_rank.minion_carrier(ctx, "Skeletal Warrior") and not screen_rank.minion_carrier(ctx, "Spark")
    assert screen_rank.minion_rank({"rank": 4000.0, "minion": 4000.0, "player": 0.0}) == 4000.0
    assert screen_rank.minion_rank({"rank": 1500.0, "minion": 0.0, "player": 1500.0}) == 0.0  # Unearth's own spikes
    assert screen_rank.minion_rank({"rank": 10.0, "minion": 0.0, "player": 0.0}) == 0.0  # Pain Offering
