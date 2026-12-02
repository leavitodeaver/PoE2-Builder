"""MECHB92: R83-7's Arbiter of Ash readings: the leap-stomp at the boss, the Storm's bands (pure tests)."""
import pytest

from builder.search import models

ARB, SLAM, STORM = "Arbiter of Ash", "GADemonClawBossOffscreenSlam", "GSDemonClawBossBulletHellDamageHigh"


def test_the_leap_stomp_lands_at_the_boss():
    areas = models.boss_skill_areas(ARB)
    centres = models.boss_area_centres(ARB, [SLAM, "GADemonClawBossChasmSlam"], areas, 6.0)
    assert centres[SLAM] == 0.0 and centres["GADemonClawBossChasmSlam"] > 0.0  # (a weapon slam keeps its reach)
    assert models.boss_area_centres(ARB, [SLAM], areas, 6.0, models.MINION_AREA_AT_YOU) == {}  # (the at-you row)


def test_the_storm_catches_its_band_share_anywhere():
    assert models.boss_area_band(ARB, STORM) == 0.9  # (MECHB95, R84-5)
    assert models.boss_area_band(ARB, STORM, "band0.8") == 0.8 and models.boss_area_band(ARB, STORM, "band1.0") == 1.0
    assert models.boss_area_band(ARB, STORM, "bone0") == 0.9 and models.boss_area_band(ARB, SLAM) is None
    assert models.boss_area_band("Xesht, We That Are One", STORM) is None
    assert models.boss_area_band_rows(ARB) == ("band0.8", "band1.0")
    assert models.boss_area_band_rows("Xesht, We That Are One") == ()
    for key in models.BOSS_AREA_BAND_ROWS:
        assert key in models.MINION_CATCH_WORDS
