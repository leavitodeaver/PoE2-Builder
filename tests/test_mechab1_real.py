"""R10 MECHAB1 (real PoB): the PoB modifiers mecha2's 1.0 models hand PoB do what the models say."""
import pytest

from builder.search import models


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
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _build(engine, skill: str, ascendancy: str):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill=skill, ascendancies=[ascendancy]))
    skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("setAssumptions", mods=[], fields=[])
    return build


def _with(build, mods: list[dict], fields: list[str]) -> dict:
    build.call("setAssumptions", mods=mods, fields=[])
    out = build.call("stats", fields=fields)
    build.call("setAssumptions", mods=[], fields=[])
    return out


def test_brittle_armours_cold_damage_taken_applies_only_while_fully_broken(engine):
    """1.0.0 line 1197 (mecha2.brittle_cold_mods): the boss's Cold damage taken INC on its ArmourFullyBroken arm."""
    from builder.search import mecha2

    build = _build(engine, "Frostbolt", "Stormweaver")
    mods = mecha2.brittle_cold_mods(1.0, "x")[0]
    assert mods  # (1.0 rules, the default)
    fields = ["TotalDPS"]
    out = {}
    for broken in (False, True):
        build.set_config({"conditionEnemyArmourBroken": broken})
        out[broken] = (float(_with(build, [], fields).get("TotalDPS") or 0),
                       float(_with(build, mods, fields).get("TotalDPS") or 0))
    build.set_config({"conditionEnemyArmourBroken": False})
    print("PROBE Brittle Cold taken: unbroken", out[False], "broken", out[True])
    assert out[False][0] > 0 and out[False][1] == pytest.approx(out[False][0], rel=1e-6)
    assert out[True][1] / out[True][0] == pytest.approx(1.25, rel=0.03)  # (Frostbolt: Cold hits)


def test_ignite_magnitude_and_faster_ignites_raise_the_ignite(engine):
    """1.0.0 lines 315 / 517: AilmentMagnitude INC (Ignite keyword) raises PoB's IgniteDPS; IgniteFaster INC is PoB's
    rate modifier (CalcOffence 5243-5248, 5400): the Ignite's duration / 1.6 and its damage a second x1.6, so its AVERAGE
    DPS rises only where the Ignite is kept up (a rarely-up Ignite deals the same total, sooner: POE2T16100's Fireball)."""
    build = _build(engine, "Fireball", "Infernalist")
    fields = ["IgniteDPS", "IgniteDuration"]
    base = _with(build, [], fields)
    magnitude = _with(build, [models.raw_mod("AilmentMagnitude", "INC", 30.0, keywords=["Ignite"])], fields)
    faster = _with(build, [models.raw_mod("IgniteFaster", "INC", 60.0)], fields)
    print("PROBE Ignite: base", base, "+30% magnitude", magnitude, "+60% faster", faster)
    assert float(base["IgniteDPS"]) > 0 and float(magnitude["IgniteDPS"]) > 1.1 * float(base["IgniteDPS"])
    assert float(faster["IgniteDuration"]) == pytest.approx(float(base["IgniteDuration"]) / 1.6, rel=1e-3)
    assert float(faster["IgniteDPS"]) >= float(base["IgniteDPS"]) * (1 - 1e-6)


def test_executioners_low_life_damage_needs_the_low_life_box(engine):
    """1.0.0 line 462: Damage INC under the enemy's LowLife condition moves DPS only with conditionEnemyLowLife on;
    KnockbackChanceOnHit (411's input) is a field PoB answers."""
    build = _build(engine, "Boneshatter", "Titan")
    mods = [models.raw_mod("Damage", "INC", 100.0, enemy_condition="LowLife")]
    fields = ["TotalDPS", "KnockbackChanceOnHit", "LightRadiusMod"]
    off = (float(_with(build, [], fields)["TotalDPS"]), float(_with(build, mods, fields)["TotalDPS"]))
    build.set_config({"conditionEnemyLowLife": True})
    on = (float(_with(build, [], fields)["TotalDPS"]), float(_with(build, mods, fields)["TotalDPS"]))
    build.set_config({"conditionEnemyLowLife": False})
    got = _with(build, [], fields)
    print("PROBE Executioner low life: off", off, "on", on, "knockback", got.get("KnockbackChanceOnHit"),
          "light", got.get("LightRadiusMod"))
    assert off[1] == pytest.approx(off[0], rel=1e-6) and on[1] > 1.2 * on[0]
    assert float(got.get("LightRadiusMod") or 0) > 0


def test_thunderous_impacts_hit_is_scored_with_the_builds_modifiers_and_leaves_the_build_as_it_was(engine):
    """1.0.0 line 346 (mecha2.thunderous_impact_hit; bridge.grantedAttackHit): PoB scores the weapon-independent hit,
    the build's Lightning modifiers raise it, and the temporary group and main group are put back."""
    from builder.search import mecha2

    build = _build(engine, "Rolling Slam", "Warbringer")
    before = build.call("groups")["groups"]
    main = build.call("stats", fields=["TotalDPS"]).get("TotalDPS")
    hit = mecha2.thunderous_impact_hit(build)
    assert not hit.get("reason"), hit
    each = float(hit["AverageDamage"])
    # base (the level-20 roll): 4.77 x (187 Physical + 374 Lightning) = 2,675 before the build's modifiers and crit
    assert 500 < each < 50_000, hit
    build.call("setAssumptions", mods=[models.raw_mod("LightningDamage", "INC", 100)], fields=[])
    more = float(mecha2.thunderous_impact_hit(build)["AverageDamage"])
    build.call("setAssumptions", mods=[], fields=[])
    assert more > each * 1.1, (each, more)
    assert len(build.call("groups")["groups"]) == len(before)
    assert build.call("stats", fields=["TotalDPS"]).get("TotalDPS") == main
    dps, notes = mecha2.thunderous_impact_dps(0.5, hit, "x")
    assert dps == pytest.approx(0.5 * each) and notes


