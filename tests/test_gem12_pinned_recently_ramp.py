"""R10 GEM12 (AUDIT97 A67-325): "Pinned the boss recently" takes the Pinned box's fight ramp (both read the same Pinned
share; before, a fight ending before the first Pin read Pinned 0% and Pinned-recently at its steady share)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import fight_ramp as fr, models as M

PINNER = {"Speed": 7.54, "HitChance": 100, "PinBuildupAvg": 0.5}


def test_pinned_recently_is_ramped_like_pinned(monkeypatch):
    assert fr.IMMOBILISE_BOXES["conditionPinnedEnemyRecently"] == fr.IMMOBILISE_BOXES["conditionEnemyPinned"] == "Pin"
    steady, how = M.immobilised_share(PINNER, "Pin")
    assert steady > 0 and how
    first = fr.first_fill(PINNER, "Pin")
    monkeypatch.setattr(fr, "ON", True)
    monkeypatch.setattr(fr, "real_fight", lambda build: (first * 0.9, "a fight shorter than the first bar"))
    owner = SimpleNamespace(build=SimpleNamespace(), alt_uptimes={})
    found = {v: (True, "steady") for v in ("conditionEnemyPinned", "conditionPinnedEnemyRecently")}
    uptimes = {v: steady for v in found}
    out = fr.ramp_boxes(owner, dict(PINNER), found, uptimes, [])
    assert out["conditionEnemyPinned"] == out["conditionPinnedEnemyRecently"] == pytest.approx(0.0)
    assert "over the real fight" in found["conditionPinnedEnemyRecently"][1]
