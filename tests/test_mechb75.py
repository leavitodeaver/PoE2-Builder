"""MECHB75: a skill's duration from its duration stat set (Tornado Shot's Tornado, SEARCH45's b16 x0.98); the Kaom
embodiment's Physical to Fire conversion reaches PoB (GEM52)."""
import pytest

from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload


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
    search = _bow_search(engine)
    build = search.build
    main = next(g for g in build.groups() if g["main"])
    row = lambda: build.call("useRates", indices=[main["index"]])["rates"][0]  # noqa: E731
    before = row()
    skill = models.Skill(before["name"].split(":")[0], group=main["index"], attack=True)
    mods, how = models.kaom_conversion(skill, 0.5)
    build.call("setAssumptions", mods=list(search.assumptions.mods) + mods, fields=[])
    after = row()
    phys = before.get("PhysicalHitAverage") or 0
    # (Lightning Arrow converts 80% of its Physical itself; the non-skill conversion takes from what's left)
    assert phys > 0 and after.get("PhysicalHitAverage", 0) < phys * 0.9, (before, after)
    assert (after.get("FireHitAverage") or 0) > (before.get("FireHitAverage") or 0) and "50.0% converted" in how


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
