"""SEARCHB50 rows 12 and 13 (FRESH1's D90, D56): what gives a build nothing, or hurts it, goes before the build is delivered; and
an empty gear slot always gets its item. Pure: small stand-ins for the build, the tree and the supports."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import inner, last_look, state, usage
from builder.search.gems import Gems
from builder.search.state import Build

# The tree half --------------------------------------------------------------------------------------------------------------

WORTH = {1: 0.5, 2: 0.0, 3: 0.0, 4: 0.3, 5: 0.0}  # (what each passive adds to the score; 6 and 7 are the better ones left out)


class FakeBuild:
    def __init__(self, nodes, points):
        self.nodes, self.points, self.stats = set(nodes), points, {}

    score = property(lambda self: sum({**WORTH, 6: 0.4, 7: 0.2}[n] for n in self.nodes))

    def snapshot(self):
        return set(self.nodes)

    def restore(self, snap):
        self.nodes = set(snap)


class FakeTree:
    def __init__(self, build, better=(6, 7), short=0.0):
        self.build, self.better, self.short = build, better, short
        self.checkpoint, self.resolve, self.candidates, self.round, self.allocations_since_full = None, None, {}, 0, 0

    def weakest_branches(self):
        return [(WORTH.get(n, 0.4), frozenset([n])) for n in sorted(self.build.nodes)]

    def remove_branch(self, branch):
        self.build.nodes -= branch

    def held(self):  # (nothing is required here; tests/test_train195.py's tree has a required passive)
        return set()

    def points_left(self):
        return self.build.points - len(self.build.nodes)

    def grow(self, deadline):
        for n in self.better:
            if self.points_left() > 0:
                self.build.nodes.add(n)

    def quick_fill(self, deadline, rank=40):
        for n in WORTH:
            if self.points_left() > 0:
                self.build.nodes.add(n)

    def repair_floors(self, deadline, short):
        pass

    def attributes_round(self):
        return False

    def shortfall(self):
        return self.short if 6 in self.build.nodes else 0.0


def a_search(**tree):
    build = FakeBuild({1, 2, 3, 4, 5}, 5)
    return SimpleNamespace(build=build, tree=FakeTree(build, **tree))


def test_passives_that_give_nothing_are_placed_again():
    search = a_search()
    assert last_look.dead_passives(search, clock.now() + 60)
    assert {1, 4, 6, 7} <= search.build.nodes and len(search.build.nodes) == 5  # (the fifth has nothing better: still spent)
    assert search.last_look_rows[0]["freed"] == 3 and search.last_look_rows[0]["kept"]
    assert "3 gave nothing" in last_look.told(search.last_look_rows)
    assert not last_look.dead_passives(search, clock.now() + 60)  # (once more: nothing better, the build as it was)
    assert len(search.build.nodes) == 5 and not search.last_look_rows[1]["kept"]


def test_a_tree_that_would_miss_a_requirement_goes_back():
    search = a_search(short=0.2)
    assert not last_look.dead_passives(search, clock.now() + 60)
    assert search.build.nodes == {1, 2, 3, 4, 5} and "(put back)" in last_look.told(search.last_look_rows)


def test_a_tree_with_nothing_to_free_or_no_time_is_left_alone():
    search = a_search()
    assert not last_look.dead_passives(search, clock.now() + 1) and search.build.nodes == {1, 2, 3, 4, 5}
    search.build.nodes = {1, 4}
    assert not last_look.dead_passives(search, clock.now() + 60)
    assert last_look.told(search.last_look_rows) == "last look, passives: each one counts"


# A support that makes its skill wait -----------------------------------------------------------------------------------------

GEMS = {"Ice Shot": {"skillTypes": ["Attack"]}, "Hit and Run": {"support": True}, "Rapid Attacks": {"support": True},
        "Scattershot": {"support": True}}
RULES = {"Hit and Run": {"addsUsageCondition": True, "stats": {usage.MOVED: 100}}, "Ice Shot": {"stats": {}}}


@pytest.fixture
def rules(monkeypatch):
    monkeypatch.setattr(usage, "_RULES", RULES)


def group(supports):
    return {"index": 1, "main": True, "fromItem": False, "label": "", "enabled": True, "gems": [
        {"name": n, "enabled": True, "support": n != "Ice Shot", "level": 20, "quality": 0} for n in ("Ice Shot", *supports)]}


def test_which_supports_make_a_skill_wait_comes_from_the_gem_data(rules):
    assert Build.capped_supports(SimpleNamespace(ctx=SimpleNamespace(gems=GEMS))) == {"Hit and Run"}


def test_it_is_put_in_for_real_only_when_the_quick_check_likes_it_and_always_taken_out_for_real(rules):
    build = SimpleNamespace(ctx=SimpleNamespace(gems=GEMS), score=1.0)
    cases = [{"group": 1, "slot": 2, "gem": "Hit and Run"}, {"group": 1, "slot": 3, "gem": "Hit and Run"},
             {"group": 1, "slot": 3, "gem": "Scattershot"}, {"group": 1, "slot": 2, "remove": True}]
    support = {0: "Hit and Run", 1: "Hit and Run", 2: "Scattershot", 3: "Hit and Run"}
    groups = {1: group(["Rapid Attacks"])}

    def picks(scores):
        return Build._hooked_picks(build, cases, groups, support, [(s, {}) for s in scores])

    assert picks([1.1, 1.2, 1.3, 0.7]) == [3, 1]
    assert picks([0.8, 0.9, 1.3, 0.7]) == [3]


def test_a_support_with_a_skill_of_its_own_is_put_in_for_real_before_it_is_believed(rules, monkeypatch):
    """(MISSING13, U254) A what-if reads the support's own skill at Path of Building's nonstop rate: the best such put-ins are tried
    for real, best first, until a support whose number can be believed is better; the same support's other sockets fall as far."""
    own = {"support": True, "tags": ["support", state.OWN_SKILL_TAG]}
    gems = {**GEMS, "Concussive Runes": own, "Runeforged Blades": own, "Gouge": own, "Flame Pillar": own}
    real = {"Concussive Runes": 1.05, "Runeforged Blades": 1.4, "Gouge": 1.3, "Flame Pillar": 1.35}
    names = ["Concussive Runes", "Concussive Runes", "Runeforged Blades", "Gouge", "Scattershot", "Flame Pillar", "Rapid Attacks"]
    cases = [{"group": 1, "slot": 2 + (n == 1), "gem": g} for n, g in enumerate(names)]
    quick = [5.0, 4.9, 3.0, 1.38, 1.2, 0.9, 1.0]
    tried = []

    class Trial(Build):
        def __init__(self):
            self.ctx, self.score, self.stopped, self.stop_at = SimpleNamespace(gems=gems), 1.0, False, None
            self.started, self.gem_rescore_seconds, self.gem_rescored, self.gem_rescore_log = clock.now() - 1000, 0.0, 0, []
            self.gem_trial_deadline = None
            self.objective = SimpleNamespace(prepare=lambda s: s, fields=[], score=lambda s: s["worth"])
            self.worth = 1.0

        groups = lambda self: [group(["Rapid Attacks"])]
        snapshot = lambda self: None
        gem_settle = refresh = lambda self: None
        added_stats = lambda self: {}
        _advice_whatif = lambda self, *a: None

        def call(self, method, **asked):
            if method == "setGroup":
                last = asked["gems"][-1]["name"] if len(asked["gems"]) > 2 else asked["gems"][1]["name"]
                self.worth = real.get(last, 1.0)
                if last in real:
                    tried.append(last)
                return {}
            return {"worth": self.worth}

    monkeypatch.setattr(state, "first_trial_fits", lambda *a: True)
    scored = Trial()._rescore_model_gems(cases, [(s, {}) for s in quick], hooked=True)
    # Concussive Runes and Runeforged Blades are tried; then 1.4 is believed, and Gouge's 1.38 can't beat it: not tried
    assert tried == ["Concussive Runes", "Runeforged Blades"]
    assert [round(s[0], 3) for s in scored] == [1.05, 0.95, 1.4, 1.38, 1.2, 0.9, 1.0]


