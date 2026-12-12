"""MODEL15 (GAP3): Acidic Concoction's 1.0 rework. No Acidic Burst; a throw turns the boss's regular Poisons Necrotic
(outside the limit) and refreshes them (models.acidic_necrotic_model)."""
from __future__ import annotations

import pytest

from builder.search import models


def test_no_limit_binding_the_refresh_alone_tops_at_x1_5():
    # h 2/s x D 4 s = 8 steady, limit 100: throwing every D s refreshes each Poison once: 1 + D / (2P) at P = D
    factor, note = models.acidic_necrotic_model(1.0, 2.0, 100.0, 4.0, 800.0)
    assert factor == pytest.approx(1.5) and "every 4.00 s" in note["basis"] and "GAP" in note["basis"]


def test_a_binding_limit_is_lifted():
    # h 10/s x D 4 s = 40 wanted, limit 8: the Necrotic ones sit beside a rebuilt stack
    factor, note = models.acidic_necrotic_model(1.0, 10.0, 8.0, 4.0, 800.0)
    assert factor > 3.0 and note["label"].startswith("Acidic Concoction (1.0)")


def test_no_throws_or_no_poison_is_x1():
    assert models.acidic_necrotic_model(0.0, 2.0, 8.0, 4.0, 800.0)[0] == 1.0
    assert models.acidic_necrotic_model(1.0, 0.0, 8.0, 4.0, 800.0)[0] == 1.0
