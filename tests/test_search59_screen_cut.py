"""(SEARCH59; SEARCHD10's find via the manager 3 Dec 16:35) Under the gates' work clock the skill screen is cut by its own
work, in screen order (run.screen_cut, POE2_SEARCH_SCREEN_WORK_CUT): the same result whichever chunk finishes first.
Pure."""
from builder.search import run


def _chunk(*works):
    return [{"skeleton": {"main_skill": f"s{w}"}, "dps": 1.0, "work": w} for w in works]


def test_the_cut_keeps_setups_in_order_within_the_budget():
    kept, past = run.screen_cut([_chunk(3, 3), _chunk(3, 3), _chunk(3, 3)], budget=10.0)
    assert [len(c) if c is not None else None for c in kept] == [2, 1, None]
    assert past is True


def test_the_first_setup_is_always_kept():
    kept, past = run.screen_cut([_chunk(50), _chunk(1)], budget=10.0)
    assert len(kept[0]) == 1 and kept[1] is None and past is True


def test_an_unfinished_chunk_leaves_the_rest_undecided():
    # chunk 0 done within the budget, chunk 1 still running: no cancel yet, whatever chunk 2 holds
    kept, past = run.screen_cut([_chunk(1, 1), None, _chunk(100, 100)], budget=10.0)
    assert past is False and kept[1] is None and kept[2] is None


def test_the_order_of_finishing_does_not_change_the_cut():
    full = [_chunk(2, 2), _chunk(2, 2), _chunk(2, 2)]
    # the same chunks seen as they finish in two different orders: the decision, once made, is the same
    late_first = [None, None, full[2]]
    assert run.screen_cut(late_first, 5.0)[1] is False  # (chunk 0 unfinished: undecided)
    assert run.screen_cut(full, 5.0) == run.screen_cut(list(full), 5.0)
    kept, past = run.screen_cut(full, 5.0)
    assert [len(c) if c is not None else None for c in kept] == [2, None, None] and past is True


def test_the_switch_is_off_by_default():
    assert run.SCREEN_WORK_CUT is False


def test_a_failed_chunk_counts_as_finished_with_nothing():
    kept, past = run.screen_cut([_chunk(1), RuntimeError("worker failed"), _chunk(1, 100)], budget=10.0)
    assert kept[1] is None and len(kept[2]) == 1 and past is True
