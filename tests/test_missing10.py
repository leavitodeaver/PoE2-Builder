"""(MISSING10) Pure tests of builder/search/missing10.py: no real Path of Building."""

from __future__ import annotations

import math

import pytest

from builder.search import bosses, conditions, missing10

# --- U56: Encroaching Ground ---

BOSS = {"_boss": "The Arbiter of Ash"}


def group(*names, support=(), **more):
    return {"gems": [{"name": n} for n in names] + [{"name": s, "support": True} for s in support], **more}


def test_the_growth_is_the_games():
    assert missing10.ground_growth() == (10.0, 50.0, "radius")  # (27643583; 1.0.0 line 1242)


def test_only_the_supported_skills_ground_grows():
    groups = [group("Ball Lightning", support=["Encroaching Ground"]), group("Incinerate"),
              group("Storm Lance", support=["Encroaching Ground"], enabled=False)]
    assert missing10.encroached(groups) == {"Ball Lightning"}
    assert missing10.encroached([]) == missing10.encroached(None) == set()
    assert missing10.growing(BOSS, False) is BOSS


def test_no_growth_is_the_old_reading():
    for moves in ("exponential", "fixed"):
        got = missing10.grown_stay(BOSS, 2.0, 6.0, (0.0, 0.0, "radius"), moves)[0]
        assert got == pytest.approx(bosses.stay_share(BOSS, 2.0, 6.0, moves=moves)[0], rel=1e-3)


def test_a_growing_ground_holds_the_boss_longer_and_at_most_as_its_widest():
    rate, metres, _ = bosses.relocations(BOSS, "headline", gain=False)
    assert rate > 0 and metres > 0  # (else this test says nothing)
    plain = conditions.ground_stay(BOSS, 2.0, 8.0, 0.05)[0]
    grown = conditions.ground_stay(missing10.growing(BOSS, True), 2.0, 8.0, 0.05)
    assert plain < grown[0] < conditions.ground_stay(BOSS, 3.0, 8.0, 0.05)[0]
    assert "Encroaching Ground" in grown[2]


def test_it_reaches_each_ground_the_supported_skill_makes():
    on, off = {**BOSS, "_encroached": {"Ball Lightning"}}, {**BOSS, "_encroached": {"Incinerate"}}
    makers = {"Ball Lightning": (0.2, "test")}
    assert conditions.ignited_ground(makers, [], on)[0] > conditions.ignited_ground(makers, [], off)[0] > 0
    side = [(2, "Lightning Warp", 0.1, 8.0, "test")]
    on = {**BOSS, "Speed": 1.0, "_sg_side": side, "_encroached": {"Lightning Warp"}}
    assert conditions.shocked_ground(on, [])[0] > conditions.shocked_ground({**on, "_encroached": set()}, [])[0] > 0
    stats = {**BOSS, "Speed": 0.1}
    with_it = conditions.jagged_ground("Stampede", {"Slam"}, {"Stampede", "Encroaching Ground"}, stats)[0]
    assert with_it > conditions.jagged_ground("Stampede", {"Slam"}, {"Stampede"}, stats)[0] > 0
    assert math.isfinite(with_it) and with_it <= 1


# --- U59: Volatile Sparks' and Volatile Ice's buildup ---


def test_the_hidden_hits_fill_the_bar_at_two_a_second():
    row = {"ElectrocuteBuildupAvg": 5.0, "FreezeBuildupAvg": 0.0}
    got = missing10.latch_fill("Chargedflame", row, 1.0, [(0.5, 2000.0)], 100000.0)
    assert got["Electrocute"] == pytest.approx(0.05 * (1 + 0.05 * 2))  # (2% of the threshold a second: 10% more)
    assert "Freeze" not in got and "2.00%" in got["how"]
    ice = missing10.latch_fill("Frostflame", {"FreezeBuildupAvg": 5.0}, 1.0, [(0.5, 0.0)], 100000.0)
    assert ice["Freeze"] == pytest.approx(0.05)


def test_no_ignite_no_hit_or_no_buildup_fills_nothing():
    row = {"ElectrocuteBuildupAvg": 5.0}
    assert missing10.latch_fill("Chargedflame", row, 1.0, [], 1000.0) == {}
    assert missing10.latch_fill("Chargedflame", row, 0.0, [(1.0, 10.0)], 1000.0) == {}
    assert missing10.latch_fill("Chargedflame", {}, 1.0, [(1.0, 10.0)], 1000.0) == {}
    assert missing10.latch_fill("Fireball", row, 1.0, [(1.0, 10.0)], 1000.0) == {}


def test_each_ignite_counts_by_how_often_it_lands():
    row = {"ElectrocuteBuildupAvg": 10.0}
    got = missing10.latch_fill("Chargedflame", row, 1.0, [(3.0, 1000.0), (1.0, 5000.0)], 100000.0)
    assert got["Electrocute"] == pytest.approx(0.1 * (1 + 0.05 * 2))  # ((3 x 1000 + 5000) / 4 = 2000 a second: 2%)


def test_the_latch_model_hands_the_fill_on():
    from types import SimpleNamespace

    from builder.search import r10_gemr1

    groups = [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": "Fireball"}]},
              {"index": 4, "enabled": True, "fullDPS": True, "skills": [{"name": "Chargedflame"}, {"name": "Volatile Sparks"}]}]

    def call(what, indices=(), actives=None, **kw):
        if what == "stats":
            return {"EnemyAilmentThreshold": 100000.0}
        if actives:
            return {"rates": [{"MainHand.AverageHit": 50.0, "HitChance": 100, "ElectrocuteBuildupAvg": 5.0}]}
        return {"rates": [{"index": 1, "name": "Fireball", "stackPotential": {"Ignite": 1.0}, "IgniteDPS": 2000.0}]}
    build = SimpleNamespace(call=call, groups=lambda: groups, main_group=lambda: groups[0],
                            objective=SimpleNamespace(press_scales={}), flammability_scale=None)
    notes = r10_gemr1.ignite_latch_for(SimpleNamespace(build=build), SimpleNamespace(name="Fireball"))[1]
    assert build.ignite_latch_fill["Electrocute"] == pytest.approx(2 * 0.5 * 0.05 * 1.1)  # (Ignited half the fight)
    assert "of the bar a hit" in notes[0]["basis"]
    groups.pop()
    r10_gemr1.ignite_latch_for(SimpleNamespace(build=build), SimpleNamespace(name="Fireball"))
    assert build.ignite_latch_fill is None


# --- U72: Thunderstorm's quality ---


def test_quality_makes_drenched_stronger_at_the_storms_own_share():
    from builder.search import models

    main = models.Skill("Spark", group=1, spell=True)
    row = {2: {"speed": 0.05, "duration": 10.0}}
    plain = models.drenched_model([main, models.Skill("Thunderstorm", group=2)], {}, main, row)
    storm = models.Skill("Thunderstorm", group=2, level_stats={missing10.DRENCHED_MAGNITUDE: 20})
    mods, notes = models.drenched_model([main, storm], {}, main, row)
    assert plain[0][0]["value"] == pytest.approx(-50) and mods[0]["value"] == pytest.approx(-40)  # (50% x 1.2 = 60%)
    assert notes[0]["value"] == "50% uptime, 20% stronger"  # (assumptions reads the leading "N%")
    mods, _ = models.drenched_model([main, storm], {}, main, {2: {"speed": 1.0, "duration": 10.0}})
    assert mods[0]["value"] == pytest.approx(20)
    assert missing10.drenched_stronger(None) == 0


# --- U63: Liberator's Chariot's Banner ---


def test_the_chariots_banner_counts_while_it_stands_with_you():
    mods, notes = missing10.chariot_banner({"uses": 0.05, "stands": 9.5, "charging": 0.5})
    assert {m["line"]: m["scale"] for m in mods} == {
        "1% increased Stun Buildup": 25, "1% increased Stun Threshold": 25, "1% increased Movement Speed": 5}
    assert notes[0]["value"] == "50% of the fight"
    assert missing10.chariot_banner(None) == ([], [])
    assert missing10.chariot_banner({"uses": 0.0, "stands": 10.0, "charging": 0.5})[0] == []
    assert missing10.chariot_banner({"uses": 5.0, "stands": 10.0, "charging": 0.5})[1][0]["value"] == "100% of the fight"


# --- U62: Dart Traps' Maim ---


