"""PERF192: the put-off what-if calculator (POE2_MISC_PASS) and finalize's side engines (POE2_SEARCH_SIDE_ENGINES), no PoB."""
import inspect
import threading
import time
from types import MappingProxyType, SimpleNamespace

import pytest

from builder.pob import engine as engine_module
from builder.pob.engine import PobError, cost_loop_mode, misc_pass_mode
from builder.search import inner, side_engines


def test_the_what_if_pass_is_put_off_unless_the_variable_says_otherwise(monkeypatch):
    monkeypatch.delenv(engine_module.MISC_PASS_VARIABLE, raising=False)
    assert misc_pass_mode() == "late"
    for text, mode in (("", "late"), ("0", "now"), ("now", "now"), (" Late ", "late")):
        monkeypatch.setenv(engine_module.MISC_PASS_VARIABLE, text)
        assert misc_pass_mode() == mode
    monkeypatch.setenv(engine_module.MISC_PASS_VARIABLE, "check")
    with pytest.raises(PobError, match="POE2_MISC_PASS"):
        misc_pass_mode()


def test_no_pipe_when_off_or_nobody_is_idle(monkeypatch):
    monkeypatch.delenv(side_engines.SWITCH, raising=False)
    assert side_engines.spec(3) is None
    monkeypatch.setenv(side_engines.SWITCH, "1")
    assert side_engines.spec(0) is None
    made = side_engines.spec(2)
    assert made["helpers"] == 2 and len(side_engines.tasks({}, made)) == 2 and side_engines.tasks({}, None) == []
    task = ("a:b", {"x": 1})
    assert side_engines.wrap(task, None) is task
    assert side_engines.wrap(task, made) == ("builder.search.side_engines:wrapped", {"side_target": "a:b", "side": made, "x": 1})


INFOS = {f"v{i}": (0.5, {"label": f"v{i}", "value": True}) for i in range(5)}


def fake_search():
    # (a snapshot carries a read-only view, conditions._share_stats: pickle alone can't send it, POE2T37065)
    build = SimpleNamespace(snapshot=lambda: {"snap": MappingProxyType({"n": 1})}, objective=SimpleNamespace(dps=lambda stats: stats["dps"]))
    return SimpleNamespace(state=lambda: {"state": 1}, skeleton=SimpleNamespace(as_dict=lambda: {"label": "x"}), build=build)


def run_weighing(monkeypatch, helper, helpers=2, switch="1"):
    """One `ahead` on a real local pipe; `helper(engine, report, ...)`'s readings from `loaded` / `do` stand-ins."""
    monkeypatch.setenv(side_engines.SWITCH, switch)
    monkeypatch.setattr(side_engines, "loaded", lambda *a, **k: "helper search")
    monkeypatch.setattr(inner, "use_cpu_clock", lambda *a, **k: None)
    monkeypatch.setattr(side_engines, "do", helper)
    made = side_engines.spec(helpers)
    side = side_engines.Side(made)
    monkeypatch.setattr(side_engines, "CURRENT", side)
    threads = [threading.Thread(target=side_engines.helper_task, args=(None, None, {}, made["address"], made["authkey"]))
               for _ in range(helpers)]
    for t in threads:
        t.start()
    try:
        end = time.monotonic() + 10
        while len(side.ready()) < helpers and time.monotonic() < end:
            time.sleep(0.01)
        got = side_engines.ahead(fake_search(), INFOS, {"dps": 10.0}, 10.0)
    finally:
        side.close()
        for t in threads:
            t.join(10)
    assert not any(t.is_alive() for t in threads)  # (every helper returns once finalize's end is closed)
    return got, side


def reading(who, job):
    dps = 1.0 + int(job[1][0][1:])
    return (dps / 10.0, {}, {"dps": dps}) if job[0] == "one" else {"dps": dps}


