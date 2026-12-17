"""(MECHR13, RESEARCH120 B18) Ancestrally Boosted Buried Blades: 30% more AND 25% increased area (radius x sqrt(1.25)),
the Blackguard's Blades included."""
import inspect
import math

import pytest

from builder import rules10
from builder.preview import master_at_arms as maa
from builder.search import mechr1

LINE = "Buried Blades are Ancestrally Boosted"


def test_area_not_radius(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert mechr1.buried_boost_radius([LINE]) == pytest.approx(math.sqrt(1.25))
    assert mechr1.buried_boost_radius(["x"]) == 1.0
    more, how = mechr1.buried_boost([LINE])
    assert more == pytest.approx(1.3) and "MEDIUM-HIGH" in how and "LOW" not in how
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert mechr1.buried_boost_radius([LINE]) == 1.0


def test_boosted_radius_reaches_more_of_the_boss():
    slam, boss = 3.0, 0.4  # (a 3 m slam: 5 Blades spread over 28.3 m^2)
    _, plain = maa.blackguard_dps(1.0, 1000.0, 200.0, slam, boss)
    _, boosted = maa.blackguard_dps(1.0, 1000.0, 200.0, slam, boss, blade_radius=math.sqrt(1.25))
    area = math.pi * slam ** 2
    assert plain == pytest.approx(5 * math.pi * (1.0 + boss) ** 2 / area)
    assert boosted == pytest.approx(5 * math.pi * (math.sqrt(1.25) + boss) ** 2 / area)
    assert boosted / plain == pytest.approx(((math.sqrt(1.25) + boss) / (1.0 + boss)) ** 2)


def test_the_blackguard_reads_both_effects():
    src = inspect.getsource(maa.maa_model)
    assert "buried_boost_radius" in src and "buried_boost(" in src
