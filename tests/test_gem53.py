"""GEM53: Earthquake's erupting Aftershock widened by the build's "increased Aftershock Area of Effect" lines (MECHB73's
reader, models.aftershock_area_increase)."""
import math

import pytest

from builder.search import models

NOTABLE = "Slam Skills you use yourself have 30% increased Aftershock Area of Effect"


def test_the_notable_widens_the_eruption_when_you_slam_yourself():
    radius, how = models.earthquake_aftershock_radius(2.0, [NOTABLE], True)
    assert radius == pytest.approx(2.0 * math.sqrt(1.3))
    assert "30% increased Aftershock Area of Effect" in how and "x1.140" in how


def test_the_notable_does_nothing_for_a_triggered_or_totem_slam():
    assert models.earthquake_aftershock_radius(2.0, [NOTABLE], False) == (2.0, "")


def test_the_plain_line_counts_for_any_slam_and_lines_add():
    radius, _ = models.earthquake_aftershock_radius(1.5, ["40% increased Aftershock Area of Effect", NOTABLE], True)
    assert radius == pytest.approx(1.5 * math.sqrt(1.7))
    radius, _ = models.earthquake_aftershock_radius(1.5, ["40% increased Aftershock Area of Effect"], False)
    assert radius == pytest.approx(1.5 * math.sqrt(1.4))


def test_no_line_leaves_the_radius():
    assert models.earthquake_aftershock_radius(1.5, ["10% increased Area of Effect"], True) == (1.5, "")
