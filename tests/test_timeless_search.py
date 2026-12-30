"""(SEEDS1, part C) The search over a Timeless jewel's seeds (builder/search/timeless_seeds.py): the adding up and the choices
on a build whose worth is known, no engine. tests/test_timeless_seeds.py has the what-ifs on the real PoB."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import timeless_draw as draw
from builder.search import timeless_seeds as T

SOCKET = 51396  # 11 notables in reach


class Known:
    """A build that is worth the sum of what its conquered notables are worth, and a little less a point."""

    def __init__(self, version: int, worth: dict[str, float], ways: dict[int, tuple[int, ...]], branches=None, together=None):
        self.version, self.worth, self.ways, self.branches = version, worth, ways, branches or {}
        self.together = together  # (names that add nothing beside another of them)
        self.objective, self.asked = SimpleNamespace(points_slack=0.0), 0

    def call(self, method, **args):
        if method == "stats":
            return {"Tribute": 50}
        assert method == "timelessCircle" and args["reach"] == T.REACH
        rows = []
        for i in draw.data()["sockets"][str(SOCKET)]["notables"]:
            row = {"id": i, "name": str(i), "type": "Notable", "allocated": i not in self.ways}
            row.update({"path": list(self.ways[i])} if i in self.ways else {"depends": [i, *self.branches.get(i, ())]})
            rows.append(row)
        return {"nodes": rows}

    def _deltas(self, method, cases):
        assert method == "timelessDeltas" and self.objective.points_slack == float("inf")
        self.asked += len(cases)
        return [(self.score(case), {}) for case in cases]

    def score(self, case) -> float:
        left, taken = set(case.get("remove") or ()), set(case.get("add") or ())
        made = [n for i, n in case["nodes"].items() if n and int(i) not in left and (int(i) not in self.ways or int(i) in taken)]
        total = sum(self.worth.get(n, 0.0) for n in made)
        if self.together and sum(n in self.together for n in made) > 1:
            total -= sum(sorted(self.worth[n] for n in made if n in self.together)[:-1])
        return 10.0 + total


def costs(price: float) -> list[float]:
    return [price * k for k in range(T.MOST_POINTS + 1)]


def search(build) -> T.SeedSearch:
    tree = SimpleNamespace(required=set(), forbidden=set(), attribute=1, protected=lambda: set())
    return T.SeedSearch(SimpleNamespace(build=build, tree=tree, gear=None))


def looked_at(found, version: int, costs: list[float]) -> T.Circle:
    circle = found.open(version, SOCKET, (), costs)
    found.ways(circle)
    return circle


def brute(build, circle, seeds) -> dict[int, float]:
    """Each seed's whole score by the build itself: every free notable taken where it pays, every held one kept or left."""
    ids, known, out = T.pool_ids(circle.version), draw.every_seed(circle.version, SOCKET), {}
    first = draw.seeds(circle.version).start
    for seed in seeds:
        total = 10.0
        for place in circle.places:
            value = build.worth.get(ids[known[place.id][seed - first]], 0.0)
            if place.path:
                total += max(value - circle.price * len(place.path), 0.0)
            else:
                total += max(value, circle.price * len(place.branch))
        out[seed] = total
    return out


@pytest.fixture(autouse=True)
def kept(tmp_path_factory, monkeypatch):
    monkeypatch.setenv(draw.KEPT, str(tmp_path_factory.getbasetemp() / "timeless"))
    draw._kept_folder.cache_clear()
    draw.every_seed.cache_clear()
    yield
    draw._kept_folder.cache_clear()
    draw.every_seed.cache_clear()


def worth_of(version: int) -> dict[str, float]:
    return {n: ((i * 7919) % 101 - 20) / 1000 for i, n in enumerate(T.pool_ids(version))}  # (-0.020 to 0.080)


