"""SEARCHB33 (the manager 18 Dec 04:30, from MECHR35): a clear-only added source. A model's credit that pays only while
clearing map packs (From the Ashes' Ignite spreading through the pack) goes on its note under
objective.CLEAR_ADDED_NOTE; Assumptions.models pops it into Objective.set_clear_added; Objective.clear_damage adds it
and dps() (the boss / per-monster DPS row) never does. Pure."""
from __future__ import annotations

import pytest

from builder.search import inner, objective
from builder.request.schema import Objective as Goal


def _objective(goal=Goal.MAPPING):
    obj = objective.Objective.__new__(objective.Objective)
    obj.base_full, obj.extra, obj.whole_scales = False, False, {}
    obj.life_factor, obj.uptime_factor, obj.added_dps = 1.0, 1.0, 0.0
    obj.press_scales, obj.entry_scales, obj.cull_scale = {}, {}, 1.0
    obj.press_busy = obj.glory_busy = obj.upkeep_busy = 0.0
    obj.main_entry_scale = lambda: 1.0
    obj.goal = goal
    return obj


STATS = {"CombinedDPS": 1000.0, objective.ADDED_FIELD: 50.0}


def test_the_clear_adds_it_and_the_boss_dps_does_not():
    obj = _objective()
    boss, clear = obj.dps(STATS), obj.clear_damage(STATS)
    obj.set_clear_added({"Ignite spreads through the pack (mapping)*": 300.0})
    assert obj.dps(STATS) == pytest.approx(boss)  # (the per-monster / boss DPS row: unchanged)
    assert obj.clear_damage(STATS) == pytest.approx(clear + 300.0)
    obj.life_factor, obj.uptime_factor = 0.8, 0.5  # (scaled as the other added sources)
    assert obj.clear_damage(STATS) == pytest.approx((1000.0 + 50.0 + 300.0) * 0.4)


def test_a_mapping_score_rises_and_a_boss_score_does_not():
    mapping, boss = _objective(Goal.MAPPING), _objective(Goal.BOSS)
    before = (mapping.value(STATS), boss.value(STATS))
    for obj in (mapping, boss):
        obj.set_clear_added({"spread": 300.0})
    assert mapping.value(STATS) > before[0]
    assert boss.value(STATS) == pytest.approx(before[1])
    assert mapping.clear(STATS)["clear_added"] == {"spread": 300.0}  # (named in the result's clear estimate)


def test_set_keeps_positive_parts_and_a_resolve_with_none_clears_it():
    obj = _objective()
    obj.set_clear_added({"a": 10.0, "b": 0.0, "c": -5.0})
    assert obj.clear_added == {"a": 10.0} and obj.clear_added_dps() == pytest.approx(10.0)
    obj.set_clear_added({})
    assert obj.clear_added == {} and obj.clear_added_dps() == 0.0
    assert "clear_added" not in obj.clear(STATS)


def test_an_old_objective_without_the_field_reads_zero():
    obj = _objective()  # (a copy made before the field: no attribute)
    assert not hasattr(obj, "clear_added")
    assert obj.clear_damage(STATS) == pytest.approx(1050.0)


def test_pop_takes_the_key_off_the_note_and_keeps_the_row():
    notes = [{"label": "Ignite spreads through the pack (mapping)*", "value": "+28 DPS a target (clear)",
              objective.CLEAR_ADDED_NOTE: 28.0},
             {"label": "other", "value": 1},
             {"label": "Ignite spreads through the pack (mapping)*", objective.CLEAR_ADDED_NOTE: 2.0},
             "not a dict"]
    out = objective.pop_clear_added(notes)
    assert out == {"Ignite spreads through the pack (mapping)*": 30.0}
    assert all(objective.CLEAR_ADDED_NOTE not in n for n in notes if isinstance(n, dict))
    assert notes[0]["value"] == "+28 DPS a target (clear)"
    assert objective.pop_clear_added(None) == {}


def test_a_worker_hand_over_carries_it():
    assert "clear_added" in inner.Search.SCORING_FIELDS
