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
    5-14 in PoB 0.5 data) from activeSkills to rescale PoB's hit to 1.0's 15%. (E0: the live 1.0.1 data gives the 15.)"""
    monkeypatch.delenv("POE2_RULES", raising=False)
    build = spark(engine).build
    build.call("setGroup", fullDPS=True, gems=[
        {"name": "Spark", "support": False, "level": 20, "quality": 0, "enabled": True},
        {"name": "Eonyr's Thunder", "support": True, "level": 1, "quality": 0, "enabled": True}])
    got = [x for x in build.call("activeSkills", levelStats=[models.VOLTAIC_FULMINATION])["skills"]
           if x["name"] == models.VOLTAIC_FULMINATION]
    assert got, [x["name"] for x in build.call("activeSkills")["skills"]]
    percent = models.number((got[0].get("levelStats") or {}).get("skill_specific_stat_description_mode"))
    assert percent == 15, got[0]


def cast_seconds(engine, name: str) -> tuple:
    """(PoB's row, the 1.0 correction of its cast time, its use rate with the cooldown lifted, m) for a level 20 gem group
    beside the Spark build: PoB's rate is m / cast time, m the build's cast speed."""
    from builder.search import r10_mechb3

    search = spark(engine)
    build = search.build
    build.call("setGroup", gems=[{"name": name, "support": False, "level": 20, "quality": 0, "enabled": True}])
    raw = next((x for x in build.call("activeSkills")["skills"] if x["name"] == name), None)
    if raw is None:
        pytest.skip(f"PoB won't socket {name} as a gem here")
    skill = models.Skill.of(raw)
    free = [models.raw_mod("CooldownDoesNotLimitSkillSpeed", "FLAG", 1, name)]

    def speed(extra):
        build.call("setAssumptions", mods=search.assumptions.mods + free + extra, fields=[])
        return models.number(build.call("useRates", indices=[raw["group"]], actives=[1])["rates"][0].get("speed"))

    plain = speed([])
    twice = speed([{"kind": "SkillData", "skill": name, "key": "castTimeOverride", "value": 2 * models.number(raw["castTime"])}])
    return raw, skill, r10_mechb3.cast_time_10_mods([skill]), plain, twice


def test_his_foul_emergence_1_0_cast_time_is_pobs_own(engine, monkeypatch):
    """1.0.0 line 524: His Foul Emergence takes 2.4 s to cast. (E0: the live 1.0.1 data has the 2.4 s itself, so the
    correction of 0.5's 1 s + 1 s adds nothing and PoB's use rate runs on it. Was: castTimeOverride 2.4 and TotalCastTime -1
    over 0.5's data.)"""
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw, skill, fix, plain, twice = cast_seconds(engine, "His Foul Emergence")
    print("PROBE foul", raw.get("castTime"), raw.get("totalTimeAdded"), plain, twice)
    assert raw["castTime"] == pytest.approx(2.4) and not raw.get("totalTimeAdded")
    assert skill.cast_time_10_from is None and fix == ([], [])
    assert plain > 0 and twice == pytest.approx(plain / 2, rel=0.02)  # (the rate runs on that cast time alone)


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


def test_snap_1_0_base_cast_time_is_pobs_own(engine, monkeypatch):
    """1.0.0 line 944: Snap 0.75 s. (E0: the live 1.0.1 data's own; 0.5's 0.5 s needed castTimeOverride.)"""
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw, skill, fix, plain, twice = cast_seconds(engine, "Snap")
    print("PROBE snap", raw.get("castTime"), plain, twice)
    assert raw["castTime"] == pytest.approx(0.75)
    assert skill.cast_time_10_from is None and fix == ([], [])
    assert plain > 0 and twice == pytest.approx(plain / 2, rel=0.02)


def boss_build(engine, skill: str, ascendancy: str) -> Search:
    payload = make_payload(BuildRequest(main_skill=skill, ascendancies=[ascendancy], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    return search


def test_lightning_conduit_holds_1_0s_numbers_and_takes_no_cut(engine, monkeypatch):
    """AUDIT66 A66-20 (1.0.0 line 940): 1.0's Lightning Conduit is a 2.4 s cast of 133-398 at level 20, 531 / 757 of 0.5's
    hit. (E0: the live 1.0.1 data's own numbers, so the correction gives no cast time and no Damage mod.)"""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    build = boss_build(engine, "Lightning Conduit", "Stormweaver").build
    raw = next(x for x in build.call("activeSkills")["skills"] if x["name"] == "Lightning Conduit")
    conduit = models.Skill.of(raw)
    assert raw["castTime"] == pytest.approx(2.4), raw
    assert conduit.cast_time_10_from is None and r10_mechb3.cast_time_10_mods([conduit]) == ([], [])
    code = ('local l = data.skills["LightningConduitPlayer"].statSets[1].levels[20]; '
            'return tostring(l[1]) .. " " .. tostring(l[2])')
    real = engine._real() if hasattr(engine, "_real") else engine
    assert [bytes(x) for x in real.lua.run(code, "bc1_conduit")] == [b"133 398"]
    assert models.number(build.call("stats", fields=["CombinedDPS"]).get("CombinedDPS")) > 0


def test_snap_has_no_unique_bonus_left_and_takes_no_cut(engine, monkeypatch):
    """AUDIT66 A66-20 (1.0.0 line 944): 0.5's Snap dealt 50% more from a Unique enemy's ailment
    (snap_damage_+%_final_if_created_from_unique), which 1.0 took out. (E0: the live 1.0.1 Snap carries no such stat, so
    our x1/1.5 isn't added either.)"""
    from builder.search import r10_mechb3

    monkeypatch.delenv("POE2_RULES", raising=False)
    build = spark(engine).build
    build.call("setGroup", gems=[{"name": "Snap", "support": False, "level": 20, "quality": 0, "enabled": True}])
    rows = [x for x in build.call("activeSkills", levelStats=["Snap"])["skills"] if x["name"] == "Snap"]
    stats = next((x.get("levelStats") or {} for x in rows if x.get("levelStats")), {})
    print("PROBE snap levelStats", rows[0].get("statSet"), stats)
    assert stats and not stats.get("snap_damage_+%_final_if_created_from_unique"), stats
    assert not [m for m in r10_mechb3.cast_time_10_mods([models.Skill.of(rows[0])])[0] if m.get("name") == "Damage"]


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


def test_elemental_discharge_uses_pobs_own_1_0_hit(engine, monkeypatch):
    """AUDIT65 A65-56 / RECHECK3B: 1.0's hit is a flat base by gem level, not a share of Intelligence. (E0: PoB's own hit on
    the live 1.0.1 data is that one, so the rescale from 0.5's stays out and the note gives no gem level: the DPS is PoB's
    Lightning hit at the Shocked share alone. A Spark one gem level lower hits for less, the same Intelligence.)"""
    from builder.search.assumptions import elemental_discharge

    monkeypatch.delenv("POE2_RULES", raising=False)
    build = boss_build(engine, "Spark", "Stormweaver").build
    main = build.main_group()

    def dps(level):
        build.call("setGroup", index=main["index"], main=True, fullDPS=True, fields=["FullDPS"],
                   gems=[{"name": "Spark", "level": level}, {"name": "Elemental Discharge"}])
        build.ailment_uptimes = {"Ignited": 0.0, "Shocked": 0.5, "Frozen": 0.0}
        return elemental_discharge(build, None)

    (high, notes), (low, _) = dps(20), dps(10)
    print("PROBE discharge", high, low, notes[0]["basis"])
    assert "Intelligence buys nothing" not in notes[0]["basis"]
    assert high > low * 1.5 > 0


def test_unique_granted_skills_have_1_0s_crit_and_our_mods_add_nothing(engine, monkeypatch):
    """COV75's routed lines (Coiling Bolts 9% crit, 0.5's 7; Starfall's Small Star 11%, 0.5's 8). (E0: the live 1.0.1 data
    ships both, the signal this test waited for: the GRANTED_10 rows must add nothing on top.)"""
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
    assert models.number(after["CritChance"]) == pytest.approx(models.number(before["CritChance"])) and before["CritChance"] >= 9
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
    assert models.number(after["CritChance"]) == pytest.approx(models.number(before["CritChance"])) and before["CritChance"] >= 11
