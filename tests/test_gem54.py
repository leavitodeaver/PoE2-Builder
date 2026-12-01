"""GEM54: Frost Bomb's Exposure reads the build's own fuse and Exposure duration (AUDIT47 A47-1, an OVERCOUNT before:
every bomb at the base 4 s fuse and 8 s Exposure)."""
import pytest

from builder.search import models
from builder.search.models import Skill

STILL = {"Speed": 2.0, "_boss": "The Bodach"}  # (no movement tally: GEM47's stay share reads 1)
MAIN = Skill("Frostbolt", 1, spell=True)
BOMB = Skill("Frost Bomb", 2, spell=True, level_stats={models.FROST_BOMB_LEVEL_STAT: 100})


def test_short_fuse_two_leaves_one_small_pulse():
    # PoB's DetonationTime 4 x (1 - 0.8) = 0.8 s: one small pulse, 22% (the forum's count), not 36%
    assert models.frost_bomb_magnitude(1 / 6, fuse=0.8) == (22.0, 1)
    mods, notes = models.frost_bomb_exposure_model([MAIN, BOMB], STILL, MAIN, side(detonationTime=0.8, durationMod=1.0),
                                                   boss_level=82)
    assert [m["value"] for m in mods] == [pytest.approx(10, abs=0.01)]  # x22/20
    assert notes[0]["value"] == "100% uptime at 22%" and "0.8 s" in notes[0]["basis"]
    assert "Short Fuse" in notes[0]["play"]


def test_long_fuse_two_adds_pulses():
    assert models.frost_bomb_magnitude(1 / 6, fuse=6.8) == (46.0, 13)


def test_overabundance_shortens_the_exposure_so_it_ramps_again():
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


def test_tricksters_shard_side_copy_is_not_counted_when_another_copy_lacks_it():
    main = Skill("Coiling Bolts", 1, spell=True)
    side_copy = Skill("Coiling Bolts", 2, spell=True, support_stats={models.TRICKSTER_STAT: -50})
    rows = {2: {"index": 2, "name": "Coiling Bolts", "speed": 2.0, "_press": None}}
    mods, notes = models.gem_stat_model([main, side_copy], stats={"Speed": 1.0}, main=main, groups=rows)
    assert not [m for m in mods if m.get("name") == "DPS"]
    assert any("in one group and not in another" in n.get("basis", "") for n in notes)
