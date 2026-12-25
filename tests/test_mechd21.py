"""MECHD21 (pure): AUDIT63 A63-18, Parry's always-Light-Stun sweep counts only when parry_plan parries."""
import pytest

from builder.search import models


def test_parry_sweep_needs_the_plan_to_parry():
    # the plan doesn't parry: 0 (the lower reading), said
    rate, how = models.bash_light_stuns({"Parry"}, [], True, 15.0, parried=(0.0, "not parrying pays less"))
    assert rate == 0.0 and "A63-18" in how and "not parrying pays less" in how
    # the plan parries at its own rate (a stunned parry lost): that rate, capped at the user's cadence
    rate, how = models.bash_light_stuns({"Parry"}, [], True, 15.0, parried=(0.15, "Parry the boss's hits"))
    assert rate == pytest.approx(0.15) and "parry_plan" in how
    rate, _ = models.bash_light_stuns({"Parry"}, [], True, 15.0, parried=(0.5, "x"))
    assert rate == pytest.approx(1 / models.PARRY_EVERY)
    # no plan given (a caller without one): the Attack-main gate alone, as before
    assert models.bash_light_stuns({"Parry"}, [], True, 15.0)[0] == pytest.approx(1 / models.PARRY_EVERY)


def test_raise_shield_in_reach_still_bashes_when_the_plan_doesnt_parry():
    rate, how = models.bash_light_stuns({"Parry", "Raise Shield"}, [], True, 15.0, parried=(0.0, "no"))
    assert rate == pytest.approx(1 / models.PARRY_EVERY) and "Raise Shield" in how and "A63-18" in how


def test_conditions_passes_the_rounds_plan():
    import inspect
    from builder.search import conditions
    src = inspect.getsource(conditions)
    at = src.index("stats[missing10.BASH_KEY] = models.bash_light_stuns(")  # (MISSING10 U74: before the boxes)
    assert "self.parry_plan.parries" in src[at:at + 700]


def test_persistent_ground_slow_takes_the_bosss_stay():
    # (the one rule, A60-100 / A61-6) the boss walks out of the ground: the share x its stay
    plain, _ = models.ground_cooldown_slow(-30.0, 0.5, 4.0, "Firestorm")
    stayed, notes = models.ground_cooldown_slow(-30.0, 0.5, 4.0, "Firestorm", stay=(0.6, 0.5, "test stay"))
    assert plain[0] == pytest.approx(0.30) and stayed[0] == pytest.approx(0.30 * 0.6)
    assert "test stay" in stayed[1] and "row the boss still: 30%" in stayed[1]
    assert models.ground_cooldown_slow(-30.0, 0.5, 4.0, "Firestorm", stay=(1.0, 1.0, ""))[0][0] == pytest.approx(0.30)


def test_persistent_ground_stay_from_the_worst_case_boss():
    from builder.search import bosses, conditions
    share, row, how = conditions.ground_stay({"_boss": bosses.WORST}, 2.0, 6.0, 0.25)
    assert 0.0 < share < 1.0 and "inside" in how


def test_the_assumptions_hook_passes_the_stay():
    import inspect
    from builder.search import assumptions
    src = inspect.getsource(assumptions)
    at = src.index("build.boss_cooldown_slow, pg_notes = models.ground_cooldown_slow(")
    assert "pg_stay)" in src[at:at + 300] and "conditions_mod.ground_stay(" in src[at - 700:at]


def test_bitter_dead_rune_slow_takes_the_bosss_stay():
    from builder.search import bosses
    plain = models.bitter_rune_slow_mods(-20, 3, 0.05, "x", 0.04, 2)
    moved = models.bitter_rune_slow_mods(-20, 3, 0.05, "x", 0.04, 2, boss_stats={"_boss": bosses.WORST})
    up_plain, up_moved = plain[0][0]["value"] / -20, moved[0][0]["value"] / -20
    assert 0 < up_moved < up_plain and "row the boss still" in moved[1][0]["basis"]
    assert models.BITTER_RUNE_RADIUS == 1.5


