"""FINALIZE9 (the manager 12 Dec 11:06; BUILDTEST9's bt44 F22): the reload check compares numbers within the re-settle
note's tolerance and keeps both values of every field that differs."""
from __future__ import annotations

from builder.search import inner


def test_reload_same_within_tolerance():
    assert inner.reload_same(10329.5, 10329.5)
    assert inner.reload_same(10329.5, 10330.0)  # 0.005% apart
    assert inner.reload_same(0, 0.0)
    assert not inner.reload_same(10000.0, 10100.0)  # 1% apart: past 0.5%
    assert not inner.reload_same("a", "b")
    assert not inner.reload_same(True, False)
    assert not inner.reload_same(None, 1.0)


def test_reload_tolerance_switch_off_is_exact(monkeypatch):
    monkeypatch.setattr(inner, "RELOAD_TOLERANCE", False)
    assert not inner.reload_same(10329.5, 10330.0)
    assert inner.reload_same(1.0, 1.0)


def test_reload_values_keeps_both_numbers():
    field = inner.RESULT_FIELDS[0]
    out = inner.reload_values({"stats": {field: 1.0}}, {"stats": {field: 1.001}})
    assert out == {field: [1.0, 1.001]}
    assert inner.reload_values({"stats": {field: 1.0}}, {"stats": {field: 1.0}}) == {}


# (FINALIZE9: FINISH_CONFIRM) the finish cut after one pass of its own that moved the build up runs one confirm pass
def _finish(monkeypatch, readings, confirm=True):
    from types import SimpleNamespace

    monkeypatch.setattr(inner, "FINISH_CONFIRM", confirm)
    now = [1000.0]
    monkeypatch.setattr(inner.clock, "now", lambda: now[0])
    hard = inner.FinalizeClock(30.0)  # (the hard end at 1030; a pass costs 40 s: the first pass here is the last)
    values = iter(readings)

    class Objective:
        def dps(self, stats):
            return stats["dps"]

    states = []
    build = SimpleNamespace(score=2.413, stats={"dps": 2413.0}, objective=Objective())
    build.snapshot = lambda: (build.score, dict(build.stats))
    build.restore = lambda s: (states.append(s), setattr(build, "score", s[0]), setattr(build, "stats", dict(s[1])))
    search = SimpleNamespace(build=build)

    def one_pass():
        now[0] += 40.0
        build.stats = {"dps": next(values)}
        build.score = build.stats["dps"] / 1000

    inner.finish_to_rest(search, one_pass, done=1, hard=hard, ahead=40.0)
    return search, build, states


def test_one_move_up_then_at_rest_delivers_the_settled_state(monkeypatch):
    # (bt11 seed 4: 2,413 -> 6,738 -> 6,738.5, at rest; FINALIZE8's run put 2,413 back)
    search, build, states = _finish(monkeypatch, [6738.0, 6738.5])
    assert search.finish_passes == 3 and search.finish_at_rest and not search.finish_cut and search.finish_note is None
    assert build.stats["dps"] == 6738.5 and not states and search.finish_confirmed == "at rest"


def test_still_moving_after_the_confirm_pass_keeps_the_lower_of_the_last_two(monkeypatch):
    # (a cycle: 2,413 -> 6,738 -> 2,413: the confirm pass's reading is the lower, kept; the guard holds)
    search, build, _ = _finish(monkeypatch, [6738.0, 2413.0])
    assert search.finish_passes == 3 and search.finish_cut and build.stats["dps"] == 2413.0
    assert search.finish_confirmed == "still moving" and "the lower shown" in search.finish_note
    # (a slide up: 2,413 -> 6,738 -> 9,000: the confirm pass's higher reading is put back to 6,738, the lower of the two)
    search, build, states = _finish(monkeypatch, [6738.0, 9000.0])
    assert build.stats["dps"] == 6738.0 and states and "6,738 shown" in search.finish_note


def test_one_move_down_needs_no_confirm_pass(monkeypatch):
    # (the lower of the two is already the latest reading: delivered as before, no extra pass)
    search, build, _ = _finish(monkeypatch, [1000.0, 5000.0])
    assert search.finish_passes == 2 and search.finish_cut and build.stats["dps"] == 1000.0
    assert search.finish_confirmed is None


def test_the_switch_off_is_the_one_pass_cut(monkeypatch):
    search, build, states = _finish(monkeypatch, [6738.0, 6738.5], confirm=False)
    assert search.finish_passes == 2 and search.finish_cut and build.stats["dps"] == 2413.0 and states


def test_the_reserve_holds_a_second_finish_pass(monkeypatch, tmp_path):
    from builder.search import tail_costs

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    monkeypatch.setenv("POE2_SEARCH_FINISH_CONFIRM", "0")
    one = tail_costs.required_tail_seconds(1)
    monkeypatch.setenv("POE2_SEARCH_FINISH_CONFIRM", "1")
    assert tail_costs.required_tail_seconds(1) == one + tail_costs.costs(1)["finish pass"]


def test_finalize_leaves_the_finish_two_passes_and_looks_ahead_one():
    import inspect

    source = inspect.getsource(inner.finalize_task)
    assert 'light["finish pass"] = 2 * one_pass' in source and "ahead=one_pass + owed(light, \"finish pass\")" in source
