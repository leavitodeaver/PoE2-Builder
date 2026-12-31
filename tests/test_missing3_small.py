"""(MISSING3) The small rows of MISSING_LIST.md nothing read (builder/search/missing3.py): Glory and Rage from Warcries, "counts
as on Low Life", Guard on Ready Stance and from Darkness. No PoB."""
from types import SimpleNamespace

import pytest

from builder import ROOT, rules10
from builder.search import assumptions, conditions, live_stats, missing3 as m3, models, poba4

OLD, NEW = "27491293", "27643583"
GLORY, RAGE = "Skills generate 4 Glory when you Warcry", "Warcries grant 2 Rage per 5 Power of Enemies in range"
REDBEAK = "You count as on Low Life if you reached Low Life in the past 20 seconds"


@pytest.fixture(autouse=True)
def on_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


@pytest.fixture(params=[OLD, NEW])
def export(monkeypatch, request):
    """Reads each export's own tables in turn (skips where this copy lacks it)."""
    folder = next((q for q in sorted((ROOT / "data").glob(f"*{request.param}"))
                   if (q / "tables" / "GrantedEffectStatSets.json").is_file()), None)
    if folder is None:
        pytest.skip(f"no export of game {request.param} here")
    monkeypatch.setattr(live_stats, "_folder", lambda: str(folder))
    return request.param


def group(index, *names, level=20, triggered=(), **more):
    return {"index": index, "enabled": True, "gems": [{"name": n, "enabled": True, "level": level} for n in names],
            "skills": [{"name": n, "triggered": n in triggered} for n in names], **more}


GEMS = {"Infernal Cry": {"skillTypes": ["Warcry"]}, "Seismic Cry": {"skillTypes": ["Warcry"]},
        "Ancestral Cry": {"skillTypes": ["Warcry"]}, "Boneshatter": {"skillTypes": ["Attack"]}}


def crying(groups, rates):
    """A stand-in build whose Warcries' groups are used at `rates` {group index: uses a second} (on their cooldowns)."""
    def call(name, **kw):
        if name == "groups":
            return {"groups": groups}
        if name == "useRates":
            return {"rates": [{"index": i, "name": "x", "cooldown": 1 / rates[i], "speed": 5.0} for i in kw["indices"]
                              if rates.get(i)]}
        raise AssertionError(name)
    return SimpleNamespace(call=call, ctx=SimpleNamespace(gems=GEMS, all_gems=GEMS), objective=None)


# --- "Skills generate N Glory when you Warcry" ---------------------------------------------------------------------------
def test_warcries_feed_every_glory_skill_at_their_own_rate(monkeypatch):
    assert models.glory_lines([GLORY])["warcry"] == 4 and models.glory_lines(["+5 to Strength"])["warcry"] == 0
    monkeypatch.setattr(conditions, "skill_use_rate", lambda r, choices=None: (1 / r["cooldown"], "its cooldown", False))
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    groups = [group(1, "Boneshatter"), group(2, "Infernal Cry"), group(3, "Seismic Cry", triggered=("Seismic Cry",)),
              group(4, "Ancestral Cry"), group(5, "War Banner")]
    build = crying(groups, {1: 2.0, 2: 0.25, 3: 1.0, 4: 1.0})
    # the triggered cry isn't used by you, and Ancestral Cry waits on Glory itself
    assert m3.warcry_uses(build) == {"Infernal Cry": 0.25}
    assert m3.glory_warcries(build, ["+5 to Strength"]) == {}
    read = m3.glory_warcries(build, [GLORY])
    stats = {"Speed": 1.0, "TotalDPS": 100.0, "AverageHit": 100.0}
    name = next(n for n in models.GLORY_SKILLS if n not in models.GLORY_FROM_LIFE)
    before, how0 = models.glory_plan([name], stats, None, [], [GLORY])
    after, how1 = models.glory_plan([name], {**stats, **read}, None, [], [GLORY])
    assert "when you Warcry': 0 (no Warcry of the build is used)" in how0
    assert "+1.00/s from your Warcries" in how1 and "Infernal Cry 0.250/s" in how1
    assert after[name][0] > before.get(name, (0.0, 0))[0]


def test_a_warcry_gives_itself_no_glory():
    stats = {m3.GLORY_WARCRIES: {"Infernal Cry": 0.25}}
    assert m3.glory_from_warcries("Infernal Cry", 4, stats)[:2] == (0.0, 0.0)
    assert m3.glory_from_warcries("War Banner", 4, stats)[:2] == (1.0, 0.25)


