"""SEARCH66 (JEWEL15's gate POE2T0372, 2b75d seed 1): Tree.ascendancy_round took a losing commit back by re-allocating the
old nodes and resolving again. On a build whose settle doesn't land where it was (the conditions, the models' carried
values, press / uptime state), that take-back left the build lower than before the round: two of 0372's three lines
logged ascendancy "reverts": 2 with step gains of -9.98 and -20.46 ln (failed floors). POE2_SEARCH_ASCEND_SNAPSHOT (ON by
default) restores a snapshot instead, so a round that keeps nothing gives the build back exactly."""
from types import SimpleNamespace

import pytest

from builder.search.tree import Tree

# Ascendancy: 1 start, 5 and 6 notables off it. Main tree: 100 class start.
ASC = {1: [5, 6], 5: [1], 6: [1]}
LINKS = {1: [5, 6], 5: [1], 6: [1], 100: []}
VALUE = {5: 4.0, 6: 3.0}
WHATIF = {5: 4.0, 6: 9.0}  # (the what-if overcounts notable 6: its real commit loses)


class _DriftBuild:
    """A build whose resolve doesn't land where it was: each resolve after the first reads `drift` lower (a settle that
    keeps moving). Snapshot / restore give the state back exactly, as Build.snapshot / restore do with the search's
    scoring state."""

    def __init__(self, alloc: set[int], drift: float = 1.0) -> None:
        self.alloc = set(alloc)
        self.offset = 0.0
        self.drift = drift
        self.score = self.value()
        self.locked_slots: set[str] = set()
        self.calls: list[tuple] = []
        self.restored = 0

    def value(self) -> float:
        return sum(VALUE.get(i, 0.0) for i in self.alloc) - self.offset

    def resolve(self) -> None:
        self.calls.append(("resolve",))
        self.offset += self.drift
        self.score = self.value()

    def call(self, method: str, **kwargs):
        if method == "conqueredNodes":
            return {"nodes": []}
        assert method == "facts"
        return {"ascendClassName": "Oracle", "className": "Druid",
                "passives": [{"id": i} for i in sorted(self.alloc | {1})]}

    def node_deltas(self, cases):
        return [(sum(WHATIF.get(i, 0.0) for i in (self.alloc - set(c["remove"])) | set(c["add"])), {}) for c in cases]

    def allocate(self, remove=(), add=()):
        self.calls.append(("allocate", tuple(remove), tuple(add)))
        self.alloc -= set(remove)
        self.alloc |= {i for i in add if i != 1}
        self.score = self.value()

    def snapshot(self):
        return (set(self.alloc), self.offset, self.score)

    def restore(self, snap):
        self.restored += 1
        self.alloc, self.offset, self.score = set(snap[0]), snap[1], snap[2]

    def worse(self, before: float) -> bool:
        return self.score < before - 1e-9


def _tree(build: _DriftBuild) -> Tree:
    tree = Tree.__new__(Tree)
    nodes = {i: {"linked": LINKS.get(i, []), "stats": [], **({"ascendancy": "Oracle"} if i in ASC else {})}
             for i in set(LINKS)}
    nodes[1]["type"] = "AscendClassStart"
    tree.build, tree.round = build, 0
    tree.ctx = SimpleNamespace(nodes=nodes, ascendancy_graph=lambda name: (1, ASC), forbidden_nodes=lambda *a: set(),
                               data=SimpleNamespace(tree={"classes": [{"name": "Druid", "startNode": 100}]}))
    tree.required_names, tree.relevant_skill, tree.fill_granted, tree.enforce = set(), None, None, None
    tree.class_name, tree.ascendancy = None, None
    tree.resolve = build.resolve
    tree.narrowed_allocations = lambda *args: [[5], [6]]
    return tree


def test_a_losing_ascendancy_commit_gives_the_build_back_exactly(monkeypatch):
    monkeypatch.delenv(Tree.SWITCH_SNAPSHOT, raising=False)
    build = _DriftBuild({5})
    before = build.score
    assert not _tree(build).ascendancy_round(None)
    assert build.alloc == {5}
    assert build.score == before  # (before the fix: before - 2 x drift, the commit's resolve and the take-back's)
    assert build.restored == 2  # (the try's take-back, then GGG6's settle before the tries undone: bt23)


def test_the_switch_off_keeps_the_old_take_back(monkeypatch):
    """The old way, kept behind POE2_SEARCH_ASCEND_SNAPSHOT=0 for a gate arm: nodes re-allocated and resolved, the score
    left where the settle landed (below the build's own score here)."""
    monkeypatch.setenv(Tree.SWITCH_SNAPSHOT, "0")
    build = _DriftBuild({5})
    before = build.score
    assert not _tree(build).ascendancy_round(None)
    assert build.alloc == {5}
    assert build.restored == 0
    assert build.score == pytest.approx(before - 2.0)


def test_a_winning_commit_is_kept_as_before(monkeypatch):
    monkeypatch.delenv(Tree.SWITCH_SNAPSHOT, raising=False)
    VALUE[6] = 9.0
    try:
        build = _DriftBuild({5})
        before = build.score
        assert _tree(build).ascendancy_round(None)
        assert build.alloc == {6} and build.restored == 0
        assert build.score > before
    finally:
        VALUE[6] = 3.0


def test_the_switch_is_on_by_default(monkeypatch):
    monkeypatch.delenv(Tree.SWITCH_SNAPSHOT, raising=False)
    assert Tree.snapshot_reverts()
    monkeypatch.setenv(Tree.SWITCH_SNAPSHOT, "0")
    assert not Tree.snapshot_reverts()