def test_the_darts_maim_the_boss_for_four_seconds_each():
    (up, how), mods = missing10.dart_maim(0.1)
    assert up == pytest.approx(0.4) and mods == [] and "0.10 darts" in how
    assert missing10.dart_maim(0.0) == (None, [])
    (up, _), mods = missing10.dart_maim(1.0, 20.0)
    assert up == 1 and mods[0]["value"] == pytest.approx(-3) and mods[0]["enemy"]  # (15% reduced Evasion x 1.2 = 18%)


# --- U78, U75: extra Projectiles that become Stages ---


def by_name(mods):
    return {m["name"]: m["value"] for m in mods}


def test_a_recast_shard_is_wider_and_its_projectiles_are_stages():
    mods, how, stages = missing10.grown_shard("Shard of Winter", 2.5, 1.3, 0)
    assert stages == 3 and by_name(mods) == {"AreaOfEffect": pytest.approx(100 * (1.25 ** 2 - 1))}  # (1.2 m -> 1.5 m)
    assert "3 of 10 Stages" in how
    mods, how, stages = missing10.grown_shard("Shard of Winter", 10.0, 1.3, 2)
    assert stages == 12 and "12 of 12 Stages" in how and by_name(mods)["NoAdditionalProjectiles"] == 1
    assert missing10.grown_shard("Shard of Winter", 0.5, 1.3, 0)[0] == [] and missing10.grown_shard("Spark", 5, 5, 5) == ([], "", 0)


def test_the_bloodmoon_bleeds_by_its_stages_and_freezes_at_its_last():
    mods, how, _ = missing10.grown_shard("Arohongui's Bloodmoon", 2.5, 1.3, 0)
    assert by_name(mods)["BleedChance"] == 30 and "EnemyFreezeBuildup" not in by_name(mods)
    assert by_name(mods)["AreaOfEffect"] == pytest.approx(100 * (1.6 ** 2 - 1)) and "row: the text's" in how
    assert by_name(missing10.grown_shard("Arohongui's Bloodmoon", 8.0, 1.3, 0)[0])["EnemyFreezeBuildup"] == 50


def test_the_shards_model_carries_its_growth():
    from builder.search import models

    shard = models.Skill("Shard of Winter", 1, spell=True, level_stats={models.EMBER_CAP_STAT: 1}, projectiles_added=2.0)
    stats = {"Speed": 2.5, "Duration": 1.3, "ProjectileCount": 1}
    mods, notes = models.ember_fusillade_model(shard, stats)
    assert {"AreaOfEffect", "NoAdditionalProjectiles"} <= set(by_name(mods)) and "3 of 12 Stages" in notes[0]["basis"]
    assert models.Skill.of({"name": "Shard of Winter", "projectilesAdded": 2}).projectiles_added == 2


def test_crushing_earth_holds_a_stage_more_for_each_projectile():
    assert missing10.crushing_top(4, 0) == 4 and missing10.crushing_top(4, 2) == 6 and missing10.crushing_top(4, 0.5) == 4
    mods, how = missing10.crushing_stage_mods("Crushing Earth", 4)
    assert by_name(mods) == {"AreaOfEffect": 60, "EnemyHeavyStunBuildup": 80} and "60% more area" in how
    assert missing10.crushing_stage_mods("Crushing Earth", 0)[0] == []


def test_crushing_earths_model_reads_the_builds_projectiles(monkeypatch):
    from types import SimpleNamespace

    from builder import rules10
    from builder.search import r10_gemr1

    monkeypatch.setattr(rules10, "on", lambda: True)

    def build(added):
        rows = [{"name": "Crushing Earth", "group": 1, "levelStats": {}, "projectilesAdded": added}]
        return SimpleNamespace(call=lambda what, **kw: {"skills": rows} if what == "activeSkills" else {"Time": 0.3})

    main = SimpleNamespace(name="Crushing Earth", triggered=False, group=1)
    (four, note), (six, more) = (r10_gemr1.crushing_earth_for(SimpleNamespace(build=build(n)), main) for n in (None, 2))
    assert by_name(four)["Damage"] == pytest.approx(320)
    assert by_name(six)["Damage"] == pytest.approx(400)  # (5 of 6 Stages: the last one's 0.337 s wait costs more)
    assert "+ 2 for the build's extra Projectiles" in more[0]["basis"] and "extra Projectiles" not in note[0]["basis"]


# --- U71: Volt's Chains ---


def test_volt_chains_when_one_use_holds_forty():
    assert missing10.volt_chains(40, 4, 40, 1) == (1, 1) and missing10.volt_chains(39, 4, 40, 1) == (0, 0)
    assert missing10.volt_chains(12, 4, 40, 1, walk=7.4, uses=4) == (0, pytest.approx(0.25))  # (29.6 Charge: the row only)
    assert missing10.volt_chains(12, 4, 40, 1, walk=10, uses=4) == (pytest.approx(0.25), pytest.approx(0.25))
    assert missing10.volt_chains(40, 4, 40, 1, walk=7.4, uses=4) == (1, 1)


def test_volts_note_hands_its_charge_over_and_only_packs_read_it(monkeypatch):
    from types import SimpleNamespace

    from builder.search import missing6, models, packs

    arrow = models.Skill("Lightning Arrow", 1, attack=True, support_stats={
        models.VOLT_PER_METRE_STAT: 4, models.VOLT_MAX_STAT: 40, models.VOLT_GAIN_STAT: 10, models.VOLT_CHAIN_STAT: 1})
    _, notes = models.volt_model([arrow], {"Speed": 0.1}, arrow)
    charge = notes[0][missing10.VOLT_CHAIN_KEY]
    assert charge[1:] == (4, 40, 1) and 0 < charge[0] <= 40
    build = SimpleNamespace(call=lambda *a, **k: {"Speed": 2.0})
    monkeypatch.setattr(missing6, "clears", lambda b: False)
    assert missing10.volt_on_packs(build, [{missing10.VOLT_CHAIN_KEY: (40, 4, 40, 1)}]) == (0.0, [])
    monkeypatch.setattr(missing6, "clears", lambda b: True)
    monkeypatch.setattr(packs, "kill_stats", lambda b: {"_map_walk": 12.0, "_map_fight": 2.0})
    held = [{"label": "Volt", missing10.VOLT_CHAIN_KEY: (10, 4, 40, 1)}]
    got, said = missing10.volt_on_packs(build, held)
    assert got == pytest.approx(0.25) and held == [{"label": "Volt"}] and "0.25 Chains" in said[0]["value"]


# --- U73: Blade Plunge's charged explosions ---


def test_a_blade_is_charged_when_a_beam_came_since_it_was_made():
    assert missing10.charged_share(0, 2) == 0 and missing10.charged_share(1, 0) == 0
    assert missing10.charged_share(1.0, 2.0) == pytest.approx(1 - (1 - math.exp(-2)) / 2)
    assert missing10.charged_share(1000, 2) == pytest.approx(1, abs=1e-3)


def test_a_charged_explosion_is_part_lightning_and_fires_a_bolt():
    same = {"Explosion": 1200.0, "Lightning Bolts": 800.0}  # (gem level 20: 1.2 and 0.8, so Lightning is worth the same here)
    added, how = missing10.charged_plunge(same, 20, 0.5, 6000.0, 4.0)
    assert added == pytest.approx(0.5 * 4 * 800) and "x1.000 here" in how and "row: all 5 bolts" in how
    better, _ = missing10.charged_plunge({**same, "Lightning Bolts": 1600.0}, 20, 0.5, 6000.0, 4.0)
    assert better == pytest.approx(0.5 * 6000 * 0.6 + 0.5 * 4 * 1600)
    worse, _ = missing10.charged_plunge({**same, "Lightning Bolts": 80.0}, 20, 1.0, 6000.0, 1.0)
    assert worse == pytest.approx(-6000 * 0.6 * 0.9 + 80)  # (a Physical build: the charge costs it damage)
    assert missing10.charged_plunge(same, 20, 0.0, 6000.0, 4.0) == (0.0, "") and missing10.charged_plunge({}, 20, 1, 1, 1)[0] == 0


