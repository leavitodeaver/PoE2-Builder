"""PBEXPORT7 (BUILDTEST11 F40): over the 1.0 overlay PoB's own Elemental Discharge entry comes out of Full DPS.

The overlay's TriggeredElementalDischargePlayer (data/pob-data-1_0/game-27353744 sup_int.lua) scores plain
spell_{min,max}imum_base_*_damage with no Consumed gate, so PoB counted it nonstop beside our trigger-rate model
(bt23: 81,189 of 88,187, ~x10). On PoB's 0.5 data the damage is gated on the Consumed boxes: nothing to cut."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models


class FakeBuild:
    def __init__(self, total, groups):
        self.total, self._groups, self.calls = total, groups, []
        self.entry = total
        self.objective = SimpleNamespace(press_scales={}, entry_scales={})

    def groups(self):
        return self._groups

    def call(self, name, **kw):
        self.calls.append((name, kw))
        if name == "useRates":
            return {"rates": [{"TotalDPS": self.total, "cooldown": 1.0}]}
        if name == "stats":
            return {"SkillDPS": [{"name": models.DISCHARGE_SKILL, "dps": self.entry, "count": 1}]}
        return {}


def _group(full=True, skills=("Arc", models.DISCHARGE_SKILL)):
    return {"index": 3, "enabled": True, "fullDPS": full, "skills": [{"name": s} for s in skills], "gems": []}


@pytest.fixture
def overlay(monkeypatch):
    monkeypatch.setattr(models, "POB_DATA_05", False)


def test_overlay_cuts_pobs_ungated_entry_read_with_the_boxes_off(overlay):
    build = FakeBuild(81189.0, [_group()])
    (note,) = assumptions.discharge_entry_cut(build, build.groups()[0], 2)
    assert note["entry_cut"] == {models.DISCHARGE_SKILL: 81189.0}
    assert "F40" in note["basis"]
    name, kw = next(c for c in build.calls if c[0] == "useRates")
    assert "config" not in kw  # (the build's own boxes, off: what PoB's Full DPS counts)


def test_no_cut_on_05_data_or_outside_full_dps_or_when_pob_reads_0(monkeypatch):
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert assumptions.discharge_entry_cut(FakeBuild(81189.0, [_group()]), _group(), 2) == []
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert assumptions.discharge_entry_cut(FakeBuild(81189.0, [_group(False)]), _group(False), 2) == []
    assert assumptions.discharge_entry_cut(FakeBuild(0.0, [_group()]), _group(), 2) == []


def test_unused_parent_leaves_nothing_to_cut(overlay):
    build = FakeBuild(81189.0, [_group()])
    build.objective.press_scales = {"Arc": 0.0}  # (child_entry_cuts already took the whole entry)
    assert assumptions.discharge_entry_cut(build, build.groups()[0], 2) == []


def test_discharge_alone_still_cuts_pobs_entry(overlay, monkeypatch):
    monkeypatch.setattr(models, "ailment_up_of", lambda build: ({}, ""))
    build = FakeBuild(500.0, [_group(skills=(models.DISCHARGE_SKILL,))])
    dps, notes = assumptions.elemental_discharge(build, None)
    assert dps == 0.0 and [n["entry_cut"] for n in notes] == [{models.DISCHARGE_SKILL: 500.0}]


def test_cut_never_passes_pobs_own_entry(overlay):
    build = FakeBuild(100085.9, [_group()])
    build.entry = 83288.3  # (bt23 POE2T20318: useRates' TotalDPS read above the SkillDPS entry)
    (note,) = assumptions.discharge_entry_cut(build, build.groups()[0], 2)
    assert note["entry_cut"] == {models.DISCHARGE_SKILL: 83288.3}
