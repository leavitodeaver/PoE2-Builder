"""LOWLIFE1: Cat O' Nine Tails holds Life at the build's own Low Life threshold (models.cat_life_lost), pure."""

import pytest

from builder.search import models


def test_cat_cap_uses_threshold_and_unreserved():
    s = {"Life": 1000, "LifeUnreserved": 1000, "LowLifeRecoveryCap": 1}
    assert models.cat_life_lost(s) == pytest.approx(650)
    assert models.cat_life_lost({**s, "LowLifePercentage": 75}) == pytest.approx(250)
    # 50% reserved: the pool already holds 500; only 150 above the 35% line goes (was 650, the reserved part twice)
    assert models.cat_life_lost({**s, "LifeUnreserved": 500}) == pytest.approx(150)
    assert models.cat_life_lost({**s, "LifeUnreserved": 300}) == 0
