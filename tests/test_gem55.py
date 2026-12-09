"""GEM55: Burgeon's channel ends at the fight's moves, read from the boss preset (AUDIT48 A48-3, THE USER's dodge ruling of
30 Nov: 2 in 3 of the boss's attacks dodged, never a fixed 2 s), release skills at their release, side carriers."""
import pytest

from builder.search import bosses, boss_hits, models
from builder.search.models import Skill

SUP = {models.BURGEON_STAT: 20, models.BURGEON_CAP_STAT: 40}


def burgeon(mods, name):
    return [m["value"] for m in mods if m.get("name") == "Damage" and m.get("skill") == name]


def test_the_gap_is_the_presets_forced_moves_plus_two_in_three_of_its_other_uses():
    name = "The Bodach"
    red = boss_hits.red_flash_rate({"_boss": name})[0]
    other = (1 - boss_hits.red_use_share(name)) / bosses.USE_EVERY[name] * boss_hits.ON_YOU_DODGE
    gap, where = models.fight_move_gap({models.FIGHT_BOSS: name})
    assert gap == pytest.approx(1 / (red + other)) and where == name
    # the build's Slows on the boss stretch its uses (PoB's enemySkillTime over its defence cadence)
    slowed = models.fight_move_gap({models.FIGHT_BOSS: name, "enemySkillTime": 2 * bosses.defence_hit_every(name)})[0]
    assert slowed > gap


def test_the_worst_case_reads_the_fewest_moves_and_the_busiest_is_a_row():
    gap, where = models.fight_move_gap({})
    busy, busy_where = models.fight_move_gap({}, busiest=True)
    assert "fewest moves" in where and "busiest" in busy_where and busy < gap
    assert 2.5 < gap < 3.5  # (~3.2 s: the manager's "about every 3 s on the worst case")


def test_a_continuous_main_channel_averages_over_the_gap_less_the_roll():
    inc = Skill("Incinerate", 1, spell=True, support_stats=SUP)
    mods, notes = models.burgeon_model([inc], inc, stats={"Speed": 5.0})
    channel = models.fight_move_gap({})[0] - models.DODGE_ROLL_SECONDS
    assert burgeon(mods, "Incinerate") == [pytest.approx(models.burgeon_average(20, 40, channel), abs=1e-3)]
    assert burgeon(mods, "Incinerate")[0] > models.burgeon_average(20, 40, 1.25)  # (the old fixed 2 s: 4%)
    assert "busiest" in notes[0]["basis"] and "50% dodged" in notes[0]["basis"] and "smoothly" in notes[0]["basis"]
    assert "walking out of the boss's attacks" in notes[0]["basis"]


def test_a_faster_roll_leaves_a_longer_channel():
    inc = Skill("Incinerate", 1, spell=True, support_stats={models.BURGEON_STAT: 10, models.BURGEON_CAP_STAT: 40})
    slow = burgeon(models.burgeon_model([inc], inc, stats={})[0], "Incinerate")[0]
    fast = burgeon(models.burgeon_model([inc], inc, stats={}, texts=["50% faster Dodge Roll"])[0], "Incinerate")[0]
    assert fast >= slow


def test_a_release_skill_deals_its_hit_at_the_time_held_a_use():
    blast = Skill("Plasma Blast", 1, attack=True, support_stats=SUP)
    # PoB's 0.8 uses/s: the shot is ready after 1.25 s: one whole second channelled, 20%
    assert burgeon(models.burgeon_model([blast], blast, stats={"Speed": 0.8})[0], "Plasma Blast") == [20.0]
    # a faster shot (0.8 s) is released before a whole second: 0 (the stepping reading; the smooth ramp a row)
    mods, notes = models.burgeon_model([blast], blast, stats={"Speed": 1.25})
    assert burgeon(mods, "Plasma Blast") == [] and "16% more" not in notes[0]["value"]
    assert "smoothly (a row): 16%" in notes[0]["basis"]


