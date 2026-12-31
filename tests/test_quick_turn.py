"""(U330 B) The quick turn: every part of a build filled once, each step ended by the clock (POE2_SEARCH_QUICK_TURN, OFF by
default). No engine: steps that take a known time on a clock of their own. Its place in a run: test_turn_plan."""

from __future__ import annotations

import types

import pytest

from builder.pob.engine import PobError
from builder.search import coarse_fill, quick_turn
from tests.test_jewel_turns import StandIn, Time

ALL = [s for s in quick_turn.STEPS if s != "feed"]  # (a main that is fed; the feeding has a test of its own)


class Search:
    """A stand-in: a step takes the seconds it is told and leaves the score it is told."""

    def __init__(self, time: Time) -> None:
        self.time, self.build = time, StandIn(time)
        self.ran: list[tuple[str, float, float]] = []  # (step, when it began, its deadline)
        self.build.objective.score = lambda stats: self.build.score
        self.build.objective.value = lambda stats: self.deals
        self.deals = 1.0
        self.weighed = self.kept = 0

    def step(self, phase: str, fn, *args) -> bool:
        return bool(fn(*args))

    def settle(self) -> bool:
        return False

    def weigh_uptimes(self) -> None:
        self.weighed += 1

    def checkpoint(self) -> None:
        self.kept += 1


@pytest.fixture
def filled(monkeypatch):
    """A function: the steps' seconds and scores -> (search, the turn's row) after `seconds` of quick turn."""
    time = Time()
    monkeypatch.setattr(quick_turn.clock, "now", time.now)
    monkeypatch.setattr(coarse_fill, "census", lambda search: {"supports": [], "gear": [], "passives": 0, "jewels": []})
    monkeypatch.setattr(coarse_fill, "open_gear", lambda search: ["a slot"] * quick_turn.SLOTS)

    def go(seconds: float, takes: dict | None = None, scores: dict | None = None, shut: tuple = (), errors: tuple = (),
           deals: dict | None = None, in_part: tuple = ()):
        search, done = Search(time), set(shut)

        def part(name: str):
            def run(search: Search, until: float, rows: list) -> bool:
                search.ran.append((name, time.now(), until))
                if name in errors:
                    search.build.score = 99.0
                    raise PobError("no such gem")
                search.deals = (deals or {}).get(name, search.deals)
                search.build.work((takes or {}).get(name, 1.0), (scores or {}).get(name, search.build.score + 0.1))
                if name not in in_part or sum(1 for ran, *_ in search.ran if ran == name) > 1:
                    done.add(name)
                return True
            return run

        monkeypatch.setattr(quick_turn, "FILL", {name: part(name) for name in ALL})
        monkeypatch.setattr(quick_turn, "_open", lambda search, name: name in ALL and name not in done)
        return search, quick_turn.run(search, time.now() + seconds)

    return go


def test_every_step_has_a_turn_the_points_first_then_the_gear(filled):
    search, row = filled(60.0)
    assert [name for name, _, _ in search.ran] == ALL and ALL[:3] == ["passives", "gear", "supports"]
    assert row["cut"] == [] and set(row["steps"]) == set(row["filled"]) == set(ALL)
    assert search.weighed == 1 + len(ALL) and search.kept == len(ALL)  # (each fill weighed and kept in reach)
    assert set(quick_turn.WEIGHTS) == {"feed", "paid supports", *ALL} and set(ALL) == set(quick_turn.FILL)


def test_a_step_that_takes_too_long_is_stopped_and_the_others_still_have_their_turn(filled):
    search, row = filled(60.0, takes={"gear": 500.0, "supports": 500.0})
    assert [name for name, _, _ in search.ran] == [*ALL, "supports", "gear"]  # (what is still open goes again)
    assert row["cut"] == ["gear", "supports"]
    assert search.time.at <= 1000.0 + 60.0 + 1.0
    assert search.build.score == pytest.approx(2.0)  # (what the two had found when they were stopped is kept)
    assert row["filled"]["gear"] == "in part"


def test_a_stopped_step_that_left_the_build_worse_gives_it_back(filled):
    search, _ = filled(60.0, takes={"gear": 500.0}, scores={"gear": -5.0})
    assert search.build.score == pytest.approx(1.7)


def test_a_fill_that_costs_is_put_back(filled):
    search, row = filled(60.0, scores={"flasks": 0.5})
    assert search.build.score == pytest.approx(1.7) and "flasks" not in row["filled"]


