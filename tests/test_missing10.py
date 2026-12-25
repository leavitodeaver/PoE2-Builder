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
    assert missing10.killer_of(STRIKE.format("Frenzy")) == "Cull the Weak"
    assert missing10.killer_of("If this Attack kills at least one enemy, it grants you a Frenzy Charge") == "Cull the Weak"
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
    assert got == {"Rending Dash": None, "Killing Palm": 0.3, "Cull the Weak": 0.1}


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
