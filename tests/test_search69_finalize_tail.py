"""SEARCH69 (COV78's bt01 F4 via the manager 9 Dec 05:37: a 600 s run took 948.5 s): the plan keeps finalize's untimed
tail back from the search (run.finalize_tail_seconds), while the polish's own window stays as it was. Pure."""
from builder.search.run import FINALIZE_TAIL_MAX, finalize_tail_seconds


def test_the_tail_is_a_share_of_the_run_capped():
    assert finalize_tail_seconds(600, on=True) == 108.0
    assert finalize_tail_seconds(3000, on=True) == FINALIZE_TAIL_MAX
    assert finalize_tail_seconds(600, on=False) == 0.0


def test_the_switch_reads_the_environment(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TAIL", "0")
    assert finalize_tail_seconds(600) == 0.0
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TAIL", "1")
    assert finalize_tail_seconds(600) == 108.0
    monkeypatch.delenv("POE2_SEARCH_FINALIZE_TAIL")  # (SEARCH73, launch: OFF by default, the 2b75d regression)
    assert finalize_tail_seconds(600) == 0.0


def test_the_reserve_holds_the_late_steps_caps(monkeypatch):
    """(SEARCH70; the manager 9 Dec 09:54) the gear late fill (min(60, polish)) and the late support fill (30) are kept
    back too; each switch off reserves nothing; FINALIZE_TAIL off keeps back neither."""
    from builder.search.run import late_steps_seconds

    for k in ("POE2_SEARCH_FINALIZE_TAIL", "POE2_SEARCH_LATE_FILL", "POE2_SEARCH_LATE_SUPPORT_FILL"):
        monkeypatch.delenv(k, raising=False)
    assert late_steps_seconds(60.0) == 0.0  # (SEARCH73, launch: FINALIZE_TAIL OFF by default)
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TAIL", "1")
    assert late_steps_seconds(60.0) == 90.0
    assert late_steps_seconds(20.0) == 30.0  # (20 + half of 20)
    monkeypatch.setenv("POE2_SEARCH_LATE_FILL", "0")
    assert late_steps_seconds(60.0) == 30.0
    monkeypatch.setenv("POE2_SEARCH_LATE_SUPPORT_FILL", "0")
    assert late_steps_seconds(60.0) == 0.0
    monkeypatch.delenv("POE2_SEARCH_LATE_FILL")
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TAIL", "0")
    assert late_steps_seconds(60.0) == 0.0
