"""PERF192: the put-off what-if calculator (POE2_MISC_PASS) and finalize's side engines (POE2_SEARCH_SIDE_ENGINES), no PoB."""
import threading
import time
from types import SimpleNamespace

import pytest

from builder.pob import engine as engine_module
from builder.pob.engine import PobError, misc_pass_mode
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
