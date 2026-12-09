"""R10 MECH149 (MECH-A), engine-free: AUDIT65 A65-187, Flammability's stacking raise read in one convention.

The probe POE2T14201 (real PoB, Rolling Slam + 20-30 added Fire; the same with crit; Shockwave Totem): the bridge's
IgniteChancePerHit equals PoB's crit-weighted globalOutput.IgniteChancePerHit (0.0197983 at 3.8% crit, 0.0219727 at
7.6%); IgniteStackPotential's extra factor is PoB's DpsMultiplier (3.3147 / 3.3606 / 0.2468 x 2 totems)."""
import pytest

from builder.search import conditions

# (POE2T14201's real numbers)
SLAM = {"Speed": 0.39455851217391, "HitChance": 76, "IgniteDuration": 5, "IgniteChancePerHit": 0.019798325456152,
        "IgniteStackPotential": 0.0009839379271244}
SLAM_CRIT = {**SLAM, "IgniteChancePerHit": 0.0219727080207, "IgniteStackPotential": 0.0011071218490478}
SHOCKWAVE = {"Speed": 1.29, "HitChance": 76, "IgniteDuration": 5, "IgniteChancePerHit": 0.017335175238069,
             "IgniteStackPotential": 0.00041936842140532}


def scale(stats):
    return conditions.flammability_ignite_scale(stats)[0]


def test_the_raise_is_the_stacked_flammabilitys_alone_at_a_low_chance():
    # below the cap the raise is (c + 8 s x hits x c) / c = 1 + 8 x hits a second, whatever the chance or crit
    hits = SLAM["Speed"] * 0.76
    assert scale(SLAM) == pytest.approx(1 + 8 * hits, rel=2e-3)
    assert scale(SLAM_CRIT) == pytest.approx(1 + 8 * hits, rel=2e-3)
    assert scale(SHOCKWAVE) == pytest.approx(1 + 8 * 1.29 * 0.76, rel=5e-3)


def test_pobs_own_count_of_applications_is_not_read_as_a_hits_chance():
    # (A65-187 a / b / c) DpsMultiplier, the totem count, 1 / maxStacks or a cooldown in PoB's potential: the raise is
    # the same (it was x the factor with the back-solve); PoB's own uptime keeps PoB's count
    base = scale(SLAM)
    for factor in (3.0, 0.5, 1 / 3):
        assert scale({**SLAM, "IgniteStackPotential": SLAM["IgniteStackPotential"] * factor}) == pytest.approx(base,
                                                                                                             rel=1e-9)


def test_the_same_count_gives_the_models_own_stacked_uptime_and_the_cap_holds():
    # 8% a hit, 0.8 hits/s, 4 s Ignites: PoB's linear 25.6%; the hit's own chance with 51.2% live Flammability on top
    # Ignites the boss 94.0% of the time, which is the answer where PoB counts the same applications
    one = {"Speed": 0.8, "HitChance": 100, "IgniteDuration": 4, "IgniteChancePerHit": 8.0, "IgniteStackPotential": 0.256}
    k = scale(one)
    assert 0.256 * k == pytest.approx(0.940, abs=2e-3)
    # (A65-187 b) PoB's Ignite stacks 2 (potential / 2): the same raise (the back-solve read half the chance: x5.25)
    assert scale({**one, "IgniteStackPotential": 0.128}) == pytest.approx(k, rel=1e-9)
    # PoB counting 3x the applications (DpsMultiplier, totems the model doesn't count): only up to 100%
    s3, how = conditions.flammability_ignite_scale({**one, "IgniteStackPotential": 0.768})
    assert s3 == pytest.approx(1 / 0.768) and "100.0%" in how
    assert scale({**one, "IgniteStackPotential": 1.5}) == 1.0


def test_totems_counted_by_the_model_and_by_pob_are_counted_once():
    # (A65-187 a) Limit 3: the totems in the model's hits (_uses_raise) and in PoB's potential (x active totems): 47.3%
    # Ignited, the model's own stacked uptime for 0.9 hits/s at 2% (the back-solve: 90.8%, the totems twice)
    s = {"Speed": 0.3, "HitChance": 100, "IgniteDuration": 4, "IgniteChancePerHit": 2.0, "_uses_raise": 3,
         "IgniteStackPotential": 3 * 0.3 * 0.02 * 4}
    assert s["IgniteStackPotential"] * scale(s) == pytest.approx(0.473, abs=2e-3)


def test_no_chance_no_raise():
    assert scale({**SLAM, "IgniteChancePerHit": 0}) == 1.0
    assert scale({**SLAM, "Speed": 0}) == 1.0


