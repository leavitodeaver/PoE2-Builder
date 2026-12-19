"""SEARCHB35 (BUILDTEST12's F42 / F43): a "taken from Mana before Life" passive the search took is judged again on the
build it ends in (Tree.mana_first_rejudge: dropped, the points spent again, resolved; kept out only if no further from
the request and higher), and 'Skill costs sustained' / the search's sustain floor read the drain the cost cap reads
(objective.COST_CAP_DRAIN). Pure."""
from __future__ import annotations

import inspect

from builder.search import inner
from builder.search import tree as tree_mod

MOM = 45918
TYPES = {10: "Normal", 11: "Normal", MOM: "Keystone", 20: "Notable", 30: "Normal"}
DEPENDS = {10: [11, MOM], 11: [MOM], MOM: [], 20: [], 30: []}
LINES = {MOM: ["All Damage is taken from Mana before Life"], 20: ["20% increased Lightning Damage"],
         10: ["+10 to Intelligence"], 11: ["+10 to Intelligence"], 30: ["8% increased Spell Damage"]}


class FakeBuild:
    def __init__(self, alloc, score_of, short_of):
        self.alloc, self.score_of, self.short_of = set(alloc), score_of, short_of
        self.score, self.resolved = score_of(self.alloc), 0

    def call(self, name, **_):
        assert name == "allocatedNodes"
        return {"nodes": [{"id": i, "name": f"n{i}", "type": TYPES[i], "depends": [d for d in DEPENDS[i] if d in self.alloc]}
                          for i in sorted(self.alloc)]}

    def snapshot(self):
        return (frozenset(self.alloc), self.score)

    def restore(self, snap):
        self.alloc, self.score = set(snap[0]), snap[1]

    def allocate(self, add=(), remove=(), attribute=1):
        self.alloc = (self.alloc - set(remove)) | set(add)
        return self.score


class FakeTree(tree_mod.Tree):
    """Tree's re-judge on a stand-in build: grow spends freed points on node 30 (a damage node), the floors stub."""

    def __init__(self, build, budget=5, required=()):
        self.build, self.budget = build, budget
        self.ctx = type("Ctx", (), {"nodes": {i: {"stats": v} for i, v in LINES.items()}})()
        self.required, self.sources, self.candidates = set(required), set(), {}
        self.round, self.allocations_since_full = 0, 0
        self.resolve = self._resolve

    def _resolve(self):
        self.build.resolved += 1
        self.build.score = self.build.score_of(self.build.alloc)

    def conquered_lines(self):
        return {}

    def points_left(self):
        return self.budget - len(self.build.alloc)

    def shortfall(self):
        return self.build.short_of(self.build.alloc)

    def repair_floors(self, deadline, target, trades=12):
        pass

    def grow(self, deadline):
        if self.points_left() > 0 and 30 not in self.build.alloc:
            self.build.allocate(add=[30])
        return True

    def attributes_round(self):
        return False


def _score(alloc):  # bt23's shape: with Mind over Matter the cost cap holds the main at a sixth (1,471 vs 6,994)
    return (1471.0 if MOM in alloc else 6000.0) + (994.0 if 30 in alloc else 0.0)


def test_the_keystone_that_cuts_the_main_is_dropped_with_its_travel_nodes():
    build = FakeBuild({10, 11, MOM, 20}, _score, lambda alloc: 0.0)
    rows = FakeTree(build).mana_first_rejudge(deadline=float("inf"))
    assert [(r["node"], r["points"], r["kept"]) for r in rows] == [(MOM, 3, True)]
    assert build.alloc == {20, 30} and build.score == 6994.0 and build.resolved >= 2


def test_one_a_floor_leans_on_stays():
    """No further from the request: Mind over Matter's Mana in the max-hit pools meets a floor the build can't meet
    without it, so the build goes back whole."""
    build = FakeBuild({10, 11, MOM, 20}, _score, lambda alloc: 0.0 if MOM in alloc else 0.4)
    rows = FakeTree(build).mana_first_rejudge(deadline=float("inf"))
    assert [(r["node"], r["kept"]) for r in rows] == [(MOM, False)]
    assert build.alloc == {10, 11, MOM, 20} and build.score == 1471.0


def test_one_that_pays_stays():
    build = FakeBuild({10, 11, MOM, 20}, lambda alloc: 9000.0 if MOM in alloc else 5000.0, lambda alloc: 0.0)
    rows = FakeTree(build).mana_first_rejudge(deadline=float("inf"))
    assert [r["kept"] for r in rows] == [False] and MOM in build.alloc


def test_a_required_passive_and_the_switch():
    build = FakeBuild({10, 11, MOM, 20}, _score, lambda alloc: 0.0)
    assert FakeTree(build, required={MOM}).mana_first_rejudge(float("inf")) == [] and MOM in build.alloc
    tree = FakeTree(build)
    tree_mod.MANA_FIRST_REJUDGE, saved = False, tree_mod.MANA_FIRST_REJUDGE
    try:
        assert tree.mana_first_rejudge(float("inf")) == [] and MOM in build.alloc
    finally:
        tree_mod.MANA_FIRST_REJUDGE = saved


def test_no_such_passive_no_try():
    build = FakeBuild({20, 30}, _score, lambda alloc: 0.0)
    assert FakeTree(build).mana_first_rejudge(float("inf")) == [] and build.resolved == 0


def test_the_pass_and_the_finish_run_it():
    blocks = inspect.getsource(inner.Search.blocks)
    assert 'steps.insert(1, ("mana first", rejudge, (deadline,)))' in blocks
    fin = inspect.getsource(inner.finalize_task)
    assert fin.index("search.spend_ascendancy()") < fin.index("mana_first_rejudge") < fin.index("final_regrow(")


def test_the_minor_drawbacks_are_tried_a_few_a_call(monkeypatch):
    """(item 2b) non-keystone drawback nodes: at most MANA_FIRST_MINOR a call, the longest untried first."""
    lines = {**LINES, 30: ["8% of Skill Mana Costs Converted to Life Costs"],
             20: ["20% increased Lightning Damage", "10% less Mana Recovery Rate"]}
    monkeypatch.setattr(tree_mod, "MANA_FIRST_MINOR", 1)
    build = FakeBuild({20, 30}, lambda alloc: 100.0 + len(alloc), lambda alloc: 0.0)
    tree = FakeTree(build, budget=2)
    tree.ctx.nodes = {i: {"stats": v} for i, v in lines.items()}
    rows = tree.mana_first_rejudge(float("inf"))
    assert [(r["node"], r["kept"]) for r in rows] == [(20, False)]  # (one a call: the lower id first, none untried)
    rows = tree.mana_first_rejudge(float("inf"))
    assert [(r["node"], r["kept"]) for r in rows] == [(30, False)]  # (the next call: the other one)
    assert build.alloc == {20, 30}
    monkeypatch.setattr(tree_mod, "MANA_FIRST_MINOR", 0)
    assert tree.mana_first_rejudge(float("inf")) == []
