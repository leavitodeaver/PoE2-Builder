"""MECH124 (MECH-A), through a real engine: bridge.useRates gives a side minion group's minion's own hits ("minion":
PoB's env.minion output with the group as main), so conditions.side_minion_rows can put them on the boss's bars and
ailments (AUDIT48 A48-11). Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import conditions, models


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _rows(engine, minion: str):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    engine.call("addSkillGroup", text=f"{minion} 20/0 1")
    groups = engine.call("groups")["groups"]
    # (PoB names the group's active skill "<gem> Minion": match the gem, take the skill's own name)
    side = next(g for g in groups if any(n.get("name") == minion for n in g.get("gems") or []))
    name = side["skills"][0]["name"]
    found = {(s["group"], s["name"]): models.Skill.of(s) for s in engine.call("activeSkills")["skills"]}
    rates = engine.call("useRates", indices=[side["index"]], actives=[1])["rates"]
    print(minion, name, rates[0].get("minion"), found.get((side["index"], name)))
    return rates, {(side["index"], 1): found[(side["index"], name)]}, groups


def test_a_skeletal_warriors_minion_row_builds_heavy_stun(engine):
    rates, skills, groups = _rows(engine, "Skeletal Warrior")
    minion = rates[0]["minion"]
    assert minion["Speed"] > 0 and minion["HitChance"] > 0 and minion["HeavyStunBuildupAvg"] > 0
    assert minion["PhysicalHitAverage"] > 0
    main = next(g["index"] for g in groups if g.get("main"))
    rows, side_groups, how = conditions.side_minion_rows(rates, skills, main)
    names = {g["gems"][0]["name"] for g in side_groups}
    assert conditions.buildup_others(rows, side_groups, names, main)["HeavyStun"] > 0, how


def test_a_skeletal_storm_mages_minion_row_shocks(engine):
    rates, skills, groups = _rows(engine, "Skeletal Storm Mage")
    minion = rates[0]["minion"]
    assert minion["Speed"] > 0 and minion.get("LightningHitAverage", 0) > 0
    assert minion.get("ShockChancePerHit", 0) > 0