@pytest.mark.parametrize("version", [6, 7])
def test_the_best_seed_is_the_best_of_all(version):
    notables = draw.data()["sockets"][str(SOCKET)]["notables"]
    ways = {notables[0]: (1, 2, notables[0]), notables[3]: (notables[3],), notables[5]: (1, 2, 3, 4, notables[5])}
    build = Known(version, worth_of(version), ways, branches={notables[1]: (9,)})
    found = search(build)
    circle = looked_at(found, version, costs(0.012))
    assert len(circle.places) == 11 and circle.base == 10.0
    found.rank(circle)
    everything = brute(build, circle, draw.seeds(version))
    best = max(everything.values())
    assert circle.best[0][0] == pytest.approx(best) and everything[circle.best[0][1]] == pytest.approx(best)
    # every sum is the seed's own, not only the best one's
    sums = dict(zip(draw.seeds(version), found.sums(circle, circle.values)))
    assert all(sums[s] == pytest.approx(everything[s]) for s in list(everything)[::301])
    # each notable valued once, a few seeds whole: no seed after seed
    assert build.asked < 160


@pytest.mark.parametrize("name, line", [("Heroic Tragedy", "Remembrancing 4242 songworthy deeds by the line of Olroth"),
                                        ("Undying Hate", "Glorifying the defilement of 12321 souls in tribute to Kurgal")])
def test_a_jewel_given_with_its_seed_is_judged_by_that_one_alone(name, line):
    """The same what-if as in the search over all seeds (walked to, left, kept), and no other seed asked for."""
    version, named = draw.VERSIONS[name], SimpleNamespace(name=name, raw=f"{name}\nTimeless Jewel\n{line}\nHistoric")
    notables = draw.data()["sockets"][str(SOCKET)]["notables"]
    ways = {notables[0]: (1, 2, notables[0]), notables[3]: (notables[3],)}
    build = Known(version, worth_of(version), ways, branches={notables[1]: (9,)})
    found, seed = search(build), T.given(named)
    circle = found.open(version, SOCKET, (), costs(0.012), named=named)
    found.ways(circle)
    found.rank(circle)
    (best,) = circle.best
    assert list(circle.seeds) == [seed] and best[1] == seed and best[0] == pytest.approx(brute(build, circle, [seed])[seed])
    circle.values, every = found.values_in(circle), looked_at(found, version, costs(0.012))
    every.values = circle.values
    assert found.case(circle, seed) == found.case(every, seed)
    assert T.conqueror_of(named) == 3


def test_two_notables_that_add_nothing_together_are_seen():
    """The sum takes each notable for its own worth; tried two by two, the second of these is seen to be worth nothing."""
    ids = T.pool_ids(6)
    worth = {ids[0]: 0.10, ids[1]: 0.09, **{n: 0.03 + i / 10000 for i, n in enumerate(ids[2:])}}
    build = Known(6, worth, {}, together={ids[0], ids[1]})
    found = search(build)
    circle = looked_at(found, 6, costs(0.0))
    found.rank(circle)
    known, ids = draw.every_seed(6, SOCKET), T.pool_ids(6)

    def whole(seed):
        return build.score({"nodes": {str(p.id): ids[known[p.id][seed - 100]] for p in circle.places}})

    best = max(whole(s) for s in draw.seeds(6))
    assert circle.best[0][0] == pytest.approx(whole(circle.best[0][1]))
    assert circle.best[0][0] > 10.0 + 0.95 * (best - 10.0)


