"""(U330 B) The quick turn's supports for the other skills, and its Spirit (quick_turn.side_supports, _spirit): no socket stays
empty for want of an attribute that a passive could give, no support is held more often than the game allows. No engine."""

from __future__ import annotations

import json
import types
from collections import Counter

import pytest

from builder.search import coarse_fill, quick_turn
from tests.test_jewel_turns import StandIn, Time

COLOURS = ("Str", "Dex", "Int")


class Build(StandIn):
    """Groups of one skill each, `sockets` sockets a group; PoB's 5 of a colour's attribute for each support in the build."""

    def __init__(self, time: Time, supports: dict, skills: dict, have: dict, needs: dict, passives: list, spirit: float) -> None:
        super().__init__(time)
        self.supports, self.have, self.needs, self.spirit = supports, dict(have), needs, spirit
        self.held = {n: [skill] for n, skill in enumerate(skills, 1)}
        self.passives = dict(enumerate(passives, 100))
        self.settled = 0

    def groups(self) -> list[dict]:
        return [{"index": n, "gems": [{"name": g, "support": k > 0} for k, g in enumerate(names)], "skills": []}
                for n, names in self.held.items()]

    def asked(self, colour: str) -> float:
        return 5.0 * sum(self.supports[g].get("colour") == colour for names in self.held.values() for g in names[1:])

    def call(self, name: str, **args) -> dict:
        if name == "attributeNodes":
            return {"nodes": [{"id": n, "attribute": a} for n, a in self.passives.items()]}
        if name == "supportReservation":
            return {"supports": {g: {"spiritFlat": self.supports[g].get("spirit", 0), "reservation": 0, **{
                "req" + c: self.asked(c) + 5.0 if self.supports[g].get("colour") == c else 0.0 for c in COLOURS}} for g in args["names"]}}
        assert name == "stats"
        used = sum(self.supports[g].get("spirit", 0) for names in self.held.values() for g in names[1:])
        return {**self.have, **{"Req" + c: max(self.needs.get(c, 0.0), self.asked(c)) for c in COLOURS}, "SpiritUnreserved": self.spirit - used}

    def set_attributes(self, choices: dict) -> None:
        for node, attribute in choices.items():
            self.have[COLOURS[self.passives[node] - 1]] -= 5.0
            self.have[COLOURS[attribute - 1]] += 5.0
            self.passives[node] = attribute

    def snapshot(self) -> dict:
        return {**super().snapshot(), "held": {n: list(g) for n, g in self.held.items()}, "have": dict(self.have), "passives": dict(self.passives)}

    def restore(self, snap: dict) -> None:
        super().restore(snap)
        self.held = {n: list(g) for n, g in snap["held"].items()}
        self.have, self.passives = dict(snap["have"]), dict(snap["passives"])


class Gems:
    def __init__(self, build: Build, skills: dict, sockets: int) -> None:
        self.build, self.skills, self.sockets = build, skills, sockets
        self.ctx = types.SimpleNamespace(request=types.SimpleNamespace())

    def copies_allowed(self, name: str) -> int | None:
        return self.build.supports[name].get("limit")

    def socket_use(self, group: dict, meta: bool) -> tuple:
        names = [g["name"] for g in group["gems"]]
        return names, 1, self.sockets - len(names) + 1

    def used_supports(self, groups: list, index: int) -> set:
        held = Counter(g["name"] for group in groups if group["index"] != index for g in group["gems"] if g["support"])
        return {n for n, count in held.items() if count >= self.build.supports[n].get("limit", 99)}

    def _fill_options(self, index: int, names: list, first: int, groups: list) -> list:
        full = self.used_supports(groups, index)
        return [c for c in self.skills[names[0]] if c not in names and c not in full]

    def families(self, name: str) -> set:
        return {name}

    def light_role(self, group: dict) -> None:
        return None

    def commit(self, index: int, names: list, group: dict, resolve: bool = True) -> None:
        self.build.held[index] = list(names)

    def _shorts(self) -> dict:
        return {}


