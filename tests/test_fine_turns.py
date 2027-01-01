"""(U330 C) The improving rounds' steps take turns, by what they gain a second (POE2_SEARCH_FINE_TURNS, OFF by default). No
engine: steps that take a known time on a clock of their own."""

from __future__ import annotations

import inspect
import math
import re
import types

import pytest

from builder.search import fine_turns, inner, quick_turn
from builder.search.inner import Search
from tests.test_jewel_turns import StandIn, Time

STEPS = [phase for phases in fine_turns.PARTS.values() for phase in phases]
BIG = {"gear": 40.0, "supports": 30.0, "prune and regrow": 30.0, "jewels": 60.0, "ascendancy": 20.0}


class Line:
    """A stand-in for Search: a step takes the seconds it is told (its trials stop at its deadline) and gains what it is told
    each second, until it has gained its `most`."""

    def __init__(self, time: Time, takes: dict, pays: dict, most: dict) -> None:
        self.time, self.build = time, StandIn(time)
        self.build.objective.score = lambda stats: self.build.score
        self.takes, self.pays, self.most = takes, pays, dict(most)
        self.kicked: set[str] = set()
        self.ran: list[tuple[str, float, float, bool | None]] = []
        self.passes_done, self.current_step = 0, None
        self.tree = types.SimpleNamespace(swap_round=lambda until: self.work("prune and regrow", until, None))
        self.gems = types.SimpleNamespace()

    def step(self, phase: str, fn, *args) -> bool:
        before = self.build.score
        fn(*args)
        return self.build.score > before

    def settle(self) -> bool:
        return False

    def checkpoint(self) -> None:
        pass

    def work(self, phase: str, until: float = math.inf, full: bool | None = None) -> bool:
        began = self.time.at
        seconds = min(self.takes.get(phase, 0.5), max(0.0, until - began))
        gain = min(self.pays.get(phase, 0.0) * seconds, self.most.get(phase, 0.0))
        self.most[phase] = self.most.get(phase, 0.0) - gain
        self.ran.append((phase, began, seconds, full))
        self.build.work(seconds, self.build.score + gain)
        return gain > 0

    def steps(self, deadline: float) -> list[tuple]:
        def call(phase: str):
            return lambda until, full=None: self.work(phase, until, full)
        return [(phase, call(phase), (deadline, False) if phase in ("gear", "supports", "jewels") else (deadline,)) for phase in STEPS]

    def lap(self, seconds: float) -> bool:
        end = self.time.at + seconds
        return fine_turns.lap(self, self.steps(end), end)

    def laps(self, seconds: float) -> int:
        """Laps until the time is up or one of them finds nothing."""
        end, count = self.time.at + seconds, 0
        while self.time.at < end - fine_turns.LEAST and count < 50:
            count += 1
            if not fine_turns.lap(self, self.steps(end), end):
                break
        return count


@pytest.fixture
def line(monkeypatch):
    monkeypatch.setenv(fine_turns.SWITCH, "1")
    time = Time()
    monkeypatch.setattr(fine_turns.clock, "now", time.now)

    def make(takes: dict | None = None, pays: dict | None = None, most: dict | None = None, quick: bool = False) -> Line:
        found = Line(time, BIG if takes is None else takes, pays or {}, most or {})
        if quick:
            fine_turns.quick_steps(found, {"gear": True, "supports": True})
        return found

    return make


def test_every_step_of_a_pass_stands_in_a_part():
    """Read from Search.blocks itself: a step added there without a part would run with the other skills."""
    source = inspect.getsource(Search.blocks)
    named = set(re.findall(r'^\s+\("([a-z ]+)", ', source, re.M)) | set(re.findall(r'steps\.insert\([^("]*\("([a-z ]+)",', source))
    assert len(named) > 20 and named <= set(STEPS)
    sweeps = re.search(r"elif phase in \(([^)]*)\) and not sweep", source).group(1)
    assert set(re.findall(r'"([a-z ]+)"', sweeps)) == set(fine_turns.SWEEPS)
    assert set(fine_turns.ORDER) == set(fine_turns.ORDER_FRESH) == set(fine_turns.PARTS)
    assert fine_turns.part_of("a step of tomorrow") == "other skills"