def test_the_conqueror_is_chosen_by_its_keystone():
    circle = T.Circle(6, SOCKET, (), costs(0.01))
    legions = {1: "one", 2: "two", 3: "three"}
    held, free = T.Place(5, "held", branch=(5, 6)), T.Place(8, "free", path=(7, 8))
    # the held keystone's replacements all cost the build, the second least; the free one pays with the third
    T.SeedSearch._keystones(circle, [held, free], legions, {5: {1: -0.3, 2: -0.1, 3: -0.2, 0: -0.25}, 8: {1: -0.02, 2: -0.02, 3: 0.05}})
    assert circle.conqueror == 2 and circle.keystones == {5: "two"} and not circle.dropped and circle.keystone_gain == -0.1
    circle = T.Circle(6, SOCKET, (), costs(0.01))
    T.SeedSearch._keystones(circle, [held, free], legions, {5: {1: -0.3, 2: -0.3, 3: -0.4, 0: -0.05}, 8: {1: -0.02, 2: -0.02, 3: 0.05}})
    assert circle.conqueror == 3 and circle.keystones == {8: "three"} and circle.dropped == (5, 6)
    assert circle.keystone_paths == {7, 8} and circle.keystone_gain == pytest.approx(0.0)
    # no keystone in reach: the first conqueror, as good as any
    circle = T.Circle(6, SOCKET, (), costs(0.01))
    T.SeedSearch._keystones(circle, [], legions, {})
    assert circle.conqueror == 1 and circle.keystone_gain == 0


def test_a_required_passive_is_never_conquered():
    build = Known(6, worth_of(6), {})
    found = search(build)
    found.tree.required = {draw.data()["sockets"][str(SOCKET)]["notables"][2]}
    assert found.open(6, SOCKET, (), costs(0.01)) is None


def test_the_kept_answers_are_the_draw_and_are_read_again():
    found = draw.every_seed(7, SOCKET)
    files = list(draw._kept_folder().glob("7-51396.bin"))
    assert len(files) == 1 and files[0].stat().st_size == 30899 * 11
    draw.every_seed.cache_clear()
    assert draw.every_seed(7, SOCKET) == found
    weights, row = draw.pool(7)["weights"], draw.row(SOCKET)
    for seed in (79, 12321, 30977):
        number = draw.hidden(seed, 7, row)
        assert all(picks[seed - 79] == draw.pick(p, number, weights) for p, picks in found.items())
    files[0].write_bytes(b"cut short")  # (a broken file is worked out again)
    draw.every_seed.cache_clear()
    assert draw.every_seed(7, SOCKET) == found and files[0].stat().st_size == 30899 * 11
    assert draw.every_seed(7, 1) == {}


def test_a_candidate_says_its_seed_has_no_known_price():
    from builder.data import GameData
    from builder.search.context import ItemOption

    raw = next(u["raw"] for u in GameData().uniques if u["name"] == "Undying Hate")
    option = ItemOption(name="Undying Hate", base="Timeless Jewel", type="Jewel", sub_type=None, raw=raw, unique=True, price=3.0,
                        confidence="high", level=1)
    jewels = SimpleNamespace(rolled_price=lambda o, variants: o)
    got = T.candidate(jewels, option, 2, 12321)
    assert "Glorifying the defilement of 12321 souls in tribute to Kulemak" in got.raw and "Amanamu" not in got.raw
    assert got.price == 3.0 and got.variants == ("Kulemak",)
    assert "if you find it" in got.price_note and "what this one costs is not known" in got.price_note
    assert T.candidate(jewels, option, 6, 12321) is None


def test_points_cost_what_the_weakest_branches_give():
    each = {1: -0.001, 2: -0.001, 3: 0.002, 4: 0.004, 5: 0.0, 6: 0.0, 7: 0.004, 8: 0.004, 9: 0.004}
    asked = []

    def score(case):
        gone = set(case["remove"])
        asked.append(gone)
        return 10.0 - sum(each[i] for i in gone) - (0.5 if {2, 5} <= gone else 0.0), {}  # (2 and 5 hold up one floor)

    found = search(SimpleNamespace(score=10.0, node_deltas=lambda cases: [score(c) for c in cases]))
    found.tree.points_left = lambda: 2
    found.tree.weakest_branches = lambda: [(-0.001, frozenset({1, 2})), (0.0, frozenset({5, 6})), (0.002, frozenset({3})),
                                           (0.003, frozenset({3, 4})), (0.004, frozenset({7, 8, 9}))]
    got = found.costs_of_points()
    # two free points, a branch better gone; 5 and 6 free alone but not after it: they stay; 3, then 4 on which it hung, then three
    assert got[:11] == pytest.approx([0, 0, 0, 0, 0, 0, 0.004, 0.016, 0.016, 0.016, 1.016]) and len(got) == T.MOST_POINTS + 1
    assert found.spare == [{1, 2}, {3}, {4}, {7, 8, 9}] and len(asked) == 8
    circle = T.Circle(6, SOCKET, (), got)
    assert circle.cost(6) == pytest.approx(0.004) and circle.cost(-2) == pytest.approx(-2 * 0.016 / 8)
    found.tree.points_left = lambda: 60
    assert found.costs_of_points() == [0.0] * (T.MOST_POINTS + 1) and not found.spare


