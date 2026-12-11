"""SEARCH65 (the manager 5 Dec 20:26; SEARCH64's evidence: finalize took 552-1,285 s of wall against a ~60 s plan):
POE2_SEARCH_FINALIZE_CLOCK puts the open-socket fill on finalize's own clock and runs reapply_drift's fresh score only
when asked. OFF is the old behaviour exactly; ON gives the same build wherever no window binds. Pure: no PoB."""
import inspect
from types import SimpleNamespace

from builder.search import gems, inner, run


def test_off_is_the_old_windows_exactly():
    for seconds in (0.0, 5.0, 37.5, 60.0, 61.0, 200.0):
        polish, fill = inner.finalize_windows(seconds, gems.FILL_SECONDS, on=False)
        assert polish == seconds
        assert fill == min(gems.FILL_SECONDS, inner.FILL_FINALIZE_RATIO * seconds)


def test_on_keeps_finalize_inside_its_own_seconds(monkeypatch):
    monkeypatch.setattr(inner, "FINALIZE_FILL_SHARE", 0.25)
    polish, fill = inner.finalize_windows(60.0, gems.FILL_SECONDS, on=True)
    assert (polish, fill) == (45.0, 15.0)
    assert polish + fill == 60.0  # (OFF: 60 + 90)
    assert inner.finalize_windows(0.0, gems.FILL_SECONDS, on=True) == (0.0, 0.0)


def test_the_switch_is_off_by_default_and_the_fresh_score_runs():
    assert inner.FINALIZE_CLOCK is False or __import__("os").environ.get("POE2_SEARCH_FINALIZE_CLOCK") == "1"
    assert inner.reapply_fresh_on(on=False) is True


def test_on_runs_the_fresh_score_only_when_asked(monkeypatch):
    monkeypatch.setattr(inner, "REAPPLY_FRESH", False)
    assert inner.reapply_fresh_on(on=True) is False
    monkeypatch.setattr(inner, "REAPPLY_FRESH", True)
    assert inner.reapply_fresh_on(on=True) is True


class _Step:
    """A fill / polish stand-in: it needs `cost` seconds of the clock and gains `gain` when it gets them."""

    def __init__(self, now, cost, gain):
        self.now, self.cost, self.gain, self.done = now, cost, gain, False

    def __call__(self, deadline):
        if self.now[0] + self.cost <= deadline:
            self.now[0] += self.cost
            self.done = True
            return self.gain
        self.now[0] = deadline
        return 0.0


def _finalize_like(seconds, on, polish_cost, fill_cost):
    """finalize_task's order with the windows: the polish to its deadline, then the fill from where it ended."""
    now = [0.0]
    polish_s, fill_s = inner.finalize_windows(seconds, gems.FILL_SECONDS, on=on)
    score = _Step(now, polish_cost, 1.0)(now[0] + polish_s)
    score += _Step(now, fill_cost, 0.5)(now[0] + fill_s)
    return score


def test_same_build_where_no_window_binds(monkeypatch):
    monkeypatch.setattr(inner, "FINALIZE_FILL_SHARE", 0.25)
    for polish_cost, fill_cost in ((10.0, 5.0), (30.0, 14.0), (44.0, 1.0)):
        assert _finalize_like(60.0, True, polish_cost, fill_cost) == _finalize_like(60.0, False, polish_cost, fill_cost)
    # (a fill that needs more than its share is cut ON, not OFF: what the gates' traces size)
    assert _finalize_like(60.0, True, 10.0, 40.0) < _finalize_like(60.0, False, 10.0, 40.0)


def test_reapply_without_the_fresh_score_keeps_the_rest(monkeypatch):
    dps = [100.0]
    build = SimpleNamespace(stats={}, objective=SimpleNamespace(dps=lambda stats: dps[0]))
    search = SimpleNamespace(build=build, settle=lambda: None)
    with_fresh = inner.reapply_drift(search, lambda: 100.0)
    without = inner.reapply_drift(search, None)
    assert without["delivered"] == with_fresh["delivered"] and without["after"] == with_fresh["after"]
    assert without["fresh"] is None and without["flagged"] is with_fresh["flagged"] is False


def test_finalize_and_the_note_use_them():
    source = inspect.getsource(inner.finalize_task)
    assert "finalize_windows(seconds, gems_module.FILL_SECONDS)" in source
    assert "deadline = clock.now() + polish_seconds" in source
    assert 'search.gems.fill_open, hard.clamp(clock.now() + fill_seconds)' in source  # (FINALIZE3: and the hard end)
    assert "or not reapply_fresh_on() else" in source  # (TRAIN176: merged with SEARCHD14's TEST_SKIP_FRESH switch)
    assert "_finalize_clock()" in inspect.getsource(run.Run)


def test_the_unsettled_note_off_is_unchanged(monkeypatch):
    monkeypatch.setattr(inner, "FINALIZE_CLOCK", False)
    assert run._finalize_clock() is False
    monkeypatch.setattr(inner, "FINALIZE_CLOCK", True)
    assert run._finalize_clock() is True
