"""(U330 G) The engines of one setup share the work and what they find (POE2_SEARCH_SHARE_FINDS, OFF by default). No engine: a build whose
score is the sum of what it holds, on a clock of its own."""

from __future__ import annotations

import copy
import inspect
import types

import pytest

from builder.search import fine_turns, inner, share_finds
from builder.search.run import Run
from builder.search.skeletons import Skeleton
from builder.search.state import OutOfTime
from builder.search.tree import Tree
from tests.test_jewel_turns import Time

SLOTS = ["Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Ring 1", "Ring 2", "Belt"]
# The class start 0, a trunk 1-2-3 and three arms; 90 the ascendancy's start, 91-92 and 93-94 its two ways
LINKS = {0: [1], 1: [0, 2, 10], 2: [1, 3, 20], 3: [2, 30], 10: [1, 11], 11: [10], 20: [2, 21], 21: [20], 30: [3, 31], 31: [30]}
ASCENT = {90: [91, 93], 91: [90, 92], 92: [91], 93: [90, 94], 94: [93]}


def item(name: str, worth: float, price: float = 0.0, unique: bool = False, runes: tuple = (), lacks: float = 0.0):
    return types.SimpleNamespace(name=name, raw=name, worth=worth, price=price, unique=unique, runes=runes, lacks=lacks)


class Holds:
    """A build whose score is what its items, supports and passives are worth. Each commit and each what-if takes a tenth of a second."""

    def __init__(self, time: Time, worth: dict) -> None:
        self.time, self.worth = time, worth
        self.equipped: dict = {}
        self.skills = [{"index": 1, "main": True, "enabled": True, "label": "", "gems": [("Ice Shot", False)]},
                       {"index": 2, "main": False, "enabled": True, "label": "", "gems": [("Snipe", False)]}]
        self.nodes, self.ascendancy = {1, 2, 3}, set()
        self.locked_slots: set = set()
        self.stop_at, self.stopped, self.stats, self.restores = None, False, {}, 0
        self.objective = types.SimpleNamespace(deficits=lambda stats: [("Life", self.lacks(), True)] if self.lacks() else [],
                                               score=lambda stats: self.score)

    def lacks(self) -> float:
        return sum(o.lacks for o in self.equipped.values())

    def valued(self) -> float:
        names = [n for g in self.skills for n, support in g["gems"] if support]
        return (sum(o.worth for o in self.equipped.values()) + sum(self.worth.get(n, 0.0) for n in names)
                + sum(self.worth.get(n, 0.0) for n in self.nodes | self.ascendancy))

    @property
    def score(self) -> float:
        return self.valued()

    def tick(self, seconds: float = 0.1) -> None:
        self.time.at += seconds
        if self.stop_at is not None and self.time.at > self.stop_at:
            self.stop_at, self.stopped = None, True
            raise OutOfTime()

    def snapshot(self) -> dict:
        return {"score": self.score, "stats": {}, "held": copy.deepcopy((self.equipped, self.skills, self.nodes, self.ascendancy))}

    def restore(self, snap: dict) -> None:
        self.equipped, self.skills, self.nodes, self.ascendancy = copy.deepcopy(snap["held"])
        self.restores += 1

    def groups(self) -> list[dict]:
        return [{**g, "gems": [{"name": n, "support": s, "level": 1, "quality": 0} for n, s in g["gems"]]} for g in self.skills]

    def call(self, what: str, **_) -> dict:
        assert what == "facts"
        return {"ascendClassName": "Deadeye", "className": "Ranger", "passives": [
            *({"id": i, "type": "Normal"} for i in sorted(self.nodes)),
            {"id": 90, "ascendancy": "Deadeye", "type": "AscendClassStart"},
            *({"id": i, "ascendancy": "Deadeye", "type": "Notable"} for i in sorted(self.ascendancy))]}

    def node_deltas(self, cases: list[dict]) -> list[tuple[float, dict]]:
        out = []
        for case in cases:
            self.tick()
            held = (self.nodes | self.ascendancy) - set(case.get("remove") or ()) | set(case.get("add") or ())
            out.append((self.valued() + sum(self.worth.get(i, 0.0) for i in held)
                        - sum(self.worth.get(i, 0.0) for i in self.nodes | self.ascendancy), {}))
        return out

    def allocate(self, add=(), remove=(), attribute=1) -> None:
        for i in remove:
            (self.ascendancy if i >= 90 else self.nodes).discard(i)
        reached, queue = {0}, [0]  # (what no longer hangs on the start goes too, as in Path of Building)
        while queue:
            for other in LINKS[queue.pop()]:
                if other in self.nodes and other not in reached:
                    reached.add(other)
                    queue.append(other)
        self.nodes &= reached
        for i in add:
            if i < 90:
                assert set(LINKS[i]) & (self.nodes | {0}), f"passive {i} has no way"
            (self.ascendancy if i >= 90 else self.nodes).add(i)
        self.tick()