def test_a_full_jewel_round_keeps_time_for_the_seeds(monkeypatch):
    """The parts before it take all the time they are given; the seed search has its turn all the same, if there is one due."""
    from builder import clock
    from builder.search import jewels as J

    now, due, seen, begun = [100.0], [True], [], [False]
    monkeypatch.setattr(clock, "now", lambda: now[0])

    def part(name, fn, *args):
        seen.append((name, next(a for a in args if isinstance(a, float))))
        now[0] = max(now[0], seen[-1][1])  # (up to its deadline)
        return False

    def round_of(deadline, full=True):
        found = J.Jewels.__new__(J.Jewels)
        found.full_rounds, found._part, found.sync, found.item_sockets = 0, part, lambda: [1, 2], lambda: []
        found.seed_search = SimpleNamespace(due=lambda until: due[0], goes_on=lambda: begun[0], run=None)
        now[0], seen[:] = 100.0, []
        found._jewel_round(deadline, full)
        return seen

    monkeypatch.setattr(J, "TIMELESS_JEWEL", True)
    assert round_of(200.0) == [("fill tree socket", 170.0), ("fill tree socket", 170.0), ("timeless_trial", 200.0)]
    begun[0] = True  # (a look the time cut short goes on first: filling the sockets would change the build it is for)
    assert round_of(200.0)[0] == ("timeless_trial", 200.0) and [name for name, _ in seen].count("timeless_trial") == 1
    begun[0] = False
    assert round_of(200.0, full=False) == [("fill tree socket", 200.0), ("fill tree socket", 200.0)]
    due[0] = False  # (nothing new to look at: nothing kept back)
    assert round_of(200.0) == [("fill tree socket", 200.0), ("fill tree socket", 200.0)]
    due[0] = True
    monkeypatch.setattr(J, "TIMELESS_JEWEL", False)
    assert round_of(200.0) == [("fill tree socket", 200.0), ("fill tree socket", 200.0)]


