"""MECHC83 (MECH125's note): Conditions._bypass_skills reads the plain cooldown without the bypass INC PoB HOLDS (recorded
at install, conditions.bypass_installed), not the one Assumptions computed for the next install. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import conditions


def test_bypass_installed_sums_tagged_cooldown_mods():
    mods, _, inc = conditions.bypass_mods({"Infernal Cry": (0.1, "x", 0.5, 8.0)})
    assert conditions.bypass_installed(mods) == pytest.approx(inc)
    assert conditions.bypass_installed([{"name": "CooldownRecovery", "type": "INC", "value": 50, "skill": "A"}]) == {}
    assert conditions.bypass_installed(None) == {}


class _Build:
    def __init__(self, recovery, installed, computed):
        self.ctx = SimpleNamespace(gems={"Infernal Cry": {"description": "", "skillTypes": ["Warcry"]}})
        self.bypass_installed, self.bypass_inc, self._recovery = installed, computed, recovery

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Infernal Cry", "cooldown": 8.0, "cooldownRecovery": self._recovery}]}
        if what == "groups":
            return {"groups": [{"index": 1, "gems": [{"name": "Infernal Cry"}]}]}
        raise KeyError(what)


def test_plain_rate_uses_what_pob_holds(monkeypatch):
    monkeypatch.setattr(conditions, "bypass_kind", lambda name, desc: "Endurance")
    monkeypatch.setattr(conditions, "bypass_time_shared", lambda out, timing, *_: out)  # (MECH125's budget, not under test)
    me = SimpleNamespace(build=None)
    me._group_uses = lambda groups, names, rows: rows.update({1: {"castRate": 1.0}})
    # PoB holds +94% from the build and NO bypass yet; Assumptions has computed +200% for its next install
    me.build = _Build(1.94, {}, {"Infernal Cry": 200.0})
    name, cap, how, base = conditions.Conditions._bypass_skills(me, {"Infernal Cry": set()})["Endurance"][0]
    assert cap == pytest.approx(1.0 - 1.94 / 8.0) and "4.12 s cooldown" in how
    # once installed, PoB's recovery holds it and the same INC comes off
    me.build = _Build(3.94, {"Infernal Cry": 200.0}, {"Infernal Cry": 200.0})
    assert conditions.Conditions._bypass_skills(me, {"Infernal Cry": set()})["Endurance"][0][1] == pytest.approx(cap)