@pytest.fixture
def sides(monkeypatch):
    """A function: the supports, each skill's options (best first by their tags) -> (the picks, the build, the search)."""
    time = Time()
    monkeypatch.setattr(quick_turn.clock, "now", time.now)

    def open_sockets(search) -> list:
        return [{"index": g["index"], "kind": "side", "open": open_, "gems": tuple(names), "meta": True} for g in search.build.groups()
                for names, _, open_ in [search.gems.socket_use(g, True)] if open_ > 0]

    def settled(search) -> float:
        build = search.build
        build.settled += 1
        build.score = 1.0 + sum(build.supports[g].get("worth", 0.0) for names in build.held.values() for g in names[1:])
        for c in COLOURS:  # (a requirement the build misses is a wall)
            build.score -= 9.0 * (build.asked(c) > build.have[c] or build.needs.get(c, 0.0) > build.have[c])
        return build.score

    monkeypatch.setattr(coarse_fill, "open_sockets", open_sockets)
    monkeypatch.setattr(coarse_fill, "_settled", settled)
    monkeypatch.setattr(coarse_fill, "_role_gems", lambda search: {})
    monkeypatch.setattr(coarse_fill, "_budget", lambda search: (None, 0.0))
    monkeypatch.setattr(coarse_fill, "_price", lambda search, name: 0.0)
    monkeypatch.setattr(coarse_fill, "quick_prior", lambda group, data, name: (0, 0))  # (the options' own order)

    def go(supports: dict, skills: dict, sockets: int = 2, have: dict | None = None, needs: dict | None = None, passives: tuple = (),
           spirit: float = 0.0, seconds: float = 60.0) -> tuple:
        build = Build(time, supports, skills, have or dict.fromkeys(COLOURS, 100.0), needs or {}, list(passives), spirit)
        search = types.SimpleNamespace(build=build, gems=Gems(build, skills, sockets), rows=[])
        return quick_turn.side_supports(search, time.at + seconds, search.rows), build, search

    return go


def test_every_other_skill_is_filled_with_one_settling(sides):
    put, build, _ = sides({c: {} for c in "abcd"}, {"Aura": "abc", "Curse": "bcd", "Totem": "ab"})
    assert put == {1: ["a", "b"], 2: ["b", "c"], 3: ["a", "b"]} and build.settled == 1


def test_a_support_the_game_allows_once_goes_into_one_skill(sides):
    """The picks of all groups are chosen before any is in: Breachlord's Rift went into three (30 Dec 2026)."""
    put, build, _ = sides({"rift": {"limit": 1}, **{c: {} for c in "abcd"}}, {"Aura": ["rift", "a", "b"], "Curse": ["rift", "c", "d"]})
    assert put == {1: ["rift", "a"], 2: ["c", "d"]}
    assert Counter(g for names in build.held.values() for g in names)["rift"] == 1


def test_the_skill_with_the_fewest_supports_to_choose_from_picks_first(sides):
    """Bow Shot, 216 to choose from, took the Intelligence that Elemental Conflux's 36 ask for."""
    supports = {**{c: {"colour": "Int"} for c in "abcd"}, **{c: {"colour": "Dex"} for c in "wxyz"}}
    put, build, _ = sides(supports, {"Bow Shot": "abwxyz", "Conflux": "cd"}, have={"Str": 0.0, "Dex": 100.0, "Int": 10.0})
    assert put == {2: ["c", "d"], 1: ["w", "x"]} and build.settled == 1


def test_a_passive_gives_the_attribute_an_open_socket_asks_for(sides):
    """From the attribute with most to spare, and only as many as the sockets need; what the build asks of it stays."""
    supports = {**{c: {"colour": "Int"} for c in "abc"}, "w": {"colour": "Dex"}}
    put, build, search = sides(supports, {"Conflux": "abcw"}, sockets=3, have={"Str": 20.0, "Dex": 100.0, "Int": 5.0},
                               needs={"Str": 20.0, "Dex": 90.0}, passives=(1, 2, 2, 2))
    assert sorted(put[1]) == ["a", "b", "w"]  # (what fits as it stands comes first)
    assert build.have == {"Str": 20.0, "Dex": 95.0, "Int": 10.0} and list(build.passives.values()).count(3) == 1
    assert build.settled == 1 and search.rows == [["1 attribute passive(s) set for supports", 1.0]]


def test_no_passive_is_turned_that_the_build_needs(sides):
    put, build, _ = sides({c: {"colour": "Int"} for c in "ab"}, {"Conflux": "ab"}, have={"Str": 0.0, "Dex": 92.0, "Int": 5.0},
                          needs={"Dex": 90.0}, passives=(2, 2))
    assert put == {1: ["a"]} and build.have["Dex"] == 92.0


def test_what_reserves_more_spirit_than_is_left_stays_out(sides):
    put, _, _ = sides({"a": {"spirit": 15}, "b": {"spirit": 15}, "c": {}}, {"Aura": "abc"}, sockets=3, spirit=20.0)
    assert put == {1: ["a", "c"]}