def test_the_plunge_adds_its_charged_blades_only_with_beams():
    from types import SimpleNamespace

    from builder.preview import plunge

    class Build(SimpleNamespace):
        def call(self, *a, **k):
            return {"skills": [], "groups": []}

    main, stats = SimpleNamespace(name="Blade Plunge", gem_level=20), {"AverageHit": 1000.0, "Speed": 2.0, "HitChance": 100.0}
    sets = {"Explosion": 1200.0, "Lightning Bolts": 800.0}
    bare = plunge.plunge_model(None, main, stats)[2]
    fired = plunge.plunge_model(Build(plunge_beams=([("Arc", 2.0, 5, "pressed")], sets, 0.0)), main, stats)
    idle = plunge.plunge_model(Build(plunge_beams=([("Arc", 0.0, 5, "not used")], sets, 0.0)), main, stats)
    assert fired[2] > bare == pytest.approx(idle[2]) and "charged by the build's beams" in fired[1][0]["basis"]


# --- U57: Charged Slash and the Blades' charge ---


def test_a_slash_charges_the_blades_and_a_readied_spin_takes_the_charge():
    from builder.search import mechr1

    beams = [("Arc", 1.0, 3, "pressed"), ("Charged Slash", 2.0, 0, "pressed")]
    out, taken = missing10.slash_beams(beams, lambda uses: 0.0, 10)
    assert out[0] == beams[0] and out[1][:3] == ("Charged Slash", 2.0, 10) and taken == 0
    out, taken = missing10.slash_beams(beams, lambda uses: 0.25, 10)
    assert out[1][1] == pytest.approx(1.5) and taken == pytest.approx(0.5) and "take the charge" in out[1][3]
    assert mechr1.blade_beam_rate(out, 4)[0] == pytest.approx(1.0 * 3 / 4 + 1.5)


def test_the_charge_lasts_less_where_something_takes_it():
    from builder.search import mechr1

    plain = missing10.charged_time(8, 4, 0.5, 0)
    assert plain == pytest.approx(mechr1.blade_charged_time(8, 4, 0.5)) and missing10.charged_time(8, 4, 0, 1) == 0
    assert 0 < missing10.charged_time(8, 4, 0.5, 0.5) < plain and missing10.charged_time(8, 4, 0, 0) == 0
    assert missing10.charged_share(1, 2, 1) < missing10.charged_share(1, 2)


# --- U65: Soul Extraction's Slow ---


def test_soul_extraction_slows_more_the_longer_it_is_held():
    from builder.search import models

    assert [missing10.soul_slow(s) for s in (0, 2, 6, 12)] == [0, 5, 15, 22.5]
    mods, notes = models.move_slow_mods("Soul Extraction", held=2.0)
    assert mods[0]["value"] == -2.5 and mods[0]["enemy"] and "2.0 s between the fight's moves" in notes[0]["basis"]
    assert models.move_slow_mods("Vine Arrow")[0][0]["value"] == -20


# --- U66: Arctic Cyclone's blood waves Bleed with their Cold damage ---


def test_the_bridge_gives_pob_the_cold_bleed_of_a_skills_own_stat():
    import re
    from pathlib import Path

    lua = (Path(__file__).parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    body = lua[lua.index("local function installCannotChill()"):]
    body = body[:body.index("\nend\n")]  # (called once, where the skills are loaded)
    assert re.search(r'skillStatMap\.cold_damage_can_inflict_bleeding = \{ \{ name = "ColdCanBleed", type = "FLAG"', body)
    assert lua.count("installCannotChill()") == 2


# --- U69: a Charge for each enemy the skill itself kills ---

DASH = ("Dash through an enemy or target location, dealing damage as you travel and Culling enemies with low enough Life. Wind Blades "
        "on enemies you Hit are activated immediately and deal extra damage, and enemies suffering from Blood Loss lose extra life. Can "
        "be used in Ready Stance without breaking the stance. Each enemy killed by this dash grants a Frenzy Charge, with higher Rarity "
        "monsters granting additional Charges. Enemies around you that can be Culled will be highlighted.")
STRIKE = ("Dash to an enemy and Strike them, Culling enemies if their life is low enough and performing additional dashing Strikes to "
          "other Cullable targets in range if your target was Culled. Each enemy killed by this strike grants a {} Charge, with higher "
          "Rarity monsters granting additional Charges. Enemies around you that can be Culled will be highlighted.")


def test_each_killer_skill_is_known_by_its_own_text():
    assert missing10.killer_of(DASH) == "Rending Dash" and missing10.killer_of(STRIKE.format("Power")) == "Killing Palm"
    assert missing10.killer_of(STRIKE.format("Frenzy")) == "Cull The Weak"
    assert missing10.killer_of("If this Attack kills at least one enemy, it grants you a Frenzy Charge") == "Cull The Weak"
    assert missing10.killer_of("25% chance to gain a Frenzy Charge on kill") is None


def test_a_side_dash_makes_one_charge_a_use_and_a_main_one_all_its_kills():
    from builder.search import conditions

    def frenzy(kills, uses, text=DASH, kind="Frenzy", **more):
        return conditions._charge_rate(text, kind, {"Speed": 2.0, "HitChance": 100.0, "_kills": (kills, kills, "the kills"),
                                                    missing10.KILLER_KEY: {missing10.killer_of(text): uses}, **more})

    assert frenzy(0.0, 0.2)[0] == 0 and frenzy(0.5, None)[0] == pytest.approx(0.5)
    assert frenzy(0.1, 0.2)[0] == pytest.approx(0.1) and frenzy(5.0, 0.2)[0] == pytest.approx(0.2)
    assert frenzy(5.0, 0.0)[0] == 0 and frenzy(5.0, 0.2, kind="Power") is None
    pack = {"_m4_map": {"rare": 0.1, "size": 10.0}}
    rate, how = frenzy(5.0, 0.2, **pack)
    assert rate == pytest.approx(0.22) and "row: every monster of a pack" in how and "2.20/s" in how
    assert frenzy(5.0, None, **pack)[0] == pytest.approx(5.5)
    shared = {"_m4_map": {**pack["_m4_map"], "main_share": 0.4}}  # (TRAIN194, A67-628: your other skills made 60% of the kills)
    rate, how = frenzy(5.0, None, **shared)
    assert rate == pytest.approx(2.2) and "40% of them by Rending Dash itself" in how
    assert frenzy(5.0, 0.2, **shared)[0] == pytest.approx(0.22)  # (a side skill: one a use, as before)
    palm = STRIKE.format("Power")
    assert frenzy(5.0, 0.3, palm, "Power")[0] == pytest.approx(0.3)  # (was 5.0: every kill of the build)
    assert frenzy(0.0, 0.3, palm, "Power", _bell_charges={"Killing Palm": (0.4, "bells")})[0] == pytest.approx(0.4)
    assert frenzy(5.0, None, _main_no_frenzy="Ferocity")[0] == 0


def test_the_killers_uses_come_from_their_own_groups():
    class Conds:
        main_skill = "Rending Dash"
        build = type("B", (), {"call": staticmethod(lambda what, **kw: {"groups": []})})()

        def _group_uses(self, groups, names):
            return {"Killing Palm": 0.3} if "Killing Palm" in names else {}

        def _chosen_use(self, name):
            return 0.1

    got = missing10.killer_uses(Conds(), [DASH, STRIKE.format("Power"), STRIKE.format("Frenzy"), "10% increased Damage"])
    assert got == {"Rending Dash": None, "Killing Palm": 0.3, "Cull The Weak": 0.1}
    from builder.pob import data10

    gems = data10.pob_data_file("Gems.lua").read_text(encoding="utf-8")  # (TRAIN194, A67-627: the names a build's groups carry)
    assert all(f'name = "{n}"' in gems for n in missing10.KILLERS)


# --- U74: Parry's Light Stuns ---


def test_a_parrys_light_stun_counts_as_a_stun_recently():
    from builder.search import conditions

    line = ["12% increased Area of Effect if you have Stunned an Enemy Recently"]
    idle = {"Speed": 0.0, "HitChance": 100.0, "HeavyStunBuildupAvg": 0.0}
    assert conditions._stunned_enemy_recently(line, idle)[0] == 0
    got = conditions._stunned_enemy_recently(line, {**idle, missing10.BASH_KEY: (0.125, "Parry always Light Stuns")})
    assert got[2] == pytest.approx(0.5) and "Parry always Light Stuns" in got[1]
    two = ["25% increased Area of Effect if you've Stunned an Enemy with a Two Handed Melee Weapon Recently"]
    assert conditions._stunned_enemy_recently(two, {**idle, missing10.BASH_KEY: (0.125, "Parry")})[0] == 0


def test_a_parry_from_ready_stance_stuns_once_in_six_seconds():
    from builder.search import models

    def rate(parries, **kw):
        return models.bash_light_stuns({"Parry"}, [], True, 15.0, parried=(parries, "the plan"), **kw)

    assert rate(0.2)[0] == pytest.approx(0.2) and rate(0.2, readied=True)[0] == pytest.approx(1 / 6)
    assert missing10.PARRY_DASH_WHY in rate(0.2, readied=True)[1] and rate(0.1, readied=True)[0] == pytest.approx(0.1)
    assert "Sand Scour" in missing10.ready_enters()


# --- U77: Whispers of the Damned's shared fate on packs ---


def test_linked_monsters_lose_a_share_of_each_others_chaos_damage():
    assert [round(missing10.fate_share(n), 4) for n in (1, 2, 5, 8)] == [0.225, 0.2, 0.125, 0.125]
    assert missing10.fate_gain(1, 1) == 0 and missing10.fate_gain(2, 1) == pytest.approx((1 * 0.2 + 0) / 2)
    assert missing10.fate_gain(8, 8) == pytest.approx(7 * 0.125) and missing10.fate_gain(8, 1) < missing10.fate_gain(8, 8)
    assert missing10.within(4, 6, 0) == 1 and missing10.within(4, 6, 10) == 0 and 0.7 < missing10.within(4, 6, 4) < 1


def test_the_chaos_part_is_the_hits_the_poison_and_the_chaos_over_time():
    hit = {"TotalDPS": 1000.0, "ChaosHitAverage": 30.0, "FireHitAverage": 70.0}
    assert missing10.chaos_dps({**hit, "CombinedDPS": 1000.0}) == pytest.approx(300)
    assert missing10.chaos_dps({**hit, "CombinedDPS": 1500.0, "PoisonDPS": 500.0}) == pytest.approx(800)
    assert missing10.chaos_dps({"TotalDPS": 1000.0, "FireHitAverage": 70.0, "CombinedDPS": 1000.0}) == 0


def test_shared_fate_credits_only_the_clear_and_only_what_is_cried(monkeypatch):
    from types import SimpleNamespace

    from builder.search import conditions, missing6, objective

    stats = {"TotalDPS": 100000.0, "CombinedDPS": 100000.0, "ChaosHitAverage": 100.0, "Speed": 2.0, "AreaOfEffectRadius": 20.0,
             "ProjectileCount": 1.0, "EffectiveMovementSpeedMod": 1.0}

    class Build:
        ctx = SimpleNamespace(gems={})
        objective = None

        def call(self, what, **kw):
            return {"groups": {"groups": [{"index": 2, "gems": [{"name": "Whispers of the Damned"}]}]},
                    "useRates": {"rates": [{"name": "Whispers of the Damned"}]}, "stats": stats}[what]

    cries = {"n": 1 / 6}
    monkeypatch.setattr(missing6, "clears", lambda b: True)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (cries["n"], "its cooldown", False))
    main = SimpleNamespace(name="Dark Tempest")
    (note,) = missing10.shared_fate(Build(), main)
    full = note[objective.CLEAR_ADDED_NOTE]
    assert 0 < full < 100000 and "0 on a lone boss" in note["basis"]
    cries["n"] = 1 / 60
    assert 0 < missing10.shared_fate(Build(), main)[0][objective.CLEAR_ADDED_NOTE] < full
    cries["n"] = 0.0
    assert objective.CLEAR_ADDED_NOTE not in missing10.shared_fate(Build(), main)[0]
    assert missing10.shared_fate(Build(), main, {missing10.FATE_ENTRY}) == []
    monkeypatch.setattr(missing6, "clears", lambda b: False)
    assert missing10.shared_fate(Build(), main) == []


