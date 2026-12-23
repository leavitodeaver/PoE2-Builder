"""SEARCHB50 row 8 (FRESH1's D27): "a run never returns a build worse than the one it was given" compares the DPS the page
shows, the lower reading of a build that doesn't settle, not the higher one."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import run as run_module
from builder.search.run import Run, main_change_note, shown_dps


def built(dps: float, settles_at: float | None = None, **more) -> dict:
    drift = {} if settles_at is None else {"reapply_drift": {"after": [settles_at, dps]}}
    return {"dps": dps, "score": 1.0, "clear": 0.0, "deficits": [], **drift, **more}


def a_run(focus=None) -> Run:
    run = Run.__new__(Run)  # (no engine)
    run.notes, run.unfinished, run.best = [], [], None
    run.request = SimpleNamespace(objective="boss", focus=focus)
    return run


def test_the_shown_dps_is_the_lower_reading_only_when_the_build_does_not_settle():
    assert shown_dps(built(6000.0)) == 6000.0
    assert shown_dps(built(10000.0, 4000.0)) == 4000.0
    assert shown_dps(built(10000.0, 9999.0)) == 10000.0  # (within the headline's own share: settled)


def test_a_build_that_settles_lower_does_not_beat_the_start():
    run, start = a_run(), built(6000.0)
    kept = run.at_least_seed(built(10000.0, 4000.0), start)
    assert kept["dps"] == 6000.0
    assert run.floor_check["kept_seed"] and run.floor_check["searched_dps"] == 4000.0


def test_a_start_that_settles_lower_is_beaten_at_what_it_shows():
    run = a_run()
    better = run.at_least_seed(built(6000.0), built(10000.0, 4000.0))
    assert better["dps"] == 6000.0 and not run.floor_check["kept_seed"]
    assert "at 6,000 DPS instead of 4,000" in run.notes[-1] and "even at lower DPS" not in run.notes[-1]


def test_the_finished_builds_are_ordered_by_what_they_show():
    run = a_run()
    order = sorted([built(10000.0, 4000.0), built(6000.0)], key=run.finished_key)
    assert [shown_dps(b) for b in order] == [6000.0, 4000.0]


def test_the_main_skill_note_tells_the_shown_numbers():
    note = main_change_note(SimpleNamespace(origin=None, require=SimpleNamespace(skills=[])),
                            built(6000.0, skeleton={"main_skill": "Spark"}),
                            built(10000.0, 4000.0, skeleton={"main_skill": "Arc"}))
    assert "4,000" in note and "10,000" not in note


@pytest.mark.parametrize("switch", [True, False])
def test_with_the_headline_rule_off_the_delivered_number_is_compared_as_the_page_shows_it(monkeypatch, switch):
    monkeypatch.setattr(run_module, "UNSETTLED_HEADLINE", switch)
    assert a_run().goal_of(built(10000.0, 4000.0)) == (4000.0 if switch else 10000.0)