def test_supports_that_deal_more_stay_though_a_requirement_reads_lower(filled):
    """POE2T39916: ten good picks came out again for the Mana they cost, and the sockets stayed empty."""
    search, row = filled(60.0, scores={"supports": 0.2}, deals={"supports": 9.0})
    assert "supports" in row["filled"] and search.build.score == pytest.approx(0.7)
    search, row = filled(60.0, scores={"supports": 0.2}, deals={"supports": 0.5})
    assert "supports" not in row["filled"]
    search, row = filled(60.0, scores={"gear": 0.2}, deals={"gear": 9.0})
    assert "gear" not in row["filled"]


def test_what_is_still_open_goes_again_in_the_time_left(filled):
    search, row = filled(60.0, in_part=("passives", "ascendancy"))
    assert [name for name, _, _ in search.ran] == [*ALL, "passives"]
    assert row["cut"] == [] and row["steps"]["passives"] == 2.0


def test_the_steps_weigh_nothing_themselves(filled, monkeypatch):
    """The Spirit step weighed twice and had no time left for a trial (POE2T39916)."""
    search, _ = filled(60.0)
    before = search.weighed
    monkeypatch.setattr(quick_turn, "_open", lambda search, name: name == "spirit")
    monkeypatch.setitem(quick_turn.FILL, "spirit", lambda search, until, rows: search.weigh_uptimes())
    quick_turn.run(search, search.time.at + 60.0)
    assert search.weighed == before + 1  # (the last one: nothing was put in)


def test_the_steps_ask_what_ifs_alone_and_the_part_time_effects_are_read_once(filled, monkeypatch):
    """Real trials of each batch's best few took half of the gear's time, a reading of every new effect in each settling the
    other half's (Ice Shot on one engine: 6 items in 75 s, then 10 in 16)."""
    search, _ = filled(60.0)
    trials, follow, seen = object(), object(), []
    search.build.reassume, search.follow_uptimes = trials, follow
    monkeypatch.setattr(quick_turn, "_open", lambda search, name: name == "gear")
    monkeypatch.setitem(quick_turn.FILL, "gear", lambda search, until, rows: seen.append(
        (search.build.reassume, search.follow_uptimes is follow, search.follow_uptimes())))
    search.weigh_uptimes = lambda: seen.append((search.build.reassume, search.follow_uptimes))
    quick_turn.run(search, search.time.at + 60.0)
    assert seen[0] == (None, False, None) and seen[-1] == (trials, follow)
    assert (search.build.reassume, search.follow_uptimes) == (trials, follow)


def test_the_weighing_at_the_end_is_inside_the_time(filled, monkeypatch):
    monkeypatch.setattr(quick_turn, "weighing_seconds", lambda search, whole: 15.0)
    search, _ = filled(60.0, takes={name: 500.0 for name in ALL})
    assert search.time.at <= 1000.0 + 45.0 + 1.0


def test_the_weighings_time_is_its_effects_but_never_most_of_the_turn(monkeypatch):
    from builder.search import inner

    monkeypatch.setattr(inner, "_part_time", lambda search: dict.fromkeys(range(8)))
    monkeypatch.setattr(inner, "trial_price", lambda build: price)
    search = types.SimpleNamespace(build=None)
    for price, seconds in ((2.5, 2.0), (0.1, 1.2), (9.0, 6.0)):  # (a tenth of a trial's price an effect)
        assert quick_turn.weighing_seconds(search, 60.0) == pytest.approx(seconds)
    assert quick_turn.weighing_seconds(types.SimpleNamespace(), 60.0) == 1.2  # (no build to ask)


@pytest.mark.parametrize("lost, said", [([3.0, 0.0, 0.0], False), ([0.0, 3.0, 0.0], True)])
def test_what_reads_worse_once_weighed_goes_back(filled, monkeypatch, lost, said):
    """At its own step, or, where only the last weighing says so, to the start."""
    search, _ = filled(60.0)
    start = search.build.score
    monkeypatch.setattr(quick_turn, "_open", lambda search, name: name == "spirit")
    monkeypatch.setitem(quick_turn.FILL, "spirit", lambda search, until, rows: search.build.work(1.0, start + 1.0) or True)
    search.weigh_uptimes = lambda: setattr(search.build, "score", search.build.score - lost.pop(0))
    row = quick_turn.run(search, search.time.at + 60.0)
    assert search.build.score == pytest.approx(start) and row["filled"] == {} and not lost
    assert ("no better once weighed" in row["rows"][-1][0]) is said