class Engine:
    """A stand-in for Search with that build."""

    def __init__(self, time: Time, worth: dict | None = None, money: float = 100.0, points: int = 6, once: tuple = ()) -> None:
        self.time, self.build = time, Holds(time, worth or {})
        build, self.kicked, self.settled = self.build, set(), 0
        ctx = types.SimpleNamespace(nodes={i: {"linked": js} for i, js in {**LINKS, **ASCENT}.items()}, level=90,
                                    ascendancy_graph=lambda name: (90, ASCENT))
        self.ctx = ctx

        def spent() -> float:
            return sum(o.price for o in build.equipped.values())

        def put(slot, option) -> None:
            build.equipped[slot] = option
            build.tick()

        def deltas(slot, raws):
            out = []
            for raw in raws:
                build.tick()
                out.append((build.score - getattr(build.equipped.get(slot), "worth", 0.0) + self.known[raw].worth, {}))
            return out

        self.known: dict = {}
        limit = {"Soul Core of Tacati": ("Soul Core of Tacati", 1)}
        self.gear = types.SimpleNamespace(
            build=build, slots=dict.fromkeys(SLOTS), resume=None, pick_groups={}, held_row=lambda slot: None,
            charges=types.SimpleNamespace(charm_limit=1), allowed=lambda slot, option: True, put=put, deltas=deltas, settle=self.settle_once,
            left_for=lambda slot: money - spent() + getattr(build.equipped.get(slot), "price", 0.0), adjusted=lambda score, option: score,
            runes=types.SimpleNamespace(limit=limit.get), runes_used=lambda slot: {
                n: 1 for s, o in build.equipped.items() if s != slot for n in o.runes})
        self.tree = types.SimpleNamespace(
            ctx=ctx, allocated=lambda: set(build.nodes), protected=set, points_left=lambda: points - len(build.nodes), round=0, candidates={},
            path_anchored=lambda facts, adjacency: {}, removal=lambda current, ids: current, attribute=1, enforce=None, anchored={},
            swap=lambda current, ids: build.allocate(add=ids, remove=current), bfs_order=Tree.bfs_order, trim_to_budget=lambda: 0,
            attributes_round=lambda: False)

        def commit(index, names, group) -> None:
            skills = {n for n, support in next(g for g in build.skills if g["index"] == index)["gems"] if not support}
            next(g for g in build.skills if g["index"] == index)["gems"] = [(n, n not in skills) for n in names]
            build.tick()

        def candidates(index, groups) -> list[str]:
            held = {g["name"] for group in groups if group["index"] != index for g in group["gems"]}
            return [n for n in build.worth if isinstance(n, str) and not (n in once and n in held)]

        self.gems = types.SimpleNamespace(build=build, ctx=ctx, candidates=candidates, settable_group=lambda group: True, commit=commit,
                                          gem_cost=lambda name: 0.0, budget_left=lambda: 0.0)

    def settle_once(self) -> None:
        self.settled += 1

    def wears(self, **gear) -> Engine:
        for slot, option in gear.items():
            self.build.equipped[slot.replace("_", " ")] = option
        return self

    def supports(self, index: int, *names: str) -> Engine:
        group = next(g for g in self.build.skills if g["index"] == index)
        group["gems"] = [gem for gem in group["gems"] if not gem[1]] + [(n, True) for n in names]
        return self

    def names(self, index: int) -> list[str]:
        return [n for n, support in next(g for g in self.build.skills if g["index"] == index)["gems"] if support]

    def finds(self) -> dict:
        return share_finds.finds(self)

    def takes(self, *others: Engine, seconds: float = 60.0) -> bool:
        offers = [o.finds() for o in others]
        for offer in offers:
            self.known.update({o.raw: o for o in offer["gear"].values()})
        return share_finds.take(self, offers, self.time.at + seconds)

    def step(self, phase: str, fn, *args) -> bool:
        before = self.build.score
        fn(*args)
        return self.build.score > before

    def settle(self) -> bool:
        return False

    def resolve(self) -> None:
        self.settled += 1

    def checkpoint(self) -> None:
        if getattr(self, "keeping", None) is not None:
            self.keeping[:] = [self.build.snapshot()]