# --- U76: the Kalguuran Runemarks' buff on your minions ---


def test_runemarks_buff_the_minions_that_fight_at_the_boss():
    class Build:
        ctx = None

        def call(self, what, **kw):
            assert what == "activeSkills"
            return {"skills": [
                {"name": "Skeletal Warrior", "group": 2, "summon": {"minion": "Skeletal Warrior", "melee": True, "range": 8}},
                {"name": "Skeletal Sniper", "group": 3, "summon": {"minion": "Skeletal Sniper", "melee": False, "range": 80}},
                {"name": "Sunder", "group": 1}]}

    mods, how = missing10.runemark_allies(Build(), 1.5)
    assert [m["group"] for m in mods] == [2] and mods[0]["name"] == "DamageGainAsLightning" and mods[0]["minion"]
    assert 0 < mods[0]["value"] < 10 and "Skeletal Sniper 0" in how
    assert missing10.runemark_allies(Build(), 0.0)[0] == []
    assert missing10.runemark_allies(Build(), 15.0)[0][0]["value"] > mods[0]["value"]
    assert missing10.buffed_share(1.0, 2.0, 0.5) > missing10.buffed_share(1.0, 2.0, 2.0) >= 0


# --- U79: Viper's Bite's serpent grows with its kills ---


def test_the_serpent_is_wider_on_maps_only(monkeypatch):
    from types import SimpleNamespace

    from builder.search import missing6

    main = SimpleNamespace(name="Viper's Bite")
    monkeypatch.setattr(missing6, "clears", lambda b: True)
    mods, notes = missing10.serpent_area(None, main)
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("AreaOfEffect", "MORE", 50)] and "tenth" in notes[0]["basis"]
    assert missing10.serpent_area(None, SimpleNamespace(name="Cyclone")) == ([], [])
    monkeypatch.setattr(missing6, "clears", lambda b: False)
    assert missing10.serpent_area(None, main) == ([], [])


# --- U54: Thunderous Impact after a sprint ---


def test_thunderous_impact_gains_its_aftershocks_on_packs_you_sprint_to(monkeypatch):
    from builder.search import missing6, objective

    monkeypatch.setattr(missing6, "clears", lambda b: True)
    monkeypatch.setattr(missing10, "pack_fight", lambda b: 8.0)
    (note,) = missing10.sprint_slam(None, 1000.0, 20, [])
    assert note[objective.CLEAR_ADDED_NOTE] == pytest.approx(1000 * 2 * 0.5) and "70% more area" in note["basis"]
    assert missing10.sprint_slam(None, 1000.0, 5, [])[0][objective.CLEAR_ADDED_NOTE] == pytest.approx(1000 * 0.5)
    monkeypatch.setattr(missing10, "pack_fight", lambda b: 2.0)
    assert missing10.sprint_slam(None, 1000.0, 20, [])[0][objective.CLEAR_ADDED_NOTE] == pytest.approx(2000)
    assert objective.CLEAR_ADDED_NOTE not in missing10.sprint_slam(None, 1000.0, 20, ["You cannot Sprint"])[0]
    assert missing10.sprint_slam(None, 0.0, 20, []) == []
    monkeypatch.setattr(missing6, "clears", lambda b: False)
    (boss,) = missing10.sprint_slam(None, 1000.0, 20, [])
    assert objective.CLEAR_ADDED_NOTE not in boss and "+2,000 DPS" in boss["basis"]


def test_a_packs_fight_is_the_clear_scores_own():
    from builder.search import objective

    class Build:
        def call(self, what, **kw):
            return {"TotalDPS": 100000.0, "CombinedDPS": 100000.0, "Speed": 2.0, "AreaOfEffectRadius": 20.0}

    got = objective.clear_estimate(Build().call("stats"), 100000.0)
    assert missing10.pack_fight(Build()) == pytest.approx(objective.PACK_SIZE / got["targets"] * (objective.MONSTER_LIFE / 100000 + 0.5))


# --- U152: an Echo's hits are yours ---
def test_a_boost_ready_each_few_seconds_takes_the_next_use():
    assert missing10.boosted_uses(3, 0.2) == 1.0  # (a use each 5 s: every one finds it ready)
    assert missing10.boosted_uses(3, 1.0) == pytest.approx(1 / 3.5)  # (3 s, and half a use's wait on average)
    assert missing10.boosted_uses(3, 0) == 0.0


def test_a_channels_spirits_spin_for_their_sustain_time():
    # Cyclone: 500% of the attack time = 5 of your spins; restarted each 6 s for its stance window, 2.5 spins a second
    assert missing10.sustained_share(3, 2.5, 5, 6) == pytest.approx(5 / 15)
    assert missing10.sustained_share(3, 1.0, 5) == 1.0


def test_the_final_strikes_share_of_a_combo():
    assert missing10.final_step("Perforate", None) == (1 / 3, 1 / 3)
    sets = [{"label": "Normal Strikes", "TotalDPS": 100, "Speed": 1}, {"label": "Third Strike", "TotalDPS": 300, "Speed": 1}]
    assert missing10.final_step("Ice Strike", sets) == (pytest.approx(0.6), 1 / 3)
    assert missing10.final_step("Boneshatter", sets) == (0.0, 0.0)