@pytest.mark.parametrize("seconds", [40.0, 90.0, 600.0])
def test_no_part_starves_whatever_takes_long(line, seconds):
    found = line(takes={**BIG, "gear": 9999.0, "supports": 9999.0}, quick=True)
    start = found.time.at
    found.lap(seconds)
    assert set(fine_turns.memory(found)["parts"]) == set(fine_turns.PARTS)
    assert found.time.at <= start + seconds + 1.0


@pytest.mark.parametrize("tasks", [(150.0,), (75.0, 75.0), (300.0, 300.0)])
def test_no_step_starves_in_a_part_whose_turns_are_short(line, tasks):
    """The seconds that each step took in a search for Ice Shot of 10 minutes, about 150 of them for a task: three steps of
    "other skills" never began."""
    takes = {"gear": 25.0, "supports": 20.0, "prune and regrow": 20.0, "tree": 3.0, "jewels": 20.0, "ascendancy": 16.0, "conditions": 10.0,
             "press rates": 6.0, "condition sources": 12.0, "persistent": 4.0, "granted metas": 0.0, "meta gems": 8.0, "marks": 6.0,
             "mirages": 6.0, "roar": 3.0}
    pays = {"prune and regrow": 0.01, "gear": 0.008, "tree": 0.008, "supports": 0.004}
    found = line(takes=takes, pays=pays, most=dict.fromkeys(pays, 0.8), quick=True)
    for seconds in tasks:
        found.laps(seconds)
    assert {phase for phase, *_ in found.ran} == set(STEPS)
    assert not any(fine_turns.undone(found, part) for part in fine_turns.PARTS)


def test_a_step_stopped_at_once_had_no_turn(line):
    found = line(takes={"persistent": 99.0, "curses": 99.0}, quick=True)
    steps = [s for s in found.steps(math.inf) if s[0] in fine_turns.PARTS["other skills"]]
    fine_turns.turn(found, "other skills", steps, found.time.at + 1.0, True)
    assert "curses" in fine_turns.undone(found, "other skills") and fine_turns.undone(found, "gear") == []
    fine_turns.turn(found, "other skills", steps, found.time.at + 30.0, True)
    assert "curses" not in fine_turns.undone(found, "other skills")


def test_a_short_task_has_few_turns_that_are_long_enough_and_the_next_goes_on(line):
    """A search of 3 minutes had 19 and 20 s for a line: turns of 0.6 to 3.7 s, in which no step came to its end."""
    found = line(takes={phase: 9999.0 for phase in STEPS}, quick=True)
    found.lap(20.0)
    began = [at for _, at, _, _ in found.ran]
    assert all(b - a >= fine_turns.TURN * fine_turns.WORK - 1e-6 for a, b in zip(began, began[1:]))
    had = set(fine_turns.memory(found)["parts"])
    found.lap(20.0)
    assert set(fine_turns.memory(found)["parts"]) == set(fine_turns.PARTS) > had


def test_a_turn_is_a_quarter_of_what_is_left(line):
    found = line(takes={phase: 9999.0 for phase in STEPS}, quick=True)
    found.lap(100.0)
    assert [phase for phase, *_ in found.ran][:4] == ["mana first", "paid supports", "tree rebuild", "jewels"]
    assert found.ran[0][2] == pytest.approx(fine_turns.WORK * 25.0)


@pytest.mark.parametrize("quick, first", [(True, ["gear", "supports", "tree"]), (False, ["gear", "ascendancy", "supports"])])
def test_the_first_turns_go_by_what_gained_most_before(line, quick, first):
    found = line(quick=quick)
    found.lap(600.0)
    assert list(dict.fromkeys(fine_turns.part_of(phase) for phase, *_ in found.ran))[:3] == first


