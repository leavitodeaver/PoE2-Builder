"""(FINALIZE5; the manager's ruling 11 Dec 23:25) finalize's quick point fill runs FIRST, before the optional steps, and
ends by the run's hard end under the build's hard stop, keeping what it committed; points still left are named. Pure: no
PoB."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

from builder.search import inner
from builder.search.state import OutOfTime

from tests.test_finalize4 import FillBuild, Now, _fill_tree


class SlowBuild(FillBuild):
    """FillBuild on a slow worker: each commit costs `cost` seconds, and Build.tick's hard stop fires after the commit is
    scored (stop_at cleared once), as state.Build does."""

    def __init__(self, now, cost=3.0):
        super().__init__()
        self.now, self.cost, self.stop_at, self.stopped = now, cost, None, False

    def allocate(self, add=(), remove=(), attribute=None):
        super().allocate(add, remove, attribute)
        self.now.t += self.cost
        if self.stop_at is not None and self.now.t > self.stop_at:
            self.stop_at, self.stopped = None, True
            raise OutOfTime()


def _slow_search(now, cost=3.0):
    t = _fill_tree()
    t.build = SlowBuild(now, cost)
    calls = []
    search = SimpleNamespace(tree=t, build=t.build, weigh_uptimes=lambda: calls.append("weigh"),
                             step=lambda phase, fn, *a: calls.append(phase) or fn(*a))
    return search, calls


def test_a_slow_worker_spends_points_inside_the_hard_end_and_names_the_rest(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    search, _ = _slow_search(now)
    trace = []
    end = now.t + 10.0  # (the hard end: 10 s left, each commit 3 s)
    spent = inner.quick_fill_round(search, end, trace)
    # (commits at 1003, 1006, 1009 in time; the fourth's recalculation ends at 1012, past the end: the stop fires there,
    # that point is kept (it doesn't score worse), and nothing more runs)
    assert spent == 4 and search.tree.points_left() == 6
    assert now.t <= end + search.build.cost  # (at most one evaluation past the end: the stop fires at the first one)
    assert search.points_stop == "time" and search.quick_filled
    assert "ended by the run's time limit" in trace[0][0] and "points left 10 -> 6" in trace[0][0]
    assert search.build.stop_at is None and not search.build.stopped  # (the build's own stop put back)
    row = inner.spent_points_row(SimpleNamespace(tree=search.tree, points_stop=search.points_stop,
                                                 unfinished=[], build=search.build))
    assert row is not None and "6 passive points unspent" in row["detail"]


def test_a_stop_inside_the_what_if_batch_commits_nothing_and_says_so(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    search, _ = _slow_search(now)

    def evaluate(cands):
        raise OutOfTime()
    search.tree.evaluate = evaluate
    trace = []
    inner.quick_fill_round(search, now.t + 5.0, trace)
    assert search.tree.points_left() == 10 and search.tree.quick_cut and search.points_stop == "time"


def test_a_commit_the_stop_cuts_is_still_taken_back_if_worse(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    search, _ = _slow_search(now)
    t = search.tree

    def evaluate(cands):  # (the loser, target 3, ranked first)
        for c in cands:
            c.value, c.stamp = (1.0 if c.id == 3 else 0.1) / c.cost, t.round
    t.evaluate = evaluate
    inner.quick_fill_round(search, now.t + 1.0, [])  # (its first commit's recalculation passes the end)
    assert 3 not in t.build.nodes and t.points_left() == 10 and t.quick_cut


def test_with_no_time_left_the_fill_spends_nothing_and_names_the_points(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    search, _ = _slow_search(now)
    trace = []
    inner.quick_fill_round(search, now.t - 1.0, trace)  # (finalize started past its hard end)
    assert search.tree.points_left() == 10 and search.points_stop == "time"


def test_after_the_first_step_fill_the_spend_window_only_refines(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "QUICK_FILL", True)
    search, calls = _slow_search(now, cost=0.0)
    search.build.budget = 20  # (more points than the fill's targets: some are left for the window)
    inner.quick_fill_round(search, now.t + 60.0, [])
    passes = []
    monkeypatch.setattr(inner, "tree_pass_round", lambda s, sec, tr, label="", weigh_first=True:
                        passes.append((label, sec, weigh_first)))
    calls.clear()
    inner.spend_points_round(search, 20.0, [])
    assert "quick point fill" not in calls  # (not a second time)
    assert passes == [("unspent points", 20.0, False)]  # (the refinement, without the extra weigh)


def test_finalize_runs_the_fill_before_the_optional_steps():
    src = inspect.getsource(inner.finalize_task)
    fill = src.index("quick_fill_round(search, hard.clamp(")
    assert fill < src.index('search.step("press rates"') < src.index("search.weigh_uptimes()")
    assert src.index("search.include_in_full_dps()") < fill  # (its score basis: Full DPS)


def test_the_switch_off_gives_finalize4s_order(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "QUICK_FILL", True)
    monkeypatch.setattr(inner, "QUICK_FILL_FIRST", False)
    search, calls = _slow_search(now, cost=0.0)
    inner.spend_points_round(search, 0.0, [])  # (no window: FINALIZE4's fill inside the spend, as before)
    assert calls[0] == "quick point fill" and search.tree.points_left() == 3


# (FINALIZE5, task 2; POE2T20723) a run that skips the skill screen warms its workers BEFORE the plan reads the time

class SlowWarmPool:
    """A pool whose warm tasks take `cost` seconds of the run's clock (the first-task imports on a busy PC)."""

    def __init__(self, size, now, cost):
        self.size, self.calls, self.now, self.cost = size, [], now, cost

    def run_tasks(self, tasks, should_cancel=None, **kw):
        self.calls.append([name for name, _ in tasks])
        self.now.t += self.cost
        return [1.0 for _ in tasks]


