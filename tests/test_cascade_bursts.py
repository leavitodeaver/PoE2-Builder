"""U511: Glacial Cascade's bursts are counted from where each lands, the boss's size and your distance, not a flat 6."""
import pytest

from builder.search import bosses, models
from builder.search.models import Skill


def _wave(boss_radius, distance=None, radius=6.0, spike=0.0):
    sets = [{"label": "Wave", "TotalDPS": 100.0, "AreaOfEffectRadius": radius},
            {"label": "Final Burst", "TotalDPS": spike}]
    return models.fissure_count_model(Skill("Glacial Cascade", 1, attack=True, melee=True), "Wave", sets,
                                      {models.FISSURE_BASE_STAT: 1}, {}, [], boss_radius, distance=distance)


def test_the_bursts_that_touch_the_boss_from_melee():
    # the bursts' middles: 0.60, 1.02, 1.60, 2.26, 2.98, 3.75, 4.56, 5.40 m; radii 0.60 to 0.81 m
    assert [models.cascade_bursts(r) for r in (0.3, 0.4, 0.5, 0.6)] == [3, 4, 4, 4]
    assert models.cascade_bursts(1.0) in (4, 5) and models.cascade_bursts(1.5) >= 6  # (what the flat 6 asked for)


def test_more_area_touches_more_and_distance_changes_the_count():
    counts = [models.cascade_bursts(0.3, 2.0, 0.6 * area ** 0.5) for area in (0.7, 1.0, 1.5, 3.0)]
    assert counts == sorted(counts) and counts[0] < counts[-1]
    assert models.cascade_bursts(0.3, 9.0) == 0  # (past its end)
    assert models.cascade_bursts(0.3, None) == models.cascade_bursts(0.3, 2.0)


def test_none_of_our_bosses_takes_six_bursts_at_the_skills_own_area():
    assert max(models.cascade_bursts(r) for r in bosses.HIT_RADIUS.values()) < 6


def test_the_model_multiplies_by_the_count_and_shows_the_old_reading():
    mods, notes = _wave(0.3)
    assert mods[0]["value"] == pytest.approx(200.0)  # x3
    basis = notes[0]["basis"]
    assert "3 of its 8 bursts" in basis and "6 of its 8 bursts a wave: x6.000" in basis and "U511" in basis
    assert mods[0].get(models.HIT_CUT_PER_USE) in (None, pytest.approx(3.0))


def test_a_wave_that_reaches_nothing_still_counts_one():
    mods, _ = _wave(0.3, distance=9.0)
    assert mods == [] or mods[0]["value"] == pytest.approx(0.0)


def test_the_spike_play_is_taken_where_it_beats_the_bursts():
    mods, notes = _wave(0.3, spike=300.0)
    assert mods[0]["value"] == pytest.approx(300.0)  # (the spike's 3 and the one burst at its foot)
    assert "the other play: the boss beside you, 3 of its 8 bursts: x3.000" in notes[0]["basis"]


def test_switched_off_it_is_the_flat_six(monkeypatch):
    monkeypatch.setattr(models, "CASCADE_BURSTS", False)
    mods, notes = _wave(0.3)
    assert mods[0]["value"] == pytest.approx(500.0) and "6 of its 8 bursts" in notes[0]["basis"]
