"""(U330 A) The time asked is shared out before the search begins (POE2_SEARCH_PLAN_TURNS, OFF by default). A whole run on a
clock of its own, with a stand-in pool: no engine."""

from __future__ import annotations

import pytest

from builder.search import finish_search, run as run_module, tail_costs, turn_plan
from tests.test_searchb46_partial_build import Pool, finished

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
    assert found.fine >= found.quick or found.quick < 40  # (the fine turns get the most, but for the shortest runs)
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