def test_a_named_main_run_warms_its_workers_before_the_plan_and_says_so(monkeypatch):
    from tests.test_finalize3 import make_run
    from builder.search import run as run_module

    now = Now()
    monkeypatch.setattr(run_module.clock, "now", now)
    run = make_run()
    pool = SlowWarmPool(2, now, 80.0)
    run.warm_before_plan(pool)
    assert pool.calls == [["builder.search.inner:warm_task"] * 2] and run.warmed
    assert run.warm_seconds == 80.0 and any("took 80 s of the time asked" in n for n in run.notes)
    run.warm_before_plan(pool)  # (warmed already, by the screen or before: not again)
    assert len(pool.calls) == 1


def test_a_quick_warm_adds_no_note_and_the_switch_off_warms_nothing(monkeypatch):
    from tests.test_finalize3 import make_run
    from builder.search import run as run_module

    now = Now()
    monkeypatch.setattr(run_module.clock, "now", now)
    run = make_run()
    run.warm_before_plan(SlowWarmPool(2, now, 2.0))
    assert run.warmed and not any("search code took" in n for n in run.notes)
    monkeypatch.setenv("POE2_SEARCH_WARM_BEFORE_PLAN", "0")
    run2, pool = make_run(), SlowWarmPool(2, now, 2.0)
    run2.warm_before_plan(pool)
    assert pool.calls == []
    monkeypatch.delenv("POE2_SEARCH_WARM_BEFORE_PLAN")
    run3, pool = make_run(cpu_clock=True), SlowWarmPool(2, now, 2.0)  # (the gates' CPU clock: unchanged)
    run3.warm_before_plan(pool)
    assert pool.calls == []


def test_execute_warms_before_it_plans():
    from builder.search import run as run_module

    src = inspect.getsource(run_module.Run.execute)
    assert src.index("self.warm_before_plan(pool)") < src.index("probe, finalize = self.plan(len(skeletons))")


# (FINALIZE5, task 3; MODEL15 section 13 (b), bt32) the delivered press split rides in the result and a re-score applies it

class PressSearch:
    """A search whose objective holds PRESS_CHOICES; press_sync keeps the names it has press rows for."""

    def __init__(self, rows):
        from builder.search.models import PRESS_CHOICES

        self.key, self.rows, self.calls = PRESS_CHOICES, set(rows), []
        self.build = SimpleNamespace(objective=SimpleNamespace(**{PRESS_CHOICES: {}}))
        self.gems = SimpleNamespace(refresh_infused=lambda: False)
        self.settles = 0

    def press_sync(self):
        choices = getattr(self.build.objective, self.key)
        setattr(self.build.objective, self.key, {k: v for k, v in choices.items() if k in self.rows})
        self.calls.append("sync")
        return True

    def settle(self):
        self.settles += 1
        self.calls.append("settle")
        return self.settles < 2  # (at rest on the second)

    def weigh_life(self):
        self.calls.append("life")

    def weigh_uptimes(self):
        self.calls.append("uptimes")