def test_the_time_goes_to_whoever_gains_most_a_second(line):
    found = line(takes={phase: 9999.0 for phase in BIG}, pays={"supports": 0.1, "gear": 0.01},
                 most={"supports": 1e9, "gear": 1e9}, quick=True)
    for _ in range(3):
        found.lap(200.0)
    spent = {part: entry["seconds"] for part, entry in fine_turns.memory(found)["parts"].items()}
    assert max(spent, key=spent.get) == "supports"
    assert min(spent["gear"], spent["jewels"], spent["tree"]) > 0


def test_a_part_that_found_nothing_rests_until_the_build_moves(line):
    found = line(takes={}, quick=True)
    assert found.laps(600.0) == 1  # (all found nothing: the pass is over, the search kicks)
    ran = len(found.ran)
    assert found.lap(100.0) is False and len(found.ran) == ran
    found.build.score += 1.0
    found.lap(100.0)
    assert len(found.ran) > ran


def test_a_kick_wakes_its_part_first(line):
    found = line(takes={}, quick=True)
    found.laps(600.0)
    found.ran.clear()
    found.kicked.add("supports")
    found.lap(100.0)
    assert fine_turns.part_of(found.ran[0][0]) == "supports"
    assert next(full for phase, _, _, full in found.ran if phase == "supports") is True  # (a whole sweep)
    assert not found.kicked


def test_a_part_of_many_steps_goes_on_where_it_was_stopped(line):
    found = line(takes={"press rates": 9999.0, "conditions": 0.1, "condition sources": 3.0, "side presses": 3.0})
    steps = [s for s in found.steps(0.0) if fine_turns.part_of(s[0]) == "play"]
    for _ in range(2):
        fine_turns.turn(found, "play", steps, found.time.at + 20.0, True)
    ran = [phase for phase, *_ in found.ran]
    assert ran[:2] == ["conditions", "press rates"] and ran[2] == "condition sources"


def test_a_step_that_overruns_its_turn_is_stopped_and_what_it_found_is_kept(line):
    found = line(quick=True)
    end = found.time.at + 10.0

    def stuck(until, full=None):
        found.build.work(500.0, found.build.score + 0.3)

    def worse(until, full=None):
        found.build.work(500.0, found.build.score - 5.0)

    gained, cut = fine_turns.turn(found, "jewels", [("jewels", stuck, (1e9, True))], end, True)
    assert gained and cut and found.time.at <= end + 1.0 and found.build.stop_at is None
    before = found.build.score
    assert fine_turns.turn(found, "jewels", [("jewels", worse, (1e9, True))], found.time.at + 10.0, True) == (False, True)
    assert found.build.score == before


def test_a_search_ends_when_no_turn_fits_any_more(line, monkeypatch):
    now = line().time.at
    assert fine_turns.over(now + 1.0) and not fine_turns.over(now + 10.0)
    monkeypatch.delenv(fine_turns.SWITCH)
    assert not fine_turns.over(now + 1.0)


def test_the_seeded_curse_trial_waits_its_turn_among_the_other_skills(line):
    """POE2T39916, 39924 to 39926: it came before everything else, up to 62 of a round's 69 s, and gained nothing."""
    search = line(quick=True)
    asked: list = []
    search.gems.curse_task, search.gems.curses_tried = True, False

    def trial(until: float) -> bool:
        asked.append(until - search.time.at)
        return search.work("curses", until)

    search.gems.curse_round = trial
    search.takes["curses"] = 1000.0
    search.lap(100.0)
    ran = [phase for phase, *_ in search.ran]
    assert fine_turns.part_of(ran[0]) == "gear" and ran.index("persistent") < ran.index("curses") and len(asked) == 1
    fine_turns.memory(search)["parts"].pop("other skills")
    search.lap(asked[0])  # (no more time than it had: not again)
    assert len(asked) == 1
    fine_turns.memory(search)["parts"].pop("other skills")
    search.lap(1000.0)
    assert len(asked) == 2 and asked[1] >= fine_turns.MORE * asked[0]
    search.gems.curses_tried = True
    fine_turns.memory(search)["parts"].pop("other skills")
    search.lap(10000.0)
    assert len(asked) == 2


