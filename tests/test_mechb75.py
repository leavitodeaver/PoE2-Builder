"""MECHB75: a skill's duration from its duration stat set (Tornado Shot's Tornado, SEARCH45's b16 x0.98); the Kaom
embodiment's Physical to Fire conversion reaches PoB (GEM52)."""
import pytest

from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    engine = PobEngine()
    yield engine
    engine.close()
    if enabled:
        faulthandler.enable()


def _bow_search(engine):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    return search


def test_use_rates_reads_tornado_shots_duration_from_its_tornado_set_when_impact_is_calculated(engine):
    """Tornado Shot's duration lives in its 2nd stat set (Tornado; base_skill_effect_duration), its Impact set has
    none (PoB act_dex TornadoShotPlayer): with Impact calculated the row reads the Tornado set's duration, named in
    durationSet; asked for a set by the caller, the row stays that set's own reading."""
    build = _bow_search(engine).build
    index = build.set_group(gems=[{"name": "Tornado Shot", "support": False, "level": 20, "quality": 0,
                                   "enabled": True}])["index"]
    group = next(g for g in build.groups() if g["index"] == index)
    skill = next(s for s in group["skills"] if s["name"] == "Tornado Shot")
    assert skill.get("statSets") == ["Impact", "Tornado"] and (skill.get("statSet") or 1) == 1, skill
    row = build.call("useRates", indices=[index])["rates"][0]
    tornado = build.call("useRates", indices=[index], statSets=[2])["rates"][0]
    impact = build.call("useRates", indices=[index], statSets=[1])["rates"][0]
    assert tornado.get("duration") and tornado["duration"] > 0 and not tornado.get("durationSet")
    assert row.get("duration") == pytest.approx(tornado["duration"]) and row.get("durationSet") == "Tornado", row
    assert impact.get("duration") is None and row["speed"] == pytest.approx(impact["speed"])


def test_the_kaom_conversion_line_turns_the_main_attacks_physical_to_fire_in_pob(engine):
    """kaom_conversion's PoB modifier (PhysicalDamageConvertToFire BASE, the skill's) moves the main attack's
    Physical hit toward Fire in PoB (PoB reads none of Ancestral Cry's own stat)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    # (a Physical Slam: the Lightning Arrow skeleton's hit reads no Physical part, POE2T9164's pre-check)
    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = next(g for g in build.groups() if g["main"])
    row = lambda: build.call("useRates", indices=[main["index"]])["rates"][0]  # noqa: E731
    before = row()
    skill = models.Skill(before["name"].split(":")[0], group=main["index"], attack=True)
    mods, how = models.kaom_conversion(skill, 0.5)
    build.call("setAssumptions", mods=list(search.assumptions.mods) + mods, fields=[])
    after = row()
    # (MECHR29, FIXUP10 item 5, POE2T32043: over the 1.0 data 92.98 -> 43.75 after mitigation, x0.47: the boss's Armour
    # takes a larger share of a smaller hit) the hit BEFORE mitigation halves (PhysicalStoredHitAvg, MECHB107's hand field);
    # the after-mitigation one falls at least that far
    phys = before.get("MainHand.PhysicalStoredHitAvg") or 0  # (an attack: its main hand's averages)
    assert phys > 0 and after.get("MainHand.PhysicalStoredHitAvg", 0) == pytest.approx(phys * 0.5, rel=0.05), (before, after)
    assert after.get("MainHand.PhysicalHitAverage", 0) <= (before.get("MainHand.PhysicalHitAverage") or 0) * 0.5 * 1.05
    assert (after.get("MainHand.FireHitAverage") or 0) > (before.get("MainHand.FireHitAverage") or 0) and "50.0% converted" in how


def test_the_natural_order_puts_each_spirits_damage_lines_on_the_unique_beast_at_one_ninth():
    """R70-11 (MECHB75): a random spirit every 20 s, the 9 animal spirits at equal odds (a LOW stand-in): 80% increased
    Damage 3/9, 30% Skill Speed 3/9, 20% as extra Cold / Lightning / Fire 1/9 each, 100% increased crit 1/9, on the
    Tamed Companion skill only; no beast, nothing."""
    assert models.natural_order_model([]) == ([], [])
    mods, notes = models.natural_order_model([("Tamed Companion", "Mighty Silverfist", 4)])
    got = {m["line"]: m["scale"] for m in mods}
    assert got["Minions deal 1% increased Damage"] == pytest.approx(80 * 3 / 9, abs=1e-3)
    assert got["Minions have 1% increased Skill Speed"] == pytest.approx(30 * 3 / 9, abs=1e-3)
    assert got["Minions have 1% increased Critical Hit Chance"] == pytest.approx(100 / 9, abs=1e-3)
    for kind in ("Cold", "Lightning", "Fire"):
        assert got[f"Minions gain 1% of Damage as Extra {kind} Damage"] == pytest.approx(20 / 9, abs=1e-3)
    assert all(m["skill"] == "Tamed Companion" and m["group"] == 4 for m in mods) and len(mods) == 6  # (MECHB90: that
    # group alone; two beasts share one PoB skill name)
    both, _ = models.natural_order_model([("Tamed Companion", "Mighty Silverfist", 4), ("Tamed Companion", "Anundr", 6)])
    assert {m["group"] for m in both} == {4, 6} and len(both) == 12
    assert notes[0]["confidence"] == "LOW" and "R70-11" in notes[0]["basis"] and "Silverfist" in notes[0]["label"]


def test_pob_reads_the_natural_order_lines_on_one_minion_skill(engine):
    """Each of natural_order_model's lines moves the tagged minion skill's DPS in PoB (the gain-as-extra lines too)."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Fireball", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Fireball"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[{"name": "Skeletal Storm Mage", "support": False, "level": 20, "quality": 0,
                                  "enabled": True}])
    index = next(g["index"] for g in build.groups() if any(s["name"] == models.STORM_MAGE for s in g["skills"]))

    def dps():
        return float((build.call("minionTypes", index=index).get("types") or [{}])[0].get("CombinedDPS") or 0)
    build.call("setAssumptions", mods=[], fields=[])
    before = dps()
    mods, _ = models.natural_order_model([(models.STORM_MAGE, "test", index)])  # (MECHB90: that group alone)
    for mod in mods:
        build.call("setAssumptions", mods=[{**mod, "scale": 100.0}], fields=[])
        assert dps() > before * 1.01, mod["line"]