@pytest.fixture
def time(monkeypatch):
    for switch in (share_finds.SWITCH, fine_turns.SWITCH):
        monkeypatch.setenv(switch, "1")
    clock = Time()
    monkeypatch.setattr(fine_turns.clock, "now", clock.now)
    monkeypatch.setattr(fine_turns, "shares_old", lambda search: False)
    return clock


def task(name: str = "Deadeye", state: dict | None = None, **args) -> tuple[str, dict]:
    skeleton = {"class_name": "Ranger", "ascendancy": name, "main_skill": "Ice Shot", "weapon": "Bow", "weapon_sub": None, "offhand": "Quiver"}
    return "builder.search.inner:optimize_task", {"skeleton": skeleton, "state": state, "goal": None, **args}


# The run: who gets what ------------------------------------------------------------------------------------------------

def test_off_nothing_is_shared(monkeypatch):
    monkeypatch.delenv(share_finds.SWITCH, raising=False)
    tasks = [task(state={"finds": {"score": s}}) for s in (1.0, 2.0)]
    was = copy.deepcopy(tasks)
    assert share_finds.give(tasks) == 0 and tasks == was
    assert share_finds.rounds(2, 600.0, 5) == 2 and share_finds.last_seconds(600.0, 5) == 0.0
    assert share_finds.restarted({"xml": "best"}, {"finds": {"score": 1.0}}) == {"xml": "best", "restarted": True}
    assert not share_finds.exchange(None, None, tasks, {}, {}, 0.0)


def test_rounds_and_the_last_exchange_need_engines_and_time(time):
    assert share_finds.rounds(2, 300.0, 5) == 3 and share_finds.rounds(2, 60.0, 5) == 2 and share_finds.rounds(2, 300.0, 1) == 2
    assert share_finds.last_seconds(100.0, 5) == pytest.approx(6.0) and share_finds.last_seconds(3000.0, 5) == share_finds.MOST
    assert share_finds.last_seconds(60.0, 5) == 0.0 and share_finds.last_seconds(300.0, 1) == 0.0


def test_each_engine_gets_what_the_others_of_its_setup_found_the_best_first(time):
    a, b, c = ({"score": s} for s in (1.0, 3.0, 2.0))
    tasks = [task(state={"finds": a}), task(state={"finds": b}), task("Amazon", {"finds": {"score": 9.0}}), task(state={"finds": c}),
             task(state={"finds": dict(a)})]
    assert share_finds.give(tasks) == 2 + 2 + 2 + 2
    assert [args.get("offers") for _, args in tasks] == [[b, c], [c, a], None, [b, a], [b, c]]
    assert [args.get("apart") for _, args in tasks] == [[0, 4], [1, 4], None, [2, 4], [3, 4]]