def test_the_improving_task_leaves_the_curse_to_the_turns():
    from builder.search import inner

    source = inspect.getsource(inner.optimize_task)
    on, off = source.index("if fine_turns.on():  # (U330 C"), source.index('search.step("curses"')
    assert "elif curses:" in source[on:off] and "search.gems.curse_task = True" in source[on:source.index("elif curses:")]


def test_an_ascendancy_round_that_was_stopped_waits_for_a_longer_turn():
    parts = {"ascendancy": {"last": 0, "rate": 9.0, "given": 20.0, "cut": True, "rest": None},
             "gear": {"last": 1, "rate": 0.0, "given": 20.0, "cut": True, "rest": None}}
    for left, whose in ((30.0, "gear"), (60.0, "ascendancy")):
        assert fine_turns.choose({"n": 0, "parts": parts}, ["gear", "ascendancy"], 1.0, set(), left) == whose


def test_every_third_turn_goes_to_whoever_waited_longest():
    parts = {name: {"last": last, "rate": rate, "given": 5.0, "cut": False, "rest": None}
             for name, last, rate in (("gear", 5, 1.0), ("tree", 2, 0.0), ("jewels", 4, 0.5))}
    picks = [fine_turns.choose({"n": n, "parts": parts}, list(parts), 1.0, set(), 60.0) for n in (6, 7, 8)]
    assert picks == ["gear", "gear", "tree"]


# The tree and the supports remember --------------------------------------------------------------------------------

def test_the_tree_goes_on_to_branches_it_has_not_tried(line):
    line()
    tree = types.SimpleNamespace(build=types.SimpleNamespace(score=1.0))
    ranked = [(0.1 * i, frozenset({i, i + 100})) for i in range(6)]
    first = fine_turns.untried(tree, ranked, 4)
    assert first == ranked[:4]
    for _, branch in first:
        fine_turns.began(tree, branch)
    assert fine_turns.untried(tree, ranked, 4) == ranked[4:]
    tree.build.score = 2.0  # (the build has moved: they are worth another look)
    assert fine_turns.untried(tree, ranked, 4) == ranked[:4]


def test_the_skill_that_waited_longest_gets_its_supports_first(line):
    line()
    gems = types.SimpleNamespace(build=types.SimpleNamespace(main_group=lambda: {"gems": [{"name": "Arc"}]}, score=1.0))
    groups = [(False, None), (True, None), (True, 3)]
    assert fine_turns.waiting_first(gems, groups) == groups
    fine_turns.visited(gems, False, None)
    assert fine_turns.waiting_first(gems, groups) == [(True, None), (True, 3), (False, None)]
    assert not fine_turns.main_rests(gems)
    fine_turns.main_idle(gems, 1.0)
    gems.build.score = 1.01
    assert fine_turns.main_rests(gems)
    gems.build.score = 1.2
    assert not fine_turns.main_rests(gems)


@pytest.mark.parametrize("seconds, gain, anew", [(60.0, 0.5, True), (60.0, -0.5, False), (10.0, 0.5, False)])
def test_the_quick_points_are_grown_anew_when_the_turn_is_long_enough(line, seconds, gain, anew):
    found = line()
    fine_turns.quick_steps(found, {"passives": True})
    found.tree = types.SimpleNamespace(
        reset=lambda: found.build.work(0.1, -9.0), grow=lambda until: found.build.work(5.0, 1.0 + gain),
        attributes_round=lambda: None, candidates={}, round=0)
    found.resolve = lambda: None
    began = found.time.at
    assert fine_turns.regrow(found, began + seconds) is anew
    assert found.build.score == (1.0 + gain if anew else 1.0) and (found.time.at > began) is (seconds > 24)
    fn, _ = fine_turns._call(found, "tree rebuild", "the old one", (1.0,), 2.0, True)
    assert (fn == "the old one") is (seconds > 24)  # (once a line; a turn too short leaves it for the next)