def test_set_rates_gives_each_gas_arrow_sets_base_multiplier_and_level(engine):
    """1.0.0 line 890 (bridge setRates' BaseMultiplier / GemLevel, mecha2.gas_arrow_10_sets reads them). (TRAIN195: PoB's data holds 1.0's
    own numbers now, 7.79 and 8.76 at level 20, so nothing is scaled and no note is written: it would count them twice.)"""
    from builder.search import mecha2

    build = _build(engine, "Gas Arrow", "Pathfinder")
    group = next(g for g in build.groups() if any(s["name"] == "Gas Arrow" for s in g["skills"]))
    sets = build.call("setRates", index=group["index"], active=1)["sets"]
    by = {s["label"]: s for s in sets}
    cloud = by.get("Gas Cloud") or by["Poison Cloud"]  # (the game's own label, and PoB's before it)
    level = by["Explosion"]["GemLevel"]
    assert level >= 1 and cloud["GemLevel"] == level
    assert by["Explosion"]["BaseMultiplier"] == pytest.approx(mecha2.gas_arrow_10_multiplier("Explosion", level), rel=0.01)
    assert cloud["BaseMultiplier"] == pytest.approx(mecha2.gas_arrow_10_multiplier("Poison Cloud", level), rel=0.01)
    assert mecha2.gas_arrow_10_sets(sets, "Arrow") == (sets, 1.0, [])
    old = [{**s, "BaseMultiplier": s["BaseMultiplier"] / 2} for s in sets]  # (as PoB's 0.5 data had them, about half)
    out, _, notes = mecha2.gas_arrow_10_sets(old, "Arrow")
    assert notes and {s["label"]: s for s in out}["Explosion"]["AverageDamage"] == pytest.approx(2 * by["Explosion"]["AverageDamage"], rel=0.02)


def test_molten_blasts_ignite_breaks_armour_from_pobs_ignite(engine):
    """1.0.0 line 960: PoB gives Molten Blast an IgniteDPS (an evidence field), which its 1.0 line reads."""
    from builder.search import conditions, mecha2

    assert "IgniteDPS" in conditions.EVIDENCE_FIELDS
    build = _build(engine, "Molten Blast", "Warbringer")
    stats = build.call("stats", fields=["IgniteDPS", "Speed", "HitChance"])
    line = mecha2.molten_blast_break_lines("Molten Blast")[0]
    got = conditions._armour_break_source(line, stats)
    assert got is not None
    assert got[0] == pytest.approx(0.5 * float(stats.get("IgniteDPS") or 0)), (got, stats)


def test_parried_duration_reads_pobs_base_and_the_parry_skills_more_duration(engine):
    """1.0.0 line 1713 (bridge.parriedDuration, mecha2.parried_seconds): Parry's 2 s from PoB, x its more Duration."""
    from builder.search import mecha2

    build = _build(engine, "Parry", "Titan")
    got = build.call("parriedDuration", names=["Parry", "Refutation"])["skills"]
    # (MECHR29, FIXUP10 item 1) over 0.5 data PoB gives the 2 s itself; over the 1.0 data the skill has no base
    # (ParryDebuffDuration absent) and the bridge gives PoB's multiplier on it instead (1 here)
    if got["Parry"].get("ParryDebuffDuration") is not None:
        assert got["Parry"]["ParryDebuffDuration"] == pytest.approx(2.0)
    else:
        assert got["Parry"]["ParryDebuffMod"] == pytest.approx(1.0)
    assert got["Parry"]["DurationMore"] == pytest.approx(1.0)
    build.call("setAssumptions", mods=[models.raw_mod("Duration", "MORE", 50, "Parry")], fields=[])
    seconds, how = mecha2.parried_seconds(build)
    assert seconds["Parry"] == pytest.approx(3.0), (seconds, how)
    # an "increased Parried Debuff Duration" line counts on either data (before, dropped over 1.0's: 3.0 there)
    build.call("setAssumptions", mods=[models.raw_mod("Duration", "MORE", 50, "Parry"),
                                       models.raw_mod("ParryDebuffDuration", "INC", 50)], fields=[])
    seconds, how = mecha2.parried_seconds(build)
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE parried", got, seconds, how)
    assert seconds["Parry"] == pytest.approx(4.5), (seconds, how)


def test_ice_armour_reads_a_real_frost_mage_builds_minions(engine):
    """1.0.0 line 1715 (mecha2.ice_armour_frozen on conditions' _minion_inputs): the real Frost Mage skill is found."""
    from builder.search import conditions, mecha2

    build = _build(engine, "Skeletal Frost Mage", "Lich")
    cond = conditions.Conditions(build, "Skeletal Frost Mage")
    found, main, stats = cond._minion_inputs()
    assert any(mecha2.FROST_MAGE in s.name and s.summon for s in found), [s.name for s in found]
    casts, up, how = mecha2.ice_armour_frozen(found, main, stats)
    assert 0 < casts <= 1 / mecha2.ICE_ARMOUR_CAST and 0 < up <= 1, how
