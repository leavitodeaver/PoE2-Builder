"""BLOCK178 pass 4 (AUDIT89 A67-194, the manager 12 Dec 10:44): Tree.quick_fill judges each "taken from Mana before Life"
step after a resolve (the Mana cost cap re-read), so a fill that would zero the main keeps the payable part instead of
all (before: kept the zeroing step, its survival read under the old cut) or nothing (SEARCHB30's whole-fill undo). Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import tree as tree_mod
from builder.search.tree import Candidate, Tree

NO_DAMAGE = -1_000_000.0
GAINS = {1: 1.0, 2: 2.0, 3: 0.5}  # node 2's what-if gain is its survival, read under the held cut
LINES = {1: ["+10 to Strength"], 2: ["10% of Damage is taken from Mana before Life"], 3: ["+5% to Fire Resistance"]}


class FakeBuild:
    """A build whose score is its nodes' gains, until a resolve re-reads the cost cap with node 2 in: then no damage."""

    def __init__(self):
        self.nodes, self.cut_zero, self.resolves = set(), False, 0

    @property
    def score(self) -> float:
        return NO_DAMAGE if self.cut_zero else sum(GAINS[n] for n in self.nodes)

    def call(self, method, **kw):
        assert method == "allocatedNodes", method
        return {"nodes": [{"id": n, "depends": []} for n in self.nodes]}

    def allocate(self, add=(), remove=(), attribute=1):
        self.nodes |= set(add)
        self.nodes -= set(remove)

    def worse(self, before, tolerance=None):
        return self.score < before - 1e-9

    def snapshot(self):
        return (set(self.nodes), self.cut_zero)

    def restore(self, snap):
        self.nodes, self.cut_zero = set(snap[0]), snap[1]

    def resolve(self):
        self.resolves += 1
        self.cut_zero = 2 in self.nodes


def make_tree(build: FakeBuild) -> Tree:
    tree = Tree.__new__(Tree)
    tree.build, tree.round, tree.attribute = build, 0, 1
    tree.ctx = SimpleNamespace(nodes={i: {"stats": v} for i, v in LINES.items()})
    tree.conquered_lines = lambda: {}
    tree.resolve, tree.enforce, tree.checkpoint = build.resolve, None, None
    tree.points_left = lambda: 3 - len(build.nodes)
    tree.frontier = lambda left, lines=False: [Candidate(i, (i,), kind="Notable", lines=tuple(LINES[i]))
                                               for i in GAINS if i not in build.nodes]

    def evaluate(pool):
        for c in pool:
            c.value = c.gain = GAINS[c.id]

    tree.evaluate = evaluate
    return tree


def test_a_quick_fill_that_would_zero_the_main_keeps_the_payable_part():
    build = FakeBuild()
    tree = make_tree(build)
    spent = tree.quick_fill(clock.now() + 60)
    assert build.nodes == {1, 3} and spent == 2, build.nodes  # (the zeroing step dropped, the rest kept)
    assert not build.cut_zero and build.score == pytest.approx(1.5)
    assert build.resolves == 1  # (only the Mind over Matter-type step pays a resolve)


def test_without_the_judge_the_fill_kept_the_step_that_zeroes_the_main(monkeypatch):
    monkeypatch.setattr(tree_mod, "MANA_BEFORE_LIFE_JUDGED", False)
    build = FakeBuild()
    tree = make_tree(build)
    tree.quick_fill(clock.now() + 60)
    assert 2 in build.nodes and build.resolves == 0  # (the old fill: its next settle reads no damage)
    build.resolve()
    assert build.score == NO_DAMAGE