def test_a_pick_the_build_cant_keep_costs_the_others_nothing(sides):
    """All together, then halves until the one at fault is found; the next one takes its place."""
    supports = {**{c: {} for c in "abcde"}, "bad": {"worth": -0.5}}
    put, build, search = sides(supports, {"Aura": ["bad", "a", "b", "c"], "Curse": ["d", "e"]})
    assert put == {2: ["d", "e"], 1: ["a", "b"]} and build.score == 1.0
    assert search.coarse_barred == {1: {"bad"}} and build.settled == 5  # (de|bad a, de, de|bad, de|ab)
    assert search.rows == [["quick supports: bad stays out of Aura (the score fell)", 1.0]]


def test_each_of_several_is_found(sides):
    supports = {**{c: {} for c in "abcde"}, "bad": {"worth": -0.5}, "worse": {"worth": -0.9}}
    put, build, search = sides(supports, {"Aura": ["bad", "a", "b", "c"], "Curse": ["d", "worse", "e"]})
    assert put == {2: ["d", "e"], 1: ["a", "b"]} and search.coarse_barred == {1: {"bad"}, 2: {"worse"}}


def test_a_passive_is_set_only_with_the_support_that_asks_for_it(sides):
    """The passive goes with its pick: one that comes out leaves the attribute where it was."""
    supports = {"a": {}, "bad": {"colour": "Int", "worth": -0.5}}
    put, build, _ = sides(supports, {"Aura": ["a", "bad"]}, have={"Str": 50.0, "Dex": 50.0, "Int": 0.0}, passives=(1, 1))
    assert put == {1: ["a"]} and build.passives == {100: 1, 101: 1} and build.have["Int"] == 0.0


def test_a_group_nothing_fits_is_given_up(sides):
    put, build, search = sides({c: {"worth": -0.5} for c in "abcdefgh"}, {"Aura": "abcdefgh"})
    assert put == {} and build.held == {1: ["Aura"]}
    assert len(search.coarse_barred[1]) == quick_turn.SIDE_MISSES


def test_stopped_by_the_clock_it_keeps_what_the_build_kept(sides, monkeypatch):
    """The first half held when the time ran out: it stays, the rest waits for the fine turns."""
    from builder.search.state import OutOfTime

    supports = {**{c: {} for c in "abc"}, "bad": {"worth": -0.5}}
    _, build, search = sides(supports, {"Aura": ["a", "b", "c", "bad"]}, sockets=4, seconds=0.0)
    settled = coarse_fill._settled

    def slow(search):
        if build.settled == 3:  # (all, the build without them, the first half)
            raise OutOfTime
        return settled(search)

    monkeypatch.setattr(coarse_fill, "_settled", slow)
    with pytest.raises(OutOfTime):
        quick_turn.side_supports(search, build.time.at + 60.0, [])
    assert build.held == {1: ["Aura", "a", "b"]} and build.score == 1.0


def test_picks_made_by_their_tags_give_way_to_a_skill_that_comes_later(sides):
    """The Spirit step adds a skill after the first supports: those picked for nothing but their tags are chosen anew with it."""
    supports = {**{c: {"colour": "Int"} for c in "abcd"}, **{c: {"colour": "Dex"} for c in "wx"}}
    put, build, search = sides(supports, {"Bow Shot": "abwx"}, have={"Str": 0.0, "Dex": 100.0, "Int": 10.0})
    assert put == {1: ["a", "b"]}
    build.held[2] = ["Conflux"]
    search.gems.skills["Conflux"] = "cd"
    assert quick_turn.side_supports(search, build.time.at + 60.0, []) == {2: ["c", "d"], 1: ["w", "x"]}
    assert build.held == {1: ["Bow Shot", "w", "x"], 2: ["Conflux", "c", "d"]}


@pytest.mark.parametrize("changed", [False, True])
def test_the_finish_knows_them_in_its_own_process(sides, monkeypatch, changed):
    """POE2T39924: the finish, a process of its own, left four sockets of Elemental Conflux open beside such picks. The rows that
    travel with the build name them; a group the fine turns have changed since keeps what it holds."""
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    monkeypatch.setattr(quick_turn, "main_supports", lambda search, until: [])
    supports = {**{c: {"colour": "Int"} for c in "abcd"}, **{c: {"colour": "Dex"} for c in "wx"}}
    _, build, search = sides(supports, {"Bow Shot": "abwx"}, have={"Str": 0.0, "Dex": 100.0, "Int": 10.0}, seconds=0.0)
    quick_turn._supports(search, build.time.at + 60.0, [])
    assert build.held == {1: ["Bow Shot", "a", "b"]}
    finish = types.SimpleNamespace(build=build, gems=search.gems)
    coarse_fill.load(finish, json.loads(json.dumps(coarse_fill.state(search))))
    if changed:
        build.held[1] = ["Bow Shot", "b", "a"]
    build.held[2] = ["Conflux"]
    search.gems.skills["Conflux"] = "cd"
    quick_turn.last_sockets(finish, [])
    assert build.held == ({1: ["Bow Shot", "b", "a"], 2: ["Conflux"]} if changed else {1: ["Bow Shot", "w", "x"], 2: ["Conflux", "c", "d"]})