def test_every_reading_is_made_once_and_the_helpers_share_them(monkeypatch):
    seen = []

    def do(search, job, infos, on_stats, on):
        seen.append((search == "helper search", job))
        time.sleep(0.05)
        return reading(search, job)
    got, side = run_weighing(monkeypatch, do)
    jobs = side_engines.jobs_of(None, INFOS)
    assert jobs == [("one", (v,)) for v in sorted(INFOS)] + [("off", tuple(sorted(INFOS)))]
    assert got == {job: reading(None, job) for job in jobs}
    assert sorted(job for _, job in seen) == sorted(jobs)
    assert True in {who for who, _ in seen}  # (on a busy PC the helpers may have taken every job before this thread's first)
    assert side.rounds[-1]["jobs"] == 6 and side.rounds[-1]["helpers"] == 2 and not side.differs


def test_a_helper_that_fails_costs_only_its_job(monkeypatch):
    def do(search, job, infos, on_stats, on):
        if search == "helper search":
            raise RuntimeError("PoB ran out of memory")
        return reading(search, job)
    got, side = run_weighing(monkeypatch, do)
    assert set(got) == set(side_engines.jobs_of(None, INFOS))
    assert any("ran out of memory" in str(r.get("lost")) for r in side.rounds) or side.rounds[-1]["own"] == 6


