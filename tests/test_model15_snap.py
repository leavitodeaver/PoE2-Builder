"""MODEL15 (GAP3; r10_mechc2's OPEN): Snap has no cooldown in 1.0 (line 930): where its group is a pressed side group its
Remnants come at the press model's rate (assumptions.snap_press_rate / with_snap_press), not one per 4 s."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions as A
from builder.search import models


class _Build:
    def __init__(self, main_index=1):
        self.ctx = SimpleNamespace(gems={}, all_gems={})
        self.objective = SimpleNamespace()
        self._main = {"index": main_index}

    def groups(self):
        return [{"index": 1, "enabled": True, "skills": [{"name": "Spark"}], "gems": []},
                {"index": 2, "enabled": True, "skills": [{"name": "Snap"}], "gems": [{"name": "Snap", "enabled": True}]}]

    def main_group(self):
        return self._main

    def call(self, what, **kw):
        assert what == "useRates" and kw["indices"] == [2] and kw["actives"] == [1]
        return {"rates": [{"name": "Snap", "index": 2, "speed": 1.33}]}


@pytest.fixture
def pressed(monkeypatch):
    monkeypatch.setattr(A, "pressed_group", lambda group, gems, granted=None: group["index"] == 2)
    monkeypatch.setattr(models, "press_group_rate", lambda row, pace=None, cap=None, chosen=None: (0.8, "chosen", "M"))


def test_1_0_snap_in_a_pressed_group_reads_its_press_rate(monkeypatch, pressed):
    monkeypatch.setenv("POE2_RULES", "1.0")
    present = A.with_snap_press(_Build(), {"Snap": {"name": "Snap", "group": 2, "cooldownRecovery": 1.0}})
    rate, how = present["Snap"][A.SNAP_PRESS]
    assert rate == pytest.approx(0.8) and "no cooldown in 1.0" in how
    supply, used = A.infusion_supply(present, [], {"FreezeActive": 1.0} if "FreezeActive" in A.SNAP_AILMENTS
                                     else dict.fromkeys(list(A.SNAP_AILMENTS)[:1], 1.0))
    assert sum(supply.values()) == pytest.approx(0.8)  # (not 0.25: one per 4 s)


def test_0_5_or_the_main_group_keeps_one_per_cooldown(monkeypatch, pressed):
    row = {"name": "Snap", "group": 2, "cooldownRecovery": 1.0}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert A.SNAP_PRESS not in A.with_snap_press(_Build(), {"Snap": row})["Snap"]
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert A.SNAP_PRESS not in A.with_snap_press(_Build(main_index=2), {"Snap": row})["Snap"]
    assert A.with_snap_press(_Build(), {"Spark": {"name": "Spark"}}) == {"Spark": {"name": "Spark"}}
