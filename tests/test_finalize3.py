"""(FINALIZE3) The slow screen cut (UIBREAK3 F39 / BUILDTEST7 F5, measured POE2T20717 / 20718): a cut keeps the setup in
flight's reading once its own build is scored (SCREEN_PARTIAL), and the workers pay their first-task cost before the
screen's share is counted (Run.warm_workers). Pure: no PoB (Search and the pool are stubbed)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.pob.pool import Cancelled
from builder.search import inner


class FakeSearch:
    """screen_task's Search: setup scores the build; gear_round is where the cut lands (`cut_at`)."""
    cut_at = "gear"
    blockers: list = []

    def __init__(self, engine, report, payload, skeleton, index):
        self.skeleton = SimpleNamespace(main_skill=skeleton["main_skill"])
        self.ctx = SimpleNamespace(request=SimpleNamespace(main_skill=None))
        self.usage = SimpleNamespace(blockers=lambda main: list(FakeSearch.blockers))
        self.assumptions = SimpleNamespace(mods=None)
        objective = SimpleNamespace(value=lambda stats: 50.0, dps=lambda stats: 50.0)
        self.build = SimpleNamespace(stats={"CombinedDPS": 50.0}, score=3.9, objective=objective)

        def gear_round(deadline):
            if FakeSearch.cut_at == "gear":
                raise Cancelled()
        self.gear = SimpleNamespace(gear_round=gear_round)

    def setup(self, quests=True):
        if FakeSearch.cut_at == "setup":
            raise Cancelled()


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(inner, "Search", FakeSearch)
    monkeypatch.setattr(inner, "use_cpu_clock", lambda payload, engine: None)
    FakeSearch.cut_at, FakeSearch.blockers = "gear", []
    return FakeSearch


SETUPS = [{"main_skill": "Arc"}, {"main_skill": "Spark"}]


def test_a_cut_after_the_setup_keeps_its_reading(fake):
    out = inner.screen_task(None, None, {}, SETUPS)
    assert len(out) == 1 and out[0]["skeleton"] == SETUPS[0] and out[0]["partial"] is True
    assert out[0]["dps"] == 50.0 and out[0]["rank"] == 50.0  # (the setup's own reading; the next setup never started)


def test_a_cut_inside_the_setup_keeps_nothing(fake):
    fake.cut_at = "setup"
    assert inner.screen_task(None, None, {}, SETUPS) == []


def test_a_blocked_skill_keeps_no_partial_reading(fake):
    fake.blockers = ["needs a combo"]
    assert inner.screen_task(None, None, {}, SETUPS) == []


def test_switch_off_drops_the_setup_in_flight(fake, monkeypatch):
    monkeypatch.setattr(inner, "SCREEN_PARTIAL", False)
    assert inner.screen_task(None, None, {}, SETUPS) == []


class WarmPool:
    def __init__(self, size):
        self.size, self.calls = size, []

    def run_tasks(self, tasks, should_cancel=None, **kw):
        self.calls.append(tasks)
        return [2.5 for _ in tasks]


def make_run(cpu_clock=False):
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    request = {"schema_version": 1, "name": "f3", "level": 90, "main_skill": None, "ascendancies": ["Blood Mage"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    return run_module.Run(BuildRequest(**request), seconds=60.0, workers=2, cpu_clock=cpu_clock)


def test_warm_workers_runs_one_warm_task_per_worker(monkeypatch):
    run = make_run()
    pool = WarmPool(2)
    run.warm_workers(pool)
    assert [name for name, _ in pool.calls[0]] == ["builder.search.inner:warm_task"] * 2
    for off in ({"env": "0"}, {"cpu": True}, {"stub": True}):
        if "env" in off:
            monkeypatch.setenv("POE2_SEARCH_SCREEN_WARM", "0")
        run = make_run(cpu_clock=bool(off.get("cpu")))
        pool = WarmPool(0 if off.get("stub") else 2)
        run.warm_workers(pool)
        assert pool.calls == []


def test_warm_task_builds_the_context(monkeypatch):
    seen = []
    monkeypatch.setattr("builder.search.context.context_for", lambda payload: seen.append(payload))
    assert inner.warm_task(None, None, {"x": 1}) >= 0.0 and seen == [{"x": 1}]
