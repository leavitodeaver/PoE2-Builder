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


# (FINALIZE3; F41 (a) + (b), the manager's ruling 11 Dec 10:27) finalize's hard end: the user's time + max(30 s, 10%)

def test_finalize_hard_seconds(monkeypatch):
    from builder.search.run import finalize_hard_seconds

    assert finalize_hard_seconds(120.0, 100.0) == pytest.approx(50.0)  # (grace 30 s: 10% of 120 is less)
    assert finalize_hard_seconds(600.0, 500.0) == pytest.approx(160.0)  # (grace 60 s)
    assert finalize_hard_seconds(120.0, 400.0) == 0.0  # (the search overran: finalize runs its least form)
    assert finalize_hard_seconds(120.0, 100.0, cpu_clock=True) is None
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_HARD", "0")
    assert finalize_hard_seconds(120.0, 100.0) is None


class Now:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def test_finalize_clock_clamps_and_names_its_cuts(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    off = inner.FinalizeClock(None)
    assert not off.past() and off.clamp(5000.0) == 5000.0
    hard = inner.FinalizeClock(30.0)
    assert hard.clamp(2000.0) == 1030.0 and hard.clamp(1010.0) == 1010.0 and not hard.past()
    now.t = 1031.0
    assert hard.past()
    build, trace = SimpleNamespace(score=1.5), []
    hard.cut(build, "gem levels", "cut, said", trace)
    assert hard.cuts == ["gem levels"] and build.unfinished[0]["step"] == "finalize"
    assert build.unfinished[0]["part"] == "gem levels" and "time limit" in trace[0][0]


class FinishBuild:
    """A build whose finishing passes alternate between two DPS readings (never at rest)."""

    def __init__(self):
        self.state = 0
        self.score, self.stats = 1.0, {}
        self.objective = SimpleNamespace(dps=lambda stats: 100.0 if self.state % 2 else 120.0)

    def snapshot(self):
        return {"state": self.state, "score": self.score}

    def restore(self, snap):
        self.state, self.score = snap["state"], snap["score"]


def test_the_hard_end_caps_the_finish_passes_and_keeps_the_lower_state(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    build = FinishBuild()
    search = SimpleNamespace(build=build)

    def one_pass():
        build.state += 1
        build.score += 0.1 if build.state % 2 == 0 else -0.1

    hard = inner.FinalizeClock(10.0)
    now.t = 2000.0  # (past the hard end before the finish)
    inner.finish_to_rest(search, one_pass, done=1, hard=hard)
    assert search.finish_passes == 2 and search.finish_cut and not search.finish_at_rest  # (one pass, then the cap)
    assert build.objective.dps(None) == 100.0  # (the lower of the last two states delivered: the guard held)
    assert "time limit" in search.finish_note
    build2 = FinishBuild()
    search2 = SimpleNamespace(build=build2)

    def pass2():
        build2.state += 1

    inner.finish_to_rest(search2, pass2, done=1, hard=inner.FinalizeClock(None))  # (no hard end: the old cap)
    assert search2.finish_passes == inner.FINISH_PASSES and not search2.finish_cut


def test_finalize_task_is_wired_to_the_hard_end():
    import inspect

    from builder.search import run as run_module

    source = inspect.getsource(inner.finalize_task)
    for wired in ("hard = FinalizeClock(hard_end)", "hard.past(fresh_ahead)",  # (FINALIZE7: each cut by its measured cost)
                  "hard.clamp(clock.now() + fill_seconds)",
                  "hard_end=None if hard.end is None else hard.before(", "finish_to_rest(search, finished_pass, done=1, hard=hard,",  # (FINALIZE6)
                  'hard.cut(build, "reapply check"', "finish_relevel(search, hard, trace"):
        assert wired in source, wired
    assert '**({"hard_end": hard_end} if hard_end is not None else {})' in inspect.getsource(run_module.Run)


def _option(name, level, price=0.0):
    return SimpleNamespace(name=name, level=level, price=price, raw=name, unique=False)


def test_bare_short_list_keeps_the_highest_levels():
    from builder.search import gear

    options = [_option(f"b{i}", i % 9, price=i) for i in range(20)]
    short = gear.bare_short_list(options)
    assert len(short) == gear.BARE_SHORT and [o.level for o in short] == [8, 8, 7, 7, 6, 6]
    assert [o.price for o in short[:2]] == [8, 17]  # (cheapest first among equals)


def _bare_gear(options):
    from builder.search import gear

    g = gear.Gear.__new__(gear.Gear)
    objective = SimpleNamespace(deficits=lambda stats: [], dps=lambda stats: 0.0)
    g.build = SimpleNamespace(equipped={"Belt": None}, locked_slots=set(), score=1.0, stats={}, objective=objective,
                              spent=lambda: 0.0)
    g.slots = ["Belt"]
    g.ctx = SimpleNamespace(budget=10.0)
    g.scored = []
    g.restriction = lambda slot: None
    g.candidates = lambda slot: list(options)
    g.allowed = lambda slot, o: True
    g.deltas = lambda slot, raws: (g.scored.append(len(raws)) or [(1.0 + i * 0.001, {}) for i in range(len(raws))])
    g.adjusted = lambda score, o: score
    g.put = lambda slot, o: g.build.equipped.__setitem__(slot, o)
    g.settle = lambda: None
    return g


def test_bare_fill_scores_a_short_list_past_the_window(monkeypatch):
    options = [_option(f"b{i}", i) for i in range(40)]
    g = _bare_gear(options)
    out = g.bare_fill(short=True)
    from builder.search import gear

    assert g.scored == [gear.BARE_SHORT] and g.bare_short == ["Belt"] and out[0]["short"] == gear.BARE_SHORT
    assert g.build.equipped["Belt"] is not None  # (never empty)
    g = _bare_gear(options)
    g.bare_fill()
    assert g.scored == [40] and g.bare_short == []  # (in time: every candidate, as before)
    monkeypatch.setenv("POE2_SEARCH_BARE_SHORT", "0")
    g = _bare_gear(options)
    g.bare_fill(short=True)
    assert g.scored == [40]


def test_a_short_bare_fill_reweighs_once():
    """(POE2T20719: 7 slots x a ~70 s reweigh made "fillers" 538 s) past the window: one reweigh after the last put."""
    options = [_option(f"b{i}", i) for i in range(40)]
    g = _bare_gear(options)
    g.slots = ["Belt", "Boots", "Gloves"]
    g.build.equipped = {s: None for s in g.slots}
    weighs = []
    g.bare_fill(lambda: weighs.append(1), short=True)
    assert len(weighs) == 1 and all(g.build.equipped[s] is not None for s in g.slots)
    g = _bare_gear(options)
    g.slots = ["Belt", "Boots", "Gloves"]
    g.build.equipped = {s: None for s in g.slots}
    weighs.clear()
    g.bare_fill(lambda: weighs.append(1))
    assert len(weighs) == 3  # (in time: after each put, as before)


def test_why_items_is_cut_past_the_hard_end_and_timed_otherwise():
    import inspect

    source = inspect.getsource(inner.finalize_task)
    assert 'hard.cut(build, "why each item"' in source and 'trace.append(["why items"' in source


def test_past_the_hard_end_the_audit_index_build_is_cut_and_said():
    import inspect

    from builder.ledger import coverage

    assert inner.blind_spot_index_ready() == (coverage._build_index.cache_info().currsize > 0)
    source = inspect.getsource(inner.finalize_task)
    assert "if hard.past(audit_ahead) and not index_ready:" in source and 'hard.cut(build, "not-modeled list"' in source


def test_late_fill_skips_its_opening_weigh_past_its_deadline():
    import inspect

    from builder.search import gear

    import re

    source = inspect.getsource(gear.Gear._late_fill)  # (FINALIZE5: late_fill is its hard-stopped wrapper)
    # (FINALIZE9, SEARCHB30's find on t179: SEARCHB28 gave late_order an `until=` window, so the call spans two lines
    # there; the pin is the rule, not one spelling: the order screen runs only in time)
    assert "in_time = clock.now() < deadline or" in source
    assert re.search(r"self\.late_order\(slots[^\n]*(?:\n[^\n]*)?\bif in_time else slots", source), source