class SupportBuild:
    """Supports that each help, and Hit and Run, which costs more than it gives."""

    def __init__(self, supports):
        self.supports, self.reverts = list(supports), {}

    score = property(lambda self: 1.0 + 0.1 * len(self.supports) - (0.8 if "Hit and Run" in self.supports else 0.0))

    def worse(self, before):
        return self.score < before

    def groups(self):  # (none to read a counted damage from: Gems.own_rises)
        return []

    def snapshot(self):
        return list(self.supports)

    def restore(self, snap):
        self.supports = list(snap)

    def gem_deltas(self, cases):  # (the real trial's word for a removal: Build._rescore_model_gems)
        return [(SupportBuild([n for i, n in enumerate(self.supports) if i != c["slot"] - 2]).score, {}) for c in cases]


def the_gems(build):
    gems = Gems.__new__(Gems)
    gems.build = build
    gems.commit = lambda index, names, group=None, resolve=True: setattr(build, "supports", list(names[1:]))
    return gems


def test_a_support_that_hurts_is_taken_out_at_once():
    build = SupportBuild(["Rapid Attacks", "Hit and Run", "Scattershot"])
    gems = the_gems(build)
    assert gems.weakest_slot(1, [2, 3, 4]) == 3 and gems.hurting == 3
    assert gems.take_out(1, 3, group(build.supports)) and build.supports == ["Rapid Attacks", "Scattershot"]
    gems.weakest_slot(1, [2, 3])
    assert gems.hurting is None  # (each of these helps: a swap has to beat it)
    assert not gems.take_out(1, 2, group(build.supports)) and build.supports == ["Rapid Attacks", "Scattershot"]


