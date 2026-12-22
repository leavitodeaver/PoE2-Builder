"""PERF192: the put-off what-if calculator (POE2_MISC_PASS) and finalize's side engines (POE2_SEARCH_SIDE_ENGINES), no PoB."""
import inspect
import threading
import time
from types import SimpleNamespace

import pytest

from builder.pob import engine as engine_module
from builder.pob.engine import PobError, cost_loop_mode, misc_pass_mode
from builder.search import inner, side_engines


def test_the_what_if_pass_runs_at_once_unless_the_variable_says_otherwise(monkeypatch):
    for text, mode in (("", "now"), ("0", "now"), ("now", "now"), (" Late ", "late")):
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
    build = SimpleNamespace(snapshot=lambda: {"snap": 1}, objective=SimpleNamespace(dps=lambda stats: stats["dps"]))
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
    assert {who for who, _ in seen} == {True, False}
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


def test_the_first_press_round_ends_with_the_late_rounds_bound_only_with_its_switch(monkeypatch):
    now = 1000.0
    monkeypatch.setattr(inner.clock, "now", lambda: now)
    hard, none = inner.FinalizeClock(300.0), inner.FinalizeClock(None)
    monkeypatch.delenv("POE2_FINALIZE_PRESS_FIRST", raising=False)
    assert inner.press_first_end(hard, now + 50, 100.0) == now + 50  # (the polish's end, as before)
    monkeypatch.setenv("POE2_FINALIZE_PRESS_FIRST", "1")
    assert inner.press_first_end(hard, now + 50, 100.0) == now + 200  # (the hard end less what is still owed)
    assert inner.press_first_end(hard, now + 50, 280.0) == now + 50  # (never before the polish's)
    assert inner.press_first_end(none, now, 100.0) == float("inf")  # (a start's score: no end)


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
    monkeypatch.delenv("POE2_SEARCH_PLAY_ONCE")
    assert not inner.play_settled(search)


class _Home:
    """A search whose PoB state is (base, inputs, mods) and whose models hold one number."""

    def __init__(self):
        self.at, self.sent, self.model = [1, {"Shocked": True}, "on mods"], [], {"value": 1}
        self.assumptions = SimpleNamespace(mods="on mods")
        self.uptime_cache = {"kept": 1}
        engine = SimpleNamespace(memo_state=lambda: (self.at[0], tuple(sorted(self.at[1].items())), self.at[2]))
        self.build = SimpleNamespace(engine=engine, call=self.call, carried=lambda: dict(self.model), score=5.0,
                                     put_carried=lambda c: self.model.update(c), stats={"dps": 10.0}, extra_stats={},
                                     recovery_sources={}, recovery_main_hits={})

    def _scoring_state(self):
        return {"mods": self.assumptions.mods}

    def _put_scoring_state(self, saved):
        self.assumptions.mods, self.uptime_cache = saved["mods"], {"the snapshot's": 0}

    def call(self, method, **args):
        self.sent.append(method)
        if method == "setConfig":
            self.at[1].update(args["vars"])
        else:
            self.at[2] = args["mods"]

    def off(self):
        self.at[1]["Shocked"], self.at[2], self.assumptions.mods = False, "off mods", "off mods"
        self.model["value"], self.build.stats, self.build.score = 2, {"dps": 4.0}, 3.0


def test_a_reading_goes_back_to_the_state_it_began_from(monkeypatch):
    search, infos = _Home(), {"Shocked": {"value": True}}
    monkeypatch.delenv("POE2_SEARCH_WITHOUT_HOME", raising=False)
    assert inner._home(search) is None and not inner._go_home(search, None, infos)
    monkeypatch.setenv("POE2_SEARCH_WITHOUT_HOME", "1")
    home = inner._home(search)
    search.off()
    assert inner._go_home(search, home, infos)
    assert (search.at, search.assumptions.mods, search.model) == ([1, {"Shocked": True}, "on mods"], "on mods", {"value": 1})
    assert search.build.stats == {"dps": 10.0} and search.build.score == 5.0 and search.uptime_cache == {"kept": 1}


def test_a_reading_that_moved_anything_else_is_settled_back_as_before(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_WITHOUT_HOME", "1")
    search = _Home()
    home = inner._home(search)
    search.off()
    search.at[0] = 2  # (an item or a group moved)
    assert not inner._go_home(search, home, {"Shocked": {"value": True}}) and search.sent == []
    search.at[0] = 1
    assert not inner._go_home(search, home, {"flaskSlot:Flask 1:x": {"value": True}}) and search.sent == []
    # an input that doesn't come back as it was: PoB and the models' list agree, and the caller settles
    assert not inner._go_home(search, home, {"Shocked": {"value": 1.5}})
    assert search.at[2] == search.assumptions.mods == "on mods" and search.model == {"value": 2}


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


def test_neutral_together_is_off_by_default(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_NEUTRAL_TOGETHER", raising=False)
    assert not inner.neutral_together_on()


def test_the_promise_keeps_the_pressed_state_only_with_press_rates_first():
    src = inspect.getsource(inner.finalize_task)
    at = src.index("promise.mark(PROMISE_PRESSED)")
    assert "if press_first_on():" in src[at - 120:at]
    assert src.index('with promise.stop("uptimes")') < at < src.index('promise.go("final choices")')


def test_the_cost_loop_is_pobs_own_unless_the_variable_says_otherwise(monkeypatch):
    for text, mode in (("", "own"), ("0", "own"), ("own", "own"), (" Shared ", "shared")):
        monkeypatch.setenv(engine_module.COST_LOOP_VARIABLE, text)
        assert cost_loop_mode() == mode
    monkeypatch.setenv(engine_module.COST_LOOP_VARIABLE, "late")
    with pytest.raises(PobError, match="POE2_COST_LOOP"):
        cost_loop_mode()
