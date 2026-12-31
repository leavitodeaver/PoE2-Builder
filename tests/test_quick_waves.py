"""(U330 I) The quick turns in waves (POE2_SEARCH_QUICK_WAVES, OFF by default): which setups each wave has, what goes on, and whole
runs on a clock of their own with a stand-in pool. No engine."""

from __future__ import annotations

import types

import pytest

from builder.search import fit_order, quick_turn, quick_waves, run as run_module, turn_plan
from builder.search.skeletons import Skeleton
from tests.test_searchb46_partial_build import Pool
from tests.test_turn_plan import Timed, make, stages  # noqa: F401  (make: a fixture)


def setup(skill: str, ascendancy: str = "Titan", weapon: str = "One Hand Mace", offhand: str | None = "Shield") -> Skeleton:
    return Skeleton("Warrior", ascendancy, skill, weapon, None, offhand)


def result(skeleton: Skeleton, dps: float, score: float | None = None, deficits: tuple = (), cut: tuple = ()) -> dict:
    import math

    return {"label": skeleton.label, "skeleton": skeleton.as_dict(), "dps": dps, "value": dps, "score": math.log(dps) if score is None else score,
            "deficits": list(deficits), "coarse": {"cut": list(cut)}}


SKILLS = ("Boneshatter", "Repulsion", "Hammer of the Gods", "Shockwave Totem")
MANY = [setup(skill, ascendancy, weapon, offhand) for skill in SKILLS for ascendancy in ("Titan", "Warbringer", "Amazon")
        for weapon, offhand in (("One Hand Mace", "Shield"), ("Two Hand Mace", None))]


@pytest.fixture
def waves(monkeypatch):
    for switch in (turn_plan.SWITCH, quick_turn.SWITCH, quick_waves.SWITCH):
        monkeypatch.setenv(switch, "1")


def test_as_many_waves_as_the_time_holds():
    assert quick_waves.count(190.0, 800, 5, 5) == 2 and quick_waves.count(60.0, 800, 5, 5) == 1
    assert quick_waves.count(190.0, 4, 5, 5) == 1  # (nothing left for a second one)
    assert quick_waves.count(190.0, 800, 2, 1) == 1  # (one engine takes two setups after each other)


def test_the_first_wave_goes_across_the_skills():
    assert [s.main_skill for s in quick_waves.first(MANY, 5)] == [*SKILLS, "Boneshatter"]


def test_a_later_wave_goes_on_from_the_best_and_never_tries_one_twice():
    tried = [MANY[0], MANY[6], MANY[12]]  # (three of the four skills, one ascendancy and weapon each; Boneshatter did best)
    batch = quick_waves.following(MANY, tried, 5)
    assert len(batch) == 5 and not {s.label for s in batch} & {s.label for s in tried}
    near = batch[:3]
    assert {s.main_skill for s in near} == {"Boneshatter"}
    changed = [(s.ascendancy != "Titan") + (s.weapon != "One Hand Mace") for s in near]
    assert changed == [1, 1, 1] and {s.ascendancy for s in near} == {"Titan", "Warbringer", "Amazon"}
    assert batch[3].main_skill == "Shockwave Totem"  # (the skill that had no turn yet)
    everything, done = [], []
    while batch := quick_waves.following(MANY, done, 5):
        everything += batch
        done += batch
    assert sorted(s.label for s in everything) == sorted(s.label for s in MANY)


def test_the_named_skills_own_builds_are_looked_at_wider_though_another_did_better():
    tried = [MANY[6], MANY[0]]  # (Repulsion did best, the request names Boneshatter)
    assert [s.main_skill for s in quick_waves.following(MANY, tried, 5)[:3]] == ["Repulsion"] * 3
    batch = quick_waves.following(MANY, tried, 5, {"boneshatter"})
    assert [s.main_skill for s in batch[:3]] == ["Boneshatter"] * 3 and len({s.label for s in batch}) == 5


def test_narrowing_never_drops_the_named_skills_own_build(monkeypatch):
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    monkeypatch.setenv(quick_waves.SWITCH, "1")
    said: list = []
    run = types.SimpleNamespace(emit=lambda *a, **k: said.append(k), with_required=lambda kept, ranked: kept)
    alive = [MANY[0], MANY[6], MANY[12]]
    read = [result(MANY[0], 5_000.0), result(MANY[6], 90_000.0), result(MANY[12], 50_000.0)]
    assert [s.label for s in quick_waves.narrowed(run, alive, read)] == [MANY[6].label]
    run.with_required = lambda kept, ranked: [*kept, ranked[-1]]
    assert [s.label for s in quick_waves.narrowed(run, alive, read)] == [MANY[6].label, MANY[0].label]
    assert quick_waves.narrowed(run, alive[:2], read[:2]) == alive[:2]  # (nothing to drop)


