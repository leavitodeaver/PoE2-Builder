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
"""R10 MECHBB4 (MECH-B2), on real PoB.

1.0.0 line 1781 ("Fixed a bug where increased reload speed modifiers on crossbows were applying twice the intended
benefit"): the tool reads every crossbow reload from PoB (EffectiveReloadTime; models / assumptions add no reload speed of
their own: checked, grep -i "reload" over builder/ and engine/bridge.lua, 9 Dec), and PoB applies a crossbow's local
"increased Reload Speed" ONCE: Item.lua 2511 folds it into weaponData.ReloadTime and calcLocal removes it from the
item's mod list (t_remove), so calcCrossbowReloadTime's skill-level ReloadSpeed sum doesn't meet it again. So the tool
already carries the INTENDED (1.0) benefit: nothing to halve under 1.0; in 0.5 the game gave twice, which the tool
under-reads (0.5 kept as today)."""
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


def _crossbow(*lines):
    return "\n".join(["Rarity: RARE", "Reload Probe", "Makeshift Crossbow", "Item Level: 80", "Implicits: 0", *lines])


def test_1781_crossbow_reload_speed_counts_once(engine, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Permafrost Bolts", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Permafrost Bolts"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build

    def reload_time(raw):
        build.call("equip", slot="Weapon 1", fields=[], raw=raw)
        build.call("setAssumptions", mods=[], fields=[])
        return build.call("stats", fields=["EffectiveReloadTime"])["EffectiveReloadTime"]

    plain = reload_time(_crossbow())
    faster = reload_time(_crossbow("40% increased Reload Speed"))
    print({"plain": plain, "faster": faster, "ratio": plain / faster})
    assert plain > 0 and faster > 0
    # once: x1.4 (0.8 s base -> 0.57 s, PoB rounds the weapon's time to 2 places); twice would be x1.8
    assert plain / faster == pytest.approx(1.4, abs=0.03)
