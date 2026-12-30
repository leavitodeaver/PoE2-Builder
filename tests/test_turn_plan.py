"""(U330 A) The time asked is shared out before the search begins (POE2_SEARCH_PLAN_TURNS, OFF by default). A whole run on a
clock of its own, with a stand-in pool: no engine."""

from __future__ import annotations

import pytest

from builder.search import finish_search, run as run_module, tail_costs, turn_plan
from tests.test_searchb46_partial_build import Pool, finished
from tests.test_searchd11_floor_wiring import FloorPool, one_part, stubbed  # noqa: F401

STARTS = 40.0  # engines and first tasks, as POE2T39842 read


class Timed(Pool):
    """Tasks that take the time they are told: a wave of them the longest of its own."""
    at = 0.0
    log: list = []

    def run_tasks(self, tasks, should_cancel=None, on_result=None, **_):
        out: list = []
        for begin in range(0, len(tasks), self.size):
            wave = tasks[begin:begin + self.size]
            if wave[0][0].endswith("screen_task") and should_cancel is not None and should_cancel():
                out += [run_module.WorkerError("cancelled")] * len(wave)
                continue
            took = 0.0
            for name, args in wave:
                kind = name.split(":")[1]
                kind = "quick turn" if args.get("quick") else kind
                seconds = {"warm_task": STARTS, "screen_task": 7.0 * len(args.get("skeletons", ())), "finalize_task": 60.0}.get(
                    kind, args.get("seconds", 0.0))
                Timed.log.append((kind, Timed.at, seconds, args))
                took = max(took, seconds)
            Timed.at += took
            for i, answer in enumerate(super().run_tasks(wave)):
                if wave[i][1].get("quick"):
                    answer = {**answer, "dps": 5000.0 - 10 * (begin + i), "value": 5000.0 - 10 * (begin + i), "coarse": {"seconds": 1.0}}
                out.append(answer)
                if on_result is not None:
                    on_result(begin + i, answer)
        return out


@pytest.fixture
def make(monkeypatch):
    from builder.request.schema import BuildRequest

    monkeypatch.setattr(run_module, "EnginePool", Timed)
    monkeypatch.setattr(run_module, "shopping_list", lambda *a, **k: [])
    monkeypatch.setattr(Pool, "answers", {"finalize_task": lambda a: finished(a["skeleton"], 1234.0)})
    monkeypatch.setattr(Pool, "made", [])
    monkeypatch.setattr(Timed, "at", 0.0)
    monkeypatch.setattr(Timed, "log", [])
    monkeypatch.setattr(run_module.clock, "now", lambda: Timed.at)

    def build(seconds: float, workers: int, **asked):
        request = BuildRequest(**{"class_name": "Huntress", "ascendancies": ["Ritualist"], "level": 90,
                                  "budget": {"gear_tier": "endgame"}, "objective": "boss", **asked})
        made = run_module.Run(request, workers=workers, seconds=seconds)
        monkeypatch.setattr(made.ctx.compiled, "checks", [])
        return made

    return build


def stages() -> list[tuple[str, float]]:
    """(stage, when it began), one entry for a stage's tasks that follow each other."""
    seen: list[tuple[str, float]] = []
    for kind, at, _, _ in Timed.log:
        if not seen or seen[-1][0] != kind:
            seen.append((kind, at))
    return seen


@pytest.mark.parametrize("asked", [180.0, 600.0, 1800.0])
@pytest.mark.parametrize("named", [False, True])
def test_the_shares_add_up_and_leave_every_stage_its_time(asked, named):
    found = turn_plan.shares(asked, STARTS, named, not named, tail_costs.DEFAULTS)
    assert found.start + found.choose + found.quick + found.fine + found.delivery == pytest.approx(asked)
    assert min(found.choose, found.quick, found.fine, found.delivery) > 0
    assert found.fine >= 0.6 * found.quick and (asked < 600 or found.fine >= found.quick)
    assert found.quick >= min(turn_plan.QUICK_NEED, 0.4 * (asked - found.start - found.delivery))  # (enough to fill a build)
    assert found.delivery <= turn_plan.DELIVERY_MOST * asked + 1e-9
    assert found.start <= found.screen_end <= found.choose_end