# ---- COV80 bt2 (1.0): Voltaic Fulmination's Bleed + Ignite counted at 0 uses (a 5,533 DPS OVERCOUNT, the headline) ----
def test_a_models_own_zero_uses_takes_the_triggered_skills_ailments_out():
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    rows = [{"name": "Best Bleed DPS", "dps": 4162.59, "source": "Voltaic Fulmination"},
            {"name": "Best Ignite DPS", "dps": 1370.40, "source": "Voltaic Fulmination"}]

    class Build:
        objective = SimpleNamespace(full=True, entry_scales={}, press_scales={})

        def call(self, what, **_):
            return {"SkillDPS": rows} if what == "stats" else {"rates": [{"name": "Detonate Dead", "BleedDPS": 0.0}]}

        def groups(self):
            return [{"index": 1, "fullDPS": True, "enabled": True}]

    guard = Assumptions.__new__(Assumptions)
    guard.build = Build()
    guard.mech149_model_zero = set()
    assert guard.zero_use_ailments([]) == []  # (no 0-use source named: PoB's rows stand)
    guard.mech149_model_zero = {"Voltaic Fulmination"}  # (its model: no Electrocuted add kills, 0 DPS)
    notes = guard.zero_use_ailments([])
    assert guard.build.objective.press_scales == {"Best Bleed DPS from Voltaic Fulmination": 0.0,
                                                  "Best Ignite DPS from Voltaic Fulmination": 0.0}
    assert len(notes) == 2 and "0 times a second" in notes[0]["basis"]


# ---- one_rule.md OPEN 3: the 0.4 s corpse-explosion delay (Fiery Reclamation, Voltaic Fulmination; an OVERCOUNT) ----
def test_fiery_reclamation_joins_the_delayed_landings():
    from builder.search import models
    assert models.DELAYED_LANDING["Fiery Reclamation"] == 0.4 == models.VOLTAIC_FULMINATION_DELAY
    assert "Decompose" not in models.DELAYED_LANDING  # (its delay's start UNVERIFIED: left as it was)


def test_voltaic_fulmination_cut_by_the_boss_still_inside():
    from builder.search import models
    base, _ = models.voltaic_fulmination_model(1000.0, 10.0, 1.0, 0.5)
    cut, notes = models.voltaic_fulmination_model(1000.0, 10.0, 1.0, 0.5, stay=(0.98, "test"))
    assert cut == pytest.approx(base * 0.98)
    assert "x0.980 the boss still inside" in notes[0]["basis"]
    assert models.voltaic_fulmination_model(1000.0, 10.0, 1.0, 0.5, stay=(1.0, "still"))[0] == pytest.approx(base)


# ---- COVU8 / one-rule: Kelari's Deception's clone explodes where it was left, at the next use (an OVERCOUNT) ----
def test_deception_clone_blast_needs_the_boss_still_there():
    from builder.search import bosses, models
    command = next(c for c in models.DJINN_COMMANDS if c.name == "Kelari's Deception")
    hits = {1: {"AverageDamage": 100.0, "Cooldown": 1.0}, 2: {"AverageDamage": 1000.0, "Cooldown": 1.0}}
    boss = {"_boss": bosses.DEFAULT}
    still_dps, _, still_notes, _ = models.djinn_commands_model([(command, hits)], 0.0)
    dps, _, notes, _ = models.djinn_commands_model([(command, hits)], 0.0, boss=boss)
    stay = bosses.still_there(boss, models.DECEPTION_CLONE_RADIUS, 1.0)[0]
    assert models.DECEPTION_CLONE_RADIUS == 2.5
    if stay < 1:
        assert dps < still_dps and "still within the clone's 2.5 m" in notes[0]["basis"]
        # (only the clone's part is cut: the blast keeps its own)
        assert dps / still_dps == pytest.approx((100.0 + 1000.0 * stay) / 1100.0, rel=1e-6)
    else:
        assert dps == pytest.approx(still_dps)


# ---- R99-4 (MECH143 OPEN 1): side Storm Lance / Spear of Solaris stay by each part's own radius and time ----
def test_side_parts_stay_takes_each_parts_radius_and_the_larger_stay():
    from builder.search import bosses, models
    boss = {"_boss": bosses.DEFAULT}
    lance = [{"label": "Projectile", "AreaOfEffectRadius": 20, "Duration": 6.0},
             {"label": "Frenzy-Charged", "AreaOfEffectRadius": 20, "AreaOfEffectRadiusSecondary": 30, "Duration": 1.5},
             {"label": "Lodged Spear", "AreaOfEffectRadius": 20, "Duration": 6.0}]
    stay, fixed, how, radius, part = models.linger_parts_stay(boss, lance, models.LINGER_STAY_PARTS["Storm Lance"], 0.2)
    lodged = models.linger_stay(boss, 2.0, 6.0, 0.2, 3)[0]
    charged = models.linger_stay(boss, 3.0, 1.5, 0.2, 0)[0]
    assert stay == pytest.approx(max(lodged, charged)) and part == "Frenzy-Charged" and radius == 3.0
    assert charged > lodged  # (the short charged life keeps more: the higher reading taken)
    solaris = [{"label": "Impact", "AreaOfEffectRadius": 20}, {"label": "Pulse", "AreaOfEffectRadius": 20}]
    s_stay = models.linger_parts_stay(boss, solaris, models.LINGER_STAY_PARTS["Spear of Solaris"], 0.1)
    assert s_stay[0] == pytest.approx(models.bosses.stay_share(boss, 2.0, 4.0)[0]) and s_stay[4] == "Pulse"
    assert models.linger_parts_stay(boss, [], models.LINGER_STAY_PARTS["Storm Lance"], 0.2)[0] == 1.0
    assert "Volcano" not in models.LINGER_STAY  # (its side reach UNVERIFIED: left as it was)


