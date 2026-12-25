"""SEARCHB51 (AUDIT112's A67-588): a finish that runs on past the time asked is said in one plain sentence (run.late_finish)."""
from types import SimpleNamespace

import pytest

from builder.search.run import BUSY_TOLD, FILL_ROWS, LATE_TOLD, Run, busy_note, late_finish

# finalize's rows: [label, score, work s, wall s, evaluations], the seconds since the finish began
ROWS = [["loaded", 1.0, 1.0, 2.0, 1], ["bare supports (Ice Shot, 0 socket(s) still open, 40 s)", 1.0, 30.0, 42.0, 90],
        ["play guide + export", 1.0, 34.0, 50.0, 95]]


def test_the_sentence_and_its_reason():
    assert late_finish(40.0, ROWS) == "Finishing took 40 s longer than you asked, to fill empty slots, supports and passives."
    assert late_finish(41.0, ROWS) == "Finishing took 41 s longer than you asked."  # (the fills don't explain all of it)
    assert late_finish(30.0, [ROWS[0], ["reapply check", 1.0, 40.0, 60.0, 9]]) == "Finishing took 30 s longer than you asked."


@pytest.mark.parametrize("late", [-100.0, 0.0, LATE_TOLD - 0.1])
def test_a_finish_in_time_says_nothing(late):
    assert late_finish(late, ROWS) is None


@pytest.mark.parametrize("trace", [None, [], [["a short row"]], ["text"]])
def test_a_finish_without_its_rows_gives_no_reason(trace):
    assert late_finish(12.0, trace) == "Finishing took 12 s longer than you asked."


@pytest.mark.parametrize("busy, reason", [(None, True), (BUSY_TOLD - 0.1, True), (BUSY_TOLD, False), (40.0, False)])
def test_a_busy_pc_is_the_only_reason_given(busy, reason):
    """(AUDIT112, A67-660) the busy note says why already"""
    assert late_finish(40.0, ROWS, busy).endswith("passives." if reason else "than you asked.")
    assert (busy_note({"busy_seconds": busy}) is None) is reason
    run = SimpleNamespace(cpu_clock=False, should_cancel=lambda: False, remaining=lambda: -40.0, result=lambda final, problems: {})
    assert Run.delivered(run, {"finalize_trace": ROWS, "busy_seconds": busy}, [])["late_finish"] == late_finish(40.0, ROWS, busy)


def test_every_row_it_looks_for_is_one_the_finish_writes():
    from pathlib import Path

    from builder.search import inner

    text = Path(inner.__file__).read_text(encoding="utf-8")
    for name in FILL_ROWS:
        assert f'["{name}' in text or f'[f"{name}' in text or f'label="{name}"' in text, name


def test_only_a_run_that_ended_by_itself_says_it():
    def said(late=40.0, **more):
        run = SimpleNamespace(**{"cpu_clock": False, "should_cancel": lambda: False, "remaining": lambda: -late,
                                 "result": lambda final, problems: {"feasible": True}, **more})
        return Run.delivered(run, {"finalize_trace": ROWS}, []).get("late_finish")

    assert said().startswith("Finishing took 40 s longer") and said(late=-3.0) is None
    assert said(should_cancel=lambda: True) is None and said(cpu_clock=True) is None
