"""R10 MECHBC1: the 1.0 rules through a real PoB engine (booked through the probe server / the queue, never locally)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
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


def spark(engine) -> Search:
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"],
                                        require=Choices(skills=["Mana Tempest"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_unbound_1_0_buff_reaches_pob_only_while_unbound(engine, monkeypatch):
    """1.0.0 line 807: 50% more Elemental Damage and the Can<Ailment> flags under Condition:Unbound; no 80% more Shock
    chance: an all-Lightning Spark's Shock chance rises only with its damage (x1.5), not x1.8 x 1.5."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    search = spark(engine)
    build = search.build
    mods, _ = models.unbound_model(["Grants Skill: Unbound Avatar"])
    assert len(mods) == 5
    fields = ["CombinedDPS", "ShockChancePerHit"]
    plain = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    off = build.call("stats", fields=fields)
    assert off["CombinedDPS"] == pytest.approx(plain["CombinedDPS"])
    build.set_config({"Unbound": True})
    on = build.call("stats", fields=fields)
    assert on["CombinedDPS"] > off["CombinedDPS"] * 1.4
    if 0 < off.get("ShockChancePerHit", 0) < 40:
        assert on["ShockChancePerHit"] == pytest.approx(off["ShockChancePerHit"] * 1.5, rel=0.02)
    build.set_config({"Unbound": False})
    build.call("setAssumptions", mods=search.assumptions.mods, fields=[])


def test_voltaic_fulmination_level_percent_is_read_for_the_1_0_rescale(engine, monkeypatch):
    """1.0.0 line 1241: assumptions.voltaic_fulmination reads the explosion's level % (skill_specific_stat_description_mode,
    5-14 in PoB 0.5 data) from activeSkills to rescale PoB's hit to 1.0's 15%."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    build = spark(engine).build
    build.call("setGroup", fullDPS=True, gems=[
        {"name": "Spark", "support": False, "level": 20, "quality": 0, "enabled": True},
        {"name": "Eonyr's Thunder", "support": True, "level": 1, "quality": 0, "enabled": True}])
    got = [x for x in build.call("activeSkills", levelStats=[models.VOLTAIC_FULMINATION])["skills"]
           if x["name"] == models.VOLTAIC_FULMINATION]
    assert got, [x["name"] for x in build.call("activeSkills")["skills"]]
    percent = models.number((got[0].get("levelStats") or {}).get("skill_specific_stat_description_mode"))
    assert 5 <= percent <= 14, got[0]


def test_his_foul_emergence_1_0_cast_time_reaches_pobs_use_rate(engine, monkeypatch):
    """1.0.0 line 524: castTimeOverride 2.4 and TotalCastTime -1 on His Foul Emergence: PoB's use rate goes from
    1 / (1 / speed + 1) to 1 / (2.4 / speed)."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    search = spark(engine)
    build = search.build
    build.call("setGroup", gems=[{"name": "His Foul Emergence", "support": False, "level": 20, "quality": 0,
                                  "enabled": True}])
    raw = next((x for x in build.call("activeSkills")["skills"] if x["name"] == "His Foul Emergence"), None)
    if raw is None:
        pytest.skip("PoB won't socket the item-granted His Foul Emergence as a gem here")
    hfe = models.Skill.of(raw)
    assert hfe.cast_time_10_from == (1.0, 1.0), raw
    # (its 8 s cooldown caps PoB's Speed: lifted in each, CalcOffence's CooldownDoesNotLimitSkillSpeed)
    free = [models.raw_mod("CooldownDoesNotLimitSkillSpeed", "FLAG", 1, "His Foul Emergence")]
    mods, _ = r10_mechb3.cast_time_10_mods([hfe])
    over = [m for m in mods if m.get("kind") == "SkillData"]
    minus = [m for m in mods if m.get("kind") == "Raw"]

    def speed(extra):
        build.call("setAssumptions", mods=search.assumptions.mods + free + extra, fields=[])
        return models.number(build.call("useRates", indices=[raw["group"]], actives=[1])["rates"][0].get("speed"))

    before, only_over, only_minus, after = speed([]), speed(over), speed(minus), speed(over + minus)
    seen = (raw.get("castTime"), raw.get("totalTimeAdded"), before, only_over, only_minus, after)
    # (POE2T14402: PoB scales the +s by the same speed factor as the base, so without it the use rate is the 1 s base's
    # s, and with the override s / 2.4; the 0.5 rate is slower than s: 1 / (1 / s + the scaled +1 s))
    s = only_minus
    assert before < s and only_over < before, seen
    assert after == pytest.approx(s / 2.4, rel=0.01), seen


