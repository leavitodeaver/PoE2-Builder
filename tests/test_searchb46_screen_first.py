"""(SEARCHB46 row 2; THE USER's rule: a partial build beats an empty one, always) A short run on a slow or busy PC still
gets its first screened setup, a request that names its skill screens that skill first and stops there when no other setup
fits, and the best setup's build is kept (pure: no PoB; the screen's pool runs on a made-up clock)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.request.schema import BuildRequest
from builder.search import partial_build, screen_first
from builder.search import run as run_module

FLOORS = {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}


def make_run(seconds: float, workers: int = 2, skills: list[str] = (), warm: float = 0.0, **request):
    r = run_module.Run(BuildRequest(name="short", level=90, ascendancies=["Stormweaver"], floors=FLOORS,
                                    require={"skills": list(skills)}, **request), seconds=seconds, workers=workers)
    r.now = warm  # (the made-up run clock)
    r.elapsed = lambda: r.now
    r.warm_workers = lambda pool, purpose="": None
    return r


class Pool:
    """`workers` engines on the run's made-up clock: a setup takes `each` seconds; dps(main skill) is its damage. A stop
    is heard at the next half second, and drops the setups in flight."""

    def __init__(self, run, each: float, dps) -> None:
        self.run, self.each, self.dps, self.calls = run, each, dps, []

    def answer(self, s: dict) -> dict:
        value = self.dps(s["main_skill"])
        return {"skeleton": s, "dps": value, "value": value, "rank": value, "score": value, "work": self.each,
                **({"build": {"skeleton": s, "dps": value, "score": value, "state": {"xml": "<x/>"}}} if value else {})}

    def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
        self.calls.append([args["skeletons"] for _, args in tasks])
        results, waiting, busy = [None] * len(tasks), list(range(len(tasks))), {}
        while waiting or busy:
            while waiting and len(busy) < self.run.workers:
                i = waiting.pop(0)
                busy[i] = self.run.now + self.each * len(tasks[i][1]["skeletons"])
            self.run.now += 0.5
            if should_cancel and should_cancel():
                break
            for i in [i for i, end in busy.items() if end <= self.run.now]:
                del busy[i]
                results[i] = [self.answer(s) for s in tasks[i][1]["skeletons"]]
                if on_result:
                    on_result(i, results[i])
        return results


def row(run, step="skill screen"):
    return next(r for r in run.unfinished if r["step"] == step)


@pytest.mark.parametrize("each", [12.0, 40.0, 100.0])
def test_a_slow_short_run_keeps_its_first_damaging_setup(each):
    """TRAIN189A's 60 s runs on a slowed clock: one setup takes longer than the screen's 15 s share."""
    run = make_run(60.0, warm=20.0)
    pool = Pool(run, each, lambda skill: 100.0)
    skeletons, problems = run.skeletons(pool)
    assert skeletons and not problems and not getattr(run, "screen_unfinished", None)
    assert len(pool.calls) == 1 and run.now <= 20.0 + max(15.0, each) + 1.0  # (it stops with the first one back)
    assert run.screened_build["state"]["xml"] and partial_build.found_build(run)[1] == partial_build.SCREEN


def test_past_its_share_the_screen_waits_for_every_engines_first_setup_then_for_one_with_damage():
    run = make_run(60.0, workers=2, warm=20.0)
    dead: list[str] = []

    def dps(skill: str) -> float:  # (the first two setups deal nothing)
        dead.append(skill)
        return 0.0 if len(dead) <= 2 else 50.0

    pool = Pool(run, 18.0, dps)
    skeletons, problems = run.skeletons(pool)
    assert len(pool.calls) == 2 and skeletons and not problems
    assert run.now <= 20.0 + 18.0 * 2 + 2.0 and run.screen_extended


def test_a_named_skill_is_screened_first_and_alone_when_nothing_else_fits():
    run = make_run(60.0, workers=2, skills=["Spark"], warm=20.0)
    pool = Pool(run, 9.0, lambda skill: 100.0)
    skeletons, _ = run.skeletons(pool)
    own = [c for c in pool.calls[0] if c[0]["main_skill"] == "Spark"]
    assert pool.calls[0][:len(own)] == own and all(len(c) == 1 for c in own)  # (each on its own, at the head)
    assert run.payload["screen_shortlist"] == ["Spark"] and {s.main_skill for s in skeletons} == {"Spark"}
    assert run.now <= 20.0 + 9.0 * -(-len(own) // 2) + 1.0  # (not the whole 15 s share)


def test_a_long_named_run_screens_the_others_too():
    run = make_run(600.0, workers=3, skills=["Spark"])
    pool = Pool(run, 5.0, lambda skill: 100.0)
    run.skeletons(pool)
    assert 140.0 < run.now <= 151.0 and row(run)["done"] > 60


def test_a_named_skill_never_reached_is_searched_all_the_same():
    """Even the wait for a first setup ran out: the named skill's setups go to the probes unscreened."""
    run = make_run(60.0, workers=1, skills=["Spark"], warm=20.0)
    pool = Pool(run, 1000.0, lambda skill: 100.0)
    skeletons, problems = run.skeletons(pool)
    assert {s.main_skill for s in skeletons} == {"Spark"} and not problems and run.screen_extended
    assert "went on with Spark" in row(run)["detail"] and "Spark" not in run.not_central