# --- "Warcries grant N Rage per 5 Power of Enemies in range" -------------------------------------------------------------
def test_every_warcry_grants_the_talismans_rage():
    skills = [{"name": "Infernal Cry", "supportStats": {conditions.RAGING_CRY_STAT: 4}},
              {"name": "Seismic Cry", "supportStats": {}}, {"name": "Boneshatter", "supportStats": {}}]
    build = SimpleNamespace(call=lambda name, **kw: {"skills": skills} if name == "activeSkills" else {"groups": []})
    me = SimpleNamespace(build=build, _group_uses=lambda groups, names: {"Infernal Cry": 0.125, "Seismic Cry": 0.1},
                         _chosen_use=lambda name: 0.0)
    cry = conditions.Conditions._raging_cry
    assert [c[:3] for c in cry(me, 20.0)] == [("Infernal Cry", 0.125, 16.0)]  # (no such line: as before)
    line = m3.warcry_rage([RAGE, "+5 to Strength"])
    assert line == 2
    both = cry(me, 20.0, line, {"Infernal Cry", "Seismic Cry"})
    assert [c[:3] for c in both] == [("Infernal Cry", 0.125, 24.0), ("Seismic Cry", 0.1, 8.0)]
    stats = {"Speed": 2.0, "HitChance": 100, "MaximumRage": 30, "_main_types": set()}
    held, basis = conditions.rage_held([RAGE], dict(stats, _raging_cry=both[1:]))
    # (MISSING5, A67-602: the boss's hits hold the loss back between cries, so they pile up; one alone held at most its 8)
    assert 8 < held <= 30 and "one gain at a time: " in basis
    assert "Seismic Cry (8 Rage a use" in basis and "with Raging Cry" not in basis


def test_the_talismans_rage_reaches_pobs_damage_only_with_a_warcry():
    assert m3.warcry_rage_mods([RAGE], ["Boneshatter"], GEMS) == []
    assert m3.warcry_rage_mods(["+5 to Strength"], ["Infernal Cry"], GEMS) == []
    (mod,) = m3.warcry_rage_mods([RAGE], ["Boneshatter", "Infernal Cry"], GEMS)
    assert (mod["name"], mod["type"]) == ("Condition:CanGainRage", "FLAG")


# --- Redbeak -------------------------------------------------------------------------------------------------------------
def test_redbeak_counts_you_as_on_low_life_for_20_seconds_after_you_get_there():
    # 1000 Life, 700 a use at 0.5 a second, 2000 a second back: really low for a moment of each use
    stats = {"Life": 1000, "LifeUnreserved": 1000, "LifeCost": 700, "Speed": 0.5, "LifeRegenRecovery": 2000}
    real = poba4.low_life_share([REDBEAK], stats)[0]
    share, how = poba4.low_life_count_as([REDBEAK], stats)
    assert 0 < real < 0.05 and share == 1.0 and "20 s after each time you reach Low Life" in how
    assert poba4.low_life_count_as([REDBEAK], {**stats, "Speed": 0.01})[0] == pytest.approx(0.2)
    # never spent that low: 0, and the boss's hits are named
    assert poba4.low_life_count_as([REDBEAK], {**stats, "LifeCost": 10})[0] == 0.0
    share, how = m3.low_life_lingers(20, 0.0, "10 Life a use", 0.5)
    assert share == 0.0 and "the boss's hits taking you there not counted" in how
    assert poba4.low_life_count_as(["+5 to Strength"], stats)[0] == 0.0


# --- Defensive Stance and Cloak of Darkness ------------------------------------------------------------------------------
def test_each_exports_guard_numbers(export):
    guard, seconds, how = m3.defensive_guard(20, 3000)
    assert (guard, seconds) == (250, 4) and "5% of your 3,000 maximum Life plus 100" in how
    assert m3.defensive_guard(10, 3000)[0] == 200
    assert m3.cloak_per_darkness(20) == (22, 4) and m3.cloak_per_darkness(8) == (7, 4) and m3.cloak_per_darkness(None) == (10, 4)


