"""SEARCHB33, AUDIT92 A67-270 (an OVERCOUNT): the cost cap is a DPS MORE line on the MAIN skill only, so the main
group's triggered children kept PoB's full rate. child_entry_cuts cuts each child of the capped main by the cap PoB holds
(main_use_cut), the smaller of it and the Ward share where both read. Pure (ROLES1's CutBuild)."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import assumptions
from tests.test_roles1_cuts import CutBuild


def cuts_for(cut, of=("Sandblast", 1), ward=None, scales=None, rated=None):
    got = {}
    build = CutBuild(scales or {})
    build.main_cost_cut, build.main_cost_cut_of = cut, of
    build.ward_sustain = ward or {}
    me = SimpleNamespace(build=build, cut_entries=lambda c, side=False: got.update(c))
    notes = assumptions.Assumptions.child_entry_cuts(me, rated)
    return got, notes


def test_a_capped_mains_children_follow_its_cap():
    got, notes = cuts_for(0.3, rated={"Concussive Runes"})
    assert abs(got["Flesh Chunks"] - 4209.0 * 0.7) < 1e-6
    assert "Concussive Runes" not in got  # (its model rates it from the main's real uses: not cut twice)
    assert "30.0% as often" in notes[0]["value"] and "cost cap" in notes[0]["value"]


def test_no_cap_or_another_skill_capped_leaves_them():
    assert cuts_for(None)[0] == {}
    assert cuts_for(1.0)[0] == {}
    assert cuts_for(0.3, of=("Fireball", 2))[0] == {}  # (the cap is on another skill)
    assert cuts_for(0.3, of=("Sandblast", 4))[0] == {}  # (the same name in another group)


def test_the_ward_share_is_not_multiplied_in():
    got, _ = cuts_for(0.5, ward={"Sandblast": 1, "_share": 0.4})
    assert abs(got["Flesh Chunks"] - 4209.0 * 0.6) < 1e-6  # (the smaller, 0.4: not 0.5 x 0.4)
    got, _ = cuts_for(0.3, ward={"Sandblast": 1, "_share": 0.8})
    assert abs(got["Flesh Chunks"] - 4209.0 * 0.7) < 1e-6


def test_press_zero_still_cuts_wholly_and_the_switch_restores(monkeypatch):
    got, _ = cuts_for(0.3, scales={"Sandblast": 0.0})
    assert got == {"Flesh Chunks": 4209.0, "Concussive Runes": 11229.0}
    monkeypatch.setattr(assumptions, "MAIN_CAP_CHILD_CUT", False)
    assert cuts_for(0.3)[0] == {}
