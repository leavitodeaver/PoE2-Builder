"""GEM54: Frost Bomb's Exposure reads the build's own fuse and Exposure duration (AUDIT47 A47-1, an OVERCOUNT before:
every bomb at the base 4 s fuse and 8 s Exposure)."""
import pytest

from builder.search import models
from builder.search.models import Skill

STILL = {"Speed": 2.0, "_boss": "The Bodach", "_held": (1.0, "held")}  # (held: GEM47's stay share reads 1; MECHD11)
MAIN = Skill("Frostbolt", 1, spell=True)
BOMB = Skill("Frost Bomb", 2, spell=True, level_stats={models.FROST_BOMB_LEVEL_STAT: 100})


def side(**row):
    return {2: {"index": 2, "name": "Frost Bomb", "speed": 1 / 6, "cooldown": 6.0, "_press": None, **row}}


def test_short_fuse_two_leaves_one_small_pulse(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHR60: 0.5's numbers; 1.0's: test_mechr60_numbers10)
    # PoB's DetonationTime 4 x (1 - 0.8) = 0.8 s: one small pulse, 22% (the forum's count), not 36%
    assert models.frost_bomb_magnitude(1 / 6, fuse=0.8) == (22.0, 1)
    mods, notes = models.frost_bomb_exposure_model([MAIN, BOMB], STILL, MAIN, side(detonationTime=0.8, durationMod=1.0),
                                                   boss_level=82)
    assert [m["value"] for m in mods] == [pytest.approx(10, abs=0.01)]  # x22/20
    assert notes[0]["value"] == "100% uptime at 22%" and "0.8 s" in notes[0]["basis"]
    assert "Short Fuse" in notes[0]["play"]


def test_long_fuse_two_adds_pulses(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHR60: 0.5's numbers; 1.0's: test_mechr60_numbers10)
    assert models.frost_bomb_magnitude(1 / 6, fuse=6.8) == (46.0, 13)


def test_overabundance_shortens_the_exposure_so_it_ramps_again(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHR60: 0.5's numbers; 1.0's: test_mechr60_numbers10)
    # 8 s x 0.5 = 4 s: a 6 s cooldown no longer holds it; each window a 4 s ramp (28% on average) then 4 s at 36%
    mods, notes = models.frost_bomb_exposure_model([MAIN, BOMB], STILL, MAIN, side(detonationTime=4.0, durationMod=0.5),
                                                   boss_level=82)
    average = (4 * 28 + 4 * 36) / 8
    assert [m["value"] for m in mods] == [pytest.approx(100 * (average / 20 - 1), abs=0.01)]
    assert "runs out before the next cast" in notes[0]["play"]


def test_the_main_bomb_reads_its_own_stats_and_missing_readings_keep_the_base():
    bomb = Skill("Frost Bomb", 1, spell=True, level_stats={models.FROST_BOMB_LEVEL_STAT: 100})
    fuse, exposure, how = models.frost_bomb_timing(bomb, {"DetonationTime": 2.4, "DurationMod": 1.3}, bomb, {})
    assert (fuse, exposure) == (2.4, pytest.approx(10.4)) and "Short / Long Fuse" in how
    fuse, exposure, how = models.frost_bomb_timing(BOMB, {}, MAIN, side())
    assert (fuse, exposure) == (4.0, 8.0) and "no Detonation Time read" in how
    assert {"DetonationTime", "DurationMod"} <= set(models.MODEL_FIELDS)