def test_the_turns_go_on_with_the_line(line, monkeypatch):
    found, other = line(quick=True), line()
    found.laps(50.0)
    state = fine_turns.saved(found)
    fine_turns.loaded(other, state)
    assert fine_turns.memory(other) == fine_turns.memory(found) and state["turns"]["n"] > 0
    monkeypatch.delenv(fine_turns.SWITCH)
    assert fine_turns.saved(found) == {}


def test_off_the_steps_are_as_they_were(monkeypatch):
    monkeypatch.delenv(fine_turns.SWITCH, raising=False)
    tree, gems = types.SimpleNamespace(), types.SimpleNamespace()
    ranked, groups = [(0.1, frozenset({i})) for i in range(6)], [(True, 3), (False, None)]
    assert fine_turns.untried(tree, ranked, 4) == ranked[:4] and fine_turns.waiting_first(gems, groups) is groups
    fine_turns.began(tree, frozenset({1}))
    fine_turns.visited(gems, True, 3)
    fine_turns.main_idle(gems, 1.0)
    assert not fine_turns.main_rests(gems) and vars(tree) == vars(gems) == {}


@pytest.mark.parametrize("on", [True, False])
def test_a_condition_a_what_if_only_supposed_isnt_kept(monkeypatch, on):
    """Sources.worth switches a condition on to see what it would bring. A turn's stop inside it kept a Shocked boss (x1.2) that nothing
    in the build Shocks: a settle takes off only what is on record (POE2T39933; on the real engine: +0.1823 kept, now 0)."""
    from builder.search import inner
    from builder.search.conditions import CONDITIONS, Conditions
    from builder.search.state import OutOfTime

    shocked = next(c.var for c in CONDITIONS if c.var == "conditionEnemyShocked")
    if on:
        monkeypatch.setenv(fine_turns.SWITCH, "1")
    else:
        monkeypatch.delenv(fine_turns.SWITCH, raising=False)
        monkeypatch.delenv(quick_turn.SWITCH, raising=False)

    class Build:
        stop_at, stopped, stats = None, False, {}
        config: dict = {}

        def call(self, name, **_):
            return {"input": dict(self.config)}

        def set_config(self, values):
            self.config = {**self.config, **values}
            self.score = 10.0 + 0.1823 * bool(self.config.get(shocked))

        def snapshot(self):
            return dict(self.config)

        def restore(self, snap):
            self.config = {}
            self.set_config(snap)

    build = Build()
    build.set_config({})
    build.objective = types.SimpleNamespace(score=lambda stats: build.score, deficits=lambda stats: [])
    conditions = types.SimpleNamespace(build=build, active={}, main_types=set(), main_skill="Comet", distance=None)
    conditions.sync = lambda: Conditions.sync(conditions)

    def settle():  # (Conditions.resolve: what is on record and has no source goes off)
        gone = [var for var in conditions.active if var == shocked]
        for var in gone:
            del conditions.active[var]
            build.set_config({var: False})
        return bool(gone)

    def supposes(deadline):
        build.set_config({shocked: True})
        raise OutOfTime()

    monkeypatch.setattr("builder.search.conditions.sprint_stance", lambda *_: True)
    search = types.SimpleNamespace(build=build, conditions=conditions, settle=settle, step=lambda phase, fn, *args: fn(*args))
    assert inner.kept_stop(search, 50.0, "condition sources", supposes, 40.0) == (None, True)
    assert build.score == pytest.approx(10.0 if on else 10.1823)  # (switches off: as before)


@pytest.mark.parametrize("found, settled, turn, kept, settlings", [
    (0.0, [0.0], True, False, 0),  # (nothing found yet: nothing to settle)
    (0.0, [0.0], False, True, 2),  # (in the finish a socket filled for nothing stays filled)
    (0.4, [-0.3], True, False, 1),  # (a trial cut in the middle)
    (0.4, [-0.3], False, False, 2),
    (0.4, [-0.01, 0.2], True, True, 2),  # (a little below, and up again)
    (0.4, [0.3], True, True, 2)])
