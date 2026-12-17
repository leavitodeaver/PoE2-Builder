"""R10 GEMR15: Dagger Stab's Ambush, both weapons hit separately with 30% less (r10_gemr1.DUAL_AMBUSH_STAT's note)."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import r10_gemr1 as g


def test_ambush_dual_factor():
    assert g.ambush_dual_factor(-30, True) == pytest.approx(1.4)
    assert g.ambush_dual_factor(-30, False) == 1.0
    assert g.ambush_dual_factor(0, True) == 1.0


def _build(pct, offhand):
    def call(what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Dagger Stab", "levelStats": {g.DUAL_AMBUSH_STAT: pct} if pct else {}}]}
        return {"OffHand.AverageHit": offhand}
    return SimpleNamespace(call=call)


def test_ambush_dual(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    factor, how = g.ambush_dual(_build(-30, 100.0), "Dagger Stab", {})
    assert factor == pytest.approx(1.4) and "both weapons" in how
    assert g.ambush_dual(_build(-30, 0.0), "Dagger Stab", {})[0] == 1.0  # (not dual wielding)
    assert g.ambush_dual(_build(0, 100.0), "Viper Strike", {}) == (1.0, "")  # (no such stat)
    # (PoB's levelStats leave constantStats out: Dagger Stab reads DUAL_AMBUSH_CONSTANT, POE2T31286)
    assert g.ambush_dual(_build(0, 100.0), "Dagger Stab", {})[0] == pytest.approx(1.4)
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.ambush_dual(_build(-30, 100.0), "Dagger Stab", {}) == (1.0, "")
