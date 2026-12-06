"""GEM74: real-PoB checks of the storm travel reader (Assumptions.storm_travel, RESEARCH97 R96-5): the supports' travel
speed reaches the bridge, the storm's Duration and radius are read, and the cut follows the fight distance."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest


@pytest.fixture(scope="module")
def search():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    payload = make_payload(BuildRequest(main_skill="Firestorm", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Firestorm"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    yield search
    if enabled:
        faulthandler.enable()


@pytest.mark.parametrize("support,more", [("Advancing Storm", 0.0), ("Morgana's Tempest", 60.0)])
def test_storm_travel_reads_the_support_and_the_distance(search, support, more):
    from builder.search import models

    build = search.build
    main = build.main_group()
    old = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
    skill = next(models.Skill.of(s) for s in build.call("activeSkills")["skills"] if s.get("name") == "Firestorm")
    build.call("setGroup", index=main["index"], gems=[{"name": "Firestorm", "level": 19}, {"name": support}], main=True)
    try:
        raw = build.call("activeSkills", supportStats=[models.STORM_TRAVEL_SPEED_STAT, models.STORM_TRAVEL_MORE_STAT])
        got = next(s for s in raw["skills"] if s.get("name") == "Firestorm")
        print(support, got.get("supportStats"))
        assert got["supportStats"][models.STORM_TRAVEL_SPEED_STAT] == 25
        assert float(got["supportStats"].get(models.STORM_TRAVEL_MORE_STAT, 0)) == more
        build.call("setConfig", vars={"enemyDistance": 80}, fields=[])
        mods, notes = search.assumptions.storm_travel(skill, build.main_group(), set())
        print(notes)
        assert notes and 0 < float(notes[0]["value"][1:]) < 1 and mods
        build.call("setConfig", vars={"enemyDistance": 10}, fields=[])
        assert search.assumptions.storm_travel(skill, build.main_group(), set()) == ([], [])
    finally:
        build.call("setGroup", index=main["index"], gems=old, main=True)


def test_crystal_explosion_count_reads_the_wall_breaker_and_reach(search):
    # (GEM74, A61-5 / R97-4) a Glacial Bolt group: one crystal broken by the build's own hits, ~8 on both walls with Gelid
    # Palm (4 a wall line), times the boss's stay in reach
    from builder.search.assumptions import crystal_explosion_count

    build = search.build
    bolt = build.call("setGroup", gems=[{"name": "Glacial Bolt", "level": 19}])
    try:
        index = bolt["group"]["index"]
        spot = next(n for n, x in enumerate(next(g for g in build.groups() if g["index"] == index)["skills"], 1)
                    if x["name"] == "Glacial Bolt")
        one, how = crystal_explosion_count(build, "Glacial Bolt", index, spot)
        print(one, how)
        assert 0 < one <= 1.0
        palm = build.call("setGroup", gems=[{"name": "Gelid Palm"}])
        try:
            more, how = crystal_explosion_count(build, "Glacial Bolt", index, spot)
            print(more, how)
            assert more == pytest.approx(8 * one, rel=0.05) and "Gelid Palm" in how
        finally:
            build.call("removeGroup", index=palm["group"]["index"])
    finally:
        build.call("removeGroup", index=bolt["group"]["index"])
