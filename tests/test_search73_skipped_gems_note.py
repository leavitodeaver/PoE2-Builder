"""(SEARCH73; AUDIT74's A67-105) The gems Build._skip_unloadable left untried are named in the result: every task's and
finalize's counts merged into one note and the result's "skipped_gems"."""
from builder.search.state import merge_unloadable, unloadable_row


def test_no_skips_no_note():
    assert unloadable_row({}) is None
    assert merge_unloadable({}, None) == {}


def test_the_note_names_each_gem_and_why():
    merged = merge_unloadable(merge_unloadable({}, {"Abundant Remnants I": 2}), {"Abundant Remnants I": 1, "Made Up": 4})
    assert merged == {"Abundant Remnants I": 3, "Made Up": 4}
    note = unloadable_row(merged)
    assert "skipped: Abundant Remnants I (PoB can't load it yet: a 1.0 preview gem; 3 trial(s) left out)" in note
    assert "skipped: Made Up (PoB can't load it yet: not in this PoB; 4 trial(s) left out)" in note
    assert note.startswith("Gems never tried: ")


def test_run_result_wiring_is_present():
    import inspect

    from builder.search import inner, run
    src = inspect.getsource(run.Run.result)
    assert "unloadable_row" in src and "skipped_gems" in src
    assert "merge_unloadable(self.__dict__.setdefault(\"unloadable_gems\"" in inspect.getsource(run)
    assert inspect.getsource(inner).count('"unloadable_gems": dict(getattr(build, "unloadable_gems"') == 2