def test_what_doesnt_fill_more_sockets_leaves_the_picks_alone(sides):
    supports = {**{c: {"colour": "Int"} for c in "abcd"}}
    put, build, search = sides(supports, {"Bow Shot": "ab"}, have={"Str": 0.0, "Dex": 100.0, "Int": 10.0})
    build.held[2] = ["Conflux"]
    search.gems.skills["Conflux"] = "cd"
    assert quick_turn.side_supports(search, build.time.at + 60.0, []) == {}
    assert build.held == {1: ["Bow Shot", "a", "b"], 2: ["Conflux"]}


def test_the_support_that_does_the_harm_comes_out_not_one_that_costs_a_trace(sides):
    """POE2T39933's Comet: of six picks Atziri's Impatience broke the Life costs (-34), Compressed Duration cost 0.0017, Arcane Surge brought
    0.066. The first one that cost anything came out, time ran out, and all six sockets were delivered empty."""
    supports = {"trace": {"worth": -0.02}, "good": {"worth": 0.07}, "bad": {"worth": -9.0}, "x": {}}
    put, build, search = sides(supports, {"Conflux": ["trace"], "Agony": ["good", "bad", "x"]})
    assert put == {1: ["trace"], 2: ["good", "x"]} and build.score == pytest.approx(1.05)
    assert [row[0] for row in search.rows] == ["quick supports: bad stays out of Agony (the score fell)"]


def test_a_skill_whose_supports_keep_failing_doesnt_hold_up_the_others(sides):
    """Virtuous Barrier dies of any second support (its Life reservation, the boss's Fire hit); Pounce behind it went out with five
    empty sockets (POE2T39930)."""
    supports = {**{f"bad {n}": {"worth": -3.0} for n in range(9)}, **{c: {} for c in "abcdefghij"}}
    put, build, _ = sides(supports, {"Barrier": [f"bad {n}" for n in range(9)], "Pounce": "abcdefghij"})
    assert put == {2: ["a", "b"]} and build.held[1] == ["Barrier"]


def test_no_second_try_at_an_unchanged_build(sides):
    put, build, search = sides({"a": {}}, {"Aura": "a"})
    assert put == {1: ["a"]}
    settled = build.settled
    assert quick_turn.side_supports(search, build.time.at + 60.0, []) == {} and build.settled == settled


# The finish -----------------------------------------------------------------------------------------------------------

def test_the_finish_fills_what_its_own_steps_opened_but_never_for_a_loss(sides, monkeypatch):
    """POE2T39920 handed over nine empty sockets in two skills that its finish had put in with no time left."""
    put, build, search = sides({"dear": {"worth": -0.005}, "a": {}, "b": {}}, {"Aura": ["dear", "a", "b"]}, seconds=0.0)
    quick = quick_turn.side_supports(search, build.time.at + 60.0, [])
    assert put == {} and quick == {1: ["dear", "a"]}  # (in the quick turn: the fine turns judge it)
    build.held, build.score, build.stop_at, search.quick_side_tried, search.quick_by_tags = {1: ["Aura"]}, 1.0, build.time.at, None, {}
    build.reassume = search.follow_uptimes = kept = lambda: None
    trace: list = []
    assert quick_turn.last_sockets(search, trace) == {} and trace == []  # (OFF)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    assert quick_turn.last_sockets(search, trace) == {1: ["a", "b"]} and build.score == 1.0
    assert trace[-1] == ["last sockets (1 group(s), 2 socket(s) filled by their tags)", 1.0] and build.stop_at is not None
    assert build.reassume is kept and search.follow_uptimes is kept