# (A48-13) Trickster's Shard on a side spell: its mimics at the side group's own casts a second
def test_tricksters_shard_on_a_side_spell_counts_at_its_own_rate():
    comet = Skill("Comet", 1, spell=True)
    spark = Skill("Spark", 2, spell=True, support_stats={models.TRICKSTER_STAT: -50})
    rows = {2: {"index": 2, "name": "Spark", "speed": 2.0, "_press": 0.5}}  # 1 cast/s pressed: the Limit is reached
    mods, notes = models.gem_stat_model([comet, spark], stats={"Speed": 1.0}, main=comet, groups=rows)
    assert [(m["value"], m.get("skill")) for m in mods if m.get("name") == "DPS"] == [(pytest.approx(50), "Spark")]
    assert any("side group" in n.get("basis", "") and n["value"].startswith("x1.500") for n in notes)
    slow = {2: {**rows[2], "_press": 0.2}}  # 0.4 casts/s: the mimics expire first
    mods, notes = models.gem_stat_model([comet, spark], stats={"Speed": 1.0}, main=comet, groups=slow)
    assert not [m for m in mods if m.get("name") == "DPS"]
    assert 2 in models.gem_stat_side_groups([comet, spark], comet)


def test_tricksters_shard_side_copy_counts_on_its_own_group_only():  # (GEM59: was "not counted when another lacks it")
    main = Skill("Coiling Bolts", 1, spell=True)
    side_copy = Skill("Coiling Bolts", 2, spell=True, support_stats={models.TRICKSTER_STAT: -50})
    rows = {2: {"index": 2, "name": "Coiling Bolts", "speed": 2.0, "_press": 0.5}}
    mods, notes = models.gem_stat_model([main, side_copy], stats={"Speed": 1.0}, main=main, groups=rows)
    assert [(m["value"], m["skill"], m.get("group")) for m in mods if m.get("name") == "DPS"] == [
        (pytest.approx(50), "Coiling Bolts", 2)]


# (A48-13) Bhatair's Vengeance on a side skill: its share of the boss's one Freeze bar
def test_bhatairs_vengeance_on_a_side_skill_takes_its_share_of_the_freezes():
    main = Skill("Shred", 1, attack=True)
    lunar = Skill("Lunar Assault", 2, attack=True, support_stats={models.BHATAIR_STAT: 15000})
    stats = {"Speed": 2, "HitChance": 100, "FreezeBuildupAvg": 0, "Rage": 30,
             models.BHATAIR_OTHERS: {"Freeze": 0.2}}  # the other groups fill 0.2 bars/s (all of it Lunar Assault's)
    rows = {2: {"index": 2, "name": "Lunar Assault", "speed": 1.0, "_press": 0.5, "HitChance": 100,
                "FreezeBuildupAvg": 40}}  # 0.5 uses/s x 40% = 0.2 bars/s
    mods, notes = models.gem_stat_model([main, lunar], stats=stats, main=main, groups=rows)
    freezes = models.buildup_rate({**stats, "_buildup_others": {"Freeze": 0.2}}, "Freeze")
    up = min(1.0, 15 * freezes)
    assert [m["value"] for m in mods if m.get("name") == "DamageGainAsCold"] == [pytest.approx(15 * up, abs=0.01)]
    assert any("Lunar Assault (side)" in n.get("basis", "") for n in notes)
    assert 2 in models.gem_stat_side_groups([main, lunar], main)


def test_bhatairs_vengeance_main_carrier_keeps_only_its_share_when_others_freeze_too():
    ice = Skill("Ice Strike", 1, attack=True, support_stats={models.BHATAIR_STAT: 15000})
    stats = {"Speed": 2, "HitChance": 100, "FreezeBuildupAvg": 10, "Rage": 31,
             models.BHATAIR_OTHERS: {"Freeze": 0.2}}  # main 0.2 bars/s, others 0.2: half the Freezes are its
    mods, notes = models.gem_stat_model([ice], stats=stats, main=ice)
    freezes = models.buildup_rate({**stats, "_buildup_others": {"Freeze": 0.2}}, "Freeze") * 0.5
    assert [m["value"] for m in mods if m.get("name") == "DamageGainAsCold"] == [
        pytest.approx(15 * min(1.0, 15 * freezes), abs=0.01)]
    assert any("50% of the bar" in n.get("basis", "") for n in notes)