def test_every_source_of_a_boosted_strike_is_read(monkeypatch):
    from builder.search import live_stats

    monkeypatch.setattr(live_stats, "value", lambda at, stat, typed, level=None: typed)
    line = "Strikes are Ancestrally Boosted, no more than once every 6 seconds"
    got = missing10.spirit_sources("Boneshatter", {"Ancestral Call II"}, [line, line], 1.0)
    assert [round(s[1], 3) for s in got] == [round(1 / 3.5, 3), round(1 / 6.5, 3)]
    got = missing10.spirit_sources("Ice Strike", {missing10.CRESCENDO}, [], 1.0)
    assert len(got) == 1 and got[0][1] == pytest.approx(1 / 3)
    assert missing10.spirit_sources("Boneshatter", {missing10.CRESCENDO}, [], 1.0) == []


def test_both_spirits_reach_the_boss_with_one_as_a_row():
    more, uses, note = missing10.spirits_for("Boneshatter", [("Ancestral Call II", 0.4, 0.4)])
    assert (more, uses) == (pytest.approx(40.0), pytest.approx(0.4)) and "one reaches it, +20.0%" in note["basis"]
    assert "UNVERIFIED" in note["basis"] and note["confidence"] == "LOW"
    more, uses, _ = missing10.spirits_for("Boneshatter", [("Ancestral Call II", 0.4, 0.4)], already=0.5)
    assert uses == pytest.approx(0.2) and 1.5 * (1 + more / 100) == pytest.approx(1.7)  # (a use already boosted is boosted once)
    assert missing10.spirits_for("Boneshatter", [])[2] is None


# --- A67-619: the spear's one timer ---


def test_one_timer_gives_its_boosts_to_the_strike_worth_most():
    alone = missing10.boosted_uses(6, 1.5) * 1.5, missing10.boosted_uses(6, 0.125) * 0.125
    assert sum(alone) == pytest.approx(0.283, abs=1e-3)  # (the auditor's case: a sixth a second is all there is)
    main_first = missing10.timer_grants([(alone[0], 500.0), (alone[1], 90.0)], 6)
    side_first = missing10.timer_grants([(alone[0], 500.0), (alone[1], 9000.0)], 6)
    for got in (main_first, side_first):
        assert sum(g * a for g, a in zip(got, alone)) == pytest.approx(1 / 6)
    assert main_first[0] == 1.0 and side_first[1] == 1.0 and side_first[0] < main_first[0]
    assert missing10.timer_grants([(0.05, 1.0), (0.06, 1.0)], 6) == [1.0, 1.0]  # (fewer uses than boosts)


def two_strikes(monkeypatch, side_hit, gems=()):
    from types import SimpleNamespace

    from builder import rules10
    from builder.search import assumptions, context, live_stats, models

    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(live_stats, "value", lambda at, stat, typed, level=None: typed)
    monkeypatch.setattr(context, "is_strike", lambda ctx, name: True)
    monkeypatch.setattr(context, "skill_types_of", lambda ctx, name: ["Attack", "MeleeSingleTarget"])
    monkeypatch.setattr(assumptions, "_skill_hits", lambda b, g, at, press, per_hit=True: (0.125, {"HitChance": 100}))
    hits = {1: 1000.0, 2: side_hit}
    build = SimpleNamespace(ctx=None, objective=None, echo_next={},
                            groups=lambda: [{"index": i, "skills": [{"name": n}], "gems": [{"name": x} for x in (n, *more)]}
                                            for i, n, more in ((1, "Boneshatter", ()), (2, "Falling Thunder", gems))],
                            call=lambda what, **kw: {"rates": [{"AverageHit": hits[kw["indices"][0]], "HitChance": 100}]})
    found = [models.Skill("Boneshatter", group=1, attack=True, melee=True), models.Skill("Falling Thunder", group=2, attack=True, melee=True)]
    line = "Strikes are Ancestrally Boosted, no more than once every 6 seconds"
    mods, notes, share = missing10.spirits(build, found[0], found, [line], 1.5, 0.0)
    return {m["skill"]: m["value"] / 100 for m in mods if m["name"] == "Damage"}, share, build.echo_next, notes


def test_the_spears_boosts_are_shared_by_all_your_strikes(monkeypatch):
    for side_hit in (200.0, 50_000.0):
        more, share, echoes, notes = two_strikes(monkeypatch, side_hit)
        assert share * 1.5 + echoes[(2, "Falling Thunder")] / 2 * 0.125 == pytest.approx(1 / 6)  # (boosts a second, both Strikes)
        assert more["Boneshatter"] == pytest.approx(share, rel=1e-4) and any("for all your Strikes together" in n["basis"] for n in notes)
    assert more["Falling Thunder"] == pytest.approx(1.0) and share == pytest.approx((1 / 6 - 0.125) / 1.5)


def test_ancestral_call_boosts_its_own_skill_whatever_the_spear_does(monkeypatch):
    more, *_ = two_strikes(monkeypatch, 200.0, ("Ancestral Call II",))
    assert more["Falling Thunder"] == pytest.approx(1.0)  # (its own timer of 3 s: each use, 8 s apart)


# --- A67-621: Guided Hand's boosts on the uses the others leave ---


def guided(monkeypatch, others, strike=True, share=0.2):
    from types import SimpleNamespace

    from builder.search import models

    main = models.Skill("Boneshatter", group=1, attack=True, melee=True)
    each = models.ANCESTOR_HITS_BOSS * 50 if strike else 30
    when = [{"var": models.GUIDED_HAND}]
    mods = [models.line("1% increased Attack Damage", 30 / models.UNIT, when=when, per=models.GUIDED_HAND),
            models.derived(models.GUIDED_HAND, "guidedHand", share * models.UNIT),
            models.line("1% more Damage", each / models.UNIT, when=when, per=models.GUIDED_HAND, skill=main.name)]
    build = SimpleNamespace(echo_next={})
    out, notes = missing10.guided_union(build, main, mods, [{"entry": "guided-hand-boost", "basis": "its stuns"}], others)
    assert out[:2] == mods[:2]
    return share * out[2]["scale"] * models.UNIT / 100, out[3:], build.echo_next, notes[0]["basis"]


def test_guided_hand_boosts_only_the_uses_no_other_source_does(monkeypatch):
    more, held, echoes, basis = guided(monkeypatch, 0.5)
    assert 1.5 * (1 + more) == pytest.approx(1 + 0.5 + 0.5 * 0.2, rel=1e-4) and "a use is boosted once" in basis
    assert held[0]["name"] == "AilmentMagnitude" and (1 + held[0]["value"] / 100) * (1 + more) == pytest.approx(1, rel=1e-4)
    assert held[0]["condition"] == "LedgerGuidedHand" and held[0]["keywordFlags"] == ["Ignite", "Bleed", "Poison"]
    assert echoes == {(1, "Boneshatter"): pytest.approx(0.5 * 0.2 * 2)}


def test_guided_hand_alone_and_on_another_attack(monkeypatch):
    more, held, echoes, basis = guided(monkeypatch, 0.0)
    assert more == pytest.approx(0.2) and echoes == {(1, "Boneshatter"): pytest.approx(0.4)} and basis == "its stuns"
    more, held, echoes, _ = guided(monkeypatch, 0.4, strike=False)  # (30% more, its Ailments too; no spirits)
    assert 1.12 * (1 + more) == pytest.approx(1 + 0.3 * (0.4 + 0.6 * 0.2), rel=1e-4) and held == [] and echoes == {}
    assert missing10.guided_union(None, None, [], [], 0.5) == ([], [])


def test_an_echos_ailments_are_weaker_than_yours_and_add_none():
    damage, held = missing10.spirit_mods("Boneshatter", 25.0)
    assert (1 + damage["value"] / 100) * (1 + held["value"] / 100) == pytest.approx(1.0)
    assert held["name"] == "AilmentMagnitude" and missing10.spirit_mods("Boneshatter", 0.0) == []


class Echoing:
    """A stand-in build with one main group."""

    def __init__(self):
        missing10.start_echoes(self)

    def main_group(self):
        return {"index": 1}


