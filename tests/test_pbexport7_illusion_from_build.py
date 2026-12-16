"""PBEXPORT7 (THE USER's card, 13 Dec ~19:4x, via the manager 13 Dec 20:15 / 14 Dec 03:19): Lingering Illusion's and
Void Illusion's dodge-roll copies come FROM THE BUILD, replacing the flat 'the boss destroys a copy every 5 s': copies
only as often as the build dodge rolls (models.roll_cadence), each destroyed only by a boss use that comes while it
stands (the preset's use rate, bosses.USE_EVERY; the copy's own duration: Lingering 3000 ms, Void 2000 ms, the same in
PoB's 0.5 data and the 1.0 overlay game-27353744), at most one a boss use; no rolls or no boss use rate: 0. Pure."""
import math

import pytest

from builder.search import bosses, models
from builder.search.assumptions import REMNANT_SOURCES


def test_lingering_illusion_follows_the_build_s_rolls_and_the_boss_s_uses():
    for boss in bosses.REAL:
        stats = {"_boss": boss}
        gap, use = models.roll_cadence(stats)[0], models.boss_use_every(stats)[0]
        rate, how = models.lingering_illusion_rate(stats)
        # (the manager 14 Dec 03:39) the copy draws no attacks: only the use each dodging roll dodged, half landing
        want = min(1 / gap, 1 / use) * models.DODGED_ON_COPY * 1.76
        assert rate == pytest.approx(want) and "from the build" in how and boss in how and "game-decided rate, LOW" in how  # (PBEXPORT8, RESEARCH114 Q2)
        assert "every boss use while it stands" in how and "none land on it 0.000/s" in how
        assert rate <= min(1 / gap, 1 / use) * 1.76  # never more copies than rolls, nor than boss uses
    assert REMNANT_SOURCES["Lingering Illusion"][0] == 0.0  # no flat rate left in the table


def test_rolling_on_purpose_adds_no_copy_the_boss_aims_at_and_a_slowed_boss_destroys_fewer():
    plain = models.lingering_illusion_rate({"_boss": "Arbiter of Ash"})[0]
    assert models.lingering_illusion_rate({"_boss": "Arbiter of Ash"}, reliant=True)[0] == pytest.approx(plain)
    hit = bosses.defence_hit_every("Arbiter of Ash")
    slowed = models.lingering_illusion_rate({"_boss": "Arbiter of Ash", "enemySkillTime": 2 * hit})[0]
    assert 0 < slowed < plain


def test_no_rolls_or_no_boss_uses_make_no_remnants(monkeypatch):
    monkeypatch.setattr(models, "roll_cadence", lambda stats=None, reliant=False: (0.0, "no rolls"))
    rate, how = models.lingering_illusion_rate({"_boss": "Arbiter of Ash"})
    assert rate == 0.0 and "no dodge rolls" in how
    monkeypatch.undo()
    monkeypatch.setattr(models, "boss_use_every", lambda stats=None: (0.0, "nobody"))
    rate, how = models.lingering_illusion_rate({"_boss": "Arbiter of Ash"})
    assert rate == 0.0 and "no boss use rate" in how


def test_copies_destroyed_caps():
    assert models.copies_destroyed(0.0, 3.0, 1.5) == 0.0
    assert models.copies_destroyed(2.0, 3.0, 0.0) == 0.0
    assert models.copies_destroyed(1.0, 2.0, 1.0, cooldown=4.0) == pytest.approx(0.25 * (1 - math.exp(-2.0)))
    assert models.copies_destroyed(0.1, 3.0, 5.0) == pytest.approx(0.2)  # at most one a boss use


def test_a_shade_draws_the_boss_s_uses_and_a_plain_copy_only_the_dodged_one():
    """1.0's Void Illusion copies are Shades (KeywordPopups Shade: enemies target them as you): every boss use while one
    stands; 0.5's plain copy: only the use the dodging roll dodged, DODGED_ON_COPY of them; rolling on purpose adds no
    aimed use, so it is never worth its time there."""
    drawn = models.copies_destroyed(2.5, 2.0, 1.5, 4.0)
    plain = models.copies_destroyed(2.5, 2.0, 1.5, 4.0, draws=False, dodge_gap=2.5)
    assert drawn == pytest.approx(0.25 * (1 - math.exp(-2 / 1.5))) and plain == pytest.approx(0.25 * models.DODGED_ON_COPY)
    dps, mods, notes = models.void_illusion_model(400.0, 4.0, main_dps=100.0, main="Boneshatter", use_every=1.5,
                                                  draws=False)
    assert dps == 0.0 and mods == []  # (no dodging rolls: nothing aims at a copy)
    dps, _, notes = models.void_illusion_model(400.0, 4.0, main="Boneshatter", fight_gap=2.5, use_every=1.5, draws=False)
    assert dps == pytest.approx(400.0 * plain) and "draws no attacks" in notes[-1]["basis"]


def test_a_copy_s_remnants_come_from_the_build_s_own_gem_level_and_quality():
    """AUDIT95 A67-306: the copy skill's chance_%_to_create_additional_remnant at the build's gem (bt20: level 2 / quality
    20 -> 24 on real PoB, POE2T20316), not the level-20 gem's 76; the level-20 76 only when the build can't be read."""
    class Build:
        def call(self, method, **kw):
            return {"skills": [{"name": "Lingering Illusion", "group": 5, "levelStats": {}},
                               {"name": "", "group": 5, "levelStats": {"chance_%_to_create_additional_remnant": 24}},
                               {"name": "", "group": 7, "levelStats": {"chance_%_to_create_additional_remnant": 99}}]}
    chance = models.lingering_chance(Build())
    assert chance[0] == 24.0 and "own level and quality" in chance[1]
    stats = {"_boss": "Arbiter of Ash"}
    low = models.lingering_illusion_rate(stats, chance=chance)[0]
    assert low == pytest.approx(models.lingering_illusion_rate(stats)[0] * 1.24 / 1.76)
    assert models.lingering_illusion_rate({**stats, "_lingering_chance": chance})[0] == pytest.approx(low)
    assert models.lingering_chance(object())[0] == 76.0  # (a stand-in build: the level-20 fallback)


def test_the_extra_remnant_chance_is_capped_at_100_with_the_uncapped_reading_a_row():
    """AUDIT95 A67-309: at most one additional Remnant a copy (2 a copy); the uncapped reading only as a row."""
    stats = {"_boss": "Arbiter of Ash"}
    base = models.lingering_illusion_rate(stats, chance=(0.0, "test"))[0]
    rate, how = models.lingering_illusion_rate(stats, chance=(150.0, "test"))
    assert rate == pytest.approx(base * 2.0) and "capped at 100%" in how and "uncapped 150%" in how
    assert "capped" not in models.lingering_illusion_rate(stats, chance=(24.0, "test"))[1]


def test_raise_zombie_s_corpse_note_says_its_corpse_zombies_are_counted():
    """AUDIT95 A67-310: the row counts the Sacrifice raises: the note no longer says corpse zombies aren't counted."""
    note = models.CORPSE_OPTIONAL["Raise Zombie"]
    assert "not counted" not in note and "counted" in note