@pytest.mark.parametrize("bare, stays", [(11.5138, True), (11.5291, False)])
def test_a_fill_isnt_blamed_for_what_the_reading_takes(filled, monkeypatch, bare, stays):
    """Both Comet lines of POE2T39939 lost ten good supports so: 11.5291 before, 11.5446 with them, 11.5158 once read; without
    them the same reading gave 11.5138."""
    search, _ = filled(60.0)
    search.build.score = 11.5291
    monkeypatch.setattr(quick_turn, "_open", lambda search, name: name == "supports")
    monkeypatch.setitem(quick_turn.FILL, "supports", lambda search, until, rows: search.build.work(1.0, 11.5446) or True)
    reads = {11.5446: 11.5158, 11.5291: bare}
    search.weigh_uptimes = lambda: setattr(search.build, "score", reads.get(search.build.score, search.build.score))
    row = quick_turn.run(search, search.time.at + 60.0)
    assert ("supports" in row["filled"]) is stays
    assert search.build.score == pytest.approx(11.5158 if stays else bare)


def test_an_engine_error_costs_its_step_alone(filled):
    search, row = filled(60.0, errors=("flasks",))
    assert [name for name, _, _ in search.ran] == ALL and row["cut"] == ["flasks"]
    assert search.build.score == pytest.approx(1.7)
    assert any("flasks failed: no such gem" in r[0] for r in row["rows"])


def test_a_step_with_nothing_open_leaves_its_time_to_the_next(filled):
    with_gear, _ = filled(60.0)
    without, row = filled(60.0, shut=("passives", "gear"))
    long = {name: until - began for name, began, until in without.ran}
    short = {name: until - began for name, began, until in with_gear.ran}
    assert "gear" not in long and "gear" not in row["steps"] and long["supports"] > short["supports"]


def test_what_had_no_turn_is_named(filled):
    search, row = filled(0.5)
    assert search.ran == [] and row["cut"] == ALL
    _, row = filled(0.5, shut=("spirit",))
    assert "spirit" not in row["cut"]


@pytest.mark.parametrize("seconds", [20.0, 60.0, 200.0])
def test_no_step_asks_for_more_than_its_part(filled, seconds):
    search, _ = filled(seconds, takes={name: 0.0 for name in ALL})
    for i, (name, began, until) in enumerate(search.ran[:len(ALL)]):
        left = 1000.0 + seconds - began
        part = quick_turn.WEIGHTS[name] / sum(quick_turn.WEIGHTS[s] for s in ALL[i:])
        assert until - began <= part * left + 1e-6


# The main skill's supports -------------------------------------------------------------------------------------------

class Gems:
    """A stand-in: `worth`: {support: (what the what-if reads, what the settled build reads)}; three open sockets."""

    def __init__(self, build: StandIn, worth: dict) -> None:
        self.build, self.worth, self.names, self.asked = build, worth, ["Comet"], []
        build.groups = lambda: [{"index": 1}]
        build.gem_deltas = self._deltas
        restore = build.restore

        def back(snap: dict) -> None:
            restore(snap)
            self.names = self.names[:-1]

        build.restore = back

    def _deltas(self, rows: list) -> list:
        self.asked.append([r["gem"] for r in rows])
        return [(self.build.score + self.worth[r["gem"]][0], {}) for r in rows]

    def socket_use(self, group: dict, meta: bool) -> tuple:
        return self.names, 1, 4 - len(self.names)

    def _fill_options(self, index: int, names: list, first: int, groups: list) -> list:
        return [c for c in self.worth if c not in names]

    def families(self, name: str) -> set:
        return {name.split()[0]}

    def commit(self, index: int, names: list, group: dict, resolve: bool = True) -> None:
        self.names = list(names)


@pytest.fixture
def supports(monkeypatch, time):
    """A function: `worth` -> (the picks, the stand-in gems, the build's score)."""
    monkeypatch.setattr(coarse_fill, "open_sockets", lambda search: [{"index": 1, "kind": "main"}])
    monkeypatch.setattr(coarse_fill, "_role_gems", lambda search: {})
    monkeypatch.setattr(coarse_fill, "_budget", lambda search: (None, 0.0))
    monkeypatch.setattr(coarse_fill, "_price", lambda search, name: 0.0)
    monkeypatch.setattr(coarse_fill, "quick_prior", lambda group, data, name: (len(name), 0))

    def settled(search) -> float:
        search.build.score += search.gems.worth[search.gems.names[-1]][1]
        return search.build.score

    monkeypatch.setattr(coarse_fill, "_settled", settled)

    def go(worth: dict, seconds: float = 60.0) -> tuple:
        build = StandIn(time)
        search = types.SimpleNamespace(build=build, gems=Gems(build, worth))
        return quick_turn.main_supports(search, time.at + seconds), search.gems, build.score

    return go