def test_the_delivered_press_split_is_applied_and_the_build_settled_on_it():
    from builder.search.models import press_choices

    search = PressSearch({"Poisonburst Arrow", "Plague Bearer"})
    delivered = {"Poisonburst Arrow": 1.25, "Plague Bearer": 0.0, "Gone Skill": 2.0}
    dropped = inner.apply_press_choices(search, delivered)
    assert press_choices(search.build) == {"Poisonburst Arrow": 1.25, "Plague Bearer": 0.0}
    assert dropped == ["Gone Skill"]  # (no press row in this build: named, not silently kept)
    assert search.calls == ["sync", "settle", "settle", "life", "uptimes"]  # (settled to rest, then weighed)


def test_finalize_carries_the_split_and_hands_it_to_the_fresh_score():
    src = inspect.getsource(inner.finalize_task)
    assert '"press_choices": dict(delivered_press)' in src and "press=delivered_press" in src
    assert src.index("delivered_press = press_choices(build)") < src.index("result = {")
    fresh = inspect.getsource(inner.fresh_score)
    assert fresh.index('fresh.press_round(float("inf"))') < fresh.index("apply_press_choices(fresh, press)")
    assert "FRESH_PRESS" in fresh  # (POE2_SEARCH_FRESH_PRESS=0: its own choice, as before)


def test_the_run_result_forwards_the_press_split():
    from builder.search import run as run_module

    assert '"press_choices": final.get("press_choices")' in inspect.getsource(run_module)  # (POE2T20727: dropped before)


# (FINALIZE5; AUDIT86 A67-179) a Keystone, or a node with a drawback line, is kept by the quick fill only for a REAL gain

class FlatBuild(FillBuild):
    """Targets 1-6: 1 gains 0.1, 2 a Keystone gaining nothing, 4 a node with a drawback line gaining nothing, 5 a plain
    node gaining nothing, 6 a Keystone gaining 0.2."""

    GAIN = {1: 0.1, 2: 0.0, 4: 0.0, 5: 0.0, 6: 0.2}

    def allocate(self, add=(), remove=(), attribute=None):
        self.nodes |= set(add)
        self.nodes -= set(remove)
        self.score = 1.0 + sum(self.GAIN.get(n, 0.0) for n in self.nodes)


def _flat_tree():
    from builder.search import tree as tree_module

    t = _fill_tree()
    t.build = FlatBuild()
    kinds = {2: "Keystone", 6: "Keystone"}
    lines = {4: ("Energy Shield does not Recharge",), 5: ("10% increased maximum Life",), 1: ("8% reduced Mana Cost",)}
    asked = []

    def frontier(limit, lines_wanted=False, **kw):
        asked.append(kw.get("lines", lines_wanted))
        return [tree_module.Candidate(i, (i,), kind=kinds.get(i, "Notable"), lines=lines.get(i, ()))
                for i in (1, 2, 4, 5, 6) if i not in t.build.nodes]
    t.frontier = lambda limit, lines=False: frontier(limit, lines=lines)
    t.asked = asked
    return t


def test_the_quick_fill_takes_a_keystone_or_a_drawback_only_for_a_real_gain(monkeypatch):
    from builder.search import tree as tree_module

    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    t = _flat_tree()
    t.quick_fill(deadline=2000.0)
    assert t.build.nodes == {1, 5, 6}  # (6: a Keystone with a real gain; 5: plain, gains nothing, still a point spent)
    assert t.asked and all(t.asked)  # (the fill asks the frontier for the nodes' lines)
    monkeypatch.setattr(tree_module, "QUICK_FILL_COSTED", False)
    t2 = _flat_tree()
    t2.quick_fill(deadline=2000.0)
    assert t2.build.nodes == {1, 2, 4, 5, 6}  # (switch off: as before, any node that isn't a loss)


def test_the_drawback_lines():
    from builder.search.tree import Candidate, costed_node

    def costed(line, kind="Notable"):
        return costed_node(Candidate(1, (1,), kind=kind, lines=(line,)))

    assert costed("", "Keystone")
    for bad in ("Energy Shield does not Recharge", "You cannot Evade Attacks", "20% less Attack Speed",
                "15% reduced Movement Speed", "10% increased Damage taken", "-10% to all Elemental Resistances",
                "Life Recovery from Flasks instead applies to Energy Shield"):
        assert costed(bad), bad
    for good in ("10% increased maximum Life", "8% reduced Mana Cost of Skills", "10% less Damage taken",
                 "15% reduced Damage taken from Hits", "+20 to Strength", "25% increased Spell Damage"):
        assert not costed(good), good