@pytest.mark.parametrize("finish", [False, True])
def test_what_a_settling_alone_takes_is_no_cost_of_the_supports(sides, monkeypatch, finish):
    """The score as it stood was read another way than a fill is: every pick came out for that, or the wrong one was blamed."""
    _, build, search = sides({"a": {}, "b": {}, "bad": {"worth": -0.5}}, {"Aura": ["a", "bad", "b"]}, seconds=0.0)
    settled = coarse_fill._settled

    def drifts(search):
        settled(search)
        build.score -= 0.03
        return build.score

    monkeypatch.setattr(coarse_fill, "_settled", drifts)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    rows: list = []
    put = quick_turn.last_sockets(search, rows) if finish else quick_turn.side_supports(search, build.time.at + 60.0, rows)
    assert put == {1: ["a", "b"]} and build.held == {1: ["Aura", "a", "b"]}
    assert [r[0] for r in rows if "stays out" in r[0]] == ["quick supports: bad stays out of Aura (the score fell)"]


def test_what_costs_only_once_all_is_read_again_comes_out_in_the_finish(sides, monkeypatch):
    """The fill's own settlings leave the part-time effects as they were; one with all of them read decides. Without what
    it shows to cost something the socket gets its next one, while there is time."""
    _, build, search = sides({"a": {}, "b": {}}, {"Aura": "ab"}, sockets=1, seconds=0.0)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    search.follow_uptimes = every = lambda: None
    settled = coarse_fill._settled

    def reads(search):
        settled(search)
        build.score -= 0.3 * (search.follow_uptimes is every and "a" in build.held[1])
        return build.score

    monkeypatch.setattr(coarse_fill, "_settled", reads)
    trace: list = []
    lost = ["last sockets: what a cost(s) shows once all is read again; the build as it was", 1.0]
    assert quick_turn.last_sockets(search, trace, 0.0) == {} and build.held == {1: ["Aura"]} and trace == []  # (no time: nothing begun)
    assert quick_turn.last_sockets(search, trace, 9.0) == {1: ["b"]} and build.held == {1: ["Aura", "b"]} and build.score == 1.0
    assert trace[0] == lost and len(trace) == 2


def test_an_empty_socket_takes_a_support_that_costs_next_to_nothing(sides, monkeypatch):
    _, build, search = sides({"dear": {"worth": -0.003}, "cheap": {"worth": -0.0002}}, {"Aura": ["dear", "cheap"]}, sockets=2, seconds=0.0)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    assert quick_turn.last_sockets(search, []) == {1: ["cheap"]}


def test_an_engine_error_leaves_the_finished_build_as_it_was(sides, monkeypatch):
    from builder.pob.engine import PobError

    _, build, search = sides({"a": {}}, {"Aura": "a"}, seconds=0.0)
    monkeypatch.setenv(quick_turn.SWITCH, "1")

    def fails(search):
        search.build.score = 99.0
        raise PobError("no such gem")

    monkeypatch.setattr(coarse_fill, "_settled", fails)
    trace: list = []
    assert quick_turn.last_sockets(search, trace) == {} and build.held == {1: ["Aura"]} and build.score == 1.0
    assert trace == [["last sockets (stopped: PobError; the build as it was)", 1.0]]


def test_a_support_held_more_often_than_the_game_allows_comes_out_where_it_costs_least(sides, monkeypatch):
    """Ice Shot, 30 Dec 2026: 431,328 damage with Breachlord's Rift in two skills, a build that PoB refuses. The socket
    it leaves gets another support."""
    _, build, search = sides({"rift": {"limit": 1}, "a": {}, "b": {}}, {"Aura": ["rift", "a"], "Curse": ["rift", "b"]}, sockets=1, seconds=0.0)
    settled = coarse_fill._settled

    def reads(search):
        settled(search)
        build.score += 0.5 * ("rift" in build.held[2])  # (the second skill's is worth more)
        return build.score

    monkeypatch.setattr(coarse_fill, "_settled", reads)
    build.held, build.stop_at = {1: ["Aura", "rift"], 2: ["Curse", "rift"]}, 7.0
    reads(search)
    trace: list = []
    quick_turn.last_sockets(search, trace)
    assert build.held == {1: ["Aura", "rift"], 2: ["Curse", "rift"]} and trace == []  # (OFF)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    quick_turn.last_sockets(search, trace)
    assert build.held == {1: ["Aura", "a"], 2: ["Curse", "rift"]} and build.stop_at == 7.0
    assert trace[0] == ["one copy: rift out of Aura (more skills held it than the game allows)", 1.5]
    settles = build.settled
    assert quick_turn.one_copy(search, trace) == [] and build.settled == settles  # (nothing over: nothing asked)