def test_echo_hits_are_read_one_pass_later():
    build = Echoing()
    missing10.add_echo(build, 1, "Boneshatter", 0.3)
    missing10.add_echo(build, 1, "Boneshatter", 0.2)
    missing10.note_added(build, 1, "Boneshatter", 2.0)
    assert missing10.main_echo(build, "Boneshatter") == 0.0
    missing10.start_echoes(build)
    assert missing10.main_echo(build, "Boneshatter") == pytest.approx(0.5)
    assert missing10.added_hits(build, 1, "Boneshatter", 1.5) == pytest.approx(3.0)
    missing10.start_echoes(build)  # (a pass that finds none: gone)
    assert missing10.main_echo(build, "Boneshatter") == 0.0 and build.added_hits == {}


def test_what_each_hit_gives_comes_from_an_echos_hit_too():
    stats = {"Speed": 2.0, "HitChance": 100.0}
    line = "20% chance to gain a Frenzy Charge on Hit"
    alone = conditions._charge_rate_uncapped(line, "Frenzy", stats)
    echoed = conditions._charge_rate_uncapped(line, "Frenzy", {**stats, missing10.ECHO_KEY: 0.5})
    assert alone and echoed[0] == pytest.approx(1.5 * alone[0])


def test_life_gained_on_hit_from_the_echoes():
    build = Echoing()
    build.echo_hits = {(1, "Boneshatter"): 0.5}
    rows = missing10.echo_income(build, "Boneshatter", {"LifeOnHitRate": 100.0, "ManaOnHitRate": 0}, 0.8)
    assert [(r["pool"], r["per_second"]) for r in rows] == [("Life", pytest.approx(40.0))]


def test_a_stance_adds_waves_and_disks_to_a_use():
    # Cyclone at 2.5 spins a second: a blood wave each 0.62 s, a sand disk each 0.333 s with 7 hits on its path
    shares = {"both": 0.5}
    wave, disk = 1 / (0.62 * 2.5), 7 / (0.333 * 2.5)
    assert missing10.stance_adds("Cyclone", shares, 2.5, {"Sand-Enhanced": 7}) == pytest.approx(0.5 * wave)
    assert missing10.stance_adds("Cyclone", shares, 2.5, {"Sand-Enhanced": 7}, disks=True) == pytest.approx(0.5 * (wave + disk))
    assert missing10.stance_adds("Sword Slash", {"ready": 0.5, "blood": 0.25, "sand": 0.25}, 1.0) == pytest.approx(0.75)
    assert missing10.stance_adds("Worldcutter", {"sand": 0.5}, 1.0, {"Sand-Enhanced": 8}) == pytest.approx(4.0)
    assert missing10.stance_adds("Boneshatter", {"blood": 1.0}, 1.0) == 0.0


def test_prowess_fires_its_disks_with_a_frenzy_charge(monkeypatch):
    from builder.search import mechr1, missing6, r10_models10

    monkeypatch.setattr(conditions, "charges_reaching", lambda b, kind, name: (0.2, "stub"))
    monkeypatch.setattr(missing6, "more_disks", lambda b, name: 0.0)
    monkeypatch.setattr(r10_models10, "build_lines", lambda b: [])
    monkeypatch.setattr(mechr1, "disk_path_model", lambda *a: ({"Sand Disks": 4}, "stub"))
    build = Echoing()
    assert missing10.added_hits(build, 2, "Gladiator's Prowess", 0.3, side=True) == pytest.approx(3 * 0.2 * 4)
    build.sand_left = (0.1, "stub")
    assert missing10.added_hits(build, 2, "Perforate", 0.3, side=True) == pytest.approx(0.1 * 4)
    assert missing10.added_hits(build, 2, "Perforate", 0.3) == 0.0  # (a main's disks have a rate of their own)


def test_the_spirits_line_can_be_taken_out_of_a_part_they_dont_repeat():
    from builder.search import models

    mods = models.in_group(missing10.spirit_mods("Gladiator's Prowess", 100.0), 11, {"Gladiator's Prowess"})
    assert missing10.spirits_held(mods, "Gladiator's Prowess", 11) == pytest.approx(2.0)  # (its Damage line alone, not the Ailments')
    assert missing10.spirits_held(mods, "Gladiator's Prowess", 12) == 1.0  # (another copy of the gem)
    assert missing10.spirits_held(mods, "Sand Scour", 11) == missing10.spirits_held(None, "Sand Scour", 11) == 1.0


def test_the_decay_counts_echoes_and_waves(monkeypatch):
    from types import SimpleNamespace

    from builder.search import assumptions, decay_hits

    monkeypatch.setattr(assumptions, "main_time_share", lambda b, m: 0.5)
    monkeypatch.setattr(assumptions, "_skill_hits", lambda b, g, at, press: (0.4, {}))
    monkeypatch.setattr(conditions, "dual_wield_hits_per_use", lambda *a: 1.0)
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: ["Attack"])
    build = Echoing()
    build.ctx = SimpleNamespace(all_gems={}, gems={})
    build.call = lambda what, **kw: {"Speed": 2.0, "HitChance": 100.0} if what == "stats" else {"skills": []}
    build.groups = lambda: [{"index": 2, "skills": [{"name": "Cyclone"}]}]
    main = SimpleNamespace(name="Boneshatter", attack=True)

    def total():
        hits, _, side = decay_hits.attack_hits(build, main)
        return hits + sum(v for _, v in side)

    assert total() == pytest.approx(1.4)  # (the main's 2 at half the fight, the side's 0.4)
    build.echo_hits = {(1, "Boneshatter"): 0.5, (2, "Cyclone"): 0.25}
    assert total() == pytest.approx(1.5 + 0.5)
    build.added_hits = {(1, "Boneshatter"): 1.0, (2, "Cyclone"): 3.0}
    assert total() == pytest.approx(1.5 + 1.0 + 0.5 + 1.2)
    build.sand_disks = (0.6, 1.0, "stub", "Boneshatter")  # (at the main's share already: not halved again)
    assert total() == pytest.approx(1.5 + 0.6 + 1.0 + 0.5 + 1.2)


def test_ancestral_call_boosts_a_channelled_strike(monkeypatch):
    from builder.search import context, live_stats

    monkeypatch.setattr(live_stats, "value", lambda at, stat, typed, level=None: typed)
    monkeypatch.setattr(context, "skill_types_of", lambda ctx, name: ["Attack", "Channel"])
    monkeypatch.setattr(context, "is_strike", lambda ctx, name: True)
    build = Echoing()
    build.ctx = None
    build.main_group = lambda: {"index": 1, "gems": [{"name": "Cyclone"}, {"name": "Ancestral Call II"}]}
    assert [share for share, _ in missing10.channel_boost(build, "Cyclone", 2.5)] == [1.0]
    build.main_group = lambda: {"index": 1, "gems": [{"name": "Cyclone"}]}
    assert missing10.channel_boost(build, "Cyclone", 2.5) == []


# --- U160 and U112: the Decay an enemy holds when it dies ---
NECROLYTE = "Enemies you Kill inflict 20% of their Decay on another enemy within 3 metres"


class Dying(Echoing):
    """A stand-in build: a main group, its lines, 100,000 DPS of hits at 2 uses a second."""

    def __init__(self, lines=(), main="Boneshatter"):
        from types import SimpleNamespace

        super().__init__()
        self.lines, self.name = lines, main
        self.ctx = SimpleNamespace(request=None)
        self.objective = None

    def main_group(self):
        return {"index": 1, "mainActiveSkill": 1, "skills": [{"name": self.name}]}

    def call(self, what, **kw):
        if what == "sourceLines":
            return {"lines": [{"text": t} for t in self.lines]}
        return {"CombinedDPS": 100_000.0, "TotalDPS": 80_000.0, "Speed": 2.0, "EffectiveMovementSpeedMod": 1.0}


@pytest.fixture
def adds(monkeypatch):
    """Half an add a second dies beside the boss, 50,000 Life each."""
    monkeypatch.setattr(bosses, "adds_near", lambda name, metres: (0.5, 1.0, "stub"))
    monkeypatch.setattr(bosses, "add_life", lambda name: (50_000.0, "stub", []))
    return monkeypatch


def test_a_dying_enemy_holds_the_decay_of_its_last_seconds():
    assert missing10.held_at_death(200, 50_000, 100_000) == pytest.approx(100.0)
    assert missing10.held_at_death(200, 50_000, 0) == 0.0