# --- Shard of Winter's Ice Fragments ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("infused, press", [(0.0, 1.0), (0.5, 1.0), (1.0, 0.5)])
@pytest.mark.parametrize("shard", list(m3.SHARDS))
def test_a_shards_fragments_come_from_the_impacts_that_consume_an_infusion(monkeypatch, shard, infused, press):
    asked = []
    rates = {1: {"speed": 2.5, "duration": 1.3, "TotalDPS": 1000.0}, 2: {"speed": 1.2, "TotalDPS": 600.0}}

    def call(name, **kw):
        if name == "useRates":
            return {"rates": [rates[kw["actives"][0]]]}
        if name == "setRates":
            return {"sets": [{"label": "Ice Fragments", "ProjectileCount": 5, "AreaOfEffectRadius": 18}]}
        if name == "activeSkills":
            return {"skills": []}
        raise AssertionError(name)
    grp = {"index": 1, "enabled": True, "main": True, "fullDPS": True, "gems": [{"name": shard, "enabled": True}],
           "skills": [{"name": shard}, {"name": "Ice Fragments"}]}
    hook = assumptions.Assumptions.__new__(assumptions.Assumptions)
    hook.build = SimpleNamespace(call=call, groups=lambda: [grp], ctx=SimpleNamespace(request=None), ward_sustain=None,
                                 objective=SimpleNamespace(press_scales={shard: press} if press < 1 else {}, entry_scales={}))
    monkeypatch.setattr(assumptions, "main_use_cut", lambda *a, **k: 1.0)
    monkeypatch.setattr(models, "ailment_up_of", lambda build: ({"Freeze": 0.1}, ""))
    monkeypatch.setattr(assumptions.Assumptions, "infusion_share",
                        lambda self, element, ailments, casts=None: asked.append((element, casts)) or (infused, "test"))
    cuts = {}
    monkeypatch.setattr(assumptions.Assumptions, "cut_entries", lambda self, c, side=False: cuts.update(c))
    hook.child_entry_cuts()
    impacts = press / (1 / 2.5 + 1.3)
    assert asked == [("Cold", pytest.approx(impacts))]
    # PoB's 600 DPS at 1.2 a second: 500 a hit, one hit for each infused impact that reaches the boss
    left = 600 - cuts["Ice Fragments"]
    assert left <= 500 * impacts * infused + 1e-6 and (left > 0.7 * 500 * impacts * infused or infused == 0)


def rows(groups, present, monkeypatch, entries=0.5, cloak=None, main="Boneshatter"):
    monkeypatch.setattr(assumptions, "entering_uses", lambda build, main, stats, name: (entries, f"{entries} a second"))
    hook = assumptions.Assumptions.__new__(assumptions.Assumptions)
    hook.build = SimpleNamespace(call=lambda name, **kw: {}, groups=lambda: groups, equipped={}, cloak_guard=cloak)
    return {row["label"].split(" (")[0]: (g, up, row) for g, up, row in
            hook.event_guards([], {"Life": 3000.0}, main, present, None)}


def test_defensive_stance_gives_guard_at_each_entry_to_ready_stance(monkeypatch):
    groups = [group(1, "Boneshatter", main=True), group(2, "Sand Scour", m3.DEFENSIVE_STANCE)]
    guard, up, row = rows(groups, {}, monkeypatch, entries=0.1)["Guard from Defensive Stance"]
    assert guard == 250 and up == pytest.approx(0.4) and "Sand Scour enters Ready Stance" in row["basis"]
    assert rows(groups, {}, monkeypatch, entries=0.0)["Guard from Defensive Stance"][1] == 0.0
    # on a skill that never enters the stance, or on none: no row
    assert rows([group(1, "Boneshatter", m3.DEFENSIVE_STANCE, main=True)], {}, monkeypatch) == {}
    assert rows([group(1, "Boneshatter", main=True), group(2, "Sand Scour")], {}, monkeypatch) == {}


def test_cloak_of_darknesss_guard_joins_the_builds_other_guards(monkeypatch):
    present = {"Cloak of Darkness": {}}
    guard, up, row = rows([], present, monkeypatch, cloak=(440.0, 1 / 8, 4.0, "22 Guard a Darkness"))["Guard from Cloak of Darkness"]
    assert guard == 440 and up == pytest.approx(0.5) and "22 Guard a Darkness" in row["basis"]
    assert rows([], present, monkeypatch) == {}  # (no Ambush in this build)
    assert rows([], {}, monkeypatch, cloak=(440.0, 1 / 8, 4.0, "x")) == {}  # (the buff gone since)