def test_the_side_support_that_breaks_the_build_comes_out_before_the_finish_judges_by_it(sides, monkeypatch):
    """Comet, 30 Dec 2026: 12.23 as loaded, -21.4 once the side skills' presses were read, for one support of one of them. In a
    trial on the real engine the first cure was another skill's support, which was worth something: the best one counts."""
    _, build, search = sides({"dear": {}, "a": {"worth": 0.1}, "b": {}, "c": {}}, {"Aura": "ab", "Agony": ["c", "dear"]}, seconds=0.0)
    search.gems.fill_targets = lambda side=None: [(False, None, "main"), (True, 1, "side"), (True, 2, "side")]

    def broken() -> bool:  # (the two together are too dear)
        return "dear" in build.held[2] and "a" in build.held[1]

    search.gems._shorts = lambda: {"Skill costs": 1.0} if broken() else {}
    settled = coarse_fill._settled

    def reads(search):
        settled(search)
        build.score -= 33.0 * broken()
        return build.score

    monkeypatch.setattr(coarse_fill, "_settled", reads)
    build.held = {1: ["Aura", "a", "b"], 2: ["Agony", "c", "dear"]}
    assert reads(search) < -30.0
    trace: list = []
    assert quick_turn.misfits(search, trace, {}) == [] and trace == []  # (OFF)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    assert quick_turn.misfits(search, trace, {"Skill costs": 1.0}) == []  # (short as it was loaded: the polish's work)
    assert quick_turn.misfits(search, trace, {}) == ["dear"] and build.score == 1.1
    assert build.held == {1: ["Aura", "a", "b"], 2: ["Agony", "c"]} and search.coarse_barred == {2: {"dear"}}
    assert trace == [["misfit: dear out of Agony (Skill costs)", 1.1]]
    settles = build.settled
    assert quick_turn.misfits(search, trace, {}) == [] and build.settled == settles  # (nothing short: nothing asked)


def test_where_no_side_skill_is_at_fault_the_build_stays_as_it_was(sides, monkeypatch):
    _, build, search = sides({"a": {}, "b": {}}, {"Aura": "ab", "Agony": "ab"}, seconds=0.0)
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    search.gems.fill_targets = lambda side=None: [(True, 1, "side"), (True, 2, "side")]
    search.gems._shorts = lambda: {"Fire Resistance": 8.0}
    build.held = {1: ["Aura", "a"], 2: ["Agony", "b"]}
    assert quick_turn.misfits(search, [], {}) == [] and build.held == {1: ["Aura", "a"], 2: ["Agony", "b"]}


def test_both_fills_of_the_finish_are_followed_by_it():
    import inspect

    from builder.search import inner

    src = inspect.getsource(inner.finalize_task)
    assert src.count("light_supports(search, trace") == src.count("quick_turn.last_sockets(search, trace)") == 2
    first = src.index("quick_turn.last_sockets(search, trace, quick_turn.FIRST_SOCKETS)")
    assert first < src.index("search.gems.fill_open") < src.index("quick_turn.last_sockets(search, trace)")  # (what is open first)


# Spirit --------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("brings, spent, trials", [(60.0, True, 0), (0.0, False, 1)])
def test_spirit_goes_by_the_what_ifs_and_real_trials_only_where_they_find_nothing(monkeypatch, brings, spent, trials):
    from builder.search import inner

    time, rows, asked = Time(), [], []
    monkeypatch.setattr(quick_turn.clock, "now", time.now)
    build = StandIn(time)
    build.stats = {"SpiritUnreserved": 110.0}

    def first_spirit(until: float, floor: float) -> bool:
        assert gems.quick_round and floor == 0.0
        build.stats["SpiritUnreserved"] -= brings
        return brings > 0

    gems = types.SimpleNamespace(first_spirit=first_spirit, quick_round=False)
    monkeypatch.setattr(inner, "spend_spirit_round", lambda search, seconds, rows: asked.append(seconds) or 3.0)
    search = types.SimpleNamespace(build=build, gems=gems)
    assert quick_turn._spirit(search, time.at + 10.0, rows) is spent
    assert len(asked) == trials and gems.quick_round is False
    assert rows == ([["quick Spirit: 60 of 110 spent", 1.0]] if spent else [])


def test_the_fast_fill_is_asked_however_much_time_there_is(monkeypatch):
    """It is for a short time alone (SEARCHB49); in the quick turn it is the way Spirit is spent."""
    from builder.search import gems as gems_mod
    from builder.search import state

    monkeypatch.setattr(state, "trials_that_fit", lambda *a, **k: 99)
    seen = []
    monkeypatch.setattr(gems_mod, "takeback_snapshot", lambda build: seen.append(build))
    stand_in = types.SimpleNamespace(build=types.SimpleNamespace(score=1.0))
    assert gems_mod.Gems.first_spirit(stand_in, 1e12, 0) is False and seen == []
    stand_in.quick_round = True
    assert gems_mod.Gems.first_spirit(stand_in, 1e12, 0) is False and len(seen) == 1