def test_a_side_carrier_reads_its_own_hold_and_the_main_its_own():
    main = Skill("Thrashing Vines", 1, spell=True)
    storm = Skill("Bonestorm", 2, spell=True, support_stats=SUP)
    # PoB's side row is one cast a use (0.07 s): the headline takes one cast (at least its 0.3 s minimum: 0%); one spike
    # a cast (20 casts, 1.43 s) is a row
    storm = Skill("Bonestorm", 2, spell=True, support_stats=SUP, level_stats={"base_minimum_channel_time_ms": 300})
    mods, notes = models.burgeon_model([main, storm], main, stats={"Speed": 2.0},
                                       groups={2: {"index": 2, "name": "Bonestorm", "speed": 1 / 0.0714}})
    assert burgeon(mods, "Bonestorm") == [] and "0.3 s minimum" in notes[0]["basis"]
    assert "one spike a cast (20 casts, 1.43 s; a row): 20%" in notes[0]["basis"]
    # a slow side Bonestorm (1.6 s a release) gets its one whole second
    mods, notes = models.burgeon_model([main, storm], main, stats={"Speed": 2.0},
                                       groups={2: {"index": 2, "name": "Bonestorm", "speed": 1 / 1.6}})
    assert burgeon(mods, "Bonestorm") == [20.0]
    assert "a side skill" in notes[0]["value"] and "Full DPS" in notes[0]["basis"]
    # its rate not read: said, not counted
    mods, notes = models.burgeon_model([main, storm], main, stats={"Speed": 2.0}, groups={})
    assert not mods and "wasn't read" in notes[0]["basis"]
    assert models.burgeon_groups([main, storm]) == {2}


def test_a_name_held_in_two_groups_one_without_burgeon_counts_on_that_group_only():
    main = Skill("Bonestorm", 1, spell=True)
    storm = Skill("Bonestorm", 2, spell=True, support_stats=SUP)
    mods, notes = models.burgeon_model([main, storm], main, stats={"Speed": 2.0}, groups={2: {"index": 2, "speed": 1.0}})
    assert mods and all(m["skill"] == "Bonestorm" and m["group"] == 2 for m in mods)  # (GEM59: was not counted)


def test_no_main_skill_no_lines():
    storm = Skill("Bonestorm", 2, spell=True, support_stats=SUP)
    assert models.burgeon_model([storm], None, stats={}) == ([], [])


# Volt (A48-5): metres from the fight's moves, walking while using the main skill, and rolls the build chooses
VOLT = {models.VOLT_PER_METRE_STAT: 2, models.VOLT_MAX_STAT: 30, models.VOLT_GAIN_STAT: 10}


def volt(mods, name, line="DamageGainAsLightning"):
    return [m for m in mods if m.get("name") == line and m.get("skill") == name]


def test_volt_a_fast_skill_rolls_no_more_than_the_fight_asks():
    arrow = Skill("Lightning Arrow", 1, attack=True, support_stats=VOLT)
    mods, notes = models.volt_model([arrow], {"Speed": 2.0}, arrow)
    fight = models.DODGE_ROLL_METRES / models.fight_move_gap({})[0]
    assert [m["value"] for m in volt(mods, "Lightning Arrow")] == [pytest.approx(2 * fight / 2 * 1.0, abs=1e-3)]
    assert not volt(mods, "Lightning Arrow", "DPS") and "extra rolls" not in notes[0]["value"]


def test_volt_a_slow_skill_rolls_on_purpose_and_pays_the_time():
    # a roll pays only when a use is slow and a roll long and quick: 9.2 Charges a base roll (+9.2% on one use) for 0.75 s
    # of the main skill's time never pays below ~8 s a use; with +3 m and 80% faster rolls (7.6 m in 0.42 s) at 4 s a use it
    # does
    bolt = Skill("Lightning Spear", 1, attack=True, support_stats=VOLT)
    texts = ["+3 metres to Dodge Roll distance", "80% faster Dodge Roll"]
    mods, notes = models.volt_model([bolt], {"Speed": 0.25}, bolt, texts)
    plain = 2 * (models.DODGE_ROLL_METRES + 3) / models.fight_move_gap({})[0] / 0.25
    assert not volt(models.volt_model([bolt], {"Speed": 0.4}, bolt)[0], "Lightning Spear", "DPS")
    gain, less = volt(mods, "Lightning Spear")[0]["value"], volt(mods, "Lightning Spear", "DPS")
    assert gain > plain and less and less[0]["value"] < 0 and 0 < less[0]["hit_cut"] < 1
    kept = 1 + less[0]["value"] / 100
    assert kept * (1 + gain / 100) > 1 + plain / 100  # (the chosen play beats not rolling)
    assert "extra rolls/s" in notes[0]["value"] and "Without extra rolls" in notes[0]["play"]