def test_after_a_cut_nothing_is_settled_that_wont_be_kept(monkeypatch, found, settled, turn, kept, settlings):
    """145 of 652 s of turns went by after the cuts, a third of them for a build that stood where its step had begun."""
    from builder.search import gear
    from builder.search.state import OutOfTime

    monkeypatch.setattr(gear, "shortfall_of", lambda build: 0.0)
    monkeypatch.delenv(fine_turns.SWITCH, raising=False)
    monkeypatch.delenv(quick_turn.SWITCH, raising=False)
    calls: list = []
    build = types.SimpleNamespace(score=1.0, state="start", stats={}, stop_at=None, stopped=False)
    build.objective = types.SimpleNamespace(score=lambda stats: build.score)
    build.snapshot = lambda: (build.score, build.state)
    build.restore = lambda snap: (setattr(build, "score", snap[0]), setattr(build, "state", snap[1]))

    def settle() -> bool:
        build.score = 1.0 + settled[min(len(calls), len(settled) - 1)]
        calls.append(1)
        return True

    def trials(until: float) -> None:
        build.score, build.state = 1.0 + found, "reached"
        raise OutOfTime

    search = types.SimpleNamespace(build=build, settle=settle, step=lambda phase, fn, *args: fn(*args), kicked=set())
    if turn:
        assert fine_turns.turn(search, "gear", [("gear", trials, (9.0,))], fine_turns.clock.now() + 5.0, True)[1] is True
        assert search.in_turn is False
    else:
        assert inner.kept_stop(search, 50.0, "gear", trials, 9.0) == (None, True)
    assert (build.state == "reached") is kept and len(calls) == settlings


class Marked:
    """A stand-in search whose step keeps things (Search.checkpoint) and is stopped in the middle of the next trial."""

    checkpoint = Search.checkpoint

    def __init__(self, deadline: float | None = None) -> None:
        self.time, self.deadline, self.boundary, self.kicked = Time(), deadline, None, set()
        self.build = StandIn(self.time)
        self.build.objective.score = lambda stats: self.build.score

    def step(self, phase: str, fn, *args) -> bool:
        fn(*args)
        return True

    def settle(self) -> bool:
        return False

    def finds(self, *scores: float, then: float = -5.0, short: float = 0.0):
        """A step: each of `scores` found and kept, then a trial that reads `then` when the stop comes."""
        def run() -> None:
            for score in scores:
                self.build.work(1.0, score)
                self.checkpoint()
            self.build.work(1000.0, then, short)
        return run


@pytest.mark.parametrize("switch", [fine_turns.SWITCH, quick_turn.SWITCH, None])
@pytest.mark.parametrize("deadline", [2000.0, None])
def test_a_stop_in_a_trial_costs_the_trial_and_not_what_was_found_before_it(monkeypatch, switch, deadline):
    """Gear, supports, passives and jewels mark each thing they keep; a turn's stop went back to where the step began."""
    from builder.search import gear

    for name in (fine_turns.SWITCH, quick_turn.SWITCH):
        monkeypatch.setenv(name, "1" if name == switch else "0")
    monkeypatch.setattr(gear, "shortfall_of", lambda build: build.stats["short"])
    search = Marked(deadline)
    assert inner.kept_stop(search, search.time.at + 10.0, "gear", search.finds(1.3, 1.5)) == (None, True)
    assert search.build.score == (1.5 if switch else 1.0)
    assert inner.kept_stop(search, search.time.at + 10.0, "gear", search.finds(1.7, then=1.6))[1] is True
    assert search.build.score == (1.7 if switch else 1.6)  # (as it was: better than the start, though not than what it had)
    assert inner.kept_stop(search, search.time.at + 10.0, "gear", search.finds(1.8, then=1.9))[1] is True
    assert search.build.score == 1.9  # (what the stop reached is better still)
    assert inner.kept_stop(search, search.time.at + 10.0, "gear", search.finds(2.0, then=2.5, short=1.0))[1] is True
    assert search.build.score == (2.0 if switch else 1.9) and search.build.stats["short"] == 0.0
    assert getattr(search, "keeping", None) is None


