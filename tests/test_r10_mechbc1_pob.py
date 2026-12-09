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


def boss_build(engine, skill: str, ascendancy: str) -> Search:
    payload = make_payload(BuildRequest(main_skill=skill, ascendancies=[ascendancy], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    return search


def test_lightning_conduit_1_0_damage_more_reaches_pobs_dps(engine, monkeypatch):
    """AUDIT66 A66-20 (1.0.0 line 940): the Damage MORE of 531 / 757 alone (its cast-time mods left out) moves PoB's
    Lightning Conduit DPS by that ratio, on PoB's 0.5 data (the tell set)."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    search = boss_build(engine, "Lightning Conduit", "Stormweaver")
    build = search.build
    raw = next(x for x in build.call("activeSkills")["skills"] if x["name"] == "Lightning Conduit")
    conduit = models.Skill.of(raw)
    assert conduit.cast_time_10_from is not None, raw
    damage = [m for m in r10_mechb3.cast_time_10_mods([conduit])[0] if m.get("name") == "Damage"]
    assert len(damage) == 1

    def dps(extra):
        build.call("setAssumptions", mods=search.assumptions.mods + extra, fields=[])
        return models.number(build.call("stats", fields=["CombinedDPS"]).get("CombinedDPS"))

    before, after = dps([]), dps(damage)
    assert before > 0 and after == pytest.approx(before * 531 / 757, rel=0.02), (before, after)


def test_snap_0_5_data_has_the_unique_bonus_and_the_1_0_cut_reaches_its_hit(engine, monkeypatch):
    """AUDIT66 A66-20 (1.0.0 line 944): PoB 0.5's Snap carries snap_damage_+%_final_if_created_from_unique 50 (so a boss
    preset, Unique, gets it), and the 1.0 Damage MORE x1/1.5 cuts Snap's Cold hit by that."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    search = spark(engine)
    build = search.build
    build.call("setGroup", gems=[{"name": "Snap", "support": False, "level": 20, "quality": 0, "enabled": True}])
    rows = build.call("activeSkills", levelStats=["Snap"])["skills"]
    raw = next(x for x in rows if x["name"] == "Snap")
    stats = next((x.get("levelStats") or {} for x in rows if x["name"] == "Snap" and x.get("levelStats")), {})
    print("PROBE snap levelStats", raw.get("statSet"), stats)
    assert models.number(stats.get("snap_damage_+%_final_if_created_from_unique")) == 50, stats
    snap = models.Skill.of(raw)
    damage = [m for m in r10_mechb3.cast_time_10_mods([snap])[0] if m.get("name") == "Damage"]
    assert len(damage) == 1, (snap.stat_set, damage)

    def hit(extra):
        build.call("setAssumptions", mods=search.assumptions.mods + extra, fields=[])
        row = build.call("useRates", indices=[raw["group"]], actives=[1])["rates"][0]
        return sum(models.number(row.get(f"{t}HitAverage")) for t in models.DAMAGE_TYPES)

    before, after = hit([]), hit(damage)
    assert before > 0 and after == pytest.approx(before / 1.5, rel=0.02), (before, after)


def test_olroths_conviction_on_primal_bounty_is_read_from_pobs_support_stats(engine, monkeypatch):
    """R101-45 (1.0.0 line 740): Spirit Walker's Primal Bounty node grants the skill; Olroth's Conviction in its group
    gives support_empowers_x_additional_other_skills 2 on Primal Bounty, the bridge read Assumptions uses for `olroth`."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    search = boss_build(engine, "Lightning Spear", "Spirit Walker")
    build = search.build
    node = next(i for i, n in search.ctx.nodes.items() if n.get("name") == "Primal Bounty" and n.get("ascendancy"))
    build.allocate(add=[node])
    search.gems.resolve()
    group = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == models.PRIMAL_BOUNTY)
    build.set_group(index=group["index"], gems=[{"name": models.PRIMAL_BOUNTY, "level": 20, "quality": 0},
                                                {"name": "Olroth's Conviction", "level": 1, "quality": 0}])
    olroth = max((models.number((s.get("supportStats") or {}).get(models.OLROTH_EMPOWERS))
                  for s in build.call("activeSkills", supportStats=[models.OLROTH_EMPOWERS])["skills"]
                  if s.get("name") == models.PRIMAL_BOUNTY and not s.get("disabled")), default=0.0)
    assert olroth == 2


def test_elemental_discharge_1_0_reads_the_builds_int_and_scores_at_the_fixed_150(engine, monkeypatch):
    """AUDIT65 A65-56: under 1.0 the hook reads PoB's Int and the note says the hit is read at 150 Intelligence; the
    DPS is PoB's hit x150 / Int (the 0.5 rules give PoB's own)."""
    from builder.search.assumptions import elemental_discharge

    search = boss_build(engine, "Spark", "Stormweaver")
    build = search.build
    main = build.main_group()
    build.call("setGroup", index=main["index"], gems=[{"name": "Spark"}, {"name": "Elemental Discharge"}], main=True,
               fullDPS=True, fields=["FullDPS"])
    build.ailment_uptimes = {"Ignited": 0.0, "Shocked": 0.5, "Frozen": 0.0}
    intelligence = models.number(build.call("stats", fields=["Int"]).get("Int"))
    assert intelligence > 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    old, _ = elemental_discharge(build, None)
    monkeypatch.delenv("POE2_RULES", raising=False)
    new, notes = elemental_discharge(build, None)
    assert "fixed 150 Intelligence" in notes[0]["basis"]
    assert new == pytest.approx(old * models.DISCHARGE_INT_10 / intelligence, rel=0.01), (old, new, intelligence)


def test_unique_granted_skills_1_0_mods_reach_pob(engine, monkeypatch):
    """COV75's routed lines: PoB 0.5's data still has the old numbers (Coiling Bolts 7% crit, Starfall's Small Star 8%,
    Embrace The Fall 0.65 s + 0.6 s; this fails once PoB ships 1.0's: the signal to drop the rows), and the
    GRANTED_10 mods move PoB: crit x(new / old) at PoB's own increases, Embrace The Fall's rate 1 / (1.5 s / speed)."""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    search = spark(engine)
    build = search.build

    def row(skill_id, name, extra):
        build.call("setGroup", gems=[{"skillId": skill_id, "name": name, "support": False, "level": 20, "quality": 0,
                                      "enabled": True}])
        raw = next(x for x in build.call("activeSkills")["skills"] if x["name"] == name)
        mods = r10_mechb3.granted_skills_10([models.Skill.of(raw)])[0] if extra else []
        free = [models.raw_mod("CooldownDoesNotLimitSkillSpeed", "FLAG", 1, name)]
        build.call("setAssumptions", mods=search.assumptions.mods + free + mods, fields=[])
        got = build.call("useRates", indices=[raw["group"]], actives=[1])["rates"][0]
        print("PROBE", name, extra, raw.get("statSet"), {k: got.get(k) for k in ("CritChance", "speed")})
        return got

    before, after = row("CoilingBoltsPlayer", "Coiling Bolts", False), row("CoilingBoltsPlayer", "Coiling Bolts", True)
    assert models.number(after["CritChance"]) == pytest.approx(models.number(before["CritChance"]) * 9 / 7, rel=0.03)
    # the item-granted skills (no gem): the uniques by their grant line, the skill's rows read by name
    def granted(slot, raw_item, name, extra):
        build.call("equip", slot=slot, raw=raw_item, fields=[])
        rows = [x for x in build.call("activeSkills")["skills"] if x["name"] == name]
        assert rows, [x["name"] for x in build.call("activeSkills")["skills"]]
        raw = rows[0]
        mods = r10_mechb3.granted_skills_10([models.Skill.of(raw)])[0] if extra else []
        free = [models.raw_mod("CooldownDoesNotLimitSkillSpeed", "FLAG", 1, name)]
        build.call("setAssumptions", mods=search.assumptions.mods + free + mods, fields=[])
        got = [r for p in range(1, 5)
               for r in build.call("useRates", indices=[raw["group"]], actives=[p])["rates"] if r.get("name") == name]
        print("PROBE", name, extra, raw, [{k: r.get(k) for k in ("CritChance", "speed", "statSet")} for r in got])
        return got[0]

    wand = "Rarity: UNIQUE\nRuneseeker's Call\nRunic Fork\nImplicits: 1\nGrants Skill: Level 20 The Stars Answer"
    before, after = granted("Weapon 1", wand, "Starfall", False), granted("Weapon 1", wand, "Starfall", True)
    assert models.number(after["CritChance"]) > models.number(before["CritChance"])
    shield = ("Rarity: UNIQUE\nNightfall\nFortress Tower Shield\nImplicits: 1\nGrants Skill: Level 20 Soaring Midnight")
    before = granted("Weapon 2", shield, "Embrace The Fall", False)
    after = granted("Weapon 2", shield, "Embrace The Fall", True)
    # PoB scales the +0.6 s like the base (probe POE2T14409: removing it alone takes 1.635 s to 0.966 s, 0.669 s, not 0.6 s), so the
    # check: the 1.0 time = the time without the +0.6 s x 1500 / 650 (the base override exactly)
    no_total = [models.raw_mod("TotalAttackTime", "BASE", -0.6, "Embrace The Fall")]
    build.call("setAssumptions", mods=search.assumptions.mods + no_total, fields=[])
    bare = [r for p in range(1, 5) for r in build.call("useRates", indices=[before["group"]] if before.get("group")
                                                       else [6], actives=[p])["rates"]
            if r.get("name") == "Embrace The Fall"][0]
    assert 1 / models.number(after["speed"]) == pytest.approx(1 / models.number(bare["speed"]) * 1500 / 650, rel=0.01)
    assert models.number(after["speed"]) < models.number(before["speed"])