def test_an_engine_far_behind_goes_on_from_the_best_and_is_offered_what_it_had_found(time):
    best, own = {"xml": "best", "finds": {"score": 9.0}}, {"xml": "own", "finds": {"score": 1.0}}
    behind = share_finds.restarted(best, own)
    assert behind["xml"] == "best" and not behind.get("restarted")
    tasks = [task(state=best), task(state=behind)]
    share_finds.give(tasks)
    assert tasks[0][1]["offers"] == [{"score": 1.0}] and tasks[1][1]["offers"] == [{"score": 9.0}, {"score": 1.0}]
    kicked = [task(state=best), task(state=share_finds.restarted(best, {"xml": "own"}))]
    share_finds.give(kicked)
    assert kicked[1][1]["state"]["restarted"] and not kicked[1][1].get("offers")


def test_engines_that_begin_apart_arent_kicked_apart(time):
    tasks = [task(state={"xml": "<a/>"}) for _ in range(3)]
    share_finds.give(tasks)
    assert Run.diverge(tasks) == 0
    assert Run.diverge([task(state={"xml": "<a/>"}) for _ in range(3)]) == 2


def test_after_the_last_round_each_engine_takes_from_the_others_once_more(time):
    asked, said = [], []

    class Stand:
        line_state, keep_lines, state_for = Run.line_state, staticmethod(Run.keep_lines), Run.state_for
        request = types.SimpleNamespace(objective="boss")
        should_cancel = staticmethod(lambda: False)
        emit = staticmethod(lambda kind, **data: said.append(data["message"]))
        keep_states = staticmethod(lambda states, results: states.update(n=len(results)))
        _record = staticmethod(lambda raw: raw)

        def _tasks(self, pool, tasks):
            asked.extend(tasks)
            return [{"state": {"xml": f"after {i}"}} for i, _ in enumerate(tasks)]

    label = Skeleton(**task()[1]["skeleton"]).label
    lines = {(label, i, ""): {"xml": str(i), "finds": {"score": float(i)}} for i in range(2)}
    tasks, states = [task(payload={}, seconds=90.0, curses=True, last=True, coarse=3.0) for _ in range(2)], {}
    assert share_finds.exchange(Stand(), None, tasks, lines, states, 12.0)
    assert [(a["seconds"], a["exchange"], a["state"]["xml"], a["offers"]) for _, a in asked] == [
        (12.0, True, "0", [{"score": 1.0}]), (12.0, True, "1", [{"score": 0.0}])]
    assert not any(k in a for _, a in asked for k in ("curses", "last", "coarse"))
    assert lines[(label, 1, "")] == {"xml": "after 1"} and states == {"n": 2} and said
    asked.clear()
    assert not share_finds.exchange(Stand(), None, tasks, {(label, i, ""): {"xml": "x"} for i in range(2)}, states, 12.0) and not asked


# Apart ----------------------------------------------------------------------------------------------------------------

def test_the_engines_begin_at_slots_spread_over_the_gear_and_go_on_where_they_were_cut(time):
    engines = [Engine(time) for _ in range(5)]
    for i, engine in enumerate(engines):
        share_finds.begin(engine, [i, 5])
    assert [e.gear.resume for e in engines] == [None, "Helmet", "Gloves", "Amulet", "Ring 2"]
    engines[1].gear.resume = "Boots"
    share_finds.begin(engines[1], [1, 5])
    assert engines[1].gear.resume == "Boots"
    engines[2].gear.resume = None  # (its round came to its end: the next begins with the first slot, as ever)
    share_finds.begin(engines[2], [2, 5])
    assert engines[2].gear.resume is None