def test_the_main_skill_takes_what_brings_most_socket_by_socket(supports):
    picks, gems, score = supports({"Echo": (0.3, 0.3), "Focus": (0.2, 0.2), "Focus II": (0.25, 0.25), "Area": (0.1, 0.1), "Chill": (0.0, 0.0)})
    assert picks == ["Echo", "Focus II", "Area"]  # (never two of one family)
    assert score == pytest.approx(1.65) and gems.names == ["Comet", *picks]


def test_a_support_the_settled_build_is_worse_with_costs_its_socket_nothing(supports):
    """Atalui's Bloodletting on Comet: +0.76 on its what-if, -0.47 settled; it took the other four out with it."""
    picks, _, score = supports({"Bloodletting": (0.76, -0.47), "Echo": (0.3, 0.3), "Focus": (0.2, 0.2), "Area": (0.1, 0.1)})
    assert picks == ["Echo", "Focus", "Area"] and score == pytest.approx(1.6)


def test_no_socket_stays_empty_for_want_of_a_gain(supports):
    picks, _, _ = supports({"Echo": (0.3, 0.3), "Chill": (0.0, 0.0), "Withering": (0.0, 0.0)})
    assert picks == ["Echo", "Withering", "Chill"]  # (by their tags)


def test_the_later_sockets_ask_fewer(supports, monkeypatch):
    monkeypatch.setattr(quick_turn, "FIRST", 4)
    monkeypatch.setattr(quick_turn, "AHEAD", 2)
    _, gems, _ = supports({c * (9 - i): (0.1 * (i + 1), 0.0) for i, c in enumerate("abcdef")})
    assert [len(asked) for asked in gems.asked] == [4, 1, 4]  # (none of the best left: by their tags once more)


def test_a_main_skill_nothing_fits_is_given_up(supports):
    picks, gems, _ = supports({c: (0.5, -0.5) for c in "abcdefghij"})
    assert picks == [] and gems.names == ["Comet"] and len(gems.asked) == quick_turn.MISSES


# Points -------------------------------------------------------------------------------------------------------------

class Points:
    """A stand-in tree: targets of two points each, the first worth most; `bad`: ids that cost score once they are in."""
    enforce, resolve, attribute = None, None, 1

    def __init__(self, time: Time, points: int, bad: tuple = ()) -> None:
        self.build, self.points, self.bad, self.round, self.commits = StandIn(time), points, set(bad), 0, []
        self.build.worse = lambda before: self.build.score < before - 1e-9
        self.build.allocate = self._allocate
        restore = self.build.restore

        def back(snap: dict) -> None:
            restore(snap)
            self.points += 2 * len(self.commits.pop())

        self.build.restore = back

    def _allocate(self, add: list, attribute: int = 1) -> None:
        self.commits.append(list(add))
        self.points -= 2 * len(add)
        self.build.score += sum(-5.0 if i in self.bad else 0.1 for i in add)

    def points_left(self) -> int:
        return self.points

    def frontier(self, limit: int, lines: bool = False) -> list:
        from builder.search.tree import Candidate

        taken = {i for ids in self.commits for i in ids}
        found = [Candidate(i, (1000 + i, i)) for i in range(1, 60) if i not in taken]
        found[0].kind = "Keystone"
        return found

    def evaluate(self, pool: list) -> None:
        for c in pool:
            c.value = 1.0 / c.id if c.id != 5 else 0.0


def test_points_go_together_half_of_what_is_left_at_a_time(time):
    tree = Points(time, 40)
    assert quick_turn.points_at_once(tree, time.at + 60) == 40 - tree.points
    assert [len(ids) for ids in tree.commits] == [10, 5] and tree.points < quick_turn.TOGETHER
    assert not {1, 5} & {i for ids in tree.commits for i in ids}  # (a Keystone, one that gains nothing: one by one, later)


