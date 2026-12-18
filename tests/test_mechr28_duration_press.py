"""MECHR28 (the manager 12:34 item 1): a damaging skill whose Duration is no effect kept up (useRates hitOnly) counts
the search's press rate below once per its duration; everything else keeps the once-per-duration floor."""
import pytest

from builder.search import models


def test_hit_only_duration_skill_takes_a_lower_chosen_rate():
    row = {"name": "Worldcutter", "duration": 1.22, "speed": 0.75, "hitOnly": True}
    presses, how = models.duration_press_rate(row, 0.3)
    assert presses == pytest.approx(0.3) and "damaging effect" in how
    assert models.duration_press_rate(row, None)[0] == pytest.approx(1 / 1.22)  # (no choice: the floor, as before)


def test_kept_up_duration_skill_keeps_its_floor():
    row = {"name": "Some Buff", "duration": 4.0, "speed": 1.0}
    assert models.duration_press_rate(row, 0.1)[0] == pytest.approx(0.25)
