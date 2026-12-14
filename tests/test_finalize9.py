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
def _finish(monkeypatch, readings, confirm=True, fits=True):
    """A finish after one done pass: the hard end at 1100, each pass 40 s; the look-ahead before pass 1 (its slowest
    pass + the export, 150 s) makes pass 1 the last; after it (1040) a slow confirm pass + the export (`fits`: 50 s,
    else 70 s) does or doesn't end by the hard end (AUDIT90 A67-219)."""
    from types import SimpleNamespace

    monkeypatch.setattr(inner, "FINISH_CONFIRM", confirm)
    now = [1000.0]
    monkeypatch.setattr(inner.clock, "now", lambda: now[0])
    hard = inner.FinalizeClock(100.0)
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

    inner.finish_to_rest(search, one_pass, done=1, hard=hard, ahead=150.0, confirm_ahead=50.0 if fits else 70.0)
    return search, build, states


def test_one_move_up_then_at_rest_delivers_the_settled_state(monkeypatch):
    # (bt11 seed 4: 2,413 -> 6,738 -> 6,738.5, at rest; FINALIZE8's run put 2,413 back)
    search, build, states = _finish(monkeypatch, [6738.0, 6738.5])
    assert search.finish_passes == 3 and search.finish_at_rest and not search.finish_cut and search.finish_note is None
    assert build.stats["dps"] == 6738.5 and not states and search.finish_confirmed == "at rest"


def test_still_moving_after_the_confirm_pass_delivers_the_lowest_of_the_three(monkeypatch):
    # (AUDIT90 A67-216: a 3-cycle 2,413 -> 6,738 -> 4,000 delivers 2,413, the pre-move state put back, as before the
    # confirm pass; never the 4,000 the last two would give)
    search, build, states = _finish(monkeypatch, [6738.0, 4000.0])
    assert search.finish_passes == 3 and search.finish_cut and build.stats["dps"] == 2413.0 and states
    assert search.finish_confirmed == "still moving" and "three states, the lowest shown" in search.finish_note
    assert "6,738 and 4,000" in search.finish_note
    # (a slide up: 2,413 -> 6,738 -> 9,000: the lowest, 2,413, as before)
    search, build, _ = _finish(monkeypatch, [6738.0, 9000.0])
    assert build.stats["dps"] == 2413.0
    # (back down below the start: 2,413 -> 6,738 -> 1,000: the latest, nothing put back)
    search, build, states = _finish(monkeypatch, [6738.0, 1000.0])
    assert build.stats["dps"] == 1000.0 and not states


def test_a_confirm_pass_that_would_end_past_the_hard_end_does_not_run(monkeypatch):
    # (AUDIT90 A67-219, the manager 12 Dec 11:51: only if a slow pass fits; else the lower of the two, as before)
    search, build, states = _finish(monkeypatch, [6738.0, 6738.5], fits=False)
    assert search.finish_passes == 2 and search.finish_cut and build.stats["dps"] == 2413.0 and states
    assert search.finish_confirmed == "did not fit" and "two states, the lower shown" in search.finish_note


def test_one_move_down_needs_no_confirm_pass(monkeypatch):
    # (the lower of the two is already the latest reading: delivered as before, no extra pass)
    search, build, _ = _finish(monkeypatch, [1000.0, 5000.0])
    assert search.finish_passes == 2 and search.finish_cut and build.stats["dps"] == 1000.0
    assert search.finish_confirmed is None


def test_the_switch_off_is_the_one_pass_cut(monkeypatch):
    search, build, states = _finish(monkeypatch, [6738.0, 6738.5], confirm=False)
    assert search.finish_passes == 2 and search.finish_cut and build.stats["dps"] == 2413.0 and states


