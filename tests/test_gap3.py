"""GAP3 (11 Dec 2026): fixes from GAP2's 1.0 code sweep (scratch/manager/r10/gaps10/gap2-27312575)."""
from __future__ import annotations

from builder.search import models


def test_pob_data_05_follows_the_overlay(monkeypatch):
    """The 0.5-PoB-data corrections apply only while no 1.0 overlay is active (else they'd apply twice)."""
    from builder.pob import data10

    monkeypatch.setattr(models, "POB_DATA_05", None)
    models._pob_data_05_auto.cache_clear()
    monkeypatch.setattr(data10, "active", lambda: True)
    assert models.pob_data_05() is False
    models._pob_data_05_auto.cache_clear()
    monkeypatch.setattr(data10, "active", lambda: False)
    assert models.pob_data_05() is True
    monkeypatch.setattr(models, "POB_DATA_05", False)  # a test's explicit choice wins
    assert models.pob_data_05() is False
    models._pob_data_05_auto.cache_clear()


def test_sniper_cooldown_not_scaled_twice_over_1_0_data(monkeypatch):
    """Gas Arrow: PoB's 0.5 6 s x 4/6 = 4 s; over the 1.0 overlay (already 4 s) no second scale."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert models.sniper_cooldown_scale() * 6.0 == 4.0
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.sniper_cooldown_scale() == 1.0
