"""(GGG3) The ascendancy round on the points it leaves unspent and on a best allocation that loses for real:
- bt5 (Master at Arms, tree 1_0): the build held 7 of 8 points; every full allocation was the held 7 plus a node the
  what-if scores 0 ("Grants 1 Passive Skill Point": the point isn't spent until the tree grows), so none beat the build
  and the round kept 7. Now a tie goes to the allocation spending more, and a point-granting node is worth what one more
  main-tree point adds (Tree.point_value: the grow step's best gain per point).
- BUILDTEST7 F7 (bt10 Chronomancer): the best what-if lost for real and nothing else was tried (8 points unspent); now
  the next best few are tried. Pure: a stand-in build (tests/test_search66_ascend_snapshot.py's)."""
from types import SimpleNamespace

from builder.search.tree import Candidate, Tree

POINT = "Grants 1 Passive Skill Point"


class _Build:
    def __init__(self, alloc, value, whatif):
        self.alloc, self.value_of, self.whatif = set(alloc), value, whatif
        self.score = self.value()
        self.locked_slots: set[str] = set()

    def value(self):
        return sum(self.value_of.get(i, 0.0) for i in self.alloc)

    def resolve(self):
        self.score = self.value()

    def call(self, method, **_):
        if method == "conqueredNodes":
            return {"nodes": []}
        return {"ascendClassName": "Master at Arms", "className": "Duelist",
                "passives": [{"id": i} for i in sorted(self.alloc | {1})]}

    def node_deltas(self, cases):
        return [(sum(self.whatif.get(i, 0.0) for i in (self.alloc - set(c["remove"])) | set(c["add"])), {})
                for c in cases]

    def allocate(self, remove=(), add=()):
        self.alloc -= set(remove)
        self.alloc |= {i for i in add if i != 1}
        self.score = self.value()

    def snapshot(self):
        return (set(self.alloc), self.score)

    def restore(self, snap):
        self.alloc, self.score = set(snap[0]), snap[1]

    def worse(self, before):
        return self.score < before - 1e-9


def _tree(build, asc, kinds, allocations, stats=None):
    tree = Tree.__new__(Tree)
    nodes = {i: {"linked": asc.get(i, []), "stats": (stats or {}).get(i, []), "ascendancy": "Master at Arms",
                 "type": kinds.get(i, "Normal")} for i in asc}
    nodes[1]["type"] = "AscendClassStart"
    nodes[100] = {"linked": [], "stats": []}
    tree.build, tree.round, tree.candidates = build, 0, {}
    tree.ctx = SimpleNamespace(nodes=nodes, ascendancy_graph=lambda name: (1, asc), forbidden_nodes=lambda *a: set(),
                               data=SimpleNamespace(tree={"classes": [{"name": "Duelist", "startNode": 100}]}))
    tree.required_names, tree.relevant_skill, tree.fill_granted, tree.enforce = set(), None, None, None
    tree.class_name, tree.ascendancy = None, None
    tree.resolve = build.resolve
    tree.narrowed_allocations = lambda *args: [list(a) for a in allocations]
    return tree


ASC = {1: [5, 7], 5: [1], 7: [1]}


def test_a_tie_spends_the_unspent_point():
    build = _Build({5}, {5: 4.0}, {5: 4.0})
    tree = _tree(build, ASC, {5: "Notable"}, [[5, 7]], {7: [POINT]})
    assert tree.ascendancy_round(None)
    assert build.alloc == {5, 7}


def test_a_point_granting_node_is_worth_the_next_main_tree_point():
    """A held 4-point notable 6 vs a node 7 granting a main-tree point the grow step values at 5 a point."""
    asc = {1: [6, 7], 6: [1], 7: [1]}
    build = _Build({6}, {6: 4.0}, {6: 4.0})
    tree = _tree(build, asc, {6: "Notable"}, [[6], [7]], {7: [POINT]})
    tree.candidates = {200: Candidate(200, (200,), value=5.0, gain=5.0, stamp=0)}
    assert tree.point_value() == 5.0
    assert tree.ascendancy_round(None)
    assert build.alloc == {7}
    # (no evaluated candidates: the point is worth 0 and the notable stays)
    build = _Build({6}, {6: 4.0}, {6: 4.0})
    tree = _tree(build, asc, {6: "Notable"}, [[6], [7]], {7: [POINT]})
    assert tree.point_value() == 0.0
    assert not tree.ascendancy_round(None)
    assert build.alloc == {6}