def test_a_packs_last_kill_has_no_neighbour_left():
    assert missing10.living_near(8, 8, 4.0, 2.0) == 0.0
    assert 0 < missing10.living_near(8, 4, 4.0, 2.0) < missing10.living_near(8, 1, 4.0, 2.0) < 3.5


def test_necrolyte_moves_a_fifth_of_a_dying_adds_decay(adds):
    from builder.search import context

    adds.setattr(context, "skill_types_of", lambda ctx, name: ["Attack"] if name == "Boneshatter" else ["Spell"])
    source = [("Contagion", 200.0, 1.0)]
    assert missing10.passed_decay(Dying(), source) == (0.0, "")  # (without the node)
    rate, how = missing10.passed_decay(Dying([NECROLYTE], "Soul Extraction"), source)
    assert rate == pytest.approx(0.2 * 0.5 * 100) and "20%" in how
    herald = [("Herald of Chayula", 200.0, 1.0)]
    rate, how = missing10.passed_decay(Dying([NECROLYTE]), herald)  # (the Killing Blow Consumes it first: the lower reading)
    assert rate == 0.0 and "10.0 Decay/s" in how and "not counted" in how
    adds.setattr(bosses, "adds_near", lambda name, metres: (0.0, 0.0, "stub"))
    assert missing10.passed_decay(Dying([NECROLYTE], "Soul Extraction"), source)[0] == 0.0  # (a lone boss)


def test_the_heralds_kill_explosions_reach_the_boss_and_the_pack(adds):
    from types import SimpleNamespace

    from builder.search import missing6, models, objective

    main = SimpleNamespace(name="Boneshatter")
    adds.setattr(missing6, "clears", lambda build: False)
    decay = models.decay_from_hits(models.HERALD_OF_CHAYULA, 2.0, 20)
    # 0.5 adds a second x 80% dying to a hit x the Decay of half a second x 3 damage a Decay
    want = 0.5 * 0.8 * decay * 0.5 * 3
    got, notes = missing10.herald_blasts(Dying(), main, 2.0, 20, 0.0, 3.0)
    assert got == pytest.approx(want) and objective.CLEAR_ADDED_NOTE not in notes[0]
    assert missing10.herald_blasts(Dying(), main, 2.0, 20, 50.0, 3.0)[0] == pytest.approx(1.5 * want)
    adds.setattr(missing6, "clears", lambda build: True)
    _, notes = missing10.herald_blasts(Dying([NECROLYTE]), main, 2.0, 20, 0.0, 3.0)
    assert 0 < notes[0][objective.CLEAR_ADDED_NOTE] < decay * 3 * 3.5 and "Necrolyte" in notes[0]["basis"]
    assert missing10.herald_blasts(Dying(), main, 0.0, 20, 0.0, 3.0) == (0.0, [])
    assert missing10.herald_blasts(Dying(), main, 2.0, 20, 0.0, 3.0, {missing10.BLAST_ENTRY}) == (0.0, [])


# --- U127: what your other skills kill on a map ---
def mapper(share, monkeypatch, full=True, **pob):
    from types import SimpleNamespace

    from builder.search import assumptions, recovery

    got = {"CombinedDPS": 100_000.0, "TotalDPS": 100_000.0, "Speed": 2.0, "EffectiveMovementSpeedMod": 1.0,
           "SkillDPS": [{"name": "Boneshatter", "dps": 100_000.0, "count": 1}, {"name": "Cyclone", "dps": 80_000.0, "count": 1}], **pob}
    monkeypatch.setattr(assumptions, "main_time_share", lambda build, main, hits=True, cost=True: share)
    return SimpleNamespace(call=lambda what, **kw: got, boss_stats={recovery.MAPPING_KEY: 80.0}, kills_skill=SimpleNamespace(name="Boneshatter"),
                           objective=SimpleNamespace(full=full, added_dps=0.0, entry_scales={}, press_scales={}))


def map_kills(build):
    from builder.search import packs

    got = packs.kill_stats(build, None, fresh=True)
    return got[bosses.KILLS_STAT], got["_map_kills_how"]


def test_side_skills_kill_too_and_their_presses_take_time(monkeypatch):
    alone, how = map_kills(mapper(1.0, monkeypatch, full=False))
    assert alone > 0 and "other skills" not in how
    both, how = map_kills(mapper(1.0, monkeypatch))
    assert both > alone and "80,000 DPS of your other skills on one monster at a time" in how
    from builder.search import missing4

    shares = []
    for full in (False, True):  # (TRAIN194, A67-628: the main skill's part of the kills)
        build = mapper(1.0, monkeypatch, full=full)
        map_kills(build)
        shares.append(missing4.map_facts(build)["main_share"])
    assert shares == [1.0, pytest.approx(100_000 / 180_000)]  # (one monster a use here)
    assert map_kills(mapper(0.5, monkeypatch, full=False))[0] < alone  # (half your time on other presses)
    cut = mapper(1.0, monkeypatch)
    cut.objective.press_scales = {"Cyclone": 0.25}
    assert alone < map_kills(cut)[0] < both


def test_minions_fight_on_while_you_press(monkeypatch):
    minions = {"CombinedDPS": 0.0, "Minion.CombinedDPS": 100_000.0, "Minion.Speed": 2.0}
    whole = map_kills(mapper(1.0, monkeypatch, full=False, **minions))[0]
    assert whole > 0 and map_kills(mapper(0.5, monkeypatch, full=False, **minions))[0] == pytest.approx(whole)


# --- U161: skills that throw one projectile whatever the build adds ---


def test_extra_projectiles_of_graven_stakes_and_soaring_midnight_are_no_projectiles():
    from types import SimpleNamespace

    got = {}
    for name in ("Graven Stakes", "Soaring Midnight"):
        mods, notes = missing10.one_projectile(SimpleNamespace(name=name, projectiles_added=2.0))
        got[name] = [(m["name"], m["type"]) for m in mods]
        assert notes[0]["value"].startswith("2, each")
    assert got == {"Graven Stakes": [("NoAdditionalProjectiles", "FLAG")],
                   "Soaring Midnight": [("NoAdditionalProjectiles", "FLAG"), ("PierceCount", "BASE")]}
    assert missing10.one_projectile(SimpleNamespace(name="Graven Stakes", projectiles_added=0.0)) == ([], [])
    assert missing10.one_projectile(SimpleNamespace(name="Spark", projectiles_added=2.0)) == ([], [])
    assert missing10.one_projectile(None) == ([], [])


def test_a_map_monster_holds_only_the_impales_of_its_own_short_life(monkeypatch):
    from types import SimpleNamespace

    from builder.search import objective, packs, r10_models10

    dps = {"now": objective.MONSTER_LIFE / 3}  # (three seconds a monster)
    build = SimpleNamespace(call=lambda verb, **k: {"CombinedDPS": dps["now"]})
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    assert missing10.impales_on_packs(build, 2.0) is None
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)
    assert missing10.impales_on_packs(build, 2.0) == pytest.approx((2 * 3 - 1) / 2)
    dps["now"] = objective.MONSTER_LIFE * 10  # (dead at the first hit)
    assert missing10.impales_on_packs(build, 2.0) == 0
    line = "5% increased Magnitude of Poison you inflict per Impale on target"
    assert r10_models10.impale_stack_mods([line], 2.0, 0.0)[0][0]["value"] == 100  # (a boss: 20)
    assert r10_models10.impale_stack_mods([line], 2.0, 0.0, 2.5)[0][0]["value"] == 12.5
    assert r10_models10.impale_stack_mods([line], 2.0, 0.0, 0.0)[0] == []


def test_graven_stakes_holds_no_bosses_impales_on_map_packs():
    from builder.search import r10_models10

    boss, _ = r10_models10.graven_stakes_mods([], 0.0, 0.0, 1.0)
    assert boss[0]["value"] == 300  # (20 Impales at 15% each)
    mods, how = r10_models10.graven_stakes_mods([], 0.0, 0.0, 1.0, packs=True)
    assert mods == [] and "map packs" in how
    # Extractions at 40 a second: 20 a hit leave half an Impale, 24 with four extra Projectiles 0.6
    assert r10_models10.graven_stakes_mods([], 0.0, 40.0, 1.0)[0][0]["value"] == pytest.approx(7.5)
    assert r10_models10.graven_stakes_mods([], 0.0, 40.0, 1.0, 4.0)[0][0]["value"] == pytest.approx(9.0)


# --- A67-615: one share for every Slow on the boss ---

VS_SLOWED = "40% increased Duration of Poisons you inflict against Slowed Enemies"