def test_use_rates_leaves_a_supports_buff_duration_out_of_the_skills_own(engine):
    """PoB maps Ice Bite II's 6 s buff duration onto the supported skill's Duration (sup_int.lua, GlobalEffect Buff,
    while you've Frozen an enemy recently): Bow Shot, no duration of its own, read as kept up once per 6 s (POE2T9158).
    The row gives duration nil and the buff's as buffDuration / buffDurationFrom; a skill's own duration stays."""
    build = _bow_search(engine).build
    index = build.set_group(gems=[{"name": "Bow Shot", "support": False, "level": 20, "quality": 0, "enabled": True},
                                  {"name": "Ice Bite II", "support": True, "level": 1, "quality": 0, "enabled": True}])["index"]
    build.call("setConfig", vars={"conditionFrozenEnemyRecently": True}, fields=[])
    row = next(r for r in build.call("useRates", indices=[index])["rates"])
    assert row.get("duration") is None and row.get("buffDuration") and row["buffDuration"] > 0, row
    assert row.get("buffDurationFrom") == "Ice Bite II", row
    build.call("setConfig", vars={"conditionFrozenEnemyRecently": False}, fields=[])
    row = next(r for r in build.call("useRates", indices=[index])["rates"])
    assert row.get("duration") is None and row.get("buffDuration") is None, row


def test_ball_lightning_hits_the_boss_for_its_balls_time_in_reach():
    """R70-3a (MECHB75): balls on the boss at once = casts/s x 2 (bolt range + boss radius) / (4 m/s x projectile
    speed); the group's hit time 0.2 s / that; only the main "Ball Lightning" set; no casts, nothing."""
    ball = models.Skill(models.BALL_LIGHTNING, group=2, spell=True)
    stats = {"Speed": 1.5, "AreaOfEffectRadius": 18, "ProjectileSpeedMod": 1.0}
    mods, notes = models.ball_lightning_model(ball, stats, 1.0, "the boss's 1 m")
    balls = 1.5 * 2 * (1.8 + 1.0) / 4.0
    assert mods == [{"kind": "SkillData", "skill": "Ball Lightning", "key": "hitTimeOverride",
                     "value": pytest.approx(0.2 / balls, abs=1e-4)}]
    assert notes[0]["value"] == f"x{balls:.3f}" and "not capped" in notes[0]["basis"]  # (no distance: MECHB76)
    faster = models.ball_lightning_model(ball, {**stats, "ProjectileSpeedMod": 2.0}, 1.0, "r")[0][0]["value"]
    assert faster == pytest.approx(0.4 / balls, abs=1e-4)  # (half the time in reach)
    infused = models.Skill(models.BALL_LIGHTNING, group=2, spell=True, stat_set="Fire-Infused")
    assert models.ball_lightning_model(infused, stats, 1.0, "r") == ([], [])
    assert models.ball_lightning_model(ball, {**stats, "Speed": 0}, 1.0, "r") == ([], [])


def test_pob_takes_ball_lightnings_group_hit_time(engine):
    """The model's SkillData hitTimeOverride reaches PoB's Ball Lightning: one ball on the boss keeps PoB's DPS; half the
    hit time, twice the DPS."""
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=models.BALL_LIGHTNING, level=90))
    skeleton = enumerate_skeletons(Context(payload), [models.BALL_LIGHTNING])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = next(g for g in build.groups() if g["main"])
    build.call("setAssumptions", mods=[], fields=[])
    before = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    build.call("setAssumptions", mods=models.ball_lightning_model(
        models.Skill(models.BALL_LIGHTNING, group=group["index"], spell=True),
        {"Speed": 2.0, "AreaOfEffectRadius": 18, "ProjectileSpeedMod": 1.8}, 0.0, "r")[0], fields=[])  # (2 casts x 3.6 m / 7.2 m/s: 1 ball, 0.2 s)
    same = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    assert same == pytest.approx(before, rel=0.02)
    build.call("setAssumptions", mods=[{"kind": "SkillData", "skill": models.BALL_LIGHTNING, "key": "hitTimeOverride",
                                        "value": 0.1}], fields=[])
    after = build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    assert before > 0 and after == pytest.approx(2 * before, rel=0.02), (before, after)
