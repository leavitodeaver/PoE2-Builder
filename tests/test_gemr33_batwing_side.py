"""GEMR33 (the manager 18 Dec 09:22 item 2): Batwing Brume beside another main skill: its Full DPS entry gets the storm
factor (Objective.entry_scales), at its own use rate (conditions.skill_use_rate: its cooldown), never as the main."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import models, r10_gemr1


def _build(full=True, side_full=True, main_index=1):
    groups = [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": "Earthrend"}]},
              {"index": 2, "enabled": True, "fullDPS": side_full, "skills": [{"name": "Batwing Brume"}]}]

    def call(what, **k):
        if what == "useRates":
            return {"rates": [{"name": "Batwing Brume", "speed": 0.2, "cooldown": 5.0, "duration": 12.0}]}
        if what == "setRates":
            return {"sets": [{"AreaOfEffectRadius": 22}]}
        return {}
    return SimpleNamespace(call=call, groups=lambda: groups, main_group=lambda: groups[main_index - 1],
                           objective=SimpleNamespace(full=full, entry_scales={}), ctx=SimpleNamespace(request=None),
                           boss_held=None)


def test_side_entry_scaled(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(models, "storm_stay", lambda boss, radius, duration: (0.5, 0.5, "test stay"))
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    monkeypatch.setattr(r10_gemr1, "stealth_entries_all", lambda build, stats: (0.0, []))
    from builder.search import conditions
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (0.2, "its 5.00 s cooldown", False))
    b = _build()
    notes = r10_gemr1.batwing_side(b, SimpleNamespace(name="Earthrend"), {})
    want = 1.0 * 0.5 / 0.33 / 0.2  # 0.2 x 12 = 2.4 -> 2 storms up, one hitting the boss (A67-452), half the time
    assert b.objective.entry_scales["Batwing Brume"] == pytest.approx(want)
    assert notes and notes[0]["entry"] == r10_gemr1.BATWING_ENTRY and "Evasion" in notes[0]["basis"]
    # not in Full DPS, the score not reading Full DPS, banned, or Batwing Brume is the main group: nothing
    for b2, forbid in ((_build(side_full=False), ()), (_build(full=False), ()), (_build(), {r10_gemr1.BATWING_ENTRY}),
                       (_build(main_index=2), ())):
        assert r10_gemr1.batwing_side(b2, None, {}, forbid) == [] and b2.objective.entry_scales == {}
