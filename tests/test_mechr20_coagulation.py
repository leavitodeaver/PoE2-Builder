"""MECHR20: Coagulation's "20% more Area of Effect of Ground Surfaces you create" widens the build's grounds in
conditions.ground_stay (radius x sqrt(1.2)), so a moving boss stays inside longer."""
from __future__ import annotations

import math

from builder.search import bosses, conditions

LINE = "20% more Area of Effect of Ground Surfaces you create"


def test_scale_from_the_builds_lines():
    assert conditions.ground_surface_scale({}) == 1.0
    assert abs(conditions.ground_surface_scale({"_texts": [LINE]}) - math.sqrt(1.2)) < 1e-12
    assert abs(conditions.ground_surface_scale({"_texts": [LINE, LINE]}) - 1.2) < 1e-12  # (two "more": multiplied)


def test_ground_stay_reads_the_wider_radius(monkeypatch):
    seen = []

    def stay(stats, radius, seconds, moves=None):
        seen.append(radius)
        return 0.5, "how"

    monkeypatch.setattr(bosses, "stay_share", stay)
    conditions.ground_stay({}, 2.0, 4.0, 0.25)
    conditions.ground_stay({"_texts": [LINE]}, 2.0, 4.0, 0.25)
    assert abs(seen[0] - 2.0) < 1e-12 and abs(seen[-1] - 2.0 * math.sqrt(1.2)) < 1e-12
