"""MECHR52 rows 1-2: a cooldown that waits for its own buff (models.BUFF_WAIT) and the per-8 s counts reading each
skill's use cycle (models.COUNT_CYCLE). Pure: no PoB."""
import math

from builder.preview import contingency
from builder.search import conditions, fight_ramp, models


def _row(**kw):
    row = {"index": 3, "name": "Convalescence", "speed": 2.0, "cooldown": 10.0, "duration": 4.0, "repeats": 1,
           "castRate": 2.0, "cooldownWaitsBuff": True}
    row.update(kw)
    return row


def test_a_buff_whose_cooldown_waits_is_pressed_each_cooldown_plus_duration():
    uses, how, _ = models.press_use_rate(_row())
    assert abs(uses - 1 / 14.0) < 1e-12
    assert "doesn't recover during its 4.00 s buff" in how
    assert abs(conditions.skill_use_rate(_row())[0] - 1 / 14.0) < 1e-12


def test_without_the_flag_or_a_duration_it_stays_each_cooldown():
    assert abs(models.press_use_rate(_row(cooldownWaitsBuff=None))[0] - 0.1) < 1e-12
    assert abs(models.press_use_rate(_row(duration=None))[0] - 0.1) < 1e-12  # (a storm: STORM_PRESS's, not this)
    assert models.buff_wait(_row(cooldown=0)) == 0.0


def test_the_switch_puts_the_old_reading_back(monkeypatch):
    monkeypatch.setattr(models, "BUFF_WAIT", False)
    assert abs(models.press_use_rate(_row())[0] - 0.1) < 1e-12
    assert abs(conditions.skill_use_rate(_row())[0] - 0.1) < 1e-12


def test_contingency_plan_uptime_isnt_waited_twice():
    casts = 1 / 56.0  # 50 s cooldown + its 6 s Buff, the read rate
    assert abs(contingency.uptime(casts, waited=True) - 6 / 56) < 1e-12
    assert abs(contingency.uptime(1 / 50.0) - 6 / 56) < 1e-12  # (the old reading of a bare cooldown rate: the same)


def test_fight_timeline_period_is_the_whole_cycle():
    rate = _row()
    fight = {"seconds": 60.0, "precast": set(), "gap": 0.0}
    k, t, _ = fight_ramp.press_fight_factor(rate, 1 / 14.0, 0.5, fight)
    assert fight["first"]["Convalescence"][1] == 14.0
    # ready at the fight's start: uses at 0.5, 14.5, 28.5, 42.5, 56.5 s = 5, against 60 / 14 steady
    assert abs(k - 5 / (60 / 14.0)) < 1e-9


def _skill(name, cooldown, spell=True, waits=False, wait=0.0):
    return models.Skill(name, 1, spell, not spell, False, False, False, 0.6, cooldown, 1.0,
                        cooldown_waits_buff=waits, buff_wait=wait)


def _spell_count(skills, main, periods=None, fight=None):
    mods, notes = models.different_skills_counts(skills, main, set(), fight, periods)
    got = next(m for m in mods if m.get("name") == "DifferentNonInstantSpells8s")
    return models.number(got.get("value")) / models.UNIT, notes


def test_a_buff_cooldown_that_waits_past_8s_is_no_longer_counted_per_8s():
    main = _skill("Spark", None)
    buff = _skill("Convalescence", 5.0, waits=True, wait=4.0)
    assert _spell_count([main, buff], main)[0] == 1
    old = _skill("Convalescence", 5.0)
    assert _spell_count([main, old], main)[0] == 2


def test_mana_tempest_counts_at_its_storm_cycle(monkeypatch):
    main = _skill("Spark", None)
    storm = _skill("Mana Tempest", 1.0, waits=True)
    assert _spell_count([main, storm], main)[0] == 2  # (no storm period known: its cooldown, as before)
    count, notes = _spell_count([main, storm], main, {"Mana Tempest": math.inf})
    assert count == 1
    assert "Mana Tempest once a fight" in notes[0]["basis"]
    assert _spell_count([main, storm], main, {"Mana Tempest": 6.0})[0] == 2  # (a short storm + refill: within 8 s)
    monkeypatch.setattr(models, "COUNT_CYCLE", False)
    assert _spell_count([main, storm], main, {"Mana Tempest": math.inf})[0] == 2


def test_storm_periods_follow_the_press_model():
    storm = _skill("Mana Tempest", 1.0, waits=True)
    runs_out = {"Mana": 1000, "ManaRegenRecovery": 40, "ManaPerSecondCost": 30}
    uses, _ = models.mana_tempest_presses(storm, runs_out, 120.0)
    assert abs(models.storm_periods([storm], runs_out, 120.0)["Mana Tempest"] - 1 / uses) < 1e-9
    kept = {"Mana": 1000, "ManaRegenRecovery": 400, "ManaPerSecondCost": 30}
    assert models.storm_periods([storm], kept, None)["Mana Tempest"] == math.inf


def test_the_real_fight_count_reads_the_press_models_period():
    main = _skill("Spark", None)
    storm = _skill("Mana Tempest", 1.0, waits=True)
    fight = {"seconds": 60.0, "first": {"Mana Tempest": (0.0, 30.0)}}
    count, _ = _spell_count([main, storm], main, {"Mana Tempest": 6.0}, fight)
    # used at 0 and 30 s: within 8 s of a use 16 s of the 60 s fight
    assert abs(count - (1 + 16 / 60)) < 1e-5  # (the count reaches the bridge x UNIT, rounded)


def test_skill_of_reads_the_bridge_fields():
    s = models.Skill.of({"name": "Refutation", "cooldownWaitsBuff": True, "buffWait": 4.0, "cooldown": 12})
    assert s.cooldown_waits_buff and s.buff_wait == 4.0
