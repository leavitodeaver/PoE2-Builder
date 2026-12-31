"""R10 MECHAB1: the second MECH-A worker's 1.0 rows (scratch/manager/r10/queues/MECHA2.tsv), pure tests, 1.0 and 0.5."""
import pytest

from builder.search import conditions, models


def test_cold_exposure_fires_on_the_main_skills_freezes_under_1_0(monkeypatch):
    """1.0.0 line 1208: "Cold Exposure: Now grants Supported Skills inflict Exposure for 8 seconds on inflicting Freeze
    (previously on Critical Hit with Cold Damage)"."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "ColdHitAverage": 100, "FreezeBuildupAvg": 10,
             "_exposure_supports": {"inflict_exposure_for_x_ms_on_cold_crit": 8000}}
    rate = models.buildup_rate(stats, "Freeze")
    assert rate > 0
    (up, how), = conditions._exposure_support_sources(stats)
    assert up == pytest.approx(min(1.0, rate * 8)) and "Freezes of the boss" in how
    # crits with Cold damage but no Freeze buildup: nothing under 1.0
    (up, how), = conditions._exposure_support_sources({**stats, "FreezeBuildupAvg": 0})
    assert up == 0.0 and "builds no Freeze" in how
    # the other groups' buildup on the one bar is theirs: the main skill's share of the fill only
    shared = {**stats, "_buildup_others": {"Freeze": models.hits_per_second(stats) * 0.10}}
    assert conditions.own_freeze_rate(shared)[0] == pytest.approx(models.buildup_rate(shared, "Freeze") / 2)
    # the 1.0 export's stat id (RECHECK3: SupportColdExposurePlayer) reads the same way
    new = {**stats, "_exposure_supports": {"support_apply_exposure_for_X_ms_on_freeze": 8000}}
    assert conditions._exposure_support_sources(new)[0][0] == pytest.approx(min(1.0, rate * 8))
    # on a side skill: 0, labelled
    side = {"_side_rows": [{"index": 3, "name": "Frost Bomb", "hits": 1.0, "crits": 0.5, "types": ["Cold"], "how": "x"}],
            "_exposure_side": [("Frost Bomb", 3, {"inflict_exposure_for_x_ms_on_cold_crit": 8000})]}
    (up, how), = conditions._exposure_support_sources(side)
    assert up == 0.0 and "GAP" in how


def test_cold_exposure_keeps_its_cold_crit_trigger_under_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 5, "ColdHitAverage": 100, "FreezeBuildupAvg": 0,
             "_exposure_supports": {"inflict_exposure_for_x_ms_on_cold_crit": 8000}}
    (up, how), = conditions._exposure_support_sources(stats)
    assert up == pytest.approx(min(1.0, models.crits_per_second(stats) * 8)) and "crits with Cold Damage" in how


def test_brittle_armour_raises_cold_damage_taken_while_fully_broken_under_1_0(monkeypatch):
    """1.0.0 line 1197: "Brittle Armour: Now also has Fully Broken Armour you inflict with Supported Skill also increases
    Cold Damage Taken from Hits"."""
    from builder.search import mecha2

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert mecha2.brittle_main_share({}) == (0.0, "")
    stats = {"_brittle_break": (100, 0.3, "x"), "_break_rate_all": 1000.0, "_break_others": [("Sunder", 250.0, "y")]}
    share, how = mecha2.brittle_main_share(stats)
    assert share == pytest.approx(0.75) and "75%" in how
    mods, notes = mecha2.brittle_cold_mods(share, how)
    assert mods == [models.raw_mod("ColdDamageTaken", "INC", 25 * 0.75, enemy=True, enemy_condition="ArmourFullyBroken",
                                   hit_only=True)]
    assert "1.0.0 line 1197" in notes[0]["confidence"]
    assert mecha2.brittle_main_share({**stats, "_break_others": []})[0] == 1.0
    assert mecha2.brittle_cold_mods(0.0, "") == ([], [])


def test_brittle_armour_adds_no_cold_damage_taken_under_0_5(monkeypatch):
    from builder.search import mecha2

    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mecha2.brittle_cold_mods(1.0, "x") == ([], [])