def test_the_parts_that_cant_be_split_begin_with_another_one_in_each():
    order = fine_turns.ORDER
    assert fine_turns.apart_order({}, order) == fine_turns.apart_order({"apart": [0, 5]}, order) == order
    orders = [fine_turns.apart_order({"apart": [i, 5]}, order) for i in range(4)]
    assert all(o[:3] == order[:3] and set(o) == set(order) for o in orders)
    assert {o[3] for o in orders} == set(fine_turns.WHOLE)


def test_each_engine_tries_other_branches_and_begins_with_another_skill(time):
    ranked = [(float(i), frozenset({i})) for i in range(10)]
    tree = types.SimpleNamespace(build=types.SimpleNamespace(score=1.0))
    first = []
    for tree.apart in ((0, 5), (1, 5), (2, 5), (3, 5)):
        first.append([int(loss) for loss, _ in fine_turns.untried(tree, ranked, 4)])
    assert first == [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9], [0, 1, 2, 3]]  # (one that has none left of its own: the weakest)
    groups = [(False, None), (True, 3), (True, 4)]
    gems = types.SimpleNamespace(apart=[1, 5])
    assert fine_turns.waiting_first(gems, groups) == [(True, 3), (True, 4), (False, None)]
    fine_turns.visited(gems, True, 3)
    assert fine_turns.waiting_first(gems, groups) == [(True, 4), (False, None), (True, 3)]
    assert fine_turns.waiting_first(types.SimpleNamespace(), groups) == groups


# What an engine takes ----------------------------------------------------------------------------------------------------

def test_the_better_items_of_two_others_come_together(time):
    a = Engine(time).wears(Helmet=item("plain helmet", 1.0), Boots=item("good boots", 3.0), Belt=item("belt", 1.0))
    b = Engine(time).wears(Helmet=item("good helmet", 4.0), Boots=item("plain boots", 1.0))
    c = Engine(time).wears(Helmet=item("fair helmet", 2.0), Ring_1=item("ring", 2.0), Belt=item("poor belt", 0.5))
    assert a.takes(b, c)
    assert {s: o.name for s, o in a.build.equipped.items()} == {"Helmet": "good helmet", "Boots": "good boots", "Belt": "belt", "Ring 1": "ring"}
    assert not a.takes(b, c)


@pytest.mark.parametrize("why, offered, held, locked", [
    ("dearer than what is left", item("crown", 9.0, price=80.0), item("sword", 5.0, price=50.0), ()),
    ("a unique worn already", item("Kalandra", 9.0, unique=True), item("Kalandra", 5.0, unique=True), ()),
    ("a required item in its place", item("crown", 9.0), item("sword", 5.0), ("Helmet",)),
    ("a rune that a character may have once", item("crown", 9.0, runes=("Soul Core of Tacati",)),
     item("sword", 5.0, runes=("Soul Core of Tacati",)), ()),
    ("a floor is no longer met", item("crown", 9.0, lacks=1.0), item("sword", 5.0), ()),
])
def test_an_item_that_the_build_cant_have_stays_out(time, why, offered, held, locked):
    a, b = Engine(time).wears(Weapon_1=held), Engine(time).wears(Helmet=offered)
    a.build.locked_slots = set(locked)
    assert not a.takes(b) and "Helmet" not in a.build.equipped, why


def test_an_ascendancy_comes_whole(time):
    a, b = (Engine(time, {91: 1.0, 92: 1.0, 93: 0.5, 94: 4.0}) for _ in range(2))
    a.build.ascendancy, b.build.ascendancy = {91, 92}, {93, 94}
    assert a.takes(b) and a.build.ascendancy == {93, 94}
    assert not b.takes(Engine(time, {91: 1.0})) and b.build.ascendancy == {93, 94}  # (one that has none offers none)