def test_a_mark_worse_than_the_start_isnt_gone_back_to(monkeypatch):
    from builder.search import gear

    monkeypatch.setenv(fine_turns.SWITCH, "1")
    monkeypatch.setattr(gear, "shortfall_of", lambda build: build.stats["short"])
    search = Marked()
    inner.kept_stop(search, search.time.at + 10.0, "gear", search.finds(0.7))
    assert search.build.score == 1.0


@pytest.mark.parametrize("found, left", [(1.5, 1.5), (0.7, 1.0)])
def test_a_step_inside_a_step_hands_on_what_it_kept(monkeypatch, found, left):
    """The same clock stops both: the outer one went back to where it began, though the inner one had kept something."""
    from builder.search import gear

    monkeypatch.setenv(quick_turn.SWITCH, "1")
    monkeypatch.setattr(gear, "shortfall_of", lambda build: build.stats["short"])
    search = Marked()
    end = search.time.at + 10.0

    def around() -> None:
        assert inner.kept_stop(search, end, "gear (coarse)", search.finds(found)) == (None, True)
        search.build.work(1.0, -5.0)

    assert inner.kept_stop(search, end, "quick gear", around) == (None, True)
    assert search.build.score == left


class Player(Marked):
    """Search.choose_play over choices of three seconds each; `pays`: {choice: what it brings}."""

    choose_play = Search.choose_play

    def __init__(self, pays: dict) -> None:
        super().__init__()
        self.made: list[str] = []
        self.conditions, self.pays = types.SimpleNamespace(moving=False, uptimes={}, active={}), dict(pays)
        self.weigh_life = self.note_curse_reach = lambda: None
        for name in inner.PLAY_CHOICES:
            setattr(self, name, lambda name=name: self.choice(name))

    def choice(self, name: str) -> bool:
        gain = self.pays.pop(name, 0.0)
        self.build.work(3.0, self.build.score + gain)
        self.made.append(name)
        return gain != 0

    def round(self) -> None:
        self.choose_play()
        self.build.work(1.0)
        fine_turns.play_through(self)

    def turn(self, seconds: float) -> bool:
        """Whether the step was cut."""
        return fine_turns.turn(self, "play", [("conditions", self.round, ())], self.time.at + seconds, True)[1]


def test_the_play_choices_go_on_where_a_turn_stopped_them(monkeypatch):
    """The distance to the boss, again and again: 32 of the step's 34 logged turns were cut."""
    from builder.search import gear

    monkeypatch.setattr(gear, "shortfall_of", lambda build: 0.0)
    monkeypatch.setattr(inner, "play_once_on", lambda: False)
    monkeypatch.setenv(fine_turns.SWITCH, "1")
    # (each pays as the first or second choice of its turn: one that pays as the stop comes moves the build, and all are made again)
    search = Player({inner.PLAY_CHOICES[0]: 0.2, inner.PLAY_CHOICES[7]: 0.1})
    turns = 1
    while search.turn(7.0):
        turns += 1
    assert search.made == list(inner.PLAY_CHOICES) and turns == 5  # (two a turn, none twice)
    assert search.build.score == pytest.approx(1.3)
    assert search.turn(100.0) is False and search.made == 2 * list(inner.PLAY_CHOICES)  # (through: all of them again)
    search.turn(7.0)
    search.build.score += 2 * fine_turns.MOVED
    search.turn(7.0)
    assert search.made[2 * len(inner.PLAY_CHOICES):] == 2 * ["choose_distance", "choose_stationary"]  # (another build: from the first one)
    search.made.clear()
    search.choose_play()  # (outside a turn: all of them)
    assert search.made == list(inner.PLAY_CHOICES)
    monkeypatch.delenv(fine_turns.SWITCH)
    search.made.clear()
    for _ in range(2):
        inner.kept_stop(search, search.time.at + 7.0, "conditions", search.round)
    assert search.made == 2 * ["choose_distance", "choose_stationary"]