def test_inevitable_attack_crits_flag_reaches_attacks_only(engine, monkeypatch):
    """1.0.0 line 257: the Attack-keyword InevitableCriticalHits flag gives an Attack 100% crit chance in PoB."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    payload = make_payload(BuildRequest(main_skill="Leap Slam", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Leap Slam"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    plain = models.number(build.call("stats", fields=["CritChance"])["CritChance"])
    mods, _ = r10_mechb3.inevitable_attack_crits(["Inevitable Attack Critical Hits"])
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    sure = models.number(build.call("stats", fields=["CritChance"])["CritChance"])
    assert plain < 100 and sure == pytest.approx(100.0), (plain, sure)


def test_pob_does_not_parse_the_rain_skills_projectile_line(engine):
    """1.0.0 line 1460: PoB 0.5 has no "Rain Skills fire an additional Projectile" form: it must not read the line as
    the all-skills "Skills fire an additional Projectile" (r10_mechb3.rain_projectiles adds it on Rain skills only)."""
    parsed = engine.call("parseLines", lines=["Rain Skills fire an additional Projectile"])["results"][0]
    assert not parsed.get("supported") or not any(m.get("name") == "ProjectileCount" and not m.get("tags")
                                                  for m in parsed.get("parsed") or []), parsed


def test_life_cost_added_physical_reaches_an_attacks_hit(engine, monkeypatch):
    """1.0.0 line 220: PoB's LifeCost field reads (0 without Blood Magic), and the Attack-keyword PhysicalMin / Max
    BASE mods raise Leap Slam's hit."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    payload = make_payload(BuildRequest(main_skill="Leap Slam", ascendancies=["Titan"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Leap Slam"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    got = build.call("stats", fields=["LifeCost", "CombinedDPS"])
    mods, _ = r10_mechb3.life_cost_physical(30, models.Skill("Leap Slam", 1, attack=True, melee=True), 1000.0)
    build.call("setAssumptions", mods=search.assumptions.mods + mods, fields=[])
    more = models.number(build.call("stats", fields=["CombinedDPS"]).get("CombinedDPS"))
    assert more > models.number(got.get("CombinedDPS")) * 1.05, (got, more)


def test_snap_1_0_base_cast_time_reaches_pobs_use_rate(engine, monkeypatch):
    """1.0.0 line 944: Snap 0.75 s (PoB 0.5 data 0.5 s): castTimeOverride alone slows PoB's use rate x0.5 / 0.75."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    search = spark(engine)
    build = search.build
    build.call("setGroup", gems=[{"name": "Snap", "support": False, "level": 20, "quality": 0, "enabled": True}])
    raw = next(x for x in build.call("activeSkills")["skills"] if x["name"] == "Snap")
    snap = models.Skill.of(raw)
    assert snap.cast_time_10_from == (0.5, 0.0), raw
    free = [models.raw_mod("CooldownDoesNotLimitSkillSpeed", "FLAG", 1, "Snap")]

    def speed(extra):
        build.call("setAssumptions", mods=search.assumptions.mods + free + extra, fields=[])
        return models.number(build.call("useRates", indices=[raw["group"]], actives=[1])["rates"][0].get("speed"))

    before, after = speed([]), speed(r10_mechb3.cast_time_10_mods([snap])[0])
    assert after == pytest.approx(before * 0.5 / 0.75, rel=0.02), (before, after)
