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
    at = src.index("stop_stats[bosses.BASH_STUN_INPUT] = models.bash_light_stuns(")
    assert "self.parry_plan.parries" in src[at:at + 600]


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