def test_the_confirm_pass_is_budgeted_on_a_slow_pass(monkeypatch, tmp_path):
    from builder.search import tail_costs

    monkeypatch.setattr(tail_costs, "P90", False)  # (FINALIZE11: the slowest-reading rule, POE2_SEARCH_RESERVE_P90=0)
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    monkeypatch.setenv("POE2_SEARCH_FINISH_CONFIRM", "0")
    one = tail_costs.required_tail_seconds(1)
    monkeypatch.setenv("POE2_SEARCH_FINISH_CONFIRM", "1")
    assert tail_costs.required_tail_seconds(1) == one + tail_costs.costs(1)["confirm pass"]
    assert tail_costs.costs(1)["confirm pass"] == tail_costs.DEFAULTS["finish pass"]  # (nothing recorded)
    for v in (29.1, 54.9, 115.0, 27.3, 43.1):  # (this PC's readings, costs_ab1.json)
        tail_costs.record(1, {"finish pass": v})
    c = tail_costs.costs(1)
    # (the first pass its slowest; the confirm pass the ~90th percentile: 54.9 + 0.6 x (115 - 54.9) = 90.96)
    assert c["finish pass"] == 115.0 and abs(c["confirm pass"] - 90.96) < 1e-6


def test_finalize_leaves_the_finish_two_passes_and_tests_the_confirm_pass_fit():
    import inspect

    source = inspect.getsource(inner.finalize_task)
    assert 'light["finish pass"] = one_pass + float(light.get("confirm pass", one_pass) or 0.0)' in source
    assert 'ahead=(one_pass + owed(light, "finish pass")' in source
    assert 'confirm_ahead=(float(light.get("confirm pass", one_pass) or 0.0) + owed(light, "finish pass")' in source


