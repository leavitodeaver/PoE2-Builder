"""MECHBB5 (R10 MECH-B2): the TRAIN172 fix round's tests (AUDIT66 A66-49 / A66-69 / A66-73 / A66-75, AUDIT65
A65-171 / A65-185 / A65-191). The lane's Forge Hammer, Rolling Slam and Spirit Vessel tests come with 81e70dc86 /
04cc09273 / 77b183185 (TRAIN173)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, models
from builder.search.models import Skill


def test_a66_49_gas_grenades_1_0_cloud_grows_once_through_ramp16s_hook():
    import math
    from builder.search import bosses
    boss = next(({"_boss": n} for n in getattr(bosses, "PRESETS", []) if bosses.relocations({"_boss": n}, gain=False)[0] > 0),
                {"_boss": bosses.DEFAULT})
    if bosses.relocations(boss, gain=False)[0] <= 0:
        pytest.skip("no moving preset")
    before = (bosses.stay_share(boss, 1.8, 3.0)[0], bosses.stay_share(boss, 1.8, 6.0)[0],
              bosses.stay_share(boss, 1.8, 2.0)[0], "x", -math.log(max(bosses.still_there(boss, 1.8, 1.0)[0], 1e-12)))
    grown = models.cloud_growth_stay("Gas Grenade", 1.8, 6.0, 3.0, 2.0, boss, before, (30.0, 100.0, "radius"))
    # the same as the shares of the radius-growing cloud itself, from the 1.8 m landing radius: grown once
    rate, metres, _ = bosses.relocations(boss, gain=False)
    body = bosses.hit_radius(boss)[0]
    assert grown[1] == pytest.approx(models.cloud_grown_share(1.8, 6.0, 30.0, 100.0, rate, metres, body, "radius"))
    assert "GROWS 30% radius a second to +100% (1.8 m -> 3.6 m" in grown[3]
    # 0.5's own (RAMP16's area reading) unchanged without the override
    assert "20% area" in models.cloud_growth_stay("Gas Grenade", 1.8, 6.0, 3.0, 2.0, boss, before)[3]