def test_a_look_cut_short_goes_on_where_it_stopped(monkeypatch):
    """Six circles, two seconds each at a glance, a study one, a jewel made for real five: with little time the best circle seen by
    then is made all the same; the rest comes in the next round, nothing twice; a build that hasn't changed isn't looked at again."""
    from builder import clock

    now, did, worth = [0.0], [], {(6, 1): 0.1, (7, 1): 0.3, (6, 2): 0.2, (7, 2): 0.5, (6, 3): 0.4, (7, 3): -0.9}
    monkeypatch.setattr(clock, "now", lambda: now[0])
    build = SimpleNamespace(score=10.0, evals=0, equipped={}, snapshot=lambda: {}, spent=lambda: 0.0, equip=lambda slot, option: None)
    build.restore = lambda snap: setattr(build, "score", 10.0)
    tree = SimpleNamespace(round=0, attribute=1)
    jewels = SimpleNamespace(build=build, tree=tree, gear=SimpleNamespace(lam=0.0), slot=str, reload_to_put_back=lambda s, was: False)
    found = T.SeedSearch(jewels)
    monkeypatch.setattr(T, "candidate", lambda *args: "a jewel")
    monkeypatch.setattr(T, "given", lambda option: None)

    def spend(seconds, *what):
        now[0] += seconds
        did.append(what)

    def opened(version, socket, path, costs, named=None):
        spend(2.0, "glance", version, socket)
        circle = T.Circle(version, socket, path, costs)
        circle.places, circle.glance = [T.Place(1, "one")], 10.0 + worth[version, socket]
        return circle

    def studied(circle, option, snap):
        spend(1.0, "study", circle.version, circle.socket)
        circle.studied, circle.best = True, [(circle.glance, 1)]

    def make(circle, option, until):
        spend(5.0, "make", circle.version, circle.socket)
        build.score = 10.0 + gain[0]

    gain = [-0.1]
    found.choices, found.signature = lambda: {6: "HT", 7: "UH"}, lambda: ("tree", round(build.score, 4))
    found.home = lambda: None
    found.costs_of_points, found.sockets = lambda: [0.0] * (T.MOST_POINTS + 1), lambda: {1: (), 2: (), 3: ()}
    found.take_out, found.socket_it, found.reseed = lambda: None, lambda *args: True, lambda *args: False
    found.at_rest = lambda: found.worth_it()
    found.open, found.study, found.make = opened, studied, make
    found.values_in, found.sums = lambda circle: [], lambda circle, values: []
    found.shortlist = lambda circle, *args: [(circle.glance, 0)]
    # 10 of 100 seconds are its own: two circles and a third begun in the first 4, the best of them made
    assert not found.run(100.0, 10.0)
    assert did == [("glance", 6, 1), ("glance", 7, 1), ("glance", 6, 2), ("study", 7, 1), ("make", 7, 1)] and not found.record["whole"]
    assert build.score == 10.0 and found.due(100.0)
    did.clear()
    assert not found.run(200.0, 20.0)  # the other three, then the best not made yet; one more would be past its time
    assert did == [("glance", 7, 2), ("glance", 6, 3), ("glance", 7, 3), ("study", 7, 2), ("study", 6, 3), ("study", 6, 2), ("make", 7, 2)]
    assert found.record["whole"] and not found.due(1000.0) and not found.run(1000.0) and len(did) == 7
    # the build changed: a new look; the best circle pays and is kept, and what it left isn't looked at again
    found.signature, gain[0] = lambda: ("another tree", round(build.score, 4)), 0.5
    did.clear()
    assert found.run(1000.0) and found.record["kept"] == (7, 2) and found.record["gain"] == pytest.approx(0.5)
    assert len(did) == 6 + 4 + 1 and did[-1] == ("make", 7, 2) and not found.due(1000.0)


def test_a_circle_walks_as_far_as_it_pays():
    """Three points are free, more cost more and more: the best notables for a point are walked to, the last one isn't."""
    circle = T.Circle(6, SOCKET, (), [0.0, 0.0, 0.0, 0.0] + [0.01 * k * k for k in range(1, T.MOST_POINTS - 2)])
    free = [(0.05, 4, "dear"), (0.06, 2, "best"), (0.03, 2, "next"), (-0.01, 1, "bad")]
    assert T.SeedSearch.worth_walking(circle, free) == (pytest.approx(0.08), ["best", "next"])
    circle.path = (1, 2, 3)  # (a socket walked to has used up the free ones)
    assert T.SeedSearch.worth_walking(circle, free) == (pytest.approx(0.02), ["best"])
    assert T.SeedSearch.worth_walking(circle, [(0.03, 4, "dear")]) == (0.0, [])


def test_what_pays_never_cuts_off_what_is_kept():
    nodes = {1: [1, 2], 2: [2], 3: [3, 4], 4: [4], 5: [5], 6: [6], 7: [7]}  # (4, walked to, hangs on 3)
    gone, trimmed = [], []
    found = search(SimpleNamespace(call=lambda method: {"nodes": [{"id": i, "depends": d} for i, d in nodes.items()]}))
    found.tree.points_left = lambda: -3
    found.tree.remove_branch, found.tree.trim_to_budget = gone.append, lambda: trimmed.append(1)
    found.tree.weakest_branches = lambda: [(0.0, frozenset({5})), (0.0, frozenset({6}))]
    found.spare = [frozenset({3}), frozenset({1, 2}), frozenset({99})]
    found.pay({4, 5})
    assert gone == [{1, 2, 6}] and trimmed
    gone.clear()
    found.tree.points_left = lambda: 0
    found.pay({4, 5})
    assert not gone