def test_a_named_skill_with_no_damage_leaves_the_rest_to_the_screen():
    run = make_run(60.0, workers=2, skills=["Spark"], warm=20.0)
    skeletons, _ = run.skeletons(Pool(run, 16.0, lambda skill: 0.0 if skill == "Spark" else 100.0))
    assert skeletons and "Spark" not in run.payload["screen_shortlist"]


def test_the_wait_for_a_first_setup_ends():
    run = make_run(60.0, workers=2, warm=20.0)
    skeletons, problems = run.skeletons(Pool(run, 100000.0, lambda skill: 100.0))
    assert not skeletons and run.screen_unfinished["screened"] == 0
    assert run.now < 20.0 + 15.0 + 3 * screen_first.FIRST_SECONDS


def test_a_stop_ends_the_wait():
    run = make_run(60.0, workers=2, warm=20.0)
    run.should_cancel = lambda: run.now > 40.0 and "stop"
    run.skeletons(Pool(run, 1000.0, lambda skill: 100.0))
    assert run.now <= 41.0


def test_the_gates_clock_keeps_its_chunks():
    run = make_run(60.0)
    run.cpu_clock = True
    pool = Pool(run, 1.0, lambda skill: 0.0)
    run.elapsed = lambda: 0.0
    run.skeletons(pool)
    assert len(pool.calls) == 1 and all(len(c) == run_module.SCREEN_CHUNK for c in pool.calls[0][:-1])


def test_the_extension_starts_with_the_likely_skills(monkeypatch):
    from builder.search import screen_prior

    setups = [SimpleNamespace(main_skill=m, weapon=w) for m, w in
              (("Weak", "a"), ("Strong", "a"), ("Strong", "b"), ("Mine", "a"), ("Mine", "b"))]
    monkeypatch.setattr(screen_prior, "ranks", lambda ctx, s, skill_of, weapon_of: [0.1, 0.9, 0.8, 0.0, 0.0])
    order, own = screen_first.likely_first(None, setups, {"mine"})
    assert [(s.main_skill, s.weapon) for s in order] == [("Mine", "a"), ("Mine", "b"), ("Strong", "a"), ("Weak", "a"),
                                                         ("Strong", "b")] and own == 2


class Searched:
    """screen_task's Search as `keep_best` reads it."""

    def __init__(self, dps: float, fails: bool = False) -> None:
        self.dps, self.fails, self.build = dps, fails, SimpleNamespace(report="pool")

    def summary(self) -> dict:
        return {"dps": self.dps, "score": self.dps}

    def state(self) -> dict:
        assert self.build.report is None  # (after a stop the pool's report raises on every call)
        if self.fails:
            raise RuntimeError("no export")
        return {"xml": f"<x{self.dps}/>"}


def test_a_task_keeps_its_best_setups_build_only():
    results: list[dict] = []
    for dps in (10.0, 30.0, 20.0, 0.0):
        search = Searched(dps)
        results.append({"dps": dps, "score": dps})
        partial_build.keep_best(search, results)
        assert search.build.report == "pool"
    assert [bool(r.get("build")) for r in results] == [False, True, False, False]
    partial_build.keep_best(Searched(99.0, fails=True), [*results, {"dps": 99.0, "score": 99.0}])
    assert results[1]["build"]["state"]["xml"] == "<x30.0/>"


def test_the_run_keeps_the_best_setup_of_the_screen():
    run = SimpleNamespace()
    for score in (1.0, 3.0, 2.0):
        chunk = [{"build": {"dps": 5.0, "score": score, "state": {"xml": "<x/>"}}}, {"dps": 0.0}]
        partial_build.note_screened(run, chunk)
        assert "build" not in chunk[0]
    partial_build.note_screened(run, None)
    assert run.screened_build["score"] == 3.0