def test_a_set_of_points_that_costs_comes_off_again(time):
    tree = Points(time, 40, bad=(7,))
    assert quick_turn.points_at_once(tree, time.at + 60) == 0
    assert tree.points == 40 and tree.commits == [] and tree.build.score == pytest.approx(1.0)


# Jewels -------------------------------------------------------------------------------------------------------------

class Gear:
    left = 1.0

    def left_for(self, slot: str) -> float:
        return self.left

    def adjusted(self, score: float, item) -> float:
        return score

    def settle(self) -> None:
        pass


class Jewels:
    """A stand-in for jewels.Jewels: a rare that adds `gain`, in `sockets` of the tree and `items` sockets of the gear."""

    def __init__(self, time: Time, gain: float = 0.2, sockets: tuple = (), items: tuple = (), price: float = 0.1) -> None:
        self.build, self.gear, self.gain, self.price = StandIn(time), Gear(), gain, price
        self.sockets, self.items, self.filled = list(sockets), list(items), []
        self.build.worse = lambda before: self.build.score < before - 1e-9
        self.build.item_deltas = lambda rows: [(self.build.score + self.gain, {})]
        self.build.equip = self._equip

    def _equip(self, slot: str, item) -> None:
        self.build.equipped[slot] = item
        self.build.score += self.gain

    def slot(self, socket: int) -> str:
        return f"Jewel {socket}"

    def sync(self) -> list[int]:
        return self.sockets

    def item_sockets(self) -> list:
        return self.items

    def build_rare(self, slot: str, until: float, bases=None):
        return types.SimpleNamespace(raw="a rare", price=self.price)

    def fill_item_socket(self, slot: str, bases, until: float) -> bool:
        self.filled.append(slot)
        return True


@pytest.fixture
def time(monkeypatch):
    time = Time()
    monkeypatch.setattr(quick_turn.clock, "now", time.now)
    return time


def test_every_empty_jewel_socket_gets_a_rare(time):
    jewels = Jewels(time, sockets=(1, 2), items=(("Belt Jewel", ()),))
    jewels.build.equipped["Jewel 1"] = "the player's own"
    assert quick_turn.quick_jewels(jewels, time.at + 10)
    assert set(jewels.build.equipped) == {"Jewel 1", "Jewel 2"} and jewels.filled == ["Belt Jewel"]
    assert jewels.build.equipped["Jewel 1"] == "the player's own"


def test_a_jewel_that_costs_damage_or_more_than_is_left_stays_out(time):
    assert not quick_turn.quick_jewel(Jewels(time, gain=-0.1), 1, time.at + 10)
    assert not quick_turn.quick_jewel(Jewels(time, price=2.0), 1, time.at + 10)


class Tree:
    """Two branches, the weaker first; `points` are spent on a new socket, what is left by the quick fill."""
    forbidden: set = set()
    attribute, round = "Strength", 0

    def __init__(self, build, loses: float = 0.05) -> None:
        self.build, self.loses, self.points, self.refilled = build, loses, 0, 0

    def points_left(self) -> int:
        return self.points

    def weakest_branches(self) -> list:
        return [(0.1, {7, 8}), (0.2, {9, 10, 11}), (0.9, {12, 13})]

    def remove_branch(self, branch: set) -> None:
        self.points += len(branch)
        self.build.score -= self.loses

    def quick_fill(self, until: float, rank: str) -> bool:
        self.refilled, self.points = self.points, 0
        return True


@pytest.mark.parametrize("gain, taken", [(0.5, True), (0.02, False)])
def test_a_tree_without_a_socket_takes_the_nearest_one_if_it_pays(time, gain, taken):
    jewels = Jewels(time, gain=gain)
    tree = jewels.tree = Tree(jewels.build)
    near, far = {"id": 1, "distance": 4, "path": [5, 6]}, {"id": 2, "distance": 7, "path": [9]}
    jewels.build.call = lambda what, **asked: {"nodes": [far, near]} if asked.get("sockets") == "only" else {}

    def allocate(add, attribute):
        assert add == [1]
        tree.points -= 4

    jewels.build.allocate = allocate
    assert quick_turn.quick_jewels(jewels, time.at + 10) is taken
    assert ("Jewel 1" in jewels.build.equipped) is taken
    if taken:
        assert tree.refilled == 1  # (five points came out for a way of four)
    else:
        assert jewels.build.score == 1.0


# The filled sockets --------------------------------------------------------------------------------------------------