# The plain weighing ---------------------------------------------------------------------------------------------------

class Models:
    def __init__(self) -> None:
        self.applied, self.ledger_switch = 0, {}

    def apply(self) -> bool:
        self.applied += 1
        return False


@pytest.mark.parametrize("plain, effect, passes", [
    (False, "conditionOnslaught", 2), (True, "conditionOnslaught", 0), ("floors", "conditionOnslaught", 0),
    (True, "ledger:BossShock", 0), ("floors", "ledger:BossShock", 2)])
def test_a_plain_weighing_applies_the_models_only_for_what_counts_through_them(monkeypatch, plain, effect, passes):
    from builder.search import inner, rest_skip

    monkeypatch.setattr(inner, "WITHOUT_REST", False)
    monkeypatch.setattr(rest_skip, "apply", lambda assumptions: assumptions.apply())
    config: list = []
    build = types.SimpleNamespace(stats={"Life": 5.0}, set_config=config.append, objective=types.SimpleNamespace(dps=lambda stats: 100.0))
    search = types.SimpleNamespace(build=build, assumptions=Models(), weigh_plain=plain)
    assert inner._off_stats(search, {effect: {"value": True, "off": False}}) == {"Life": 5.0}
    assert search.assumptions.applied == passes
    search.assumptions.applied = 0
    assert inner._without(search, effect, {"value": True, "off": False}, build.stats, 100.0)[0] == 1.0
    assert search.assumptions.applied == (0 if plain else 2)  # (one effect alone is never read with them)
    assert inner._models_at_rest(search) == 100.0


def test_the_improving_tasks_weigh_plainly_only_with_their_switch(monkeypatch):
    import inspect

    from builder.search import focus, inner

    monkeypatch.delenv(quick_turn.PLAIN, raising=False)
    assert not quick_turn.plain_on()
    monkeypatch.setenv(quick_turn.PLAIN, "1")
    assert quick_turn.plain_on()
    assert all("quick_turn.plain_on()" in inspect.getsource(task) for task in (inner.optimize_task, focus.focus_task))


def test_the_finish_steers_by_plain_weighings_and_delivers_none():
    """Plain up to its "uptimes" step; there, before the weighing, every plain reading is forgotten. Nothing sets it again after."""
    import inspect

    from builder.search import inner

    source = inspect.getsource(inner.finalize_task)
    plain, exact, last = source.index("search.weigh_plain ="), source.index("quick_turn.weigh_exactly(search)"), source.index('promise.go("uptimes")')
    assert plain < source.index("search.load(state)") < source.index('trace.append(["weighed"') < exact < last < source.index("finish_to_rest(")
    assert source.count("weigh_plain") == 1 and "return" not in source[exact:last]
    search = types.SimpleNamespace(weigh_plain="floors", _ratios_at=(1, 2, 3, 4.0), _weigh_last={"key": 1})
    quick_turn.weigh_exactly(search)
    assert (search.weigh_plain, search._ratios_at, search._weigh_last) == (False, None, None)
    kept = types.SimpleNamespace(weigh_plain=False, _ratios_at=(1, 2, 3, 4.0), _weigh_last={"key": 1})
    quick_turn.weigh_exactly(kept)  # (the switch off: as before, an unchanged build isn't read twice)
    assert kept._ratios_at and kept._weigh_last


class Seeds:
    """The curse step's seeds: what each costs and which families it belongs to."""

    COST = {"Hex": 0.0, "Undoing": 0.0, "Fulmination": 0.5, "Imminent": 0.0, "Impending": 0.0, "Dear": 9.0}
    FAMILY = {"Undoing": "ground", "Fulmination": "ground", "Imminent": "doom", "Impending": "doom"}


@pytest.fixture
def seeds(monkeypatch):
    from builder.search import gems as gems_mod

    monkeypatch.setenv(quick_turn.SWITCH, "1")
    monkeypatch.setattr(gems_mod, "CURSE_SEEDS_PRICED", True)
    own = gems_mod.Gems.__new__(gems_mod.Gems)
    own.ctx = types.SimpleNamespace(budget=1.0, gem_price=lambda name: (Seeds.COST[name], "a price"),
                                    gems={n: {"families": [f]} for n, f in Seeds.FAMILY.items()}, any_gems={})
    own.build = types.SimpleNamespace(spent=lambda: 0.0)
    return own