# --- Stone Ward ----------------------------------------------------------------------------------------------------------
def test_stone_ward_is_used_each_time_it_is_full(export, monkeypatch):
    guard, rate, seconds, how = m3.stone_ward(772.0)
    assert (guard, seconds) == (1158, 6) and rate == pytest.approx(1 / (1158 / (0.3 * 772) + 6)) and "full after 5.0 s" in how
    assert m3.stone_ward(0.0)[1] == 0.0 and m3.stone_ward(1000.0, pct=35, cap=2000)[0] == 2000
    # through event_guards: the boss's Physical Hits x the reduction PoB gives the build
    from builder.search import boss_hits
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 0.5)
    monkeypatch.setattr(boss_hits, "type_shares", lambda name: {"Physical": 0.4})
    hook = assumptions.Assumptions.__new__(assumptions.Assumptions)
    read = {"PhysicalEnemyDamage": 5000, "PhysicalDamageReduction": 60}
    hook.build = SimpleNamespace(call=lambda name, **kw: read if name == "stats" else {"skills": []}, groups=lambda: [],
                                 equipped={})
    stats = {"Life": 3000.0, "enemySkillTime": 1.0}
    ((guard, up, row),) = hook.event_guards([], stats, "Boneshatter", {"Stone Ward": {}}, None)
    # (U438) each real boss's own hit (Armour does more against a smaller one) at its own pace: the least of them
    rows = boss_hits.gain_rows({**stats, **read}, "Physical")
    prevented = min(5000 * r * 1.5 / (1.5 + r) * 0.4 * landed for _, r, share, landed in rows)
    assert len(rows) > 5 and guard == 1158 and up == pytest.approx(6 / (1158 / (0.3 * prevented) + 6))
    monkeypatch.setattr(boss_hits, "GAIN_HIT_SIZES", False)
    ((guard, up, row),) = hook.event_guards([], stats, "Boneshatter", {"Stone Ward": {}}, None)
    fill = 1158 / (0.3 * 5000 * 0.6 * 0.4 * 0.5)
    assert guard == 1158 and up == pytest.approx(6 / (fill + 6))


# --- Inner Rage ----------------------------------------------------------------------------------------------------------
def test_inner_rage_turns_an_ambushs_darkness_into_rage(export):
    build = SimpleNamespace(darkness_spent=(22.0, 0.2))
    ((name, uses, amount, said),) = m3.inner_rage(build, "Boneshatter", ["Boneshatter", m3.INNER_RAGE])
    assert (name, uses, amount) == ("Boneshatter", 0.2, 22.0) and "100% of the 22 Darkness" in said
    assert len(m3.inner_rage_mods(build, "Boneshatter", [m3.INNER_RAGE])) == 1
    for spent, gems in ((None, [m3.INNER_RAGE]), ((0.0, 0.2), [m3.INNER_RAGE]), ((22.0, 0.2), ["Brutality"])):
        build.darkness_spent = spent
        assert m3.inner_rage(build, "Boneshatter", gems) == [] and m3.inner_rage_mods(build, "Boneshatter", gems) == []
    stats = {"Speed": 2.0, "HitChance": 100, "MaximumRage": 30, "_main_types": set()}
    assert conditions.rage_held([], dict(stats))[0] == 0.0
    held, basis = conditions.rage_held([], dict(stats, _inner_rage=[(name, uses, amount, said)]))
    assert 0 < held <= 30 and "Inner Rage" in basis


# --- Punch Through -------------------------------------------------------------------------------------------------------
BOW = ["Projectile", "Attack"]


def test_punch_through_makes_the_next_projectile_hit_stronger(export):
    side = [("Armour Breaker", ["Punch Through"], 0.5)]  # (its Hits Knock Back)
    (mod,), (note,) = m3.punch_through("Lightning Arrow", BOW, 2.0, side, [])
    assert (mod["name"], mod["type"], mod["value"]) == ("Damage", "INC", pytest.approx(15 * 0.25))
    assert mod["skill"] == "Lightning Arrow" and "25% of them" in note["basis"]
    # more Knockbacks than hits: every hit, no more
    assert m3.punch_through("Lightning Arrow", BOW, 0.2, side, [])[0][0]["value"] == pytest.approx(15)
    # no Knockback, no uses, a Spell main, no such side skill: nothing
    mods, (note,) = m3.punch_through("Lightning Arrow", BOW, 2.0, [("Boneshatter", ["Punch Through"], 0.5)], [])
    assert mods == [] and "no source of Knockback" in note["basis"]
    assert m3.punch_through("Lightning Arrow", BOW, 2.0, [("Armour Breaker", [], 0.0)], [])[0] == []
    assert m3.punch_through("Spark", ["Projectile", "Spell"], 2.0, side, []) == ([], [])
    assert m3.punch_through("Lightning Arrow", BOW, 2.0, [], []) == ([], [])
    assert m3.knocks("Boneshatter", ["Punch Through", "Knockback"], [])[0] == 1.0