@pytest.mark.parametrize("asked, least", [(180.0, 30.0), (600.0, 200.0), (1800.0, 900.0)])
def test_the_improving_rounds_have_most_of_the_time(make, monkeypatch, asked, least):
    """Before: nothing was left for them at 180 and at 600 s."""
    monkeypatch.setenv(turn_plan.SWITCH, "1")
    made = make(asked, 2, main_skill="Explosive Spear")
    made.execute()
    finish = next(at for kind, at, _, _ in Timed.log if kind == "finalize_task")
    assert finish - made.shares.choose_end >= least and Timed.at <= 1.25 * asked


def test_off_the_plan_is_the_old_one(make, monkeypatch):
    monkeypatch.delenv(turn_plan.SWITCH, raising=False)
    made = make(600.0, 2)
    monkeypatch.setattr(Timed, "at", Timed.at + STARTS)
    probe, finalize = made.plan(6)
    assert finalize > 300 and getattr(made, "shares", None) is None
    assert not turn_plan.choosing_over(made, 1e9, 6) and turn_plan.screen_chunk(6) == 6
    assert turn_plan.screen_seconds(made, 0.25, True) == 150.0
    made.execute()
    assert "quick turn" not in [kind for kind, *_ in Timed.log]


class Clock:
    """A run at `at` seconds of 600."""
    seconds = 600.0

    def __init__(self, at: float) -> None:
        self.at = at

    def elapsed(self) -> float:
        return self.at

    def remaining(self) -> float:
        return self.seconds - self.at


def test_the_finish_improves_until_the_time_asked(monkeypatch):
    """Before: until a tenth past it, and the reading came after that."""
    monkeypatch.setenv(turn_plan.SWITCH, "1")
    assert turn_plan.finish_seconds(Clock(470.0), 280.0) == 130.0
    assert turn_plan.finish_seconds(Clock(640.0), 110.0) == turn_plan.FINISH_LEAST
    assert turn_plan.finish_seconds(Clock(1.0), None) is None
    monkeypatch.delenv(turn_plan.SWITCH)
    assert turn_plan.finish_seconds(Clock(470.0), 280.0) == 280.0


def test_a_second_lines_finish_is_not_waited_for_past_the_grace(monkeypatch):
    monkeypatch.setenv(turn_plan.SWITCH, "1")
    asked = turn_plan.other_lines(Clock(760.0), 3)
    assert list(asked["spare"]) == [1, 2] and asked["give_up"](5.0, [{}, None, None])
    assert not asked["give_up"](5.0, [run_module.WorkerError("lost"), None, None])  # (then it is the only build)
    assert not turn_plan.other_lines(Clock(650.0), 2)["give_up"](5.0, [{}, None])
    assert turn_plan.other_lines(Clock(760.0), 1) == {}
    monkeypatch.delenv(turn_plan.SWITCH)
    assert turn_plan.other_lines(Clock(760.0), 3) == {}