def test_battershout_adds_its_1_0_flat_physical_part_at_the_warcrys_level(monkeypatch):
    """1.0.0 line 1180: "a flat Physical Damage component that scales with the level of the socketed Skill gem, dealing 215
    to 322 Physical Damage at level 20"."""
    from builder.search import assumptions, mecha2

    monkeypatch.setenv("POE2_RULES", "1.0")
    # (RECHECK3: the 1.0 export's TriggeredBattershoutExplosionPlayer table: level 20 214.9-322.4, 21 247.6-371.4, 10
    # 46.4-69.6; the old 5.5%-a-level reading gave level 10 x2.7 too much)
    assert mecha2.battershout_flat(20)[0] == pytest.approx((214.9 + 322.4) / 2)
    assert mecha2.battershout_flat(21)[0] == pytest.approx((247.6 + 371.4) / 2)
    assert mecha2.battershout_flat(10)[0] == pytest.approx((46.4 + 69.6) / 2)
    asked = {}

    class Build:
        battershout = (0.25, 8000.0, "cycle")

        def groups(self):
            return [{"index": 2, "enabled": True, "gems": [
                {"name": "Infernal Cry", "level": 20, "support": False, "enabled": True},
                {"name": "Battershout", "level": 20, "support": True, "enabled": True}]},
                {"index": 3, "enabled": True, "gems": [{"name": "Fireball", "level": 25, "support": False}]}]

        def call(self, what, **kw):
            asked[what] = kw
            return {"groups": [{"index": 2, "warcry": "Infernal Cry", "AverageDamage": 3000.0}], "found": 1}

    dps, notes = assumptions.battershout(Build())
    assert asked["battershoutHit"]["base"] == pytest.approx(3200.0 + 268.65)  # (Fireball's level 25 not read)
    assert "215-322" in notes[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mecha2.battershout_flat(20) == (0.0, "")
    assumptions.battershout(Build())
    assert asked["battershoutHit"]["base"] == pytest.approx(3200.0)


def test_thunderstep_triggers_thunderous_impact_at_the_builds_own_leaps():
    """1.0.0 line 346: "Skills which Leap into the air Trigger Thunderous Impact when you land ... leaving Shocked Ground"."""
    from builder.search import mecha2

    line = ["Skills which leap into the air Trigger Thunderous Impact when you land"]
    leapers = {"Leap Slam": ({"Attack", "Jumping", "Slam"}, 0.5), "Escape Shot": ({"Attack", "Jumping"}, 0.2),
               "Fireball": ({"Spell"}, 2.0)}
    rate, how = mecha2.thunderous_landings(line, leapers)
    assert rate == pytest.approx(0.5) and "Leap Slam 0.50/s" in how and "Escape Shot leap backwards" in how
    assert mecha2.thunderous_landings([], leapers) == (0.0, "")  # (no Thunderstep: nothing)
    assert mecha2.thunderous_landings(line, {"Fireball": ({"Spell"}, 2.0)})[0] == 0.0  # (no leap: 0, said)
    # one 8 s patch a landing: 0.1 landings/s keep the ground under a still boss 80% of the fight
    stats = {"Speed": 0.0, "HitChance": 100, "_sg_thunderous": (0.1, "Thunderous Impact on landing (Leap Slam 0.10/s)")}
    share, basis = conditions.shocked_ground(stats, [])
    assert 0 < share <= 0.8 + 1e-9 and "Thunderous Impact" in basis and "8 s, 2.2 m" in basis
    assert conditions.shocked_ground({"Speed": 0.0, "HitChance": 100}, [])[0] == 0.0


def test_birth_of_furys_flamewalker_skill_lays_its_trail_as_the_old_line_did():
    """1.0.0 line 213: "Now grants the Flamewalker Skill. while active ... leaving a trail of Ignited Ground with every
    step"; the passive notable Flamewalker isn't read as it."""
    from builder.search import mecha2

    # (RECHECK3B: the 1.0 export's flamewalker.csd "lasts 6 seconds", as though dealing 1011-1516 at level 19)
    assert mecha2.flamewalker_trail("Grants Skill: Level 19 Flamewalker") == 6.0
    assert mecha2.flamewalker_trail("Gain 15% of Damage as Extra Fire Damage while on Ignited Ground") == 0.0
    assert mecha2.flamewalker_trail("Flamewalker") == 0.0
    stats = {"_distance_choice": (1.0, "x")}
    pieces: list = []
    share, how = conditions.ignited_ground({}, ["Grants Skill: Level 19 Flamewalker"], stats, None, pieces)
    assert share == 1.0 and "Flamewalker's trail" in how and pieces[0][2] == 6.0
    assert pieces[0][3] == pytest.approx((1011 + 1516) / 2, abs=1.0)
    still = conditions.ignited_ground({}, ["Grants Skill: Level 19 Flamewalker"], {**stats, "_stationary": True})
    assert still[0] == 0.0 and "stands still" in still[1]


def test_radiant_griefs_light_radius_raises_ignite_magnitude():
    """1.0.0 line 315: "Increases and Reductions to Light Radius also apply to Ignite Magnitude"."""
    from builder.search import mecha2

    line = ["Increases and Reductions to Light Radius also apply to Ignite Magnitude"]
    mods, notes = mecha2.light_radius_ignite_mods(line, 1.3)
    assert mods == [models.raw_mod("AilmentMagnitude", "INC", 30.0, keywords=["Ignite"])] and "line 315" in notes[0]["confidence"]
    assert mecha2.light_radius_ignite_mods(line, 0.8)[0][0]["value"] == pytest.approx(-20.0)
    assert mecha2.light_radius_ignite_mods([], 1.3) == ([], [])
    assert mecha2.light_radius_ignite_mods(line, 1.0) == ([], [])


def test_radiance_ignites_the_boss_in_reach_of_its_light_scaled_area():
    """1.0.0 line 317: the Radiance skill ignites enemies in an area, Light Radius applying to its area. (FIX1, U315) 2.4 m in the
    game's data (RadiancePlayer), not your Presence's radius."""
    from builder.search import mecha2

    line = ["Grants Skill: Level 19 Radiance"]
    share, how, fire = mecha2.radiance_ignite(line, 2.8, 1.44)  # (2.4 m x 1.2 = 2.88 m reaches 2.8 m)
    # (RECHECK3B: the 1.0 export's RadiancePlayer, 972-1458 at level 19, not the old aura's 200)
    assert share == 1.0 and fire == pytest.approx((972 + 1458) / 2, abs=1.0) and "2.9 m around you" in how
    assert mecha2.radiance_ignite(line, 2.8, 1.0)[0] == 0.0
    assert mecha2.radiance_ignite(line, 2.8, 1.0, reach_m=3.0)[0] == 1.0  # (PoB's own radius, your Area in it)
    assert mecha2.radiance_ignite(["Grants Skill: Level 19 Radiant Strike"], 1.0, 1.0) == (0.0, "", 0.0)


def test_empires_grasp_sunders_the_fully_broken_boss_on_each_knockback():
    """1.0.0 line 411: "Now grants Sundered Armour on Knocking back enemies with Fully Broken Armour"."""
    from builder.search import mecha2

    line = ["Inflict Sundered Armour when you Knock Back an Enemy with Fully Broken Armour"]
    rate, how = mecha2.knockback_sunders(line, 2.0, 25.0)
    assert rate == pytest.approx(0.5) and "Empire's Grasp" in how
    assert mecha2.knockback_sunders(line, 2.0, 0.0)[0] == 0.0
    assert mecha2.knockback_sunders(["Now grants Sundered Armour on Knocking back enemies with Fully Broken Armour"],
                                    1.0, 100.0)[0] == pytest.approx(1.0)  # (the note's own wording)
    assert mecha2.knockback_sunders(["Knockback direction is reversed"], 2.0, 100.0) == (0.0, "")


def test_myris_uxors_executioner_raises_the_cull_threshold_and_low_life_damage():
    """1.0.0 line 462: "the Executioner Buff, which grants 100% increased Culling Strike Threshold as well as damage
    against enemies on low life"."""
    from builder.search import mecha2

    mods, notes = mecha2.executioner_mods(["Grants the Executioner Buff, which grants 100% increased Culling Strike "
                                           "Threshold and 100% increased Damage against Enemies on Low Life"])
    assert mods == [models.raw_mod("CullPercent", "INC", 100.0),
                    models.raw_mod("Damage", "INC", 100.0, enemy_condition="LowLife", mod_flags=["Hit"])]
    assert "KeywordPopups" in notes[0]["confidence"]  # (RECHECK3D: the 1.0 keyword settles both 100s, Hits only)
    assert mecha2.executioner_mods(["40% increased Damage with Hits against Enemies that are on Low Life"]) == ([], [])
    assert mecha2.executioner_mods(["Executioner's Guillotine"]) == ([], [])


def test_the_sentrys_ignites_burn_faster_per_ignite_inflicted_recently():
    """1.0.0 line 517: "your ignites deal Damage 10% faster per Ignite you have inflicted recently, up to a maximum of
    200%"."""
    from builder.search import mecha2

    line = ["Your Ignites deal Damage 10% faster per Ignite you have inflicted Recently, up to a maximum of 200%"]
    mods, notes = mecha2.sentry_mods(line, 1.5, "x")  # (1.5/s x 4 s = 6 Ignites: 60%)
    assert mods == [models.raw_mod("IgniteFaster", "INC", 60.0)] and "6.00 Ignites" in notes[0]["basis"]
    assert mecha2.sentry_mods(line, 10.0, "x")[0][0]["value"] == pytest.approx(200.0)  # (capped)
    assert mecha2.sentry_mods(line, 0.0, "x")[0] == []
    assert mecha2.sentry_mods(["Ignites you inflict deal Damage 30% faster"], 5.0, "x") == ([], [])
    rate, how = mecha2.ignites_a_second({"Speed": 2.0, "HitChance": 100, "IgniteChancePerHit": 10,
                                         "_ailment_others": {"Ignite": [("Fireball", 1.0, 0.5, 4.0)]}})
    assert rate > 0.5 + 2.0 * 0.1 and "other groups' 0.50/s" in how  # (Flammability stacking raises the main's chance)
    assert mecha2.ignites_a_second({"Speed": 2.0, "HitChance": 100})[0] == 0.0


def test_thunderous_impact_dps_is_landings_times_pobs_hit_and_nothing_without_landings():
    """1.0.0 line 346 (mecha2.thunderous_impact_dps): landings a second x bridge.grantedAttackHit's AverageDamage."""
    from builder.search import mecha2

    assert mecha2.thunderous_impact_dps(0.0, {"AverageDamage": 1000}, "x") == (0.0, [])
    dps, notes = mecha2.thunderous_impact_dps(0.8, {"AverageDamage": 2500}, "Leap Slam 0.80/s")
    assert dps == 2000 and "Leap Slam" in notes[0]["basis"] and "1.0 export" in notes[0]["basis"]
    dps, notes = mecha2.thunderous_impact_dps(0.8, {"reason": "PoB calculated no Thunderous Impact"}, "x")
    assert dps == 0 and "calculated no" in notes[0]["basis"]


def test_thunderous_impact_hit_hands_the_bridge_the_level_20_roll():
    from builder.search import mecha2

    class Fake:
        def call(self, method, **args):
            self.seen = (method, args)
            return {"AverageDamage": 1}

    fake = Fake()
    assert mecha2.thunderous_impact_hit(fake) == {"AverageDamage": 1}
    assert fake.seen[0] == "grantedAttackHit"
    # (RECHECK3: the 1.0 export's level-20 row of TriggeredThunderousImpactPlayer: 487%, 149-224 / 37-709, 9%)
    assert fake.seen[1]["mult"] == pytest.approx(4.87) and fake.seen[1]["crit"] == 9  # (the level-20 roll)
    assert fake.seen[1]["damage"] == {"Physical": [149, 224], "Lightning": [37, 709]}


def test_gas_arrow_10_multipliers_meet_the_patch_ends_and_lift_only_from_pobs_own(monkeypatch):
    """1.0.0 line 890 (mecha2.gas_arrow_10_sets): 273-779% / 307-876% at levels 7-20; x1 where PoB already has them."""
    from builder.search import mecha2

    assert mecha2.gas_arrow_10_multiplier("Poison Cloud", 7) == pytest.approx(2.73)
    assert mecha2.gas_arrow_10_multiplier("Explosion", 20) == pytest.approx(8.76)
    assert mecha2.gas_arrow_10_multiplier("Explosion", 13) == pytest.approx(4.74)  # (RECHECK3B: the export, not a curve)
    assert mecha2.gas_arrow_10_multiplier("Poison Cloud", 13) == pytest.approx(4.22)  # (the geometric curve read 4.43)
    assert mecha2.gas_arrow_10_multiplier("Poison Cloud", 1) == pytest.approx(1.60)
    assert mecha2.gas_arrow_10_multiplier("Poison Cloud", 45) == pytest.approx(52.41)
    assert mecha2.gas_arrow_10_multiplier("Arrow", 20) == 0.0
    sets = [{"label": "Arrow", "TotalDPS": 100.0, "BaseMultiplier": 0.94, "GemLevel": 20},
            {"label": "Poison Cloud", "TotalDPS": 218.0, "PoisonDPS": 50.0, "BaseMultiplier": 2.18, "GemLevel": 20},
            {"label": "Explosion", "TotalDPS": 281.0, "IgniteDPS": 10.0, "BaseMultiplier": 2.81, "GemLevel": 20}]
    out, ratio, notes = mecha2.gas_arrow_10_sets(sets, "Explosion")
    assert out[0] == sets[0]
    assert out[1]["TotalDPS"] == pytest.approx(779.0) and out[1]["PoisonDPS"] == pytest.approx(50 * 7.79 / 2.18)
    assert out[2]["TotalDPS"] == pytest.approx(876.0) and ratio == pytest.approx(8.76 / 2.81) and notes
    updated = [{**s, "BaseMultiplier": mecha2.gas_arrow_10_multiplier(s["label"], 20) or 0.94} for s in sets]
    assert mecha2.gas_arrow_10_sets(updated, "Explosion") == (updated, 1.0, [])  # (PoB already 1.0: no double count)
    assert mecha2.gas_arrow_10_sets([{"label": "Explosion", "TotalDPS": 1.0}], "Explosion")[1] == 1.0  # (no level)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mecha2.gas_arrow_10_sets(sets, "Explosion") == (sets, 1.0, [])


def test_gas_arrows_cloud_poison_is_necrotic_under_10_only(monkeypatch):
    """1.0.0 line 890's Necrotic part is MECH147's: the cloud pool sits outside the Poison limit under 1.0."""
    from builder.search import models

    assert "AddedGasArrowCloud" in models.NECROTIC_POOLS


def test_molten_blasts_ignite_breaks_half_its_ignite_damage_in_armour_under_10_only(monkeypatch):
    """1.0.0 line 960 (mecha2.molten_blast_break_lines / ignite_break, conditions._armour_break_source)."""
    from builder.search import conditions, mecha2

    lines = mecha2.molten_blast_break_lines("Molten Blast")
    assert lines and mecha2.molten_blast_break_lines("Fireball") == []
    stats = {"IgniteDPS": 1000.0, "Speed": 1.0, "HitChance": 100.0}
    got = conditions._armour_break_source(lines[0], stats)
    assert got is not None and got[0] == pytest.approx(500.0) and "Ignite" in got[3]
    assert mecha2.ignite_break("Hits Break 50 Armour", stats) is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mecha2.molten_blast_break_lines("Molten Blast") == []


def test_parried_seconds_take_the_skills_more_duration_under_10_only(monkeypatch):
    """1.0.0 line 1713 (mecha2.parried_seconds; models.parry_plan reads stats["_parried_seconds"])."""
    from builder.search import mecha2, models

    class Fake:
        def __init__(self, rows):
            self.rows = rows

        def call(self, method, **args):
            assert method == "parriedDuration"
            return {"skills": self.rows}

    fake = Fake({"Parry": {"ParryDebuffDuration": 2.4, "DurationMore": 1.5}})
    got, how = mecha2.parried_seconds(fake)
    assert got == {"Parry": pytest.approx(3.6)} and "1713" in how
    assert mecha2.parried_seconds(Fake([])) == ({}, "")
    assert mecha2.parried_seconds(Fake({"Parry": {"DurationMore": 1.0}}))[0] == {"Parry": models.PARRIED_SECONDS}
    parry = models.Skill.of({"name": "Parry", "skillTypes": []})
    stats = {"Speed": 2.0, "HitChance": 100.0}
    short = models.parry_plan([parry], dict(stats), True)
    long = models.parry_plan([parry], {**stats, "_parried_seconds": got}, True)
    assert long.box > short.box and "3.6 s" in long.how
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mecha2.parried_seconds(fake)[0] == {"Parry": pytest.approx(2.4)}


def test_ice_armour_frozen_minions_on_the_commands_10_cooldown_and_none_under_05(monkeypatch):
    """1.0.0 line 1715 (mecha2.ice_armour_frozen): a press per 6 s over the Cooldown Recovery, 4 s armour each."""
    from builder.search import mecha2, models

    mages = models.Skill("Skeletal Frost Mage Minion", group=3, cooldown_recovery=1.0,
                         summon={"limit": 2, "persistent": True, "undead": True, "skeleton": True, "reviveBase": 12})
    spark = models.Skill("Spark", group=1, spell=True)
    casts, up, how = mecha2.ice_armour_frozen([mages, spark], spark, {"Speed": 1.0})
    assert casts == pytest.approx(1 / 6) and up == pytest.approx(4 / 6) and "1715" in how
    fast = models.Skill("Skeletal Frost Mage Minion", group=3, cooldown_recovery=2.0, summon=mages.summon)
    assert mecha2.ice_armour_frozen([fast, spark], spark, {"Speed": 1.0})[1] == pytest.approx(1.0)
    assert mecha2.ice_armour_frozen([spark], spark, {"Speed": 1.0})[:2] == (0.0, 0.0)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mecha2.ice_armour_frozen([mages, spark], spark, {"Speed": 1.0})[:2] == (0.0, 0.0)


def test_granted_skill_lines_read_cov75s_ssf_range_text_at_the_level_20_roll():
    """AUDIT67 A67-37: COV75's 279f67b70 keeps "Grants Skill: Level (1-20) ..." in SSF; the readers must still match."""
    from builder.search import mecha2

    radiance = "Grants Skill: Level (1-20) Radiance"
    flamewalker = "Grants Skill: Level (1-20) Flamewalker"
    impact = ["Grants Skill: Level (1-20) Thunderous Impact",
              "Skills which leap into the air Trigger Thunderous Impact when you land"]
    assert mecha2.RADIANCE_LINE.search(radiance) and mecha2.FLAMEWALKER_SKILL_LINE.search(flamewalker)
    assert mecha2.THUNDEROUS_IMPACT_GRANT.search(impact[0])
    assert mecha2.granted_level(radiance) == 20 and mecha2.granted_level("Grants Skill: Level 19 Radiance") == 19
    assert mecha2.granted_level("no grant") == 0
    assert mecha2.flamewalker_trail(flamewalker) == mecha2.FLAMEWALKER_GROUND_SECONDS
    assert mecha2.radiance_ignite([radiance], 2.0, 1.0)[0] == 1.0
    # (RECHECK3B) the level-20 roll's damage: 1127-1690 / 1172-1758 (the 1.0 export)
    assert mecha2.radiance_ignite([radiance], 2.0, 1.0)[2] == pytest.approx((1127 + 1690) / 2, abs=1.0)
    assert mecha2.flamewalker_fire(flamewalker) == pytest.approx((1172 + 1758) / 2, abs=1.0)
    assert mecha2.flamewalker_fire("Grants Skill: Level 1 Flamewalker") == pytest.approx(30.3)
    assert mecha2.flamewalker_fire("no grant") is None
    assert mecha2.thunderous_landings(impact, {"Leap Slam": ({"Jumping"}, 0.5)})[0] == 0.5
    assert not mecha2.RADIANCE_LINE.search("Grants Skill: Level (1-20) Radiance Of Something".replace("Radiance ", "Radiancer "))
