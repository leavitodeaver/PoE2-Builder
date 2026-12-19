"""PERF187 row 1 (the manager 18 Dec 14:30): the finish pass that always runs after the fills is reserved from THIS
build's own step times in the same finish (inner.own_rows / own_pass_seconds), not only the costs file's reading."""
from builder.search import inner

# (POE2T32793's finalize trace, PERF186's gate tip seed 2: [label, score, task clock s, wall s, evaluations])
T32793 = [["loaded", 5.24, 0.5, 0.5, 0], ["full dps", 5.15, 28.2, 28.2, 0], ["weighed", 5.15, 35.7, 35.7, 0],
          ["light supports (4 group(s), 3 socket(s) filled)", 5.75, 288.5, 288.5, 2425],
          ["play", 5.83, 295.2, 295.2, 2425], ["resolve", 5.83, 301.2, 301.2, 2425],
          ["press rates", 5.83, 304.4, 304.4, 2425],
          ["granted presses (cut at its window: what it found kept)", 5.83, 319.1, 319.1, 2425],
          ["uptimes", 5.83, 334.3, 334.3, 2425], ["choices (unchanged)", 5.83, 377.3, 377.3, 2425]]


def test_own_rows_reads_each_pass_step_since_the_row_before_it():
    rows = inner.own_rows(T32793)
    assert set(rows) == set(inner.OWN_PASS_ROWS)
    assert abs(rows["play"] - 6.7) < 1e-6 and abs(rows["granted presses"] - 14.7) < 1e-6
    assert abs(rows["choices"] - 43.0) < 1e-6


def test_the_own_estimate_is_the_rows_plus_choices_again_times_the_margin():
    rows = inner.own_rows(T32793)
    want = inner.OWN_PASS_MARGIN * (88.8 + 43.0)
    assert abs(inner.own_pass_seconds(rows) - want) < 1e-6
    # (the costs file's ~77 s reading for run1 on 3 workers: the build's own reading is the larger)
    assert inner.own_pass_seconds(rows) > 77.0


def test_no_rows_reads_zero_so_the_file_reading_stands():
    assert inner.own_pass_seconds({}) == 0.0
    assert inner.own_rows([["loaded", 1.0, 0.5, 0.5, 0]]) == {}


def test_a_granted_step_with_no_row_falls_into_the_next_rows_seconds():
    trace = [["choices", 1.0, 10.0, 10.0, 0], ["play", 1.0, 12.0, 12.0, 0], ["uptimes", 1.0, 30.0, 30.0, 0]]
    rows = inner.own_rows(trace)
    assert rows == {"choices": 10.0, "play": 2.0, "uptimes": 18.0}


def test_own_clock_adds_each_calls_seconds_and_returns_its_answer(monkeypatch):
    """(POE2T33782: reading rows charged ROLES5's row-less charm advice, 79.5 s, to "play"; the calls are timed now)"""
    ticks = iter([10.0, 12.5, 20.0, 21.0])
    monkeypatch.setattr(inner.clock, "now", lambda: next(ticks))
    seen: dict = {}
    assert inner.own_clock(seen, "uptimes", lambda: "a") == "a"
    assert inner.own_clock(seen, "uptimes", lambda: None) is None
    assert seen == {"uptimes": 3.5}


def test_finalize_times_the_pass_sub_steps_with_own_clock():
    import inspect

    src = inspect.getsource(inner.finalize_task)
    for name in ("play", "resolve", "press rates", "granted presses", "uptimes", "choices"):
        assert f'own_clock(seen, "{name}"' in src
    assert "pass_rows = dict(seen) if OWN_PASS else {}" in src