def test_what_two_others_changed_in_the_tree_adds_up(time):
    worth = {10: 0.1, 11: 0.1, 20: 1.0, 21: 1.0, 30: 1.0, 31: 1.0}
    a, b, c = (Engine(time, worth, points=7) for _ in range(3))
    for engine in (a, b, c):
        engine.build.nodes = {1, 2, 3, 10, 11}
        share_finds.begin(engine, [0, 3])
    b.build.nodes = {1, 2, 3, 20, 21}  # (one gave up 10 and 11 for 20 and 21)
    c.build.nodes = {1, 2, 3, 10, 11, 30, 31}  # (the other had two points left)
    assert b.finds()["added"] == [20, 21] and b.finds()["removed"] == [10, 11]
    assert a.takes(b, c) and a.build.nodes == {1, 2, 3, 20, 21, 30, 31}


@pytest.mark.parametrize("why, points, jewel, stays", [("no points for it", 5, False, False), ("a jewel sits there", 7, True, False),
                                                      ("a passive that must stay", 7, False, True)])
def test_a_change_that_doesnt_fit_the_tree_isnt_tried(time, why, points, jewel, stays):
    a, b = (Engine(time, {20: 1.0, 21: 1.0, 11: 0.1}, points=points) for _ in range(2))
    for engine in (a, b):
        engine.build.nodes = {1, 2, 3, 10, 11}
        share_finds.begin(engine, [0, 2])
    b.build.nodes = {1, 2, 3, 20, 21} if points == 7 else {1, 2, 3, 10, 11, 20, 21}
    if jewel:
        a.build.equipped["Jewel 11"] = item("ruby", 0.0)
    if stays:
        a.tree.protected = lambda: {11}
    assert not a.takes(b) and a.build.nodes == {1, 2, 3, 10, 11}, why


def test_supports_come_skill_by_skill_and_one_that_another_skill_holds_stays_there(time):
    worth = {"Rakiata's Flow": 3.0, "Pierce": 1.0, "Freeze": 2.0, "Scattershot": 2.5}
    a = Engine(time, worth, once=("Rakiata's Flow",)).supports(1, "Pierce").supports(2, "Rakiata's Flow")
    b = Engine(time, worth).supports(1, "Rakiata's Flow", "Freeze", "Scattershot").supports(2, "Pierce")
    assert a.takes(b)
    assert a.names(1) == ["Freeze", "Scattershot"] and a.names(2) == ["Rakiata's Flow"]


def test_a_skill_that_this_build_hasnt_brings_nothing(time):
    a, b = Engine(time, {"Freeze": 2.0}), Engine(time, {"Freeze": 2.0}).supports(2, "Freeze")
    del a.build.skills[1]
    assert not a.takes(b) and len(a.build.skills) == 1


def test_two_skills_alike_are_told_apart(time):
    engine = Engine(time)
    engine.build.skills[1]["gems"] = [("Ice Shot", False)]
    assert [key for key, _ in engine.finds()["supports"]] == [["", "Ice Shot", 0], ["", "Ice Shot", 1]]


def test_the_exchange_ends_by_the_clock_and_keeps_what_it_had_taken(time):
    a, b = Engine(time), Engine(time).wears(**{s.replace(" ", "_"): item(s, 1.0) for s in SLOTS})
    began = time.at
    assert a.takes(b, seconds=1.8)
    assert time.at - began <= 1.8 + 0.2 and 0 < len(a.build.equipped) < len(SLOTS)
    late = Engine(time)
    assert not late.takes(b, seconds=0.0) and not late.build.equipped


def test_a_task_tries_the_offers_first_and_an_exchange_does_nothing_else():
    source = inspect.getsource(inner.optimize_task)
    assert source.index("share_finds.begin(") < source.index("share_finds.take(") < source.index("only = only or exchange") < source.index(
        "search.run(deadline")
    rounds = inspect.getsource(Run.execute)
    assert rounds.index("share_finds.give(tasks)") < rounds.index("self.diverge(tasks)") < rounds.index("share_finds.exchange(")