# (FINALIZE9; AUDIT90's HOLD A67-211, the manager 12 Dec 11:28) the halving rounds never run into the reserve --------------
def _halving(monkeypatch, tmp_path, seconds, workers, count, start=20.0, old=False):
    """AUDIT90's fin_sim (scratch/audit90/h/fin_sim.py): plan, fit_probes' count, then the halving loop, each wave one
    probe exactly; returns (run, finalize, rounds). `old`: 8a68a379c's stop (probe_finalize + 2 probes)."""
    import math

    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    request = {"schema_version": 1, "name": "f9", "level": 90, "main_skill": "Arc", "ascendancies": ["Stormweaver"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    run = run_module.Run(BuildRequest(**request), seconds=seconds, workers=workers)
    now = [start]
    run.elapsed = lambda: now[0]
    run.cpu_clock = False
    probe, finalize = run.plan(count)
    alive = list(range(count))
    fit = run_module.probes_that_fit(run.remaining() - run.probe_finalize, run_module.MIN_PROBE, workers, count)
    if run_module.PROBE_FIT and fit < count:
        probe, finalize = run.plan(fit)
        alive = alive[:fit]
    rounds = 0
    while alive:
        now[0] += (math.ceil(len(alive) / workers) if len(alive) > workers else 1) * probe
        rounds += 1
        keep = max(1, min(len(alive), max(workers // 3, 1)))
        survivors = alive[:math.ceil(len(alive) / 2)]
        stop = (run.probe_finalize + 2 * probe if old else
                run_module.halving_stop(finalize, run.probe_finalize, probe, len(survivors), workers, False))
        if len(alive) <= max(keep, workers) or run.remaining() < stop:
            break
        alive = survivors
    return run, finalize, rounds


def test_the_halving_rounds_leave_the_tail_inside_the_hard_end_on_one_worker(monkeypatch, tmp_path):
    from builder.search import run as run_module
    from builder.search import tail_costs

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    hint, warm = tail_costs.shortest_seconds(1), tail_costs.costs(1)["warm"]

    def short(seconds, count, start, old=False):  # (how far finalize starts short of its planned time; the grace)
        run, finalize, rounds = _halving(monkeypatch, tmp_path, seconds, 1, count, start=start, old=old)
        grace = max(run_module.FINALIZE_GRACE_MIN, run_module.FINALIZE_GRACE_SHARE * seconds)
        return max(0.0, finalize - run.remaining()), grace, rounds

    # (the manager 12 Dec 11:28: a 1-worker 300 s case; AUDIT90's 600 s / 12; and the Run page's hint)
    for seconds, count, start in ((300.0, 6, 20.0), (600.0, 12, 20.0), (hint, 6, warm)):
        gap, grace, rounds = short(seconds, count, start)
        assert gap <= grace, (seconds, count, gap, grace, rounds)  # (the required tail ends inside the hard end)
        old_gap, _, old_rounds = short(seconds, count, start, old=True)
        assert old_gap >= gap and old_rounds >= rounds
    old_gap, grace, _ = short(300.0, 6, 20.0, old=True)
    assert old_gap > grace  # (8a68a379c's stop ran the tail past the hard end there: AUDIT90's A67-211)


def test_the_halving_stop_reads_the_next_rounds_real_length():
    from builder.search import run as run_module

    probe = 20.0
    assert run_module.halving_stop(100.0, 40.0, probe, 3, 1, False) == 100.0 + 3 * probe * run_module.PROBE_OVERRUN
    assert run_module.halving_stop(100.0, 40.0, probe, 3, 6, True) == (100.0 + probe * run_module.PROBE_OVERRUN
                                                                       + run_module.coarse.CLOSE_SHARE * probe)


def test_the_halving_stop_switch_off_is_the_old_one(monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "PROBES_FIRST", False)
    assert run_module.halving_stop(100.0, 100.0, 20.0, 3, 1, True) == 140.0


def test_the_screens_extension_leaves_finalize_its_whole_time_on_one_worker(monkeypatch, tmp_path):
    # (AUDIT90 pass 390c, the manager 12 Dec 11:51, A67-211 wider: it stops on the FULL finalize, the reserve kept)
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    request = {"schema_version": 1, "name": "f9", "level": 90, "main_skill": "Arc", "ascendancies": ["Stormweaver"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    run = run_module.Run(BuildRequest(**request), seconds=300.0, workers=1)
    until = run.screen_more_until()
    _, finalize = run.plan(1)
    assert run.required_tail_seconds > 0 and run.probe_finalize < finalize
    assert run.seconds - until == finalize + 2 * run_module.MIN_PROBE  # (the reserve inside what it leaves)


# (FINALIZE9; BUILDTEST6 bt14, the manager 12 Dec 12:06) the main's open-socket fill scales with the run ---------------------
def test_the_main_fill_gets_more_time_on_a_longer_run(monkeypatch):
    from builder.search import gems
    from builder.search import run as run_module

    assert run_module.main_fill_extra_seconds(600.0) == 0.0  # (600 s and under: the fixed 90 s, as before)
    assert run_module.main_fill_extra_seconds(950.0) == 0.15 * 950.0 - gems.FILL_SECONDS  # (bt14: 142.5 s in all)
    assert run_module.main_fill_extra_seconds(5000.0) == run_module.MAIN_FILL_MAX - gems.FILL_SECONDS
    monkeypatch.setenv("POE2_SEARCH_MAIN_FILL_SCALE", "0")
    assert run_module.main_fill_extra_seconds(950.0) == 0.0


def test_the_main_fills_extra_is_planned_and_handed_to_finalize(monkeypatch, tmp_path):
    import inspect

    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    request = {"schema_version": 1, "name": "f9", "level": 90, "main_skill": "Arc", "ascendancies": ["Stormweaver"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    long_run = run_module.Run(BuildRequest(**request), seconds=950.0, workers=3)
    _, finalize = long_run.plan(3)
    monkeypatch.setenv("POE2_SEARCH_MAIN_FILL_SCALE", "0")
    old = run_module.Run(BuildRequest(**request), seconds=950.0, workers=3)
    _, old_finalize = old.plan(3)
    assert long_run.fill_extra_seconds == 52.5 and finalize == old_finalize + 52.5  # (out of the search's time)
    src = inspect.getsource(run_module.Run)
    assert '"fill": self.fill_extra_seconds' in src and '- getattr(self, "fill_extra_seconds", 0.0))' in src
    assert "fill_seconds += max(0.0, float(fill or 0.0))" in inspect.getsource(inner.finalize_task)
