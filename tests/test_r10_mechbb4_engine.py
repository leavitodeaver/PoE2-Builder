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


def test_917_gas_grenade_cloud_radius_on_real_pob(engine, monkeypatch):
    """1.0.0 line 917 / RESEARCH101 R101-68: Assumptions.cloud_stay reads Gas Grenade's 1.0 cloud (1.8 m base growing to
    +100% at gem 20, read at its mean) over PoB's 0.5 Poison Cloud radius; the 0.5 path reads PoB's as before."""
    from builder.request.schema import BuildRequest
    from builder.search.assumptions import Assumptions, main_row
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    payload = make_payload(BuildRequest(main_skill="Gas Grenade", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Gas Grenade"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setAssumptions", mods=[], fields=[])
    row = main_row(build.call("activeSkills")["skills"], "Gas Grenade", None)
    hook = Assumptions(build)
    got10 = hook.cloud_stay(row["group"], "Gas Grenade", 6.0, 3.0, 0.0)
    monkeypatch.setenv("POE2_RULES", "0.5")
    got05 = hook.cloud_stay(row["group"], "Gas Grenade", 6.0, 3.0, 0.0)
    print(row.get("gemLevel"), got10, got05)
    assert got10 is not None and got05 is not None  # (the default boss moves)
    assert "917" in got10[3] and "917" not in got05[3]
    assert got10[1] >= got05[1]  # a bigger cloud: the boss stays in it at least as long


def test_925_galvanic_rounds_can_shock_under_1_0_on_real_pob(engine, monkeypatch):
    """1.0.0 line 925: the bridge drops Galvanic Rounds' (PoB 0.5's Shockburst Rounds) own CannotShock under 1.0
    (installRegainedAbilities10); under 0.5 it still can't Shock. Then models.galvanic_rounds_1_0's 400% more chance."""
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    payload = make_payload(BuildRequest(main_skill="Shockburst Rounds", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Shockburst Rounds"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    fields = ["ShockChancePerHit", "TotalDPS"]
    build.call("setAssumptions", mods=[], fields=[])
    on10 = build.call("stats", fields=fields)
    skill = next(models.Skill.of(s) for s in build.call("activeSkills")["skills"] if s["name"] == "Shockburst Rounds")
    mods, _ = models.galvanic_rounds_1_0(skill)
    build.call("setAssumptions", mods=mods, fields=[])
    more10 = build.call("stats", fields=fields)
    monkeypatch.setenv("POE2_RULES", "0.5")
    build.call("setAssumptions", mods=[], fields=[])
    on05 = build.call("stats", fields=fields)
    print({"1.0": on10, "1.0 + 400% more": more10, "0.5": on05})
    assert on05.get("ShockChancePerHit", 0) == 0
    assert on10["ShockChancePerHit"] > 0
    assert more10["ShockChancePerHit"] > on10["ShockChancePerHit"]  # (x5 before the 100% cap and the roll mean)


def test_960_molten_blast_use_time_on_real_pob(engine, monkeypatch):
    """1.0.0 line 960: Molten Blast at 100% of base attack speed (PoB 0.5's data -25) + 0.2 s Added Attack Time scaled by
    attack speed: a use takes 0.75 x PoB's 0.5 time + 0.2 / m (m: PoB's attack speed multiplier, bridge speedMult)."""
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    payload = make_payload(BuildRequest(main_skill="Molten Blast", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Molten Blast"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setAssumptions", mods=[], fields=[])
    before = build.call("stats", fields=["Speed"])["Speed"]
    skill = next(models.Skill.of(s) for s in build.call("activeSkills")["skills"] if s["name"] == "Molten Blast")
    mods, notes = models.added_attack_time_1_0(skill)
    build.call("setAssumptions", mods=mods, fields=[])
    after = build.call("stats", fields=["Speed"])["Speed"]
    print(before, after, skill.speed_mult, skill.attack_speed_multiplier, notes)
    assert skill.attack_speed_multiplier == pytest.approx(-25)
    assert 1 / after == pytest.approx(0.75 / before + 0.2 / skill.speed_mult, rel=0.02)


def test_harmony_withins_1_0_cost_efficiency_and_the_tagged_count_line_reach_pob(engine):
    """(MECHBB4; 1.0.0 line 620) PoB parses "50% increased Cost Efficiency" on one skill and divides its cost by 1.5
    (CalcOffence 2132); the TotemCount-tagged speed line still moves its Speed."""
    from builder.search import models

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Fireball 20/0 1", main=True)
    engine.call("setAssumptions", mods=[], fields=[])
    plain = engine.call("stats", fields=["ManaCost", "Speed"])
    engine.call("setAssumptions", mods=[models.line("1% increased Cost Efficiency", 50.0, skill="Fireball"),
                                        models.line("1% more Attack and Cast Speed", 100.0, skill="Fireball",
                                                    tag=models.TOTEM_COUNT_TAG)], fields=[])
    got = engine.call("stats", fields=["ManaCost", "Speed"])
    engine.call("setAssumptions", mods=[], fields=[])
    print("HARMONY", plain, got)
    assert got["ManaCost"] == pytest.approx(plain["ManaCost"] / 1.5, abs=1.0)
    assert got["Speed"] == pytest.approx(2 * plain["Speed"], rel=0.02)