def test_a_side_group_with_punch_through_counts_and_the_main_one_does_not(monkeypatch):
    monkeypatch.setattr(assumptions, "group_uses", lambda build, name: (0.5, "chosen"))
    groups = [group(1, "Lightning Arrow", "Punch Through"), group(2, "Armour Breaker", "Punch Through"), group(3, "Engage")]
    build = SimpleNamespace(call=lambda name, **kw: {"groups": groups},
                            ctx=SimpleNamespace(gems={"Punch Through": {"support": True}}))
    assert assumptions.missing3_sides(build, SimpleNamespace(group=1)) == [("Armour Breaker", ["Punch Through"], 0.5)]


# --- Stormshroud ---------------------------------------------------------------------------------------------------------
def test_standing_in_the_storm_turns_physical_hits_to_lightning(export):
    mods, (note,) = m3.storm_buff(0.5, "test")
    assert {(m["name"], m["type"], m["value"]) for m in mods} == {
        ("PhysicalDamageFromHitsTakenAsLightning", "BASE", 15.0), ("EnemyElectrocuteBuildup", "MORE", 15.0)}
    assert "50% of the fight" in note["basis"]
    assert m3.storm_buff(0.0, "") == ([], [])


# --- Blazing Vortex ------------------------------------------------------------------------------------------------------
VORTEX = {"hits": 3.0, "penalty": -13.0, "seconds": 15.0, "cooldown": 8.0, "use": 0.5}


def bow(name="Lightning Arrow", **more):
    return models.Skill.of({"name": name, "attack": True, "group": 1, **more})


def vortex(stats, own=VORTEX, main=None, still=True, monkeypatch=None, **more):
    return m3.vortex_copy_model(main or bow(), {"Attack", "Projectile"}, stats, own, [], {"Bow"}, {}, **more)


@pytest.fixture
def standing(monkeypatch):
    """A boss of 1.5 m that stands still."""
    from builder.search import bosses
    monkeypatch.setattr(bosses, "hit_radius", lambda *a, **k: (1.5, "test"))
    monkeypatch.setattr(bosses, "stay_share", lambda *a, **k: (1.0, "standing"))
    monkeypatch.setattr(bosses, "relocations", lambda *a, **k: (0.0, 0.0, "standing"))
    return m3.scattered_ring(1.5, 4.0, 7, 6.0)


def test_the_vortices_copy_24_arrows_a_cooldown(export, standing):
    assert 0.8 < standing < 1.0
    (mod,), (note,) = vortex({"ProjectileCount": 6, "Speed": 2.0})
    # 8 Vortices x 3 arrows = 4 of the 16 uses in 8 s; each of 6 arrows one copy at 87% for the one arrow that would hit
    each = 6 * 0.87 * standing
    want = 1 + (4 * (each - 1) - 2.0 * 0.5) / 16
    assert 1 + mod["scale"] / 100 == pytest.approx(want, abs=1e-4) and want > 1.5
    assert mod["skill"] == "Lightning Arrow" and note["entry"] == m3.VORTEX_TAG and "8 Vortices every 8.0 s" in note["basis"]


def test_one_arrow_a_use_is_better_shot_at_the_boss(export, standing):
    mods, (note,) = vortex({"ProjectileCount": 1, "Speed": 2.0})
    assert mods == [] and note["value"].startswith("x1")
    # a volley whose arrows would all hit the boss anyway loses by going into the Vortices
    shotgun = next(n for n in sorted(models.SHOTGUN_SKILLS_05) if n in models.SHOTGUN_SKILLS)
    assert vortex({"ProjectileCount": 6, "Speed": 2.0}, main=bow(shotgun))[0] == []


def test_a_slow_bow_cannot_fill_every_vortex(export, standing):
    (mod,), _ = vortex({"ProjectileCount": 2, "Speed": 1.0})  # (12 uses would fill them; 7.5 fit beside the Vortex's own use)
    assert 1 + mod["scale"] / 100 == pytest.approx(1 + (7.5 * (2 * 0.87 * standing - 1) - 0.5) / 8, abs=1e-4)