def test_a_play_choice_that_the_stop_undid_is_made_again(monkeypatch):
    """One that corrects the score downwards is a mark below the start: the build goes back to the start, without the choice."""
    from builder.search import gear

    monkeypatch.setattr(gear, "shortfall_of", lambda build: 0.0)
    monkeypatch.setattr(inner, "play_once_on", lambda: False)
    monkeypatch.setenv(fine_turns.SWITCH, "1")
    search = Player({"choose_distance": -0.03})
    assert search.turn(4.0) and search.build.score == 1.0
    search.turn(4.0)
    assert search.made == 2 * ["choose_distance"]


class Shared(Marked):
    """A search with an effect up for part of the fight: `reads` is what the build scores once its share is read."""

    def __init__(self, reads: dict) -> None:
        super().__init__()
        self.reads, self.weighings = reads, 0

    def weigh_uptimes(self) -> None:
        self.weighings += 1
        self.build.score = self.reads.get(self.build.score, self.build.score)

    def turn(self, score: float) -> None:
        fine_turns.turn(self, "ascendancy", [("ascendancy", lambda: self.build.work(1.0, score), ())], self.time.at + 20.0, True)


@pytest.mark.parametrize("found, reads, kept, weighings", [
    (1.2, {1.2: 1.04}, 1.04, 1),  # (less than it looked, and still better)
    (1.2, {1.2: 0.9}, 1.0, 2),  # (worse than the start, which is read the same way: the start again)
    (1.2, {1.2: 0.9, 1.0: 0.8}, 0.9, 2),  # (the start's own reading was too high as well)
    (1.03, {1.03: 0.9}, 1.03, 0)])  # (a small gain waits for the task's end)
def test_a_turns_large_gain_is_read_with_the_shares_as_they_are(monkeypatch, found, reads, kept, weighings):
    from builder.search import gear

    monkeypatch.setenv(fine_turns.SWITCH, "1")
    monkeypatch.setattr(gear, "shortfall_of", lambda build: 0.0)
    monkeypatch.setattr(fine_turns, "shares_old", lambda search: True)
    search = Shared(reads)
    search.turn(found)
    assert (search.build.score, search.weighings) == (kept, weighings)
    monkeypatch.setattr(fine_turns, "shares_old", lambda search: False)  # (nothing part-time, or read on this very build)
    search = Shared(reads)
    search.turn(found)
    assert (search.build.score, search.weighings) == (found, 0)


def test_the_best_kept_build_is_read_the_same_way_before_it_replaces_the_last(monkeypatch):
    monkeypatch.setattr(fine_turns, "shares_old", lambda search: fine_turns.on())
    for switch, kept in (("1", 1.1), ("0", 1.3)):
        monkeypatch.setenv(fine_turns.SWITCH, switch)
        search = Shared({1.3: 1.05})
        search.build.work(1.0, 1.3)
        best = search.build.snapshot()
        search.build.work(1.0, 1.1)
        fine_turns.better_weighed(search, best)
        assert search.build.score == kept


def test_shares_are_old_once_the_build_has_changed(monkeypatch):
    monkeypatch.setenv(fine_turns.SWITCH, "1")
    known: dict = {}
    effects = {"conditionOpenWeaknessEnemyPresence": (0.3, {})}
    monkeypatch.setattr(inner, "_part_time", lambda search: effects)
    monkeypatch.setattr(inner, "_ratios_known", lambda search: known)
    search = types.SimpleNamespace(conditions=object())
    assert fine_turns.shares_old(search)
    known["conditionOpenWeaknessEnemyPresence"] = (0.8, {})
    assert not fine_turns.shares_old(search)
    known.clear()
    effects.clear()
    assert not fine_turns.shares_old(search)