# (FINALIZE5; AUDIT86 A67-180, the manager's revised ruling 11 Dec 23:59) the tree spend first while the measured time
# allows, the quick fill as the closer; on a slow worker the fill alone, first

def test_the_tree_spend_goes_first_only_when_the_measured_time_allows(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    search, _ = _slow_search(now, cost=0.0)
    # (100 s to the hard end, 15 s opening, 77 s tail, 4 s fill: 4 s of room, under TREE_SPEND_MIN)
    assert not inner.tree_spend_first(search, 45.0, now.t + 100.0, 77.0, 4.0, 15.0)
    assert inner.tree_spend_first(search, 45.0, now.t + 200.0, 77.0, 4.0, 15.0)  # (104 s of room)
    assert inner.tree_spend_first(search, 45.0, None, 77.0, 4.0, 15.0)  # (no hard end)
    assert not inner.tree_spend_first(search, 0.0, None, 0.0, 0.0, 0.0)  # (no spend window planned)
    monkeypatch.setattr(inner, "TREE_SPEND_FIRST", False)
    assert not inner.tree_spend_first(search, 45.0, None, 77.0, 4.0, 15.0)


def test_with_time_grow_spends_first_and_the_quick_fill_closes_inside_the_hard_end(monkeypatch):
    now = Now()
    monkeypatch.setattr(inner.clock, "now", now)
    monkeypatch.setattr(inner, "QUICK_FILL", True)
    search, calls = _slow_search(now, cost=0.0)
    order = []

    def grow(s, seconds, trace, label="", weigh_first=True, room_end=None):  # (grow spends 4 of the 10 points in its window)
        order.append(("grow", round(seconds, 1), weigh_first))
        for node in (1, 2):
            s.tree.build.allocate(add=[node])
        now.t += seconds
        s.points_stop = "time"
    monkeypatch.setattr(inner, "tree_pass_round", grow)
    trace = []
    end = now.t + 60.0
    inner.spend_points_round(search, 45.0, trace, borrow=10.0, room=30.0, closer_end=end)
    assert order[0] == ("grow", 30.0, False)  # (its window cut to the room, the closer's and tail's time kept)
    assert len(order) == 1  # (no borrow: the room was used up)
    assert trace[-1][0].startswith("quick point fill") and search.tree.points_left() < 8  # (the closer spent more)
    assert now.t <= end


def test_with_no_time_the_fill_alone_runs_first_in_finalize():
    src = inspect.getsource(inner.finalize_task)
    decide = src.index("grow_first = whole and spend_points_on() and tree_spend_first(")
    early = src.index("quick_fill_round(search, hard.clamp(")
    assert decide < early < src.index('search.step("press rates"')
    assert "and not grow_first:" in src[decide:early]  # (the early fill only when grow has no room)
    assert "room=tree_spend_room(hard.end, tail, fill_cost)" in src and "closer_end=hard.end" in src


def test_the_closer_and_opening_costs_are_measured_and_passed(tmp_path, monkeypatch):
    from builder.search import run as run_module
    from builder.search import tail_costs

    trace = [["loaded", 0, 0.2, 0.2, 0], ["quick point fill (4 s)", 0, 4.4, 4.4, 1], ["full dps", 0, 8.0, 8.0, 1],
             ["weighed", 0, 11.1, 11.1, 1]]
    out = inner.tail_costs(trace, 0)
    assert abs(out["quick fill"] - 4.2) < 1e-9 and abs(out["opening"] - (11.1 - 4.4)) < 1e-9
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    tail_costs.record(1, out)
    assert abs(tail_costs.costs(1)["quick fill"] - 4.2) < 1e-6
    run = SimpleNamespace(workers=1, cpu_clock=False, required_tail_seconds=77.0)
    args = run_module.finalize_costs_args(run, quick=False)
    assert args["tail"] == 77.0 and abs(args["fill_cost"] - 4.2) < 1e-6 and args["opening"] == tail_costs.costs(1)["opening"]
    assert run_module.finalize_costs_args(run, quick=True) == {}