def test_returning_arrows_are_not_copied(export, standing):
    plain = vortex({"ProjectileCount": 6, "Speed": 2.0})[0][0]["scale"]
    some = vortex({"ProjectileCount": 6, "Speed": 2.0}, returning=1 / 6, return_more=100 / 6)[0][0]["scale"]
    assert 0 < some < plain
    assert vortex({"ProjectileCount": 6, "Speed": 2.0}, returning=1.0, return_more=100.0)[0] == []


def test_a_walking_boss_leaves_the_vortices(export, standing, monkeypatch):
    from builder.search import bosses
    still = vortex({"ProjectileCount": 6, "Speed": 2.0})[0][0]["scale"]
    monkeypatch.setattr(bosses, "stay_share", lambda *a, **k: (0.5, "walks"))
    monkeypatch.setattr(bosses, "relocations", lambda *a, **k: (0.1, 9.0, "walks"))
    assert 0 < vortex({"ProjectileCount": 6, "Speed": 2.0})[0][0]["scale"] < still


def test_a_spell_or_a_quarterstaff_feeds_no_vortex(export, standing):
    stats = {"ProjectileCount": 6, "Speed": 2.0}
    spell = models.Skill.of({"name": "Spark", "attack": False, "group": 1})
    assert m3.vortex_copy_model(spell, {"Spell", "Projectile"}, stats, VORTEX)[0] == []
    assert m3.vortex_copy_model(bow(), {"Attack", "Projectile"}, stats, VORTEX, [], {"Quarterstaff"}, {})[0] == []


def test_the_builds_own_vortex_is_read_from_pob(export, standing):
    calls = {"activeSkills": {"skills": [{"name": m3.VORTEX, "levelStats": {models.TORNADO_HITS_STAT: 3}}]},
             "useRates": {"rates": [{"name": m3.VORTEX, "speed": 0.125, "cooldown": 8.0, "castRate": 2.0, "duration": 15.0}]},
             "setRates": {"sets": []}}
    groups = [{"index": 1, "skills": [{"name": "Lightning Arrow"}]}, {"index": 2, "skills": [{"name": m3.VORTEX}]}]
    build = SimpleNamespace(call=lambda name, **kw: calls[name], groups=lambda: groups,
                            ctx=SimpleNamespace(request=None, gems={"Lightning Arrow": {
                                "skillTypes": ["Attack", "Projectile"], "weaponTypes": ["Bow"]}}))
    own = models.Skill.of({"name": m3.VORTEX, "attack": True, "group": 2})
    stats = {"ProjectileCount": 6, "Speed": 2.0}
    (mod,), _ = m3.vortex_copies(SimpleNamespace(build=build), [bow(), own], bow(), stats)
    assert mod["scale"] == pytest.approx(vortex(stats)[0][0]["scale"])  # (its use: 1 / castRate, 0.5 s; not the cooldown)
    assert m3.vortex_copies(SimpleNamespace(build=build), [bow()], bow(), stats) == ([], [])


# --- Perfect Draw --------------------------------------------------------------------------------------------------------
def test_perfect_draws_attack_speed_raises_its_critical_damage_bonus():
    (mod,), (note,) = m3.perfect_draw("Perfect Draw", "Perfect Dash", 45.0)
    assert (mod["name"], mod["type"], mod["value"], mod["skill"]) == ("CritMultiplier", "INC", 45.0, "Perfect Draw")
    assert note["entry"] == m3.PERFECT_DRAW_TAG and "45%" in note["value"]
    # the plain dash hasn't the line, less Attack Speed takes nothing off, and it is Perfect Draw's alone
    assert m3.perfect_draw("Perfect Draw", "Dash", 45.0) == ([], [])
    assert m3.perfect_draw("Perfect Draw", "Perfect Dash", -10.0) == ([], [])
    assert m3.perfect_draw("Snipe", "Perfect Dash", 45.0) == ([], [])


def test_the_bridge_answers_for_the_main_skills_own_total():
    bridge = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf8")
    assert m3.MAIN_SPEED_INC.startswith("MainSkillIncreases:") and 'field:match("^MainSkillIncreases:(.+)$")' in bridge


# --- Open Weakness and Skewer --------------------------------------------------------------------------------------------
def test_an_open_weakness_is_20_percent_more_damage(on_1_0):
    (mod,), (note,) = m3.open_weakness_damage(0.35, "test")
    assert (mod["name"], mod["type"], mod["value"]) == ("Damage", "MORE", pytest.approx(7.0))
    assert "35% of the fight" in note["basis"]
    assert m3.open_weakness_damage(0.0, "") == ([], [])