def test_bitter_dead_hook_passes_the_boss():
    import inspect
    from builder.search import assumptions
    src = inspect.getsource(assumptions.Assumptions.bitter_rune_slow)
    assert "bosses_mod.held_boss(build)" in src


def test_kulemaks_dominion_spikes_take_the_bosss_stay():
    from builder.search import bosses
    offering = models.Skill("Pain Offering", 3)
    skel = models.Skill("Skeletal Warrior", 4, summon={"persistent": True, "duration": 0, "limit": 4})
    main = models.Skill("Fireball", 1, spell=True)
    args = (main, {"Cascadable", "Spell"}, [offering, skel], {3: [models.KULEMAK]})
    plain = models.kulemak_dominion_model(*args)[0][0]["value"]
    moved, notes = models.kulemak_dominion_model(*args, {"_boss": bosses.WORST}, 2.0)
    wider = models.kulemak_dominion_model(*args, {"_boss": bosses.WORST}, 4.0)[0][0]["value"]
    assert 0 < moved[0]["value"] < wider < plain and "row the boss still" in notes[0]["basis"]


def test_kulemak_hook_passes_the_boss_and_radius():
    import inspect
    from builder.search import assumptions
    src = inspect.getsource(assumptions)
    at = src.index("kd_mods, kd_notes = models.kulemak_dominion_model(")
    assert 'stats.get("AreaOfEffectRadius")' in src[at:at + 300]


POISON40 = "40% increased Duration of Poisons you inflict against Slowed Enemies"


def test_main_area_stay_reads_the_gap_between_casts():
    from builder.search import bosses
    fast = models.main_area_stay({"_boss": bosses.WORST, "AreaOfEffectRadius": 20, "Duration": 4, "Speed": 2.0})
    slow = models.main_area_stay({"_boss": bosses.WORST, "AreaOfEffectRadius": 20, "Duration": 4, "Speed": 0.2})
    assert 0 < slow[0] < fast[0] <= 1 and "every 0.5 s" in fast[1]
    assert models.main_area_stay({"_boss": bosses.WORST}) is None


def test_move_slow_takes_back_the_against_slowed_line():
    mods, notes = models.move_slow_mods("Oil Grenade", [], (0.8, "test stay"), [POISON40])
    back = [m for m in mods if m["name"] == "EnemyPoisonDuration"]
    assert back and back[0]["value"] == pytest.approx(-40 * 0.2) and "test stay" in notes[0]["basis"]
    assert [m for m in models.move_slow_mods("Oil Grenade", [], None, [POISON40])[0]
            if m["name"] == "EnemyPoisonDuration"] == []


def test_tornado_slow_takes_back_the_against_slowed_line():
    mods, notes = models.tornado_slow_mods("Tornado", 30.0, stay=(0.5, "test"), texts=[POISON40])
    assert any(m["name"] == "EnemyPoisonDuration" and m["value"] == pytest.approx(-20) for m in mods)
    assert len(models.tornado_slow_mods("Tornado", 30.0)[0]) == 1


def test_beast_siphon_ring_grows_to_the_beasts_level():
    # (AUDIT63 A63-19's GAP) a ranged beast whose ring reaches the boss: x the level scale the hook passes
    args = ("MonsterManaSiphonAura1", 3, False, (2.6, False), 0.4)
    base, how = models.beast_object_lines(*args)
    grown, grown_how = models.beast_object_lines(*args, level_scale=(35.0, "level 80"))
    if not base:
        return  # (the ring misses at this range: covered by test_mechd19)
    assert grown[0]["args"]["fixed"] == pytest.approx(base[0]["args"]["fixed"] * 35.0, rel=1e-3)
    assert "level 80" in grown_how[0] and "A63-19" in how[0]