def test_a_side_group_is_filled_too_once_the_quick_turn_is_on(monkeypatch):
    """The quick pass left a side group that deals damage to the fine pass; after the quick turn no socket stays empty."""
    monkeypatch.setattr(coarse_fill, "_main_reopened", lambda *a: False)
    monkeypatch.setattr(coarse_fill, "_deals_damage", lambda *a: True, raising=False)
    search = types.SimpleNamespace(gems=types.SimpleNamespace(light_role=lambda group: None), quick_unread=True)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    for kind in ("side", "free"):
        assert coarse_fill.fine_owned(search, {"index": 3}, kind, ["Frost Bomb"]) is None
    assert coarse_fill._flat_batch(search, {"index": 3}, "meta") is None
    assert coarse_fill.on() and quick_turn.on()
    monkeypatch.delenv(quick_turn.SWITCH)
    monkeypatch.delenv("POE2_SEARCH_COARSE_FILL", raising=False)
    assert not coarse_fill.on() and not quick_turn.on()


@pytest.mark.parametrize("workers, setups", [(1, 2), (2, 2), (4, 4), (10, 10)])
def test_one_setup_for_each_engine_and_two_at_least(workers, setups):
    assert quick_turn.lines(workers) == setups


# The ascendancy round's allocations, by the clock -----------------------------------------------------------------------

@pytest.mark.parametrize("switch, stop, price, kept", [
    ("1", None, 0.01, 600),  # (no stop: all of them)
    ("0", 10.0, 0.01, 600),  # (OFF)
    ("1", 30.0, 0.01, 600),  # (time for 1,470)
    ("1", 10.0, 0.01, 400),  # (time for 470: the four strongest notables)
    ("1", 1.0, 0.1, 0),  # (time for none: the least number, 40, is below one notable's 100)
])
def test_an_ascendancy_round_asks_as_many_as_its_time_allows(monkeypatch, switch, stop, price, kept):
    """POE2T39925: over a thousand allocations of a Smith of Kitava, every round stopped with nothing read."""
    from builder.search import tree as tree_module

    at = [100.0]
    monkeypatch.setattr(tree_module.clock, "now", lambda: at[0])
    monkeypatch.setenv(quick_turn.SWITCH, switch)
    tree = tree_module.Tree.__new__(tree_module.Tree)
    tree.build = types.SimpleNamespace(evals=0, stop_at=None if stop is None else at[0] + stop)

    def rank(*_):
        at[0] += 20 * price
        tree.build.evals += 20
        return [1, 2, 3, 4, 5, 6]

    tree.rank_notables, tree.path_from = rank, lambda start, notable, core: [notable]
    tree.allocations = lambda start, core, *_: [[n] for n in core if n for _ in range(100)]
    core = {n: [m for m in range(7) if m != n] for n in range(7)}
    found = tree.narrowed_allocations(0, core, {}, set(), {}, [])
    assert len(found) == (kept or 100) and (switch == "1" and stop is not None) == (tree.build.evals > 0)


def test_the_finish_spends_open_points_by_the_clock(monkeypatch):
    """The finish made the whole round, 141 and 184 s in a search of 300."""
    from builder.search import inner

    seen: list = []
    build = types.SimpleNamespace(score=1.0, stop_at=None, stopped=False, call=lambda name, **_: {"ascendancyAllocated": len(seen)},
                                  snapshot=lambda: None, restore=lambda snap: seen.clear())
    tree = types.SimpleNamespace(ascendancy_points=lambda: 8, quick_round=False)
    tree.ascendancy_round = lambda: seen.append((getattr(tree, "quick_round"), build.stop_at)) or True
    search = types.SimpleNamespace(build=build, tree=tree, resolve=lambda: None, step=lambda phase, fn, *a: fn(*a))
    monkeypatch.setattr(inner, "kept_stop", lambda search, end, phase, fn, *a: (setattr(build, "stop_at", end), fn(*a), setattr(build, "stop_at", None)))
    monkeypatch.setattr(inner.clock, "now", lambda: 50.0)
    assert inner.Search.spend_ascendancy(search) and seen == [(False, None)]
    seen.clear()
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    assert inner.Search.spend_ascendancy(search) and seen == [(True, 50.0 + quick_turn.LAST_POINTS)] and tree.quick_round is False


# What the main skill lives on, first ------------------------------------------------------------------------------------