def test_the_old_rules_give_no_open_weakness_bonus(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert m3.open_weakness_damage(0.35, "test") == ([], [])


def test_skewer_inflicts_one_weakness_and_one_more_each_heavy_stun(export):
    # no Heavy Stun: the boss is immune after the first, however often you use it
    assert m3.inflicted_life(1.0, 0.0, 0.0, 30.0, False)[0] == pytest.approx(0.08)
    assert m3.inflicted_life(5.0, 0.0, 0.0, 30.0, False)[0] == pytest.approx(0.08)
    assert m3.inflicted_life(1.0, 0.0, 0.0, 30.0, True)[0] == pytest.approx(1 - 0.92 ** 2)
    # three Heavy Stuns in 30 s: 16% each, as far as your uses reach
    assert m3.inflicted_life(1.0, 0.1, 0.0, 30.0, False)[0] == pytest.approx(1 - 0.92 * 0.84 ** 3)
    assert m3.inflicted_life(2 / 30, 0.1, 0.0, 30.0, False)[0] == pytest.approx(1 - 0.92 * 0.84)
    # Bleeding all fight: each grows 1% a second the way its Life goes, so in 100 s one holds to the end
    assert m3.inflicted_life(1.0, 0.0, 1.0, 50.0, False)[0] == pytest.approx(0.16)
    assert m3.inflicted_life(1.0, 0.0, 1.0, 100.0, False)[0] == 1.0
    assert m3.inflicted_life(0.0, 0.1, 1.0, 30.0, False) == (0.0, "")


def test_a_builds_skewer_is_read_as_the_main_or_a_side_skill(export, monkeypatch):
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (0.1, "test"))
    monkeypatch.setattr(conditions, "ailment_uptime", lambda stats, ailment: 0.0)
    monkeypatch.setattr(assumptions, "group_uses", lambda build, gem: (0.5, "chosen"))
    build = SimpleNamespace(call=lambda name, **kw: {"Flag:Condition:DualWielding": False})
    want = pytest.approx(1 - 0.92 * 0.84 ** 3)
    assert m3.skewer_weakness(build, "Skewer", {"Speed": 1.0}, 30.0)[0] == want
    assert m3.skewer_weakness(build, "Boneshatter", {"Speed": 1.0}, 30.0)[0] == want
    monkeypatch.setattr(assumptions, "group_uses", lambda build, gem: (0.0, "not pressed"))
    assert m3.skewer_weakness(build, "Boneshatter", {"Speed": 1.0}, 30.0) == (0.0, "")


def test_the_share_of_the_time_counts_the_bonus_itself(monkeypatch):
    """45% of its Life gone through 1.2 times as fast: 0.375 / 0.925 of the time (0.405, not 0.45)."""
    monkeypatch.setattr(conditions, "probe_dps", lambda stats: 100.0)
    me = SimpleNamespace(build=SimpleNamespace(call=lambda name, **kw: {"input": {}, "stats": {}}))
    share, how = conditions.Conditions._open_weakness(me, [], inherent=0.2)
    assert share == pytest.approx(0.375 / 0.925) and "45% of its Life;" in how
    share, how = conditions.Conditions._open_weakness(me, [], 0.08, " (Skewer)", 0.2)
    assert share == pytest.approx((0.08 / 1.2) / (0.08 / 1.2 + 0.92)) and "8% of its Life (Skewer);" in how
    assert conditions.Conditions._open_weakness(me, [])[0] == pytest.approx(0.45)


# --- Elevore -------------------------------------------------------------------------------------------------------------
def test_elevores_life_counts_each_equipped_charm():
    lines = [{"text": "+40 to maximum Life per Charm", "source": "item:Helmet"}]
    charms = [{"text": "Used when you become Frozen", "source": "item:Charm 1"},
              {"text": "15% increased Duration", "source": "item:Charm 1"},
              {"text": "Used when you start Bleeding", "source": "item:Charm 2"}]
    (mod,), (note,) = m3.life_per_charm(lines + charms)
    assert (mod["name"], mod["type"], mod["value"]) == ("Life", "BASE", 80.0) and "2 equipped" in note["basis"]
    assert m3.life_per_charm(lines)[0] == [] and m3.life_per_charm(charms) == ([], [])