def test_bhatairs_vengeance_side_skill_without_a_rate_is_said_not_counted():
    main = Skill("Shred", 1, attack=True)
    lunar = Skill("Lunar Assault", 2, attack=True, support_stats={models.BHATAIR_STAT: 15000})
    mods, notes = models.gem_stat_model([main, lunar], stats={"Speed": 2, "HitChance": 100, "Rage": 30}, main=main)
    assert not [m for m in mods if m.get("name") == "DamageGainAsCold"]
    assert any("use rate wasn't read" in n.get("basis", "") for n in notes)


# (A47-5) Rising Tempest: 12% more per other Elemental type used in the last 4 s, at the build's own rates
def test_rising_tempest_counts_the_other_types_used_recently(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (REWORK1: 0.5's 4 s window; 1.0's 8 s: test_rework1)
    spark = Skill("Spark", 1, spell=True)  # Lightning, the main: 1 cast/s -> always used recently
    volcano = Skill("Volcano", 2, attack=True, support_stats={models.RISING_TEMPEST_STAT: 12})  # Fire
    comet = Skill("Comet", 3, spell=True)  # Cold, 1 cast / 8 s -> used recently half the time
    # (GEM57, R77-1: an unpressed side skill is used at its cooldown / once per its duration / the chosen presses)
    rows = {2: {"index": 2, "name": "Volcano", "speed": 0.5, "duration": 2.0, "_press": None},
            3: {"index": 3, "name": "Comet", "speed": 0.125, "cooldown": 8.0, "_press": None}}
    mods, notes = models.rising_tempest_model([spark, volcano, comet], {"Speed": 1.0}, spark, rows)
    # (GEM56, RESEARCH76 R76-7) Volcano's own Fire counts too: 2.5 types the headline; the other types only (1.5) a row
    assert mods == [models.raw_mod("ElementalDamage", "MORE", 12 * 2.5, "Volcano", tag=models.RISING_TEMPEST_ENTRY)]
    assert "2.50 types" in notes[0]["basis"] and "1.50 types" in notes[0]["basis"]
    assert {2, 3} <= set(models.gem_stat_side_groups([spark, volcano, comet], spark))


def test_rising_tempest_with_nothing_else_used_counts_only_its_own_type():
    volcano = Skill("Volcano", 2, attack=True, support_stats={models.RISING_TEMPEST_STAT: 12})
    main = Skill("Volcanic Fissure", 1, attack=True)
    mods, notes = models.rising_tempest_model([main, volcano], {"Speed": 1.0}, main,
                                              {2: {"index": 2, "name": "Volcano", "speed": 0.5, "_press": None}})
    # (GEM56, R76-7) Fire alone (Volcano's own, and the Fire main's): one type, 12%; the other types only: 0% (a row)
    assert mods == [models.raw_mod("ElementalDamage", "MORE", 12.0, "Volcano", tag=models.RISING_TEMPEST_ENTRY)]
    assert "0% more" not in notes[0]["value"] and "0.00 types, 0%" in notes[0]["basis"]


def test_bhatairs_side_fill_adds_to_the_bar_when_the_others_count_left_it_out():
    main = Skill("Shred", 1, attack=True)
    lunar = Skill("Lunar Assault", 2, attack=True, support_stats={models.BHATAIR_STAT: 15000})
    stats = {"Speed": 2, "HitChance": 100, "FreezeBuildupAvg": 10, "Rage": 30}  # main 0.2 bars/s, no others' count
    rows = {2: {"index": 2, "name": "Lunar Assault", "speed": 1.0, "_press": 0.5, "HitChance": 100,
                "FreezeBuildupAvg": 40}}  # 0.2 bars/s
    mods, notes = models.gem_stat_model([main, lunar], stats=stats, main=main, groups=rows)
    assert any("50% of the bar" in n.get("basis", "") for n in notes)