def test_a_late_helpers_job_is_done_here(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(side_engines, "LATE_LEAST", 0.2)
    monkeypatch.setattr(side_engines, "LATE", 0.0)

    def do(search, job, infos, on_stats, on):
        if search == "helper search":
            release.wait(5)
        else:
            time.sleep(0.02)
        return reading(search, job)
    t = time.monotonic()
    timer = threading.Timer(3.0, release.set)
    timer.start()
    got, side = run_weighing(monkeypatch, do, helpers=1)
    assert set(got) == set(side_engines.jobs_of(None, INFOS))
    assert any("late" in r for r in side.rounds) and time.monotonic() - t < 10


def test_check_makes_every_helpers_reading_here_too_and_names_a_difference(monkeypatch):
    def do(search, job, infos, on_stats, on):
        time.sleep(0.03)
        got = reading(search, job)
        if search == "helper search" and job == ("off", tuple(sorted(INFOS))):
            return {"dps": 9.0}
        return got
    _, side = run_weighing(monkeypatch, do, helpers=3, switch="check")
    assert all(row["job"][0] == "off" for row in side.differs)


def test_a_weighing_reads_what_was_made_ahead_and_drops_it(monkeypatch):
    search = SimpleNamespace(side_ahead={("one", ("v1",)): (0.4, {}, {"dps": 4.0}), ("off", ("v1", "v2")): {"dps": 2.0}})
    assert inner._without(search, "v1", {}, {}, 10.0) == (0.4, {}, {"dps": 4.0})
    assert inner._off_stats(search, {"v2": {}, "v1": {}}) == {"dps": 2.0}
    monkeypatch.setattr(inner.Search, "_weigh_uptimes", lambda self: self.__dict__.update(side_ahead={1: 2}))
    made = inner.Search.__new__(inner.Search)
    made.weigh_uptimes()
    assert made.side_ahead == {}


@pytest.mark.parametrize("helpers", [False, True])
def test_a_settles_own_readings_go_to_the_idle_engines(monkeypatch, helpers):
    """Search.follow_uptimes: each effect without a ratio and the floors' all-off reading, asked in one round, then dropped."""
    effects = {name: (up, {"value": True}) for name, up in (("a", 0.5), ("b", 0.5), ("known", 1.0))}
    monkeypatch.setattr(inner, "_part_time", lambda search: effects)
    monkeypatch.setattr(inner, "_models_at_rest", lambda search: 1e6)
    own, asked = [], []
    monkeypatch.setattr(inner, "_switch", lambda *a: own.append(a) or None)
    monkeypatch.setattr(inner, "_apply_to_rest", lambda search: None)
    monkeypatch.setattr(side_engines, "CURRENT", SimpleNamespace(ready=lambda: ["a helper"]) if helpers else None)

    def share(search, jobs, infos, on_stats, on):
        asked.extend(jobs)
        return {job: ((0.6, {}, {}) if job[0] == "one" else {"Life": 7.0}) for job in jobs}

    monkeypatch.setattr(side_engines, "share", share)
    s = inner.Search.__new__(inner.Search)
    s.build = SimpleNamespace(stats={"Life": 9.0}, score=0.0, objective=SimpleNamespace(
        dps=lambda stats: 1e6, score=lambda stats: 1.0, uptime_factor=1.0, flask_uptime_factor=1.0, floor_deltas=[]))
    s.uptime_cache, s.uptime_floor, s.uptime_groups = {"known": (1.0, {})}, {}, {}
    s.follow_uptimes()
    if helpers:
        assert asked == [("one", ("a",)), ("one", ("b",)), ("off", ("a", "b", "known"))] and not own
        assert s.uptime_cache["a"][0] == 0.6 and s.build.objective.floor_deltas == [{"Life": -2.0}]
        assert s.build.objective.uptime_factor == pytest.approx(0.8 * 0.8) and s.side_ahead == {}
        asked.clear()
        s.follow_uptimes()
        assert asked == []  # (every ratio and the floors known: nothing to read)
    else:
        assert not asked and own and "side_ahead" not in s.__dict__


def test_the_first_press_round_ends_with_the_late_rounds_bound_only_with_its_switch(monkeypatch):
    now = 1000.0
    monkeypatch.setattr(inner.clock, "now", lambda: now)
    hard, none = inner.FinalizeClock(300.0), inner.FinalizeClock(None)
    monkeypatch.setenv("POE2_FINALIZE_PRESS_FIRST", "0")
    assert inner.press_first_end(hard, now + 50, 100.0) == now + 50  # (the polish's end, as before)
    monkeypatch.setenv("POE2_FINALIZE_PRESS_FIRST", "1")
    assert inner.press_first_end(hard, now + 50, 100.0) == now + 200  # (the hard end less what is still owed)
    assert inner.press_first_end(hard, now + 50, 280.0) == now + 50  # (never before the polish's)
    assert inner.press_first_end(none, now, 100.0) == float("inf")  # (a start's score: no end)


@pytest.mark.parametrize("sure, useful, tried", [(False, {"a", "b", "c"}, ""), (True, {"a", "b", "c"}, "a"), (True, {"b"}, "ab"),
                                                 (True, set(), "abc")])
def test_the_first_press_round_goes_on_past_its_end_until_one_rate_is_chosen(monkeypatch, sure, useful, tried):
    """(POE2T37076 / 37087) its end had passed before the first trial: nothing was chosen, and every later step measured a build
    that presses nothing. A round that finds no useful skill tries each once."""
    chosen, asked = {}, []
    nothing = lambda *a, **k: False  # noqa: E731
    build = SimpleNamespace(score=1.0, stats={}, objective=SimpleNamespace(), restore=nothing)

    def one(name, row, start):
        asked.append(name)
        if name in useful:
            chosen[name] = 0.25
            build.score += 1.0

    search = SimpleNamespace(build=build, press_rows={}, fit_buttons=nothing, press_sync=nothing, settle=nothing,
                             press_candidates=lambda: {n: {} for n in "cab"}, _press_one=one, time_over=lambda: 0.0,
                             **{n: nothing for n in ("bypass_round", "command_round", "barrier_round", "totem_main_round", "parry_play_round",
                                                     "consume_order_round", "upkeep_round", "press_fit_trim", "required_press",
                                                     "press_order_round")})
    monkeypatch.setattr(inner, "press_choices", lambda build: chosen)
    inner.Search.press_round(search, inner.clock.now() - 100.0, None, sure)
    assert "".join(asked) == tried


def test_a_finish_pass_repeats_its_play_choices_only_when_something_moved(monkeypatch):
    from builder.search import play_state

    held = {"distance": 2.0, "moving": True, "moving_scales": [["a", "b", 1.0]]}
    monkeypatch.setattr(play_state, "read", lambda search: dict(held))
    stats = {"dps": 100.0}
    search = SimpleNamespace(build=SimpleNamespace(stats=stats, objective=SimpleNamespace(dps=lambda s: s["dps"])))
    monkeypatch.setenv("POE2_SEARCH_PLAY_ONCE", "1")
    assert not inner.play_settled(search)  # (never chosen)
    search.play_made = (inner.play_choices(search), 100.0)
    held["moving_scales"] = [["a", "b", 1.01]]  # (a reading, not a choice)
    stats["dps"] = 100.05
    assert inner.play_settled(search)
    stats["dps"] = 100.2
    assert not inner.play_settled(search)
    stats["dps"], held["distance"] = 100.0, 5.0
    assert not inner.play_settled(search)
    held["distance"] = 2.0
    monkeypatch.setenv("POE2_SEARCH_PLAY_ONCE", "0")
    assert not inner.play_settled(search)


class _Neutral:
    """A search whose DPS and floors follow which effects are on; every reading with some off is counted."""

    def __init__(self, dps, life=lambda off: 100.0):
        self.dps, self.life, self.reads = dps, life, []
        self.build = SimpleNamespace(objective=SimpleNamespace(dps=lambda s: s["dps"], penalties=[SimpleNamespace(stat="Life", label="Life")]))

    def off_stats(self, infos):
        self.reads.append(tuple(sorted(infos)))
        return {"dps": self.dps(set(infos)), "Life": self.life(set(infos))}


def _neutral_case(monkeypatch, search, before):
    monkeypatch.setattr(inner, "_off_stats", lambda s, infos: s.off_stats(infos))
    effects = {var: (0.5, {"value": True}) for var in ("a", "b", "c", "d")}
    return inner._neutral_together(search, effects, before, {"dps": 1000.0, "Life": 100.0}, 1000.0)


def test_neutral_effects_are_read_again_together(monkeypatch):
    before = {"a": (1.0000002, {}), "b": (0.999994, {"Life": -7.0}), "c": (0.8, {}), "d": (1.0, {})}
    search = _Neutral(lambda off: 1000.0, lambda off: 100.0 - 7.0 * ("b" in off))
    got = _neutral_case(monkeypatch, search, before)
    assert search.reads == [("a", "b", "d")] and set(got) == {"a", "b", "d"}  # (c moved the DPS: read alone)
    assert got["b"] == (0.999994, {"Life": -7.0}, {"dps": 1000.0, "Life": 93.0}) and got["a"][2]["Life"] == 100.0


def test_neutral_effects_that_moved_are_read_one_by_one(monkeypatch):
    before = {var: (1.0, {}) for var in ("a", "b", "d")}
    search = _Neutral(lambda off: 900.0 if "b" in off else 1000.0)  # (b counts on this build)
    assert _neutral_case(monkeypatch, search, before) == {} and len(search.reads) == 1
    assert _neutral_case(monkeypatch, search, before) == {} and len(search.reads) == 1  # (not tried again)
    search = _Neutral(lambda off: 1000.0, lambda off: 90.0 if "d" in off else 100.0)  # (d holds a floor now)
    assert _neutral_case(monkeypatch, search, before) == {}
    search = _Neutral(lambda off: 1000.0)
    assert _neutral_case(monkeypatch, search, {"a": (1.0, {}), "c": (0.8, {})}) == {} and search.reads == []  # (one alone)


def test_the_promise_keeps_the_pressed_state_only_with_press_rates_first():
    src = inspect.getsource(inner.finalize_task)
    at = src.index("promise.mark(PROMISE_PRESSED)")
    assert "if press_first_on():" in src[at - 120:at]
    assert src.index('with promise.stop("uptimes")') < at < src.index('promise.go("final choices")')


def test_the_cost_loop_shares_one_environment_unless_the_variable_says_otherwise(monkeypatch):
    monkeypatch.delenv(engine_module.COST_LOOP_VARIABLE, raising=False)
    assert cost_loop_mode() == "shared"
    for text, mode in (("", "shared"), ("0", "own"), ("own", "own"), (" Shared ", "shared")):
        monkeypatch.setenv(engine_module.COST_LOOP_VARIABLE, text)
        assert cost_loop_mode() == mode
    monkeypatch.setenv(engine_module.COST_LOOP_VARIABLE, "late")
    with pytest.raises(PobError, match="POE2_COST_LOOP"):
        cost_loop_mode()


def test_luajit_keeps_more_translated_code_unless_the_variable_says_otherwise(monkeypatch):
    monkeypatch.delenv(engine_module.LUAJIT_LIMITS_VARIABLE, raising=False)
    assert engine_module.luajit_limits() == "large"
    for text, mode in (("", "large"), (" Large ", "large"), ("own", "own"), ("0", "own")):
        monkeypatch.setenv(engine_module.LUAJIT_LIMITS_VARIABLE, text)
        assert engine_module.luajit_limits() == mode
    monkeypatch.setenv(engine_module.LUAJIT_LIMITS_VARIABLE, "20000")
    with pytest.raises(PobError, match="POE2_LUAJIT_LIMITS"):
        engine_module.luajit_limits()


def test_the_distances_are_settled_side_by_side_and_the_best_is_settled_here(monkeypatch):
    """(row 4) With idle engines each distance is an arm from the state as it stands; this engine then settles the best one to
    rest itself. Without them nothing changes."""
    made = []
    search = SimpleNamespace(distance_settles=4, conditions=SimpleNamespace(distance=None))
    search.settle = lambda: made.append(search.conditions.distance) or len(made) < 3
    search.build = SimpleNamespace(stats={}, objective=SimpleNamespace(value=lambda s: 7.0, choice_key=lambda s: (1, 2, 3.0)))
    assert inner.Search.distance_arm(search, 4.0, 2.0) == (7.0, (1, 2, 3.0))
    assert made == [(4.0, "")] * 3  # (settled until at rest)
    monkeypatch.setattr(side_engines, "CURRENT", None)
    assert side_engines.distances(search, [2.0, 4.0], 2.0) == {}
    asked = []
    monkeypatch.setattr(side_engines, "CURRENT", SimpleNamespace(ready=lambda: ["a helper"]))
    monkeypatch.setattr(side_engines, "share", lambda s, jobs, *rest: asked.extend(jobs) or {job: (job[1][0], ()) for job in jobs})
    assert side_engines.distances(search, [2.0, 4.0], 2.0) == {2.0: (2.0, ()), 4.0: (4.0, ())}
    assert asked == [("distance", (2.0, 2.0)), ("distance", (4.0, 2.0))]
    src = inspect.getsource(inner.Search.choose_distance)
    assert "if best in ahead else 1" in src and "side_engines.CURRENT is not None" in src


def test_pob_is_lean_unless_the_variable_says_otherwise(monkeypatch):
    """(PERF193) POE2_LEAN_POB: no drawing into a window that isn't there."""
    for text, on in (("", True), ("1", True), (" On ", True), ("0", False), ("off", False)):
        monkeypatch.setenv(engine_module.LEAN_POB_VARIABLE, text)
        assert engine_module.lean_pob() is on
    monkeypatch.setenv(engine_module.LEAN_POB_VARIABLE, "check")
    with pytest.raises(PobError, match="POE2_LEAN_POB"):
        engine_module.lean_pob()


def test_an_engine_with_nothing_set_puts_the_unread_passes_off(monkeypatch):
    """What an engine starts its PoB with: all four savings, unless one is switched off by name."""
    asked = []

    def boot(self, pob_dir, src, calcs, misc="now", costs="own", lean=True, limits="own"):
        asked.append((calcs, misc, costs, limits))
        raise KeyboardInterrupt  # (no PoB here)

    from builder.pob.replay import PobEngine  # (the real class: the tests' own stand-in has engine.PobEngine's name)

    monkeypatch.setattr(PobEngine, "_boot", boot)
    monkeypatch.setattr(engine_module.slots, "take", lambda: None)
    monkeypatch.setattr(engine_module.os, "chdir", lambda path: None)
    names = (engine_module.CALCS_PASS_VARIABLE, engine_module.MISC_PASS_VARIABLE, engine_module.COST_LOOP_VARIABLE,
             engine_module.LUAJIT_LIMITS_VARIABLE)
    for off in ((), (0,), (1,), (2,), (3,), (0, 1, 2, 3)):
        for at, name in enumerate(names):
            monkeypatch.setenv(name, "0") if at in off else monkeypatch.delenv(name, raising=False)
        with pytest.raises(KeyboardInterrupt):
            PobEngine()
    assert asked == [("late", "late", "shared", "large"), ("now", "late", "shared", "large"), ("late", "now", "shared", "large"), ("late", "late", "own", "large"),
                     ("late", "late", "shared", "own"), ("now", "now", "own", "own")]
