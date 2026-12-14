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
        want = min(1 / gap * (1 - math.exp(-3.0 / use)), 1 / use) * 1.76
        assert rate == pytest.approx(want) and "from the build" in how and boss in how
        assert rate <= min(1 / gap, 1 / use) * 1.76  # never more copies than rolls, nor than boss uses
    assert REMNANT_SOURCES["Lingering Illusion"][0] == 0.0  # no flat rate left in the table


def test_rolling_on_purpose_rolls_more_and_a_slowed_boss_destroys_fewer():
    plain = models.lingering_illusion_rate({"_boss": "Arbiter of Ash"})[0]
    assert models.lingering_illusion_rate({"_boss": "Arbiter of Ash"}, reliant=True)[0] > plain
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