# An empty gear slot always gets its item -------------------------------------------------------------------------------------

@pytest.mark.parametrize("always, room, filled", [(True, -40.0, True), (False, -40.0, False), (True, 100.0, True)])
def test_the_empty_slots_get_their_item_whatever_the_time(monkeypatch, always, room, filled):
    bare, ends = ["Helmet", "Gloves"], []
    search = SimpleNamespace(build=SimpleNamespace(score=1.0), settle=lambda: False, weigh_uptimes=lambda: None)

    def quick_gear(search, end, slots):
        ends.append(end - clock.now())
        found = list(slots)
        bare.clear()
        return found

    monkeypatch.setattr(inner, "BARE_GEAR_ALWAYS", always)
    monkeypatch.setattr(inner.coarse_fill, "open_gear", lambda s: list(bare))
    monkeypatch.setattr(inner.coarse_fill, "quick_gear", quick_gear)
    monkeypatch.setattr(inner, "kept_stop", lambda s, end, phase, fn, *args: (fn(*args), False))
    trace = []
    took = inner.bare_gear_round(search, room, trace)
    assert (not bare) is filled and (took == 0.0 or room > 0)  # (time it had to borrow doesn't move the later windows)
    assert not ends or math.isclose(ends[0], 2 * inner.BARE_GEAR_SECONDS, abs_tol=0.5)
    assert ("no time for them" in trace[0][0]) is not filled