def test_f7_the_next_best_is_tried_when_the_best_loses_for_real():
    asc = {1: [5, 6, 8], 5: [1], 6: [1], 8: [1]}
    kinds = {5: "Notable", 6: "Notable", 8: "Notable"}
    build = _Build({5}, {5: 4.0, 6: 0.0, 8: 6.0}, {5: 4.0, 6: 9.0, 8: 7.0})  # (6's what-if overcounts: it loses)
    tree = _tree(build, asc, kinds, [[6], [8], [5]])
    assert tree.ascendancy_round(None)
    assert build.alloc == {8}


def test_f7_gives_the_build_back_when_every_try_loses():
    asc = {1: [5, 6, 8], 5: [1], 6: [1], 8: [1]}
    kinds = {5: "Notable", 6: "Notable", 8: "Notable"}
    build = _Build({5}, {5: 4.0, 6: 0.0, 8: 1.0}, {5: 4.0, 6: 9.0, 8: 7.0})
    tree = _tree(build, asc, kinds, [[6], [8], [5]])
    assert not tree.ascendancy_round(None)
    assert build.alloc == {5} and build.score == 4.0


def test_free_nodes_cost_no_point_and_one_per_group():
    """(GGG3, probe POE2T20465) PoB allocates isFreeAllocate nodes for no point (Master at Arms' Weapon Masteries, Smith's
    Masterwork, Sanguimancy, Sacred Unity); the round counted each as a point, so an allocation holding one spent 7 of 8.
    Start 1 - 2 - 3 (paid); 3 - 4, 3 - 5 (free, one group: at most one); limit 2 paid points."""
    from builder.search.tree import rooted_subsets

    adjacency = {1: [2], 2: [1, 3], 3: [2, 4, 5], 4: [3], 5: [3]}
    free = frozenset({4, 5})
    group = {4: "m", 5: "m"}
    found = set(rooted_subsets(1, adjacency, 2, free, group))
    assert frozenset({1, 2, 3, 4}) in found and frozenset({1, 2, 3, 5}) in found  # (2 paid + 1 free)
    assert frozenset({1, 2, 3, 4, 5}) not in found  # (one free node per group)
    assert set(rooted_subsets(1, adjacency, 2)) == {frozenset({1}), frozenset({1, 2}), frozenset({1, 2, 3})}  # (no free: as before)


def test_the_round_reads_free_nodes_from_the_bridge():
    class _Free(_Build):
        def call(self, method, **kw):
            if method == "freeNodes":
                return {"ids": [7]}
            return super().call(method, **kw)

    asc = {1: [5, 6], 5: [1, 7], 6: [1], 7: [5]}
    build = _Free(set(), {5: 1.0, 6: 1.0, 7: 1.0}, {5: 1.0, 6: 1.0, 7: 1.0})
    tree = _tree(build, asc, {5: "Notable", 6: "Notable", 7: "Notable"}, [])
    del tree.narrowed_allocations
    tree.ascendancy_points = lambda: 2
    free, group = tree.free_nodes({1: [5, 6], 5: [1, 7], 6: [1], 7: [5]})
    assert free == {7} and group == {7: frozenset({5})}
    allocations = tree.allocations(1, {1: [5, 6], 5: [1, 7], 6: [1], 7: [5]}, {}, set(), asc)
    # (GGG4, A67-148: the free node is optional, never forced: both ways)
    assert sorted(map(sorted, allocations)) == [[5, 6], [5, 6, 7]]


def test_bt10_a_shared_culprit_is_dropped_and_points_get_spent():
    """(BUILDTEST7 F7, bt10) Every top what-if holds Inevitability (9), which loses for real: after two losses the shared
    notable is the culprit, the third allocation holding it is skipped and one without it is kept (8 unspent before)."""
    asc = {1: [9, 2, 3, 4, 5], 9: [1], 2: [1], 3: [1], 4: [1], 5: [1]}
    kinds = {i: "Notable" for i in (9, 2, 3, 4, 5)}
    value = {9: -10.0, 2: 1.0, 3: 1.0, 4: 1.0, 5: 2.0}
    whatif = {9: 10.0, 2: 1.0, 3: 1.0, 4: 1.0, 5: 2.0}
    build = _Build(set(), value, whatif)
    tree = _tree(build, asc, kinds, [[9, 2], [9, 3], [9, 4], [5, 2]])
    tried = _spy(tree)
    assert tree.ascendancy_round(None)
    assert build.alloc == {5, 2}
    assert [4, 9] not in tried, tried  # (GGG4, A67-150's NIT: the culprit rule skipped it)