def test_the_seeded_curse_never_holds_two_supports_of_one_family(seeds):
    """Doedre's Undoing beside Hayoxi's Fulmination: the finish took one out and its socket stayed open (Comet, 30 Dec 2026)."""
    sets = seeds.seed_sets(list(Seeds.COST))
    assert sets[0] == ["Hex", "Undoing", "Imminent"]  # (the dear one stays out for its price)
    for names in sets:
        families = [f for n in names for f in seeds.families(n)]
        assert len(families) == len(set(families)), names
    assert {n for names in sets for n in names} == set(Seeds.COST) - {"Dear"}  # (each one that was left out has a set of its own)
    assert len(sets) == 3


def test_a_seed_left_out_for_its_family_leaves_its_room_to_the_next(seeds, monkeypatch):
    from builder.search import gems as gems_mod

    monkeypatch.setattr(gems_mod, "SUPPORT_SLOTS", 3)
    assert seeds.seed_sets(["Undoing", "Fulmination", "Imminent", "Hex"])[0] == ["Undoing", "Imminent", "Hex"]
    assert seeds.seed_sets(["Undoing", "Fulmination"], beside=0.8) == [["Undoing"]]  # (no money for the other)
    assert seeds.seed_sets(["Dear"]) == [[]]


def test_without_the_switch_the_curse_step_tries_what_it_tried(seeds, monkeypatch):
    monkeypatch.delenv(quick_turn.SWITCH)
    assert seeds.seed_sets(list(Seeds.COST)) == [seeds.priced_seeds(list(Seeds.COST))[1]]
    assert seeds.seed_sets(list(Seeds.COST))[0] == ["Hex", "Undoing", "Fulmination", "Imminent", "Impending"]


@pytest.fixture
def filler(monkeypatch):
    """Four skills of three sockets: the main one and "Counted" full or open by a support's rule, "Agony" bare."""
    from builder.search.gems import Gems

    held = {1: ["Comet", "a", "b", "c"], 2: ["Counted", "Augury", "d"], 3: ["Agony"], 4: ["Despair", "e", "f", "g"]}
    g = Gems.__new__(Gems)
    g.asked = []
    g.build = types.SimpleNamespace(score=1.0, snapshot=dict, restore=lambda snap: None, equipped={}, groups=lambda: [
        {"index": n, "enabled": True, "main": n == 1, "gems": [{"name": x, "support": k > 0} for k, x in enumerate(names)]}
        for n, names in held.items()])
    g.fill_log = {}
    g.fill_targets = lambda side=None: [(False, 1, "main"), (False, 2, "side"), (False, 3, "side"), (False, 4, "side")]
    g.supports_group = lambda groups, meta, index: next(x for x in groups if x["index"] == index)
    g.socket_use = lambda group, meta: (held[group["index"]], 1, 4 - len(held[group["index"]]))
    g.count_rule = lambda name: "exactly one other" if name == "Augury" else None
    for name in ("_fill_dead", "_fill_without_each", "_fill_sockets"):
        setattr(g, name, lambda index, *a, _name=name: bool(g.asked.append((_name[6:], held[index][0]))))
    monkeypatch.setattr("builder.search.gems.fill_kinds", lambda: ("main", "side"))
    return g


def test_the_finish_fills_the_open_sockets_and_looks_at_no_full_skill(filler, monkeypatch):
    """22 to 29 s in most finishes went into the skills that had nothing open, and the skill with five open sockets was
    never reached (Comet, 30 Dec 2026)."""
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    filler.fill_open(1e18)
    assert filler.asked == [("without_each", "Counted"), ("sockets", "Counted"), ("sockets", "Agony")]
    assert {names[0] for _, names in filler.fill_log} == {"Counted", "Agony"}


def test_without_the_switch_and_in_the_search_every_skill_is_looked_at(filler, monkeypatch):
    monkeypatch.delenv(quick_turn.SWITCH, raising=False)
    filler.fill_open(1e18)
    assert len(filler.asked) == 12 and filler.asked[:3] == [("dead", "Comet"), ("without_each", "Comet"), ("sockets", "Comet")]
    filler.asked.clear()
    monkeypatch.setenv(quick_turn.SWITCH, "1")
    filler.fill_open(1e18, kinds=("main",))  # (the search's own check of the main skill's supports)
    assert filler.asked == [("dead", "Comet"), ("without_each", "Comet"), ("sockets", "Comet")]
