"""SEARCHB47 row 1: a support what-if of a main skill its Mana holds back is read at the pace THAT support would let it
pay (state.CAPPED_WHATIF), so a support that lifts the cut is seen and one that costs more isn't over-read. No PoB."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import state
from builder.search.state import Build, cap_factor


def stats(dps, cost, regen, life_cost=0.0, life_regen=0.0):
    return {"CombinedDPS": dps, "ManaPerSecondCost": cost, "ManaRegenRecovery": regen,
            "LifePerSecondCost": life_cost, "LifeRegenRecovery": life_regen}


def build(now, cut):
    self = Build.__new__(Build)
    self.stats, self.mana_cap_scale = now, cut
    self.objective = SimpleNamespace(goal=SimpleNamespace(value="boss"), value=lambda s: s["CombinedDPS"])
    return self


def test_the_share_a_case_pays():
    now = stats(100, 100.0, 15.0)
    assert cap_factor(0.2, now, now) == pytest.approx(1.0)  # (nothing changed: the cut held now, start pool and all)
    assert cap_factor(0.2, now, stats(100, 50.0, 15.0)) == pytest.approx((0.30 + 0.05) / 0.2)  # half the cost
    assert cap_factor(0.2, now, stats(130, 130.0, 15.0)) < 1.0  # it costs more: a slower pace
    # its cost paid with Life: the Life pool's share, not Mana's
    assert cap_factor(0.2, now, stats(100, 0.0, 15.0, 100.0, 60.0)) == pytest.approx(0.65 / 0.2)
    assert cap_factor(0.2, now, stats(100, 0.0, 15.0)) == pytest.approx(1.0 / 0.2)  # never past its full pace
    # a cut the costs a second don't explain is left alone
    assert cap_factor(0.2, stats(100, 10.0, 15.0), stats(100, 5.0, 15.0)) == 1.0


def test_capped_cases_are_reordered_and_uncapped_ones_left_alone(monkeypatch):
    now = stats(100, 100.0, 20.0)
    dearer, cheaper = stats(130, 140.0, 20.0), stats(100, 50.0, 20.0)
    cases = [(math.log1p(s["CombinedDPS"]) - 3.0, s) for s in (dearer, cheaper)]
    held = build(now, 0.2)._uncapped(cases)
    assert cases[0][0] > cases[1][0] and held[1][0] > held[0][0]
    assert held[1][0] == pytest.approx(math.log1p(200) - 3.0) and held[0][0] < math.log1p(100) - 3.0
    assert [s for _, s in held] == [dearer, cheaper]
    assert build(now, 1.0)._uncapped(cases) is cases
    assert build(now, 0.0)._uncapped(cases) is cases  # (nothing to scale: COST_CAP_GAP's slope)
    monkeypatch.setattr(state, "CAPPED_WHATIF", False)
    assert build(now, 0.2)._uncapped(cases) is cases
