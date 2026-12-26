"""SEARCHB51 (AUDIT96's A67-586 and A67-587): the main skill never goes out without a support because the clock ran out while its first set was
settling, and a finish never goes out with a tree it freed and had no time to fill. Pure: stand-ins for the build, the supports and the
tree under the finish's own Search.step and kept_stop, on a clock the stand-ins move."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import inner, last_look
from builder.search.state import OutOfTime
from tests.test_searchb49_first_fill import Build as SupportBuild
from tests.test_searchb49_first_fill import stand_in


@pytest.fixture
def at(monkeypatch):
    now = {"now": 1000.0}
    monkeypatch.setattr(clock, "now", lambda: now["now"])
    monkeypatch.delenv("POE2_SEARCH_COARSE_FILL", raising=False)
    monkeypatch.setattr(inner, "KEPT_SETTLE", False)
    return now


class Stopped:
    """Build.tick's stop: once, at the first reading after stop_at."""

    stop_at, stopped, evals, phase = None, False, 0, ""
    objective = SimpleNamespace(deficits=lambda stats: [], full=False)
    stats: dict = {}

    def tick(self):
        if self.stop_at is not None and clock.now() > self.stop_at:
            self.stop_at, self.stopped = None, True
            raise OutOfTime()


def a_search(build, **parts):
    search = SimpleNamespace(build=build, timing={}, overrun={}, deadline=None, task_steps=0, **parts)
    search.step = lambda phase, fn, *args: inner.Search.step(search, phase, fn, *args)
    return search


# A skill without a support (A67-586) ---------------------------------------------------------------------------------------------------


class Skill(Stopped, SupportBuild):
    """The main group: a batch of what-ifs takes 1 s, a set put in and settled `settle` s, and the stop is read at its end."""

    def __init__(self, at, settle, **kwargs):
        self.at, self.settle_seconds = at, settle
        super().__init__(**kwargs)

    def gem_deltas(self, cases, skip_ehp=True):
        self.at["now"] += 1.0
        self.tick()
        return super().gem_deltas(cases, skip_ehp)

    def snapshot(self):
        return {**super().snapshot(), "score": self.score}

    def restore(self, snap):
        self.put(snap["names"])


def a_skill(at, settle, clash=(), names=("Ice Shot",), options=("A II", "B", "C", "D")):
    build = Skill(at, settle, names=names, clash=clash)
    gems = stand_in(build, options=options)
    put = gems.commit

    def commit(index, names, group=None, resolve=True):
        put(index, names, group, resolve)
        at["now"] += build.settle_seconds
        build.tick()

    gems.commit = commit
    gems.socket_use = lambda group, meta: ([g["name"] for g in group["gems"]], 1, 6 - len(group["gems"]))
    return a_search(build, gems=gems), build


def held(build):
    return [g["name"] for g in build.group["gems"][1:]]


@pytest.mark.parametrize("settle", [9.0, 30.0, 90.0])
def test_a_bare_skill_keeps_its_first_set_though_the_window_ends_while_it_settles(at, settle):
    """(POE2T37644, "One target, coarse forms": the window's stop threw the set away, and the skill went out with five open sockets)"""
    search, build = a_skill(at, settle)
    trace = []
    assert inner.bare_supports_round(search, trace) is True
    assert held(build) == ["A II", "B", "C", "D"] and trace[0][0].startswith("bare supports (Ice Shot, 1 socket(s) still open")
    assert build.stop_at is None


def test_a_stop_that_is_already_armed_doesnt_end_it_either(at):
    """(as the finish's own hard end is; it is armed again for what comes after)"""
    search, build = a_skill(at, 30.0)
    build.stop_at = at["now"] + 5
    assert inner.bare_supports_round(search, []) is True
    assert held(build) == ["A II", "B", "C", "D"] and build.stop_at == 1005.0


def test_the_last_look_tries_all_three_sizes_for_a_bare_skill(at):
    """Together they hurt, and so do the best two (the clash): the best one stays, however late it is."""
    search, build = a_skill(at, 30.0, clash=(("A II", "B"),))
    assert inner.bare_supports_round(search, [], last=True) is True
    assert build.commits == [["A II", "B", "C", "D"], ["A II", "B"], ["A II"]] and held(build) == ["A II"]


def test_nothing_that_helps_leaves_it_bare(at):
    search, build = a_skill(at, 5.0, options=("Dead", "Harm"))
    assert inner.bare_supports_round(search, [], last=True) is False and held(build) == [] and not build.commits


@pytest.mark.parametrize("last, swept, filled", [(False, False, True), (True, False, False), (False, True, False)])
def test_a_skill_that_holds_a_support_has_its_window_as_before(at, last, swept, filled):
    search, build = a_skill(at, 1.0, names=("Ice Shot", "E"))
    assert inner.bare_supports_round(search, [], last=last, swept=swept) is filled
    assert (held(build) == ["E", "A II", "B", "C", "D"]) is filled


