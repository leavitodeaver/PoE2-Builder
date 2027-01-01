"""(FIX5) Three small overcounts: Dismember's chunks (U607), Silks of Veneration's base (U704), Lunar Blessing's howl (U709)."""
from __future__ import annotations

import pytest

from builder.search import r10_gemr1


def test_one_chunk_of_a_throw_hits_the_boss(monkeypatch):
    assert r10_gemr1.dismember_throw(0.64) == pytest.approx(0.983, abs=1e-3)
    assert r10_gemr1.dismember_throw(1.0) == 1.0 and r10_gemr1.dismember_throw(0.0) == 0.0
    assert r10_gemr1.dismember_model(5.0, 10.0, 100.0, 1.0) == pytest.approx((50.0, 2.0))
    monkeypatch.setattr(r10_gemr1, "DISMEMBER_ONE_HIT", False)
    assert r10_gemr1.dismember_model(5.0, 10.0, 100.0, 1.0) == pytest.approx((200.0, 2.0))
