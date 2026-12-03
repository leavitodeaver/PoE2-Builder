"""MECHB96: a side Grim Pillars' eruptions (RESEARCH84 R84-4 on a Full DPS copy), and a granted main's trigger rate
read under the mods its pass installs (Assumptions.regrant; MECHC86's POE2T0885 drift on 67daeb5342)."""
import pytest

from builder.search import assumptions, models


def test_a_side_pillars_copy_takes_the_mains_eruption_reading_on_its_own_group():
    copies = [{"group": 4, "scored": "Pillars", "made": 8, "field": 4.0, "erupt": 1.2, "at_boss": False, "where": ""}]
    mods, notes = models.side_grim_pillars_model(copies, 2.0, 1.0)
    want = 8 * models.pillar_eruption_share(4.0, 1.2, 1.0, 2.0)
    assert float(notes[0]["value"][1:]) == pytest.approx(want, abs=1e-3)
    assert len(mods) == 1 and mods[0]["group"] == 4 and mods[0]["skill"] == models.GRIM_PILLARS
    assert mods[0]["value"] == pytest.approx(100 * (want - 1), abs=0.01)
    basis = notes[0]["basis"]
    assert "R84-4" in basis and "one hit a cast when any reaches it" in basis and "all 8 spears" in basis


def test_each_side_copy_reads_its_own_numbers_and_an_explosion_copy_is_a_labelled_gap():
    copies = [
        {"group": 4, "scored": "Pillars", "made": 8, "field": 4.0, "erupt": 1.2, "at_boss": False, "where": ""},
        {"group": 5, "scored": "Pillars", "made": 10, "field": 5.0, "erupt": 1.5, "at_boss": False, "where": ""},
        {"group": 6, "scored": "Pillars", "made": 8, "field": 4.0, "erupt": 1.2, "at_boss": True,
         "where": "a support casts it at the target"},
        {"group": 7, "scored": "Explosion", "made": 8, "field": 4.0, "erupt": 1.2, "at_boss": False, "where": ""}]
    mods, notes = models.side_grim_pillars_model(copies, 3.0, 1.0)
    by_group = {m["group"]: m["value"] for m in mods}
    assert set(by_group) == {4, 5, 6}  # (the Explosion copy: no mod)
    assert by_group[5] == pytest.approx(100 * (10 * models.pillar_eruption_share(5.0, 1.5, 1.0, 3.0) - 1), abs=0.01)
    assert by_group[6] == pytest.approx(100 * (8 * models.pillar_eruption_share(4.0, 1.2, 1.0, 0.0) - 1), abs=0.01)
    gap = next(n for n in notes if "group 7" in n["label"])
    assert "not modelled" in gap["value"] and "GAP" in gap["basis"]
    # no distance read: the minion standoff stand-in, said
    _, far = models.side_grim_pillars_model(copies[:1], None, 1.0)
    assert "MINION_STANDOFF" in far[0]["basis"]
    # switched off by its ledger entry or the main's
    assert models.side_grim_pillars_model(copies, 3.0, 1.0, {models.GRIM_PILLARS_ENTRY}) == ([], [])
    assert models.side_grim_pillars_model(copies, 3.0, 1.0, {models.GRIM_PILLARS_SIDE_ENTRY}) == ([], [])


def test_same_mod_compares_numbers_within_a_tolerance():
    a = {"kind": "SkillData", "skill": "Lightning Bolt", "key": "triggerRate", "value": 2.4895, "group": 3}
    assert assumptions._same_mod(a, {**a, "value": 2.4895 * (1 + 1e-9)})
    assert not assumptions._same_mod(a, {**a, "value": 2.372})
    assert not assumptions._same_mod(a, {**a, "group": 4})
    assert not assumptions._same_mod(a, {k: v for k, v in a.items() if k != "group"})


class _Objective:
    fields = ["TotalDPS"]


class _Build:
    def __init__(self):
        self.objective = _Objective()
        self.installs = []

    def call(self, what, **kw):
        assert what == "setAssumptions"
        self.installs.append([dict(m) for m in kw["mods"]])
        return {}

    def _committed(self, _):
        pass


def _rate(value):
    return {"kind": "SkillData", "skill": "Lightning Bolt", "key": "triggerRate", "value": value, "group": 3}


def _regrant(reads):
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = _Build()
    old_note = {"label": "Lightning Bolt (the main skill) triggers a second*", "value": 2.372}
    other = {"kind": "Raw", "name": "Speed", "type": "INC", "value": -14.7}
    a.mods = [other, _rate(2.372)]
    a.active = [{"label": "something else"}, old_note]
    a.granted_pass = ("Lightning Bolt", ([_rate(2.372)], [old_note]))
    calls = iter(reads)
    a.granted_main = lambda name: ([_rate(v := next(calls))], [{**old_note, "value": v}])
    a.regrant()
    return a


def test_regrant_reads_the_granted_main_again_under_the_mods_just_installed():
    # (POE2T10964: 2.372 read under the charm-OFF pass's Speed; 2.4895 under the ON pass's own mods)
    a = _regrant([2.4895, 2.4895])
    assert a.mods[0]["name"] == "Speed" and a.mods[1]["value"] == 2.4895  # (in place; the others untouched)
    assert len(a.build.installs) == 1 and a.build.installs[0][1]["value"] == 2.4895
    assert a.active[1]["value"] == 2.4895 and a.active[0] == {"label": "something else"}
    assert a.granted_pass[1][0][0]["value"] == 2.4895


def test_regrant_leaves_a_settled_rate_alone_and_stops_after_its_rounds():
    a = _regrant([2.372])
    assert a.build.installs == [] and a.mods[1]["value"] == 2.372
    b = _regrant([2.40, 2.45, 2.47])  # (never settles: REGRANT_ROUNDS reinstalls at most)
    assert len(b.build.installs) == assumptions.Assumptions.REGRANT_ROUNDS
    assert b.mods[1]["value"] == 2.45


def test_regrant_keeps_the_pass_reading_when_its_mods_were_changed_after_the_model():
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = _Build()
    a.mods = [{**_rate(2.372), "copied": True}]
    a.active = []
    a.granted_pass = ("Lightning Bolt", ([_rate(2.372)], []))
    a.granted_main = lambda name: ([_rate(2.4895)], [])
    a.regrant()
    assert a.build.installs == [] and a.mods[0]["value"] == 2.372
    a.granted_pass = None
    a.regrant()  # (no granted main this pass: nothing)
    assert a.build.installs == []