def test_the_last_look_itself_fills_a_bare_skill(at, monkeypatch):
    monkeypatch.setattr(last_look, "main_supports", lambda search, end: False)
    search, build = a_skill(at, 30.0)
    trace = []
    inner.last_look_step(search, "supports", SimpleNamespace(before=lambda owe: at["now"] - 100), 0, trace)
    assert held(build) == ["A II", "B", "C", "D"] and trace[0][0].startswith("bare supports")


# Open passive points (A67-587) ---------------------------------------------------------------------------------------------------------


class Tree(Stopped):
    """A build that is its tree: `nodes` passives of `points`, `dead` of them worth nothing; growing one takes `grow` s, the quick fill
    `quick` s."""

    def __init__(self, at, nodes, points, dead, grow=2.0, quick=0.25):
        self.at, self.good, self.dead, self.points, self.grow_seconds, self.fill_seconds = at, nodes - dead, dead, points, grow, quick
        self.build, self.checkpoint, self.resolve, self.candidates, self.round = self, None, None, {}, 0
        self.allocations_since_full, self.quick_cut, self.useful = 0, False, points

    score = property(lambda self: 0.01 * self.good)

    def snapshot(self):
        return {"good": self.good, "dead": self.dead, "score": self.score}

    def restore(self, snap):
        self.good, self.dead = snap["good"], snap["dead"]

    def weakest_branches(self):
        return [(0.0, frozenset(range(self.dead)))] if self.dead else []

    def remove_branch(self, branch):
        self.dead -= len(branch)

    def points_left(self):
        return self.points - self.good - self.dead

    def _add(self, deadline, seconds):
        while self.points_left() > 0 and self.good < self.useful and clock.now() < deadline:
            self.at["now"] += seconds
            self.good += 1
            self.tick()

    def grow(self, deadline):
        self._add(deadline, self.grow_seconds)

    def quick_fill(self, deadline, rank=40):
        self.quick_cut = False
        try:
            self._add(deadline, self.fill_seconds)
        except OutOfTime:
            self.quick_cut = True

    def held(self):  # (nothing is required here)
        return set()

    def repair_floors(self, deadline, short):
        self.tick()

    def attributes_round(self):
        return False

    def shortfall(self):
        return 0.0


def test_every_freed_point_is_spent_though_the_growing_took_the_time(at):
    """(POE2T37644, "Bosses", 300 s, coarse forms: a round freed 90 passives, grew 38 of them in its 21 s, and the fill had 2 s left)"""
    tree = Tree(at, nodes=120, points=120, dead=90)
    search = a_search(tree, tree=tree)
    assert last_look.dead_passives(search, at["now"] + 30)
    assert tree.points_left() == 0 and tree.good == 120 and search.last_look_rows[0]["open"] == 0


def test_a_stop_inside_the_growing_ends_the_growing_only(at):
    """(one step of the growing that runs past the window: the points it left are filled all the same)"""
    tree = Tree(at, nodes=120, points=120, dead=90, grow=40.0)
    search = a_search(tree, tree=tree)
    inner.kept_stop(search, at["now"] + 32, "last look: passives", last_look.dead_passives, search, at["now"] + 30)
    assert tree.points_left() == 0 and tree.good == 120 and search.last_look_rows[0]["kept"]


def test_a_round_the_clock_ends_with_more_points_open_isnt_kept(at):
    """(this fill needs more than its 60 s: the score is higher, but the tree would go out half empty)"""
    tree = Tree(at, nodes=120, points=120, dead=90, quick=5.0)
    search = a_search(tree, tree=tree)
    assert not last_look.dead_passives(search, at["now"] + 30)
    assert tree.dead == 90 and tree.points_left() == 0
    assert search.last_look_rows[0]["open"] > 0 and "more point(s) open" in last_look.told(search.last_look_rows)


def test_points_that_nothing_can_use_stay_open_and_the_round_is_kept(at):
    tree = Tree(at, nodes=20, points=20, dead=10)
    tree.useful = 15
    search = a_search(tree, tree=tree)
    assert last_look.dead_passives(search, at["now"] + 30)
    assert tree.good == 15 and tree.points_left() == 5 and search.last_look_rows[0]["kept"]


def test_the_last_look_fills_the_points_that_another_step_left_open(at):
    tree = Tree(at, nodes=68, points=120, dead=0)
    search = a_search(tree, tree=tree)
    trace = []
    inner.last_look_step(search, "passives", SimpleNamespace(before=lambda owe: at["now"] - 100), 0, trace)
    assert tree.points_left() == 0 and any("quick point fill" in row[0] and "52 -> 0" in row[0] for row in trace)


def test_the_growing_leaves_the_fill_its_time(at):
    tree = SimpleNamespace(points_left=lambda: 90, quick_rate=None)
    assert last_look.quick_seconds(tree) == pytest.approx(22.5)
    assert last_look.grow_end(tree, at["now"] + 100) - at["now"] == pytest.approx(47.5)
    assert last_look.grow_end(tree, at["now"] + 30) - at["now"] == pytest.approx(10.5)  # (never under its least)
    tree.quick_rate = 0.1  # (what this finish's own fill took a point)
    assert last_look.grow_end(tree, at["now"] + 100) - at["now"] == pytest.approx(61.0)