@pytest.mark.parametrize("on", [False, True])
def test_a_one_part_run_keeps_its_finishs_time_and_ends_it(stubbed, monkeypatch, on):  # noqa: F811
    """POE2T39914: "the jewels" for 360 s took 759, its finish had 36 s kept back and no end. POE2T39934: 545 s; without the
    steps' measured costs nothing in the finishing passes was bounded, and they searched the choices once more (40 s)."""
    monkeypatch.setenv(turn_plan.SWITCH, "1" if on else "0")
    given, answer = {}, FloorPool.run_tasks

    def seen(self, tasks, **more):
        given.update({name.split(":")[-1]: args for name, args in tasks})
        return answer(self, tasks, **more)

    monkeypatch.setattr(FloorPool, "run_tasks", seen)
    run = stubbed(one_part())
    run.cpu_clock, run.seconds = False, 360.0
    run.execute()
    kept = turn_plan.delivery(360.0, tail_costs.costs(2, measured=True))
    if on:
        assert given["focus_task"]["seconds"] <= 360.0 - kept
        assert kept <= given["finalize_task"]["hard_end"] <= 360.0
        assert given["seed_finalize_task"]["hard_end"] == given["finalize_task"]["hard_end"]
        assert given["finalize_task"]["light"]["finish pass"] > 0.0
    else:
        assert given["focus_task"]["seconds"] > 300.0
        assert not {"hard_end", "light"} & set(given["finalize_task"]) and "hard_end" not in given["seed_finalize_task"]


def test_a_step_of_the_finish_has_no_window_of_its_own_past_the_end_unless_something_is_empty(monkeypatch):
    """POE2T39920: 107 s of looking again past the time asked, on a build with nothing open."""
    monkeypatch.setenv(turn_plan.SWITCH, "1")
    assert turn_plan.late_window(30.0, empty=False) == 0.0 and turn_plan.late_window(30.0, empty=True) == 30.0
    monkeypatch.delenv(turn_plan.SWITCH)
    assert turn_plan.late_window(30.0, empty=False) == 30.0


def test_the_last_choice_begins_only_if_the_rest_fits_and_has_an_end(monkeypatch):
    """POE2T39962: it began a moment before the end and took 52 s."""
    import types

    from builder.search import inner

    now, asked = [100.0], []
    monkeypatch.setattr(inner.clock, "now", lambda: now[0])
    monkeypatch.setattr(inner, "kept_stop", lambda search, end, phase, fn, *args: asked.append((end, phase)) or (fn(*args), False))
    search = types.SimpleNamespace(final_choices=lambda: True)
    hard = inner.FinalizeClock(60.0)
    monkeypatch.setenv(turn_plan.SWITCH, "1")
    step, owe = turn_plan.last_choice(search, hard, 40.0)
    assert owe == 40.0 and not hard.past(owe) and step() is True and asked == [(120.0, "final choices")]
    now[0] = 121.0
    assert hard.past(owe) and not hard.past()
    assert turn_plan.last_choice(search, inner.FinalizeClock(None), 40.0) == (search.final_choices, 0.0)  # (a build only scored)
    monkeypatch.delenv(turn_plan.SWITCH)
    assert turn_plan.last_choice(search, hard, 40.0) == (search.final_choices, 0.0)


@pytest.mark.parametrize("on, left, looks", [(True, 0, []), (True, 5, ["points"]), (False, 0, ["look"])])
def test_the_last_look_past_the_end_only_places_what_is_left(monkeypatch, on, left, looks):
    import types

    from builder.search import inner, last_look

    monkeypatch.setenv(turn_plan.SWITCH, "1" if on else "0")
    seen: list = []
    monkeypatch.setattr(last_look, "on", lambda: True)
    monkeypatch.setattr(last_look, "dead_passives", lambda *a: seen.append("look"))
    monkeypatch.setattr(last_look, "told", lambda *a: "last look, passives")
    monkeypatch.setattr(last_look, "quick_seconds", lambda tree: 1.0)
    monkeypatch.setattr(inner, "kept_stop", lambda search, end, phase, fn, *args: (fn(*args), False))
    monkeypatch.setattr(inner, "quick_fill_round", lambda *a: seen.append("points"))
    build = types.SimpleNamespace(score=1.0, snapshot=lambda: {"score": 1.0})
    search = types.SimpleNamespace(build=build, tree=types.SimpleNamespace(points_left=lambda: left))
    inner.last_look_step(search, "passives", inner.FinalizeClock(0.0), 40.0, [])
    assert seen == looks