def test_volt_walking_while_using_a_skill_usable_while_moving():
    spark = Skill("Spark", 1, spell=True, support_stats=VOLT)
    still = models.volt_model([spark], {"Speed": 2.0}, spark)[0]
    moving = models.volt_model([spark], {"Speed": 2.0, models.VOLT_WALK: (True, 0.0, False)}, spark)[0]
    standing = models.volt_model([spark], {"Speed": 2.0, models.VOLT_WALK: (True, 0.0, True)}, spark)[0]
    assert volt(moving, "Spark")[0]["value"] > volt(still, "Spark")[0]["value"] == volt(standing, "Spark")[0]["value"]


def test_volt_on_a_side_skill_counts_the_free_metres_at_its_own_uses():
    main = Skill("Spark", 1, spell=True)
    magma = Skill("Rolling Magma", 2, spell=True, support_stats=VOLT)
    # (GEM57: a side skill outside Full DPS at the search's chosen presses, not PoB's Speed)
    mods, notes = models.volt_model([main, magma], {"Speed": 2.0, models.PRESS_CHOICES_KEY: {"Rolling Magma": 1.0}},
                                    main, groups={2: {"index": 2, "name": "Rolling Magma", "speed": 1.0}})
    fight = models.DODGE_ROLL_METRES / models.fight_move_gap({})[0]
    assert [m["value"] for m in volt(mods, "Rolling Magma")] == [pytest.approx(2 * fight, abs=1e-3)]
    assert not volt(mods, "Rolling Magma", "DPS") and "Full DPS" in notes[0]["basis"]
    assert models.volt_groups([main, magma]) == {2}
    assert models.volt_model([main, magma], {"Speed": 2.0}, main)[0] == []  # (its rate not read: said)


def test_side_notes_say_whether_the_group_is_in_full_dps():
    assert "ISN'T in the build's Full DPS" in models.full_dps_said({models.IN_FULL_DPS: False})
    assert "is in the build's Full DPS" in models.full_dps_said({models.IN_FULL_DPS: True})
    assert "only where" in models.full_dps_said({})
    main = Skill("Thrashing Vines", 1, spell=True)
    storm = Skill("Bonestorm", 2, spell=True, support_stats=SUP)
    notes = models.burgeon_model([main, storm], main, stats={"Speed": 2.0},
                                 groups={2: {"index": 2, "speed": 14.0, models.IN_FULL_DPS: False}})[1]
    assert "ISN'T in the build's Full DPS" in notes[0]["basis"]


def test_trickster_side_note_says_when_the_spell_isnt_in_full_dps():
    main = Skill("Lightning Bolt", 1, spell=True)
    spark = Skill("Spark", 2, spell=True, support_stats={models.TRICKSTER_STAT: 1})
    rows = {2: {"index": 2, "name": "Spark", "speed": 3.0, "_press": None, models.IN_FULL_DPS: False}}
    notes = models.trickster_side([main, spark], {"Speed": 2.0}, main, rows, "Trickster")[1]
    side = [n for n in notes if "a side spell" in str(n["value"])]
    assert side and "not in Full DPS" in side[0]["value"] and "ISN'T" in side[0]["basis"]


def test_a_full_charge_skill_isnt_cut_at_the_next_move_and_says_so():
    blast = Skill("Plasma Blast", 1, attack=True, support_stats=SUP)
    mods, notes = models.burgeon_model([blast], blast, stats={"Speed": 1 / 8.15})  # (b5c415b25e: 8.15 s a shot)
    assert burgeon(mods, "Plasma Blast") == [40.0]
    assert "released after 8.15 s" in notes[0]["basis"] and "possible OVERCOUNT of its rate" in notes[0]["basis"]


