"""(SEARCH73; SEARCHD14's Finding A, an OVERCOUNT in the ranking) A model that replaces PoB's flat rate for a triggered
damage skill cuts that skill's Full DPS entry (Objective.entry_scales) and adds its own DPS. When that skill is the MAIN
skill's calculated one (Magma Barrier's Magma Spray, Ancestral Cry's Volcanic Eruption), the main-skill score (outside
Full DPS: the probe stage, the main-DPS focus rounds, the screens) must cut it too, as Full DPS does. No engine needed."""

from __future__ import annotations

import pytest

from builder.search import objective as objective_mod
from builder.search.inner import Search
from builder.search.involvement import entry_rows
from builder.search.objective import Objective


def bare(main_entry=None, scales=None, added=0.0, full=False) -> Objective:
    o = Objective.__new__(Objective)
    o.base_full, o.extra = full, False
    o.added_dps, o.added_parts = added, {}
    o.entry_scales = dict(scales or {})
    o.press_scales, o.whole_scales = {}, {}
    o.cull_scale, o.life_factor, o.uptime_factor = 1.0, 1.0, 1.0
    o.press_busy = o.glory_busy = o.upkeep_busy = 0.0
    o.on_death = set()
    o.main_entry = main_entry
    return o


STATS = {"CombinedDPS": 2077.0}


def test_a_main_whose_own_entry_is_cut_scores_the_cut_outside_full_dps():
    # Magma Barrier: Magma Spray cut to 0 (PoB's flat rate out), the model's rate added: the main view is the model's
    o = bare("Magma Spray", {"Magma Spray": 0.0}, added=150.0)
    assert o.dps(STATS) == pytest.approx(150.0)
    # a partial cut (Ancestral Cry's Volcanic Eruption kept at 40% of PoB's rate)
    o = bare("Volcanic Eruption", {"Volcanic Eruption": 0.4})
    assert o.dps({"CombinedDPS": 147.0}) == pytest.approx(58.8)


def test_the_full_dps_branch_and_the_main_branch_agree_on_the_cut():
    o_main = bare("Magma Spray", {"Magma Spray": 0.25}, added=10.0)
    o_full = bare("Magma Spray", {"Magma Spray": 0.25}, added=10.0, full=True)
    full_stats = {"FullDPS": 2077.0, "CombinedDPS": 2077.0,
                  "SkillDPS": [{"name": "Magma Spray", "dps": 2077.0, "count": 1}]}
    assert o_main.dps(STATS) == pytest.approx(o_full.dps(full_stats)) == pytest.approx(2077 * 0.25 + 10)


def test_nothing_changes_without_a_cut_on_the_main_or_with_the_switch_off(monkeypatch):
    # a cut on another (side) entry leaves the main alone
    assert bare("Spark", {"Magma Spray": 0.0}).dps(STATS) == pytest.approx(2077.0)
    # no main name read: as before
    assert bare(None, {"Magma Spray": 0.0}).dps(STATS) == pytest.approx(2077.0)
    # an Objective made before the field (a restored state without it): as before
    o = bare(None, {"Magma Spray": 0.0})
    del o.main_entry
    assert o.dps(STATS) == pytest.approx(2077.0)
    monkeypatch.setenv(objective_mod.MAIN_ENTRY_CUT_SWITCH, "0")
    assert bare("Magma Spray", {"Magma Spray": 0.0}).dps(STATS) == pytest.approx(2077.0)


def test_clear_damage_and_the_source_rows_read_the_same_cut():
    o = bare("Magma Spray", {"Magma Spray": 0.0}, added=150.0)
    # (R10 MAP4 pass 15: the clear reads the model's added damage as dps() does, the manager 13 Dec 08:13; the main
    # entry's own cut is the same, 0)
    assert o.clear_damage(STATS) == pytest.approx(150.0) == pytest.approx(o.dps(STATS))
    o.added_dps = 0.0
    assert o.clear_damage(STATS) == pytest.approx(0.0)
    rows = entry_rows(o, STATS, {"Magma Spray model": 150.0}, "Magma Barrier", {})
    assert rows[0]["dps"] == pytest.approx(0.0)
    assert rows[1]["dps"] == pytest.approx(150.0)


def test_the_main_entry_is_carried_in_snapshots():
    assert "main_entry" in Search.SCORING_FIELDS


def test_a_full_dps_cut_to_nothing_reads_zero_not_a_float_residue():
    # (SEARCHD14's POE2T19000: 262.365 - 262.365 left ~3e-13, so Full DPS scored -43.70 where the main branch read -1e6)
    o = bare("Volcanic Steps", {"Volcanic Steps": 0.0, "Volcanic Eruption": 0.0}, full=True)
    stats = {"FullDPS": 262.36504756109, "CombinedDPS": 151.48494926159,
             "SkillDPS": [{"name": "Volcanic Steps", "dps": 151.48494926159, "count": 1},
                          {"name": "Volcanic Eruption", "dps": 110.8800982995, "count": 1}]}
    assert o.dps(stats) == 0.0
    o.penalty = lambda s: 43.7
    o.goal = objective_mod.Goal.BOSS
    assert o.score(stats) == pytest.approx(-objective_mod.NO_DAMAGE_OFFSET - 43.7)
    assert bare("Volcanic Steps", {"Volcanic Steps": 0.0}, full=False, added=0.0).dps({"CombinedDPS": 151.0}) == 0.0
    # a real small remainder still counts
    o = bare(None, {"Volcanic Eruption": 0.0}, full=True)
    assert o.dps(stats) == pytest.approx(151.48494926159)
