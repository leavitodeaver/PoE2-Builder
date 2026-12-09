"""R10 MECHBB4 (MECH-B2), on real PoB. (TRAIN171: only the tests of the MECHBB4 fixes this train takes; its other
tests, of MECHBB4 commits not in this train, come with those commits.)"""
import faulthandler

import pytest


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



def test_a65_92_sunders_attack_time_holds_over_settles(engine, monkeypatch):
    """TRAIN171's A65-92 (probe POE2T16447): under 1.0 Sunder's Added Attack Time and its 100%-of-base speed came and
    went on alternate settles (666.85 / 509.48 DPS), the bridge reading the data's attackSpeedMultiplier from skillData,
    where the tool's own SkillData 0 lands. Read from the level data now: every settle gives the same rate."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Sunder", ascendancies=["Warbringer"], level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Sunder"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    seen = []
    for _ in range(4):
        search.settle()
        sunder = next(s for s in build.call("activeSkills")["skills"] if s["name"] == "Sunder")
        seen.append((round(build.call("stats", fields=["Speed"])["Speed"], 4), sunder.get("attackSpeedMultiplier"),
                     any(m.get("tag") == "AddedAttackTime10" for m in search.assumptions.mods)))
    print(seen)
    assert seen[0][1] == -60  # (the data's own, whatever the tool's SkillData)
    assert all(s == seen[-1] for s in seen[1:]) and seen[-1][2]  # (the same rate every settle, the added time on)


def test_eye_of_winter_projectile_more_reaches_its_shard_rate(engine):
    """(MECHBB4; TRAIN171's Eye of Winter item) the bridge's projectileMore is PoB's ProjectileCount MORE product, so
    models.eye_shard_rate cuts 1.0's 10 base shards x it: 50% more shards on the Eye's 30 -> PoB 45, 1.0 30."""
    from builder.search import models

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Eye of Winter 20/0 1", main=True)

    def read():
        row = next(s for s in engine.call("activeSkills")["skills"] if s["name"] == models.EYE)
        return models.Skill.of(row), engine.call("stats", fields=["ProjectileCount"])["ProjectileCount"]

    engine.call("setAssumptions", mods=[], fields=[])
    plain, count = read()
    engine.call("setAssumptions", mods=[models.raw_mod("ProjectileCount", "MORE", 50, models.EYE)], fields=[])
    more, count_more = read()
    engine.call("setAssumptions", mods=[], fields=[])
    print("EYE", plain.projectile_more, count, more.projectile_more, count_more,
          models.eye_shard_rate(more, count_more))
    assert plain.projectile_more == 1.0 and count == pytest.approx(30)
    assert more.projectile_more == pytest.approx(1.5) and count_more == pytest.approx(45)
    assert models.eye_shard_rate(more, count_more) == pytest.approx(30)