def _spy(tree):
    tried = []
    swap = tree.swap

    def spy(current, ids):
        tried.append(sorted(ids))
        return swap(current, ids)

    tree.swap = spy
    return tried


def test_a67_150_a_notable_every_try_holds_is_never_the_culprit():
    """(GGG4) Hub 9 is in every allocation (as Smith's Masterwork, a choose-one parent or Manifold Master): after two
    losses ([9, 2] and [9, 3] lose for 2 and 3) the hub must not be blamed, so [9, 4] is still tried and kept."""
    asc = {1: [9], 9: [1, 2, 3, 4], 2: [9], 3: [9], 4: [9]}
    kinds = {i: "Notable" for i in (9, 2, 3, 4)}
    value = {9: 1.0, 2: -10.0, 3: -10.0, 4: 2.0}
    whatif = {9: 1.0, 2: 5.0, 3: 4.0, 4: 2.0}
    build = _Build(set(), value, whatif)
    tree = _tree(build, asc, kinds, [[9, 2], [9, 3], [9, 4]])
    tried = _spy(tree)
    assert tree.ascendancy_round(None)
    assert build.alloc == {9, 4}, tried


def test_a67_148_a_free_node_is_optional_so_a_locked_restriction_still_spends_points():
    """(GGG4) Free node 7 (Smith's Masterwork) next to the start: allocations come with and without it, so one that
    leaves it out survives when its slot is locked."""
    class _Free(_Build):
        def call(self, method, **kw):
            if method == "freeNodes":
                return {"ids": [7]}
            return super().call(method, **kw)

    core = {1: [7, 5], 7: [1], 5: [1, 6], 6: [5]}
    build = _Free(set(), {}, {})
    tree = _tree(build, core, {7: "Notable", 5: "Notable", 6: "Notable"}, [])
    del tree.narrowed_allocations
    tree.ascendancy_points = lambda: 2
    allocations = sorted(map(sorted, tree.allocations(1, core, {}, set(), core)))
    assert allocations == [[5, 6], [5, 6, 7]]
    # (paid room left: the free node is the way on, so [7] alone isn't maximal)
    core = {1: [7], 7: [1, 5], 5: [7]}
    allocations = sorted(map(sorted, tree.allocations(1, core, {}, set(), core)))
    assert allocations == [[5, 7]]


def test_a67_148_a_locked_body_armour_still_gets_its_ascendancy_points():
    """(GGG4; the manager 09:36) Smith of Kitava's shape: free 7 (Smith's Masterwork, "Can only use a Normal Body
    Armour") next to the start, paid 8 behind it, paid branch 5 - 6 beside it; 2 points; the body armour slot locked
    (a required unique). Allocations holding 7 are filtered, so one without it must exist and be taken (ea30f56b6
    forced 7 into every allocation: none survived and no point was spent; the real 1_0 Smith graph: 10 of 44,994
    allocations leave the Masterwork out, scratch/ggg3/smith_fixed.py)."""
    class _Free(_Build):
        def call(self, method, **kw):
            if method == "freeNodes":
                return {"ids": [7]}
            return super().call(method, **kw)

    asc = {1: [7, 5], 7: [1, 8], 8: [7], 5: [1, 6], 6: [5]}
    build = _Free(set(), {5: 1.0, 6: 1.0, 8: 5.0}, {5: 1.0, 6: 1.0, 8: 5.0})
    build.locked_slots = {"Body Armour"}
    tree = _tree(build, asc, {7: "Notable", 8: "Notable", 5: "Notable", 6: "Notable"}, [],
                 {7: ["Can only use a Normal Body Armour"]})
    del tree.narrowed_allocations
    tree.ascendancy_points = lambda: 2
    assert tree.ascendancy_round(None)
    assert build.alloc == {5, 6}


def test_a67_149_the_next_point_is_valued_on_the_frontier_now():
    """(GGG4) The node grow() just allocated (value 9, still in the kept candidates) must not set the next point's worth:
    the frontier is evaluated afresh (2 a point)."""
    build = _Build(set(), {}, {})
    tree = _tree(build, ASC, {}, [])
    tree.candidates = {200: Candidate(200, (200,), value=9.0, gain=9.0, stamp=0)}
    fresh = [Candidate(300, (300,)), Candidate(301, (301, 302))]

    def evaluate(cands):
        for c, v in zip(cands, (2.0, 1.0)):
            c.value, c.stamp = v, tree.round

    tree.frontier = lambda limit: fresh if limit >= 1 else []
    tree.evaluate = evaluate
    assert tree.point_value() == 2.0