def test_a_build_goes_on_beside_the_best_only_where_it_is_near():
    run = types.SimpleNamespace(workers=5, with_required=lambda kept, ranked: kept)
    best, near, far = result(MANY[0], 50_000.0), result(MANY[1], 30_000.0), result(MANY[2], 20_000.0)
    assert quick_waves.chosen(run, [best, near, far]) == [best, near] and quick_waves.chosen(run, [best, far]) == [best]
    run.workers = 2
    assert quick_waves.chosen(run, [best, near]) == [best]  # (one engine each would be no search)
    run.workers = 10
    assert len(quick_waves.chosen(run, [result(s, 50_000.0 - i) for i, s in enumerate(MANY)])) == 3
    short = result(MANY[1], 60_000.0, score=1.0)  # (a requirement short: its score says so)
    assert quick_waves.behind(short, best)


@pytest.mark.parametrize("asked", [180.0, 300.0, 600.0, 1800.0])
@pytest.mark.parametrize("workers", [1, 2, 5, 10])
@pytest.mark.parametrize("main", [None, "Explosive Spear"])
def test_a_run_tries_more_setups_and_still_ends_in_time(make, waves, monkeypatch, asked, workers, main):
    monkeypatch.setenv(fit_order.SWITCH, "1")
    made = make(asked, workers, ascendancies=["Ritualist", "Amazon"], **({"main_skill": main} if main else {}))
    found = made.execute()
    quick = [args for kind, _, _, args in Timed.log if kind == "quick turn"]
    labels = [run_module.Skeleton(**a["skeleton"]).label for a in quick]
    assert len(labels) == len(set(labels)) and found["dps"]["full"] == 1234.0
    each = [seconds for kind, _, seconds, _ in Timed.log if kind == "quick turn"]
    if asked >= 600 and workers >= 5:
        assert len(quick) > quick_turn.lines(workers) and min(each) >= 0.9 * turn_plan.QUICK_NEED
    order = [kind for kind, _ in stages()]
    first = order.index("quick turn")
    assert "optimize_task" not in order[:first]  # (no probes)
    fine = {at: s for kind, at, s, _ in Timed.log if kind == "optimize_task"}
    assert fine and sum(fine.values()) > 5
    assert Timed.at <= 1.25 * asked


def test_the_best_build_goes_on_alone_after_the_first_round_and_is_filled_first(make, waves, monkeypatch):
    made = make(600.0, 5, ascendancies=["Ritualist", "Amazon"])
    real = Timed.run_tasks

    def open_ones(self, tasks, **more):
        out = real(self, tasks, **more)
        for i, answer in enumerate(out):
            if tasks[i][1].get("quick"):
                answer["coarse"] = {"seconds": 1.0, "cut": ["jewels"]}
                answer["score"] = 8.0
            elif isinstance(answer, dict) and tasks[i][0].endswith("optimize_task"):
                answer["dps"] = answer["value"] = 9000.0 + i
        return out

    monkeypatch.setattr(Timed, "run_tasks", open_ones)
    made.execute()
    rounds: dict[float, list] = {}
    for kind, at, _, args in Timed.log:
        if kind == "optimize_task":
            rounds.setdefault(at, []).append(args)
    first, *later = [rounds[at] for at in sorted(rounds)]
    assert len({run_module.Skeleton(**a["skeleton"]).label for a in first}) == 2
    assert all(0 < a["rest"] <= quick_waves.REST_MOST for a in first)
    assert later and not any("rest" in a for tasks in later for a in tasks)
    assert {run_module.Skeleton(**a["skeleton"]).label for a in later[0]} == {run_module.Skeleton(**first[-1]["skeleton"]).label}
    assert len(later[0]) == 5


def test_a_wave_that_fails_leaves_the_run_its_probes(make, waves):
    from tests.test_quick_turn_run import plain
    from tests.test_searchb46_partial_build import XML, finished

    made = make(600.0, 2)
    Pool.answers = {**Pool.answers, "optimize_task": lambda a: run_module.WorkerError("lost") if a.get("quick") else {
        **finished(a["skeleton"], 1234.0), "value": 1234.0, "goal": a["goal"], "evals": 1,
        "state": {"xml": XML, "equipped": {}, "active": {}, "press_choices": {}, "virtual": {}}}}
    real, Timed.run_tasks = Timed.run_tasks, plain
    try:
        assert made.execute()["dps"]["full"] == 1234.0
    finally:
        Timed.run_tasks = real


def test_off_nothing_changes(monkeypatch):
    monkeypatch.delenv(quick_waves.SWITCH, raising=False)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    assert not quick_waves.on()
    run, tasks = types.SimpleNamespace(rest_open={MANY[0].label}), [("x", {"skeleton": MANY[0].as_dict()})]
    quick_waves.rest(run, tasks, 60.0)
    assert "rest" not in tasks[0][1]
    alive = MANY[:2]
    assert quick_waves.narrowed(run, alive, [result(MANY[1], 5.0)]) is alive
    monkeypatch.setenv(quick_waves.SWITCH, "1")
    monkeypatch.delenv(quick_turn.SWITCH)
    assert not quick_waves.on()  # (waves of what isn't there)
