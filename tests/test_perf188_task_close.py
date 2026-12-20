"""PERF188 row 1 (SEARCHB39's POE2T35041: one probe task's ascendancy step ran 127.65 s past its deadline, ~131 s came off
each focus round and neither ran): a round's close-out reading is its tasks' MEDIAN, and a focus round loses at most
run.TASK_CLOSE_SHARE of its seconds to it."""
from builder.search import run as run_module

TASK = ("builder.search.inner:optimize_task", {"seconds": 60.0})


def test_one_slow_task_does_not_set_the_rounds_close_out():
    # POE2T35041's probe round: walls 68.31 / 69.03 / 191.61 on 60 s asked
    raw = [{"wall": 68.31}, {"wall": 69.03}, {"wall": 191.61}]
    assert abs(run_module.task_close([TASK] * 3, raw, 0.0) - 9.03) < 1e-9
    # an even count: the middle two's mean; a failed task (no wall) is skipped
    raw = [{"wall": 62.0}, {"wall": 66.0}, RuntimeError("x"), {"wall": 70.0}, {"wall": 190.0}]
    assert abs(run_module.task_close([TASK] * 5, raw, 0.0) - 8.0) < 1e-9


def test_the_slowest_again_with_the_switch_off(monkeypatch):
    monkeypatch.setattr(run_module, "TASK_CLOSE_MEDIAN", False)
    raw = [{"wall": 68.31}, {"wall": 69.03}, {"wall": 191.61}]
    assert abs(run_module.task_close([TASK] * 3, raw, 0.0) - 131.61) < 1e-9


def test_a_focus_round_keeps_most_of_its_seconds_whatever_the_close_out():
    # POE2T35041's focus stage: ~189 s over 2 rounds, ~94.5 s each; the old cut left 5 s (the round didn't run)
    assert run_module.close_cut(131.61, 94.5) == run_module.TASK_CLOSE_SHARE * 94.5
    assert 94.5 - run_module.close_cut(131.61, 94.5) > 5
    # a small close-out is taken whole; a tiny round keeps PERF186's 5 s floor
    assert run_module.close_cut(9.0, 94.5) == 9.0
    assert run_module.close_cut(9.0, 6.0) == 1.0
    assert run_module.close_cut(0.0, 3.0) == 0.0


def test_the_focus_loop_reads_the_capped_cut():
    import inspect

    source = inspect.getsource(run_module)
    assert "seconds -= close_cut(getattr(self, \"task_close\", 0.0), seconds) if TASK_CLOSE else 0.0" in source