def test_a_tie_within_epsilon_spends_the_unspent_point():
    """(GGG4, A67-149's NIT) the 8-point allocation 1e-12 below the 7-point one still wins the tie."""
    build = _Build({5}, {5: 4.0}, {5: 4.0, 7: -1e-12})
    tree = _tree(build, ASC, {5: "Notable"}, [[5], [5, 7]], {7: [POINT]})
    assert tree.ascendancy_round(None)
    assert build.alloc == {5, 7}


def test_a_neutral_allocation_spends_the_points_when_every_gain_loses():
    """Points unspent, the only what-if gain loses for real, and an allocation the what-if scores level with the build
    (it spends more): taken, unless it really loses."""
    asc = {1: [6, 7], 6: [1], 7: [1]}
    build = _Build(set(), {6: -1.0, 7: 0.0}, {6: 5.0, 7: 0.0})
    tree = _tree(build, asc, {6: "Notable", 7: "Notable"}, [[6], [7]])
    assert tree.ascendancy_round(None)
    assert build.alloc == {7}


def test_bt23_after_a_loss_the_try_with_fewest_lost_notables_comes_next():
    """(GGG6, BUILDTEST6 bt23 Stormweaver Arc on main c9fef442c: 0 of 8 points spent) Every gaining what-if holds 2
    (Tempest Caller: Arc's costs break once resolved) or 3 (Force of Will); in what-if order the tries ran out on near
    copies of them and the clean allocation [4, 5], level by the what-if, was never tried. Now it comes second."""
    asc = {1: [2, 3, 4, 5, 6], 2: [1], 3: [1], 4: [1], 5: [1], 6: [1]}
    kinds = {i: "Notable" for i in (2, 3, 4, 5, 6)}
    value = {2: -10.0, 3: -10.0, 4: 0.0, 5: 0.0, 6: 0.0}
    whatif = {2: 1.0, 3: 0.5, 4: 0.0, 5: 0.0, 6: 0.0}
    build = _Build(set(), value, whatif)
    tree = _tree(build, asc, kinds, [[2, 3], [2, 4], [2, 5], [3, 4], [3, 5], [3, 6], [4, 5]])
    tried = _spy(tree)
    assert tree.ascendancy_round(None)
    assert build.alloc == {4, 5}
    assert tried == [[2, 3], [4, 5]], tried


class _UnsettledBuild(_Build):
    """(GGG6, bt23) a build whose score reads 1.0 high until its first resolve (the search's resolve settles over more
    than one pass: bt23 9.781 -> 9.515 with nothing changed)."""

    def __init__(self, alloc, value, whatif):
        self.unsettled = 1.0
        super().__init__(alloc, value, whatif)

    def value(self):
        return super().value() + self.unsettled

    def resolve(self):
        self.unsettled = 0.0
        super().resolve()

    def node_deltas(self, cases):  # (a what-if reads the same unsettled state the build is in)
        return [(s + self.unsettled, x) for s, x in super().node_deltas(cases)]

    def snapshot(self):
        return (set(self.alloc), self.score, self.unsettled)

    def restore(self, snap):
        self.alloc, self.score, self.unsettled = set(snap[0]), snap[1], snap[2]


def test_bt23_the_tries_are_judged_against_the_build_resolved_once_more(monkeypatch):
    """A clean allocation gaining 0.5 for real read as a loss against the unsettled score (4.5 after its own resolve
    against 5.0); against the build resolved as it is (4.0) it gains and is kept."""
    monkeypatch.delenv(Tree.SWITCH_SNAPSHOT, raising=False)
    asc = {1: [7], 7: [1]}
    build = _UnsettledBuild(set(), {7: 0.5}, {7: 0.5})
    assert build.score == 1.0
    tree = _tree(build, asc, {7: "Notable"}, [[7]])
    assert tree.ascendancy_round(None)
    assert build.alloc == {7} and build.score == 0.5


def test_bt23_a_round_that_keeps_nothing_gives_the_unsettled_build_back(monkeypatch):
    monkeypatch.delenv(Tree.SWITCH_SNAPSHOT, raising=False)
    asc = {1: [7], 7: [1]}
    build = _UnsettledBuild(set(), {7: -0.5}, {7: 0.5})
    tree = _tree(build, asc, {7: "Notable"}, [[7]])
    assert not tree.ascendancy_round(None)
    assert build.alloc == set() and build.score == 1.0 and build.unsettled == 1.0
