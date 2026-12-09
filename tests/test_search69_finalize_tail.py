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
    monkeypatch.delenv("POE2_SEARCH_FINALIZE_TAIL")
    assert finalize_tail_seconds(600) == 108.0