# Retreat (A47-13): its Projectile line at the share of the fight with a Melee Hit in its window
R8 = "support_retreating_assault_projectile_damage_+%_final_if_melee_hit_in_past_8_seconds"
R2 = "support_retreating_assault_projectile_damage_+%_final_if_melee_hit_in_past_2_seconds"
TWISTER = Skill("Twister", 1, attack=True, support_stats={R8: 20})
WHIRL = Skill("Whirling Assault", 2, attack=True, melee=True)
ROWS = {2: {"index": 2, "name": "Whirling Assault", "speed": 2.0}}


def projectile(mods, name):
    return [m["scale"] for m in mods if m.get("line") == "1% more Projectile Damage" and m.get("skill") == name]


def test_retreat_reads_the_searchs_melee_presses_as_random_hits_the_lower_reading():
    import math
    stats = {"Speed": 3.0, models.PRESS_CHOICES_KEY: {"Whirling Assault": 0.2}}  # (a press every 5 s < 8 s)
    mods, notes = models.retreat_model([TWISTER, WHIRL], stats, TWISTER, ROWS, {})
    share = 1 - math.exp(-0.2 * 8)  # (as MECH106's pursuit_model; regular presses would hold it 100%: a row)
    assert projectile(mods, "Twister") == [pytest.approx(20 * share, abs=1e-3)]
    assert not [m for m in mods if m.get("name") == "DPS"]  # (pressing more on purpose: x0.938 x 1.2 < 1 + 0.16)
    assert "up 80%" in notes[0]["basis"] and "a row: 100%" in notes[0]["basis"]


def test_retreat_on_a_main_presses_a_melee_skill_on_purpose_when_it_pays(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (0.5's Retreat III, 30% in 2 s; 1.0's 35% Recently: tests/test_gemb1.py)
    mods, notes = models.retreat_model([TWISTER, WHIRL], {"Speed": 3.0}, TWISTER, ROWS, {})
    less = [m for m in mods if m.get("name") == "DPS"]
    assert projectile(mods, "Twister") == [20.0] and less[0]["value"] == pytest.approx(-6.25) and less[0]["hit_cut"] < 1
    assert "pressed every 8 s" in notes[0]["value"] and "Without it: 0%" in notes[0]["play"]
    # Retreat III's 2 s window: a press every 2 s costs 25% of the main's time for 30%: x0.975, not taken
    three = Skill("Twister", 1, attack=True, support_stats={R2: 30})
    mods, notes = models.retreat_model([three, WHIRL], {"Speed": 3.0}, three, ROWS, {})
    assert mods == [] and "0%" in notes[0]["value"]


def test_retreat_leaves_a_melee_main_to_pobs_box_and_skips_without_carriers():
    mods, notes = models.retreat_model([TWISTER, WHIRL], {"Speed": 3.0}, TWISTER, ROWS, {"conditionHitMeleeRecently": True})
    assert mods == [] and notes[0]["value"] == "as PoB"
    assert models.retreat_model([WHIRL], {"Speed": 3.0}, WHIRL, ROWS, {}) == ([], [])
    assert models.retreat_groups([TWISTER, WHIRL]) == {1, 2} and models.retreat_groups([WHIRL]) == set()


def test_retreat_on_a_side_skill_counts_its_share_but_presses_nothing_for_it():
    main = Skill("Spark", 1, spell=True)
    side = Skill("Twister", 3, attack=True, support_stats={R8: 20})
    rows = {**ROWS, 3: {"index": 3, "name": "Twister", "speed": 1.0, models.IN_FULL_DPS: True}}
    mods, notes = models.retreat_model([main, side, WHIRL], {"Speed": 2.0}, main, rows, {})
    assert mods == [] and "a side skill" in notes[0]["value"] and "is in the build's Full DPS" in notes[0]["basis"]


def test_the_bridge_is_asked_for_retreats_stats():
    # (a model reads Skill.support_stats only for the stats gem_stat_support_stats asks the bridge to sum)
    assert set(models.RETREAT_STATS) <= set(models.gem_stat_support_stats())


def test_the_bridge_is_asked_for_rising_tempests_stat():
    # (GEM54's a6af76df left it out: Rising Tempest never fired in a real build, POE2T1231 341f0687f9 x1.000, no note)
    assert models.RISING_TEMPEST_STAT in models.gem_stat_support_stats()