def test_undying_hate_goes_with_the_tribute():
    """Its notables are valued once, and count by the Tribute of the circle they are looked at in; Heroic Tragedy's as they are."""
    build = Known(7, worth_of(7), {})
    found = search(build)
    circle = looked_at(found, 7, costs(0.0))
    values, asked = found.values_in(circle), build.asked
    circle.tribute = 60.0
    assert found.values_in(circle) == pytest.approx([v * 60 / 50 for v in values]) and build.asked == asked
    circle.tribute = 100.0  # (twice as much: read again there)
    assert found.values_in(circle) == pytest.approx(values) and build.asked > asked
    build = Known(6, worth_of(6), {})
    found = search(build)
    circle = looked_at(found, 6, costs(0.0))
    values, asked = found.values_in(circle), build.asked
    circle.tribute = 500.0
    assert found.values_in(circle) == values and build.asked == asked


def test_a_notable_stays_while_a_wanted_one_hangs_on_it():
    notables = draw.data()["sockets"][str(SOCKET)]["notables"]
    parent, child = notables[0], notables[1]
    build = Known(6, worth_of(6), {}, branches={parent: (child, 9)})
    found = search(build)
    circle = looked_at(found, 6, costs(0.0104))
    circle.values, ids = found.values_in(circle), T.pool_ids(6)
    seen = set()
    for seed in range(100, 700):
        made = {i: build.worth[ids[circle.known[i][seed - 100]]] for i in (parent, child)}
        left = set(found.case(circle, seed)[0].get("remove", ()))
        keeps_child, keeps_parent = made[child] > 0.0104, made[parent] > 0.0312
        seen.add((keeps_parent, keeps_child))
        assert (parent in left) == (not keeps_parent and not keeps_child), (seed, made)
        assert (child in left) == (not keeps_child)
    assert len(seen) == 4


def test_a_jewel_given_with_its_seed_keeps_it():
    from builder.data import GameData
    from builder.search.context import ItemOption
    from builder.search.gear import OWNED

    raw = next(u["raw"] for u in GameData().uniques if u["name"] == "Undying Hate")
    feed = ItemOption(name="Undying Hate", base="Timeless Jewel", type="Jewel", sub_type=None, raw=raw, unique=True, price=3.0,
                      confidence="high", level=1)
    mine = "Undying Hate\nTimeless Jewel\nGlorifying the defilement of 12321 souls in tribute to Kulemak\nHistoric"
    owned = ItemOption(name="Undying Hate", base="Timeless Jewel", type="Jewel", sub_type=None, raw=mine, unique=True, price=0.0,
                       confidence=OWNED, level=1)
    assert T.given(feed) is None and T.given(owned) == 12321
    assert T.candidate(None, owned, 3, 100) is owned
    other = ItemOption(name="Heroic Tragedy", base="Timeless Jewel", type="Jewel", sub_type=None, raw=raw, unique=True, price=3.0,
                       confidence="high", level=1)
    build = SimpleNamespace(equipped={"Jewel 5": owned}, score=1.0)
    request = SimpleNamespace(require=SimpleNamespace(uniques=[]))
    ctx = SimpleNamespace(item_options={"Jewel": [feed, other]}, compiled=SimpleNamespace(request=request))
    found = T.SeedSearch(SimpleNamespace(build=build, tree=None, gear=None, ctx=ctx))
    assert found.options() == {7: owned} and not found.reseed(found.options(), float("inf"))
    build.equipped = {}
    assert found.options() == {7: feed, 6: other}
    request.require.uniques = ["Heroic Tragedy"]
    assert found.options() == {6: other}