@pytest.mark.parametrize("half", ["supports", "passives"])
def test_both_halves_run_through_the_finishs_own_step_and_stop(monkeypatch, half):
    """(POE2T37631) The real Search.step and kept_stop: a stand-in for them hid that the step was handed too few arguments."""
    monkeypatch.delenv("POE2_SEARCH_COARSE_FILL", raising=False)
    search = a_search()
    build = search.build
    build.evals, build.stop_at, build.stopped, build.objective = 0, None, False, SimpleNamespace(deficits=lambda stats: [])
    search.timing, search.overrun, search.deadline, search.task_steps = {}, {}, None, 0
    search.step = lambda phase, fn, *args: inner.Search.step(search, phase, fn, *args)
    looked = []
    held = {"index": 1, "enabled": True, "gems": [{"name": "Ice Shot"}, {"name": "Scattershot", "support": True}]}
    search.gems = SimpleNamespace(supports_group=lambda groups, meta: held,
                                  _fill_dead=lambda index, meta, kind, entry, deadline: looked.append(index) or False)
    build.groups = lambda: [{"index": 1, "gems": [{"name": "Ice Shot"}]}]
    trace = []
    inner.last_look_step(search, half, SimpleNamespace(before=lambda owe: clock.now() + 300), 0, trace)
    if half == "supports":
        assert looked == [1] and trace[0][0] == "last look, main supports: each one counts" and search.gems.dead_checked[0] == 1
    else:
        assert build.nodes >= {1, 4, 6, 7} and trace[0][0].startswith("last look, passives: 3 gave nothing, placed again +0.6000")


def test_the_last_look_gets_its_least_when_no_time_is_left(monkeypatch):
    seen = []

    def stop(search, end, phase, fn, *args):
        seen.append(round(args[-1] - clock.now()))
        return False, False

    monkeypatch.setattr(inner, "kept_stop", stop)
    search = SimpleNamespace(build=SimpleNamespace(score=1.0, snapshot=dict), gems=None, tree=SimpleNamespace(points_left=lambda: 0))
    hard = SimpleNamespace(before=lambda owe: clock.now() + 300 - owe)
    trace = []
    for half, owe in (("supports", 500), ("passives", 500), ("supports", 0), ("passives", 0)):
        inner.last_look_step(search, half, hard, owe, trace)
    assert seen == [12, 30, 30, 90] and len(trace) == 4
    monkeypatch.setenv("POE2_SEARCH_LAST_LOOK", "0")
    inner.last_look_step(search, "passives", hard, 0, trace)
    assert len(seen) == 4


def test_a_cut_look_does_not_say_that_everything_counts():
    """(POE2T37639: "each one counts (cut at its window)" of a round that never ended; and of a main skill without a support)"""
    assert last_look.told([], cut=True) == "last look, passives: not finished"
    assert last_look.told_supports({"cut": False, "held": 0}) == "last look, main supports: the main skill has none"
    assert last_look.told_supports({"cut": False, "held": 5}) == "last look, main supports: each one counts"


def test_a_round_like_the_last_one_has_to_fit():
    search = a_search()
    search.last_look_rows = [{"seconds": 40.0}]
    assert not last_look.dead_passives(search, clock.now() + 20) and search.build.nodes == {1, 2, 3, 4, 5}


@pytest.mark.parametrize("open_, on, asked", [(3, True, 1), (0, True, 0), (3, False, 0)])
def test_open_main_sockets_get_their_first_fill_whatever_the_time(monkeypatch, open_, on, asked):
    calls, trace, left = [], [], [open_]
    monkeypatch.setattr(inner, "BARE_SUPPORTS", on)
    monkeypatch.setattr(inner, "kept_stop", lambda s, end, phase, fn, *args: (fn(*args), False))

    def first_fill(end, sure=0):  # (a skill that holds a support: no sure set, tests/test_searchb51_bare_open.py)
        assert sure == 0
        calls.append(end - clock.now())
        left[0] = 0
        return True

    skill = {"index": 1, "enabled": True, "gems": [{"name": "Ice Shot"}, {"name": "Scattershot", "support": True}]}
    gems = SimpleNamespace(supports_group=lambda groups, meta: skill,
                           socket_use=lambda group, meta: ([], 0, left[0]), first_fill=first_fill)
    search = SimpleNamespace(gems=gems, build=SimpleNamespace(groups=list, score=1.0))
    assert inner.bare_supports_round(search, trace) is bool(asked)
    assert len(calls) == asked == len(trace) and (not calls or math.isclose(calls[0], inner.BARE_SUPPORT_SECONDS, abs_tol=0.5))
