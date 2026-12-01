"""SEARCH51 (AUDIT48 A48-12): the boss's Low Life weight is 35% of its LIFE, not of its Life + Energy Shield pool, less
what a Culling build never deals (inner.low_life_share)."""
from types import SimpleNamespace

import pytest

from builder.search import bosses, inner


def _build(cull_multiplier: float, boss: str | None = None):
    return SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(boss=boss)), stats={"CullMultiplier": cull_multiplier})


def test_low_life_is_35_percent_of_the_bosss_life_not_its_pool():
    life = bosses.life_share_of_pool(bosses.DEFAULT)
    share, how = inner.low_life_share(_build(1.0))
    assert share == pytest.approx(0.35 * life)
    assert "Culls" not in how


def test_a_culling_build_never_deals_the_last_part():
    c = bosses.cull_threshold(bosses.DEFAULT) / 100  # (PoB's Unique threshold on the pool: 5% x the Life share)
    share, how = inner.low_life_share(_build(1.0 / (1.0 - c)))
    life = bosses.life_share_of_pool(bosses.DEFAULT)
    assert share == pytest.approx((0.35 * life - c) / (1 - c))
    assert share < 0.35 * life and "Culls" in how
    if bosses.DEFAULT == "Pinnacle (worst case)":
        assert share == pytest.approx(0.29, abs=0.005)  # (AUDIT48's worst-case reading: 0.2899, not 0.35)
