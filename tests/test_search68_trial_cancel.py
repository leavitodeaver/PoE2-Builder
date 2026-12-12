"""SEARCH68 (AUDIT63 A63-6 on 66daa86a; SEARCH67's half-made fix): a cancel inside an item trial's settle raised Cancelled
again in _after_item_trials' own settle (a cancelled task's report raises at every later evaluation), so the build was
left HALF-SETTLED in a trial state, which a later `except Cancelled: pass` would deliver. Now the snapshot comes back
quietly (state.quiet_build: report and stop time held off) before the exception goes on, also when the cancel lands in
the close-call trials' FIRST trial (tried == 0 before). Pure: the stand-in engine of test_search65_item_trial_settle."""
from builder.pob.pool import Cancelled
from builder import clock
from builder.search import state
from tests.test_search65_item_trial_settle import _build

HALF = -0.3  # (a settle cut halfway: the models half re-applied)


def _cancelling(b, engine):
    """A settle that gets halfway, then the cancelled task's report raises; restore must run quietly."""
    def report(progress):
        raise Cancelled("cancelled")

    def gem_settle():
        engine.m = HALF
        if b.report is not None:
            report(None)
        engine.m = 0.0

    real_restore = b.restore

    def restore(snap):
        assert b.report is None and b.stop_at is None, "a put-back after a cancel must not report"
        real_restore(snap)

    b.report, b.stop_at, b.gem_settle, b.restore = report, None, gem_settle, restore


def test_a_cancel_mid_trial_leaves_the_settled_snapshot(monkeypatch):
    b, engine = _build(monkeypatch)
    settled = b.score
    _cancelling(b, engine)
    try:
        b._rescore_model_items([{"slot": "Flask 1", "raw": "Opportunity"}], [(0.0, {})])
        raise AssertionError("the cancel must go on")
    except Cancelled:
        pass
    assert engine.item == "Ultimate Life Flask" and engine.m == 0.0  # (not left half-settled at HALF)
    assert b.score == settled and b.item_rescore_restores == 1
    assert b.report is not None  # (the report is back for the caller)


def test_a_cancel_in_the_first_close_call_trial_still_restores(monkeypatch):
    b, engine = _build(monkeypatch)
    settled = b.score
    _cancelling(b, engine)
    b.started, b.close_seconds, b.close_rescored, b.stopped = clock.now() - 10_000, 0.0, 0, False
    try:
        b._rescore_close_calls([{"slot": "Flask 1", "raw": "Opportunity"}], [(settled, {})], set())
        raise AssertionError("the cancel must go on")
    except Cancelled:
        pass
    assert engine.item == "Ultimate Life Flask" and engine.m == 0.0
    assert b.score == settled


def test_quiet_build_puts_report_and_stop_time_back_after_an_error():
    class B:
        report, stop_at = "r", 5.0

    b = B()
    seen = []
    try:
        state.quiet_build(b, lambda: seen.append((b.report, b.stop_at)) or (_ for _ in ()).throw(ValueError()))
    except ValueError:
        pass
    assert seen == [(None, None)] and (b.report, b.stop_at) == ("r", 5.0)