@pytest.mark.parametrize("starved", [{}, {"Corpse": "its description"}])
def test_a_main_that_deals_nothing_is_fed_before_anything_is_chosen_for_it(starved):
    """Raise Zombie on a lone boss: no corpse, no damage, and gear, passives and supports all chosen blind."""
    asked: list = []
    build = types.SimpleNamespace(score=-1e6, stats={"dps": 0.0}, objective=types.SimpleNamespace(dps=lambda s: s["dps"]), snapshot=lambda: None)
    search = types.SimpleNamespace(build=build, starved_reads=lambda: starved)

    def feeds(until: float) -> bool:
        asked.append(until)
        build.stats = {"dps": 483.0}
        search.build.score = -102.0
        search.starved_row = {"states": starved, "persistent": {"tried": {"Sacrifice": -1e6, "Sacrifice + Skeletal Sniper": -102.0},
                                                                "kept": "Sacrifice + Skeletal Sniper"}, "ranked": []}
        return True

    search.starved_finish = feeds
    assert quick_turn.STEPS[0] == "feed" and {*quick_turn.STEPS, *quick_turn.AGAIN} == set(quick_turn.WEIGHTS) == set(quick_turn.FILL)
    assert quick_turn._open(search, "feed") == bool(starved)  # (a main that lives on nothing pays nothing)
    build.stats = {"dps": 63.0}
    assert not quick_turn._open(search, "feed")  # (a bare Comet: what it would do with an Infusion is an extra)
    build.stats = {"dps": 0.0}
    rows: list = []
    assert quick_turn._feed(search, 7.0, rows) and asked == [7.0]
    assert rows == [[f"quick feed ({', '.join(starved)}): Sacrifice + Skeletal Sniper, 2 tried", -102.0]]


@pytest.mark.parametrize("had, has, stays", [(341.0, 348.0, False), (1.27, 483.0, True), (0.0, 1.0, True)])
def test_a_main_that_deals_without_it_isnt_fed(had, has, stays):
    """Comet's Infused cast is an extra: Siphon Elements for 2% more on a bare build took five supports' attributes and 30 Spirit
    through a whole search (POE2T39933). A Raise Zombie that reads 1.27 lives on its corpses all the same."""
    build = types.SimpleNamespace(score=-98.5, stats={"dps": had}, objective=types.SimpleNamespace(dps=lambda s: s["dps"]))
    build.snapshot = lambda: dict(build.stats)
    build.restore = lambda snap: setattr(build, "stats", snap)

    def feeds(until: float) -> bool:
        build.stats = {"dps": has}
        search.starved_row = {"states": {"Infusion": "its description"}, "persistent": {"tried": {"Siphon Elements": -98.4}, "kept": "Siphon Elements"}}
        return True

    search = types.SimpleNamespace(build=build, starved_reads=dict, starved_finish=feeds)
    rows: list = []
    assert quick_turn._feed(search, 7.0, rows) is stays and build.stats["dps"] == (has if stays else had)
    assert rows[0][0] == ("quick feed (Infusion): " + ("Siphon Elements, 1 tried" if stays else "not needed, the main skill deals damage without it"))


def test_a_companion_without_a_skill_gets_one_first(monkeypatch):
    """Summon Squire as the main skill: 0 damage through the whole quick turn, its sockets full of supports."""
    monkeypatch.setattr(quick_turn.clock, "now", lambda: 100.0)
    group = {"index": 3, "main": True, "gems": [{"name": "Summon Squire", "support": False}]}
    other = {"index": 1, "main": False, "gems": [{"name": "Spellslinger", "support": False}]}
    empty = lambda: [g for g in (other, group) if len(g["gems"]) == 1]
    asked: list = []

    def fills(end: float, only: set) -> bool:
        asked.append((end, only))
        group["gems"].append({"name": "Shield Wall", "support": False})
        return True

    search = types.SimpleNamespace(build=types.SimpleNamespace(score=-102.5, groups=lambda: [other, group]), starved_reads=dict,
                                   gems=types.SimpleNamespace(granted_meta_groups=empty, granted_meta_round=fills))
    assert quick_turn._open(search, "feed")
    rows: list = []
    assert quick_turn._feed(search, 120.0, rows) and asked == [(100.0 + 20.0 * quick_turn.COMPANION, {3})]
    assert rows == [["quick feed (skills for your companion): Shield Wall", -102.5]]
    assert not quick_turn._open(search, "feed")  # (the item's own meta group isn't the main skill: the fine turns')