def test_falling_blade_lands_its_fall_later():
    from builder.search import bosses, models
    assert models.FALLING_BLADE == "Falling Blade" and models.DELAYED_LANDING[models.FALLING_BLADE] == 0.3
    stats = {"_boss": bosses.DEFAULT}
    mods, notes = models.delayed_landing_model(models.Skill("Falling Blade", 1, spell=False), stats, 1.2)
    still = bosses.still_there(stats, 1.2, 0.3)[0]
    assert still < 1 and notes and notes[0]["value"] == f"x{still:.3f}"


# ---- R102-32: Tornado Shot's copies against a boss walking off the Tornado (an OVERCOUNT: one copy wherever it stood) ----
def test_tornado_ring_share_matches_r102_table():
    from builder.search import models
    assert models.tornado_ring_share(1.5, 1.5) == 1.0
    assert models.tornado_ring_share(1.5, 2.0) == pytest.approx(0.81, abs=0.01)
    assert models.tornado_ring_share(1.5, 5.0) == pytest.approx(0.29, abs=0.01)
    assert models.tornado_ring_share(0.3, 2.0) == pytest.approx(0.14, abs=0.01)
    assert models.tornado_ring_share(0.3, 5.0) == pytest.approx(0.057, abs=0.002)
    assert models.tornado_ring_share(0.3, 10.0) == 0.0


def test_tornado_copies_cut_by_the_boss_walking_off():
    from builder.search import bosses, models
    main = models.Skill("Lightning Arrow", 1, attack=True)
    tornado = models.Skill(models.TORNADO_SHOT, 2, attack=True)
    stats = {"Speed": 2.0, "ProjectileCount": 5}
    level = {models.TORNADO_HITS_STAT: 8, models.TORNADO_DAMAGE_STAT: -40, models.TORNADO_DURATION_STAT: 4000}
    still, still_notes = models.tornado_copy_model(main, {"Projectile"}, stats, tornado, level, 1.0)
    moved, notes = models.tornado_copy_model(main, {"Projectile"}, stats, tornado, level, 1.0,
                                             boss={"_boss": bosses.DEFAULT})
    assert still and still_notes[0]["value"] == "x1.300"  # (5 x 0.6 x 1.6 uses + 0.4) / (2 volleys + 2 s): standing still
    assert "the copies on the boss" in notes[0]["basis"]
    factor = float(notes[0]["value"][1:].split(" ")[0]) if notes[0]["value"].startswith("x") else 0.0
    assert factor < 1.3


# ---- R102-33: Flame Wall's ~1 m strip against a moving boss (an OVERCOUNT: PoB burns the boss in it all its life) ----
def test_flame_wall_is_a_placed_strip_and_fortress_a_circle():
    from builder.search import bosses, models
    assert models.PLACED_SKILLS["Flame Wall"][0] == 0.5 == models.PLACED_FIXED_RADIUS["Flame Wall"]
    assert models.FLAME_WALL_FORTRESS_RADIUS == pytest.approx(1.59, abs=0.01)
    boss = {"_boss": bosses.DEFAULT}
    strip, notes = models.placed_skill_model("Flame Wall", 0.25, 4.5, 0.5, boss, "test", main=True)
    circle, _ = models.placed_skill_model("Flame Wall", 0.25, 4.5, models.FLAME_WALL_FORTRESS_RADIUS, boss, "test",
                                          main=True)
    assert strip == pytest.approx(bosses.stay_share(boss, 0.5, 4.0)[0]) and strip < circle <= 1.0
    assert "~1 m strip" in notes[0]["basis"]


# ---- COV80 bt3 (1.0): Minion Pact II counted x1.35 with no minion (an OVERCOUNT) ----
def test_minion_pact_with_no_minion_to_drain_takes_its_more_out():
    from builder.search import models
    main = models.Skill("Frost Darts", 1, support_stats={models.MINION_PACT_STAT: 150,
                                                         "support_minion_pact_damage_+%_final": 35})
    stats = {"Speed": 2.0}
    mods, notes = models.minion_pact_model([main], main, stats, temporary=0.0)
    assert mods[0]["name"] == "Damage" and mods[0]["value"] == pytest.approx(100 * (1 / 1.35 - 1), abs=1e-3)
    assert "no minion to drain" in notes[0]["label"]
    assert models.minion_pact_model([main], main, stats, temporary=0.5) == ([], [])  # (a supply: PoB's, no guess)
    assert models.minion_pact_model([main], main, stats) == ([], [])  # (supply not modelled: as before)