def slow(tag, share=None, value=-10.0, name="ActionSpeed"):
    from builder.search import models

    mods = [models.raw_mod(name, "INC", value, tag=tag, enemy=True)]
    return mods if share is None else [*mods, models.raw_mod("EnemyPoisonDuration", "INC", -40 * (1 - share), tag=tag)]


def left(mods):
    """What stays of the 40%."""
    return 40 + sum(m["value"] for m in mods if m["name"] == "EnemyPoisonDuration")


def test_one_slow_is_as_it_was():
    mods = slow("BitterRune", 0.5)
    assert missing10.one_slow(mods, [VS_SLOWED], {}) == (mods, []) and left(mods) == 20
    assert missing10.one_slow(mods + slow("MoveSlow"), ["+10 to Strength"], {"Chilled": 1.0}) == (mods + slow("MoveSlow"), [])


def test_reprieve_beside_another_slow():
    reprieve = slow("model-missing9-reprieve", 0.1)
    assert left(reprieve + slow("BitterRune", 0.5)) == -16  # (before: taken back twice, below nothing)
    got, note = missing10.one_slow(reprieve + slow("BitterRune", 0.5), [VS_SLOWED], {})
    assert left(got) == pytest.approx(40 * (1 - 0.9 * 0.5)) and "55%" in note[0]["basis"]
    assert sum(m.get("enemy", False) for m in got) == 2  # (the Slows themselves stay)
    for lasting in ((slow("MoveSlow"), {}), ([], {"Temporal Chains": 1.0})):  # (one that stays all fight: the whole line)
        got, _ = missing10.one_slow(reprieve + lasting[0], [VS_SLOWED], lasting[1])
        assert left(got) == 40
    got, _ = missing10.one_slow(reprieve, [VS_SLOWED], {"Chilled": 0.4})
    assert left(got) == pytest.approx(40 * (1 - 0.9 * 0.6))


def test_a_chill_part_of_the_fight_gives_its_share():
    got, note = missing10.one_slow([], [VS_SLOWED], {"Chilled": 0.4})
    assert left(got) == pytest.approx(16) and note[0]["entry"] == missing10.SLOWED_ENTRY


def test_the_hindered_box_holds_the_heralds_share_and_a_beast_its_time_alive():
    got, _ = missing10.one_slow(slow("HeraldHinder", 0.3, name="MovementSpeed"), [VS_SLOWED], {"Hindered": 0.3})
    assert left(got) == pytest.approx(12)
    from builder.search import models

    got, _ = missing10.one_slow(slow(models.BEAST_TAG, None, -15 * 0.5, "MovementSpeed") + slow("BitterRune", 0.5), [VS_SLOWED], {})
    assert left(got) == pytest.approx(40 * 0.75)


def test_the_slows_path_of_building_enters_itself():
    class Build:
        slow_shares, enemy_shares = {"Chilled": 0.4, "Maimed": 0.0}, {"Cursed": 0.8}
        gems = [{"name": "Temporal Chains"}]

        def groups(self):
            return [{"gems": self.gems}]

    build = Build()
    assert missing10.slow_shares(build, []) == {"Chilled": 0.4, "Temporal Chains": 0.8}
    build.gems = [{"name": "Temporal Chains", "enabled": False}]
    assert missing10.slow_shares(build, []) == {"Chilled": 0.4}


@pytest.mark.parametrize("near", [True, False])
def test_slowed_by_your_presence_needs_the_boss_in_it(monkeypatch, near):
    monkeypatch.setattr(conditions, "boss_in_presence", lambda build, texts=None: {"_boss_in_presence": near, "_boss_presence_how": ""})

    class Build:
        def groups(self):
            return []

    assert missing10.slow_shares(Build(), ["Enemies in your Presence are Slowed by 20%"]) == ({"your Presence": 1.0} if near else {})


# --- U164: the damage over time of a Puppet's or a visage's cast ---


def test_how_long_a_copys_debuff_is_on_the_boss():
    assert missing10.copies_up(1, 10, 4) == pytest.approx(0.4) and missing10.copies_up(2, 10, 4) == pytest.approx(0.2)
    assert missing10.copies_up(1, 4, 5) == 1.0  # (each cast before the last runs out)
    assert missing10.copies_up(2, 4, 8) == pytest.approx(0.75)  # (one of the last two casts was it)
    assert missing10.copies_up(0, 4, 8) == missing10.copies_up(2, 4, 0) == 0.0


def copies(names=("Contagion", "Essence Drain"), main="Glacial Cascade", full=False, owner="Idle Hands", radius=0.0, counted=None):
    from types import SimpleNamespace

    from builder.search import models

    types = {"Contagion": ["Spell", "DamageOverTime"], "Essence Drain": ["Spell", "DamageOverTime"], "Flame Wall": ["Spell", "DamageOverTime"],
             "Arc": ["Spell"]}
    rows = {"Contagion": [{"label": "Contagion", "TotalDot": 900.0, "Duration": 5.0}],
            "Essence Drain": [{"label": "Projectile", "AverageDamage": 2e3, "TotalDot": 0.0, "Duration": 4.0},
                              {"label": "Damage over Time", "TotalDot": 4500.0, "Duration": 4.0}],
            "Flame Wall": [{"label": None, "TotalDot": 1000.0, "Duration": 6.0, "AreaOfEffectRadius": radius}], "Arc": [{"label": None}]}
    found = [models.Skill(n, group=i + 2, spell=True, stat_set=rows[n][0]["label"]) for i, n in enumerate(names)]
    groups = [{"index": s.group, "fullDPS": True, "gems": [{"name": s.name, "level": 20}]} for s in found]

    def call(what, **kw):
        if what == "setRates":
            return {"sets": rows[names[kw["index"] - 2]]}
        return {"skills": []} if what == "activeSkills" else dict(BOSS)
    build = SimpleNamespace(call=call, groups=lambda: groups, objective=SimpleNamespace(full=full),
                            ctx=SimpleNamespace(skill_types=lambda n: types.get(n, []), gems={k: {"skillTypes": v} for k, v in types.items()}))
    search = SimpleNamespace(skill_spot=lambda group, name: (group, 1))
    level = {models.ALIGN_INTERVAL_STAT: 14_000.0, models.ALIGN_PER_SPELL_STAT: 20.0}
    return missing10.copies_dots(search, build, models.Skill(main, group=1, attack=True), found, owner, sorted(names), level, 1.0,
                                 counted=counted)


def total(mods):
    return sum(m["value"] for m in mods) / 100


def test_a_puppets_essence_drain_and_contagion_deal_their_damage_over_time():
    mods, (note,) = copies()
    every = 14 / 1.4  # (two Spells, 20% more often each)
    assert total(mods) == pytest.approx(4500 * 4 / every / 2 + 900 * 5 / every / 2, rel=1e-3)
    assert "Essence Drain 227 Decay a second" in note["basis"] and "Not counted" in note["basis"]
    assert total(copies(owner="Align Fate")[0]) == pytest.approx(total(mods)) and "visages" in copies(owner="Align Fate")[1][0]["label"]


def test_no_damage_over_time_is_counted_twice():
    mods, (note,) = copies(full=True)
    assert mods == [] and "already" in note["basis"]  # (Full DPS scored: the group's debuff is in it at all times)
    assert "Essence Drain" not in copies(main="Essence Drain")[1][0]["basis"].split("puts on him")[0]  # (your own casts keep it up)
    assert copies(names=("Arc",)) == ([], [])  # (a Spell with only a hit: idle_hands has it)


def test_puppets_and_visages_together_put_one_debuff_on_him():
    counted, alone = {}, total(copies(names=("Contagion",))[0])
    first, second = copies(names=("Contagion",), counted=counted), copies(names=("Contagion",), counted=counted, owner="Align Fate")
    up = alone / 900
    assert 0 < up < 1 and total(first[0]) == pytest.approx(alone)
    assert total(first[0]) + total(second[0]) == pytest.approx(900 * (1 - (1 - up) ** 2), rel=1e-3)  # (A67-620: not 2 x up)
    assert "your other clones" in second[1][0]["basis"] and "your other clones" not in first[1][0]["basis"]


def test_a_puppets_ground_needs_the_boss_in_it():
    still = 1000 * missing10.copies_up(1, 14 / 1.2, 6.0)
    assert 0 < total(copies(names=("Flame Wall",), radius=5)[0]) < total(copies(names=("Flame Wall",), radius=40)[0]) < still + 1e-6