def test_elevore_counts_plain_charms_in_the_open_slots():
    """(TRAIN193) A Charm with no line of its own (every Normal one) counted as none; one past the Charm limit still does."""
    lines = [{"text": "+40 to maximum Life per Charm", "source": "item:Helmet"}]
    worn = {"Charm 1": object(), "Charm 2": object(), "Charm 3": object(), "Belt": object()}

    def build(limit, equipped):
        return SimpleNamespace(equipped=equipped, call=lambda name, **_kw: {"CharmLimit": limit})

    assert [m3.charms_worn(build(n, worn)) for n in (0, 2, 3)] == [0, 2, 3]
    assert m3.charms_worn(build(3, {"Charm 2": object()})) == 1 and m3.charms_worn(build(None, None)) == 0
    (mod,), (note,) = m3.life_per_charm(lines, 2)
    assert mod["value"] == 80.0 and "2 equipped" in note["basis"]
    named = [{"text": "15% increased Duration", "source": "item:Charm 1"}]
    assert m3.life_per_charm(lines + named, 2)[0][0]["value"] == 80.0  # (never counted twice)


# --- AUDIT112's two findings ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("steady, entry, cycle, want", [(3, 10, 3, 25.5), (3, 10, 5, 22.3), (3, 10, 8, 16.0)])
def test_the_darkness_that_refills_pushes_inner_rages_rage_out(steady, entry, cycle, want):
    """(A67-601) The audit's stepped numbers: a space of 30, 3 Darkness a second and 10 at the Stealth entry."""
    amount = min(30.0, steady * cycle + entry)
    level, found = m3.ambush_space(steady, entry, cycle)
    assert level == pytest.approx(want, abs=0.3) and found == pytest.approx(amount, abs=0.01)
    stats = {"Speed": 2.0, "HitChance": 100, "MaximumRage": 30, "_main_types": set(),
             "_inner_rage_space": (float(steady), float(entry), 30.0, 1.0), "_inner_rage": [("Main", 1 / cycle, amount, "test")]}
    held, how = conditions.rage_held([], stats)[:2]
    assert held == pytest.approx(level, abs=0.01) and "pushes Rage out" in how


def test_darkness_gained_only_at_the_entry_leaves_the_rage_alone():
    level, found = m3.ambush_space(0.0, 10.0, 3.0)
    assert found == pytest.approx(10.0) and level > 20


def test_rapid_assault_leap_slam_and_pounce_knock_back_by_themselves(export):
    for skill in ("Rapid Assault", "Leap Slam", "Pounce"):
        assert m3.knocks(skill, [m3.PUNCH_THROUGH], []) == (1.0, f"{skill}'s Hits Knock Back")


def test_a_melee_mains_knockbacks_help_a_side_skills_projectiles(export):
    """(A67-603, the other half) Each Knockback helps one Projectile Hit; a side skill used more often gets a part."""
    melee = ["Melee", "Attack"]
    (mod,), (note,) = m3.punch_through_main("Rapid Assault", melee, [m3.PUNCH_THROUGH], 2.0, [("Lightning Spear", 0.5)], [])
    assert (mod["value"], mod["skill"]) == (15.0, "Lightning Spear") and "100% of its uses" in note["basis"]
    mods, _ = m3.punch_through_main("Rapid Assault", melee, [m3.PUNCH_THROUGH], 0.5, [("Lightning Spear", 0.4), ("Barrage", 0.4)], [])
    assert [m["value"] for m in mods] == [15.0, pytest.approx(15 * 0.1 / 0.4)]
    assert m3.punch_through_main("Boneshatter", melee, [m3.PUNCH_THROUGH], 2.0, [("Lightning Spear", 0.5)], []) == ([], [])
    assert m3.punch_through_main("Rapid Assault", melee, [], 2.0, [("Lightning Spear", 0.5)], []) == ([], [])
    assert m3.punch_through_main("Rapid Assault", melee, [m3.PUNCH_THROUGH], 2.0, [("Lightning Spear", 0.0)], []) == ([], [])


def test_only_pressed_projectile_attacks_beside_the_main_skill_are_helped(monkeypatch):
    monkeypatch.setattr(assumptions, "group_uses", lambda build, name: (0.5, "chosen"))
    monkeypatch.setattr(assumptions, "skill_types_of",
                        lambda ctx, name: {"Projectile", "Attack"} if name in ("Lightning Spear", "Barrage") else {"Melee", "Attack"})
    groups = [group(1, "Barrage", "Punch Through"), group(2, "Lightning Spear"), group(3, "Engage")]
    build = SimpleNamespace(call=lambda name, **kw: {"groups": groups}, ctx=None)
    assert assumptions.projectile_sides(build, SimpleNamespace(group=1)) == [("Lightning Spear", 0.5)]
