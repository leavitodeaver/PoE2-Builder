"""GEMR34 (AUDIT106 A67-460, an OVERCOUNT under a Full DPS objective): once r10_gemr1.slicing_winds scores the wind
waves (GEMR33 79331083e), PoB's own hidden "Wind Wave" entry (SlicingWindsShockwavePlayer) left in Full DPS counted
them a second time. Assumptions now cuts it whenever the model reads the group (0 included), as Greatwolf's Bane's
beams. Real PoB POE2T34601 (Sword Slash + Slicing Winds in Full DPS, the score on Full DPS, ROLES7's fed ring): the
Wind Wave entry scale 0.068 -> 0, weighed DPS 103.98 -> 102.86 (x0.989). Pure: a stand-in build."""
from __future__ import annotations

import inspect

import pytest

from builder.search import assumptions, models, r10_gemr1


class EntryBuild:
    def __init__(self, groups, totals, entries):
        self._groups, self.totals, self.entries = groups, totals, entries

    def groups(self):
        return self._groups

    def call(self, name, **kw):
        if name == "useRates":
            return {"rates": [{"TotalDPS": self.totals[(i, a)]} for i, a in zip(kw["indices"], kw["actives"])]}
        if name == "stats":
            return {"SkillDPS": self.entries}
        return {}


@pytest.fixture(autouse=True)
def _overlay(monkeypatch):
    monkeypatch.setattr(models, "POB_DATA_05", False)
    monkeypatch.setattr(assumptions, "_child_left", lambda build, group: 1.0)


def test_the_slicing_winds_groups_wind_wave_entry_is_the_one_cut():
    groups = [{"index": 2, "enabled": True, "fullDPS": True,
               "skills": [{"name": r10_gemr1.SLICING_WINDS}, {"name": r10_gemr1.WIND_WAVE}],
               "gems": [{"name": r10_gemr1.SLICING_WINDS}]}]
    build = EntryBuild(groups, {(2, 2): 16.48}, [{"name": "Wind Wave", "dps": 16.48, "count": 1}])
    assert assumptions.owned_entry_cuts(build, r10_gemr1.SLICING_WINDS, r10_gemr1.WIND_WAVE) == {
        "Wind Wave": pytest.approx(16.48)}


def test_the_cut_follows_the_wave_model_in_assumptions():
    src = inspect.getsource(assumptions)
    at = src.index("gemr5_sm.slicing_winds(build, main, stats)")
    assert "owned_entry_cuts(build, gemr5_sm.SLICING_WINDS, gemr5_sm.WIND_WAVE)" in src[at:at + 1200]
