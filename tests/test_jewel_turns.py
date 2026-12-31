"""(U330 D) A jewel round whose parts take turns (POE2_SEARCH_JEWEL_TURNS, OFF by default). No engine: parts that take a
known time on a clock of their own, and a build that raises the search's own stop."""

from __future__ import annotations

import inspect
import math
import re
import types

import pytest

from builder.search import jewel_turns, jewels
from builder.search.state import OutOfTime


class Time:
    def __init__(self) -> None:
        self.at = 1000.0

    def now(self) -> float:
        return self.at


class Goal:
    def deficits(self, stats: dict) -> list:
        return [("Life", stats["short"], False)] if stats["short"] else []


class StandIn:
    def __init__(self, time: Time) -> None:
        self.time, self.objective, self.equipped = time, Goal(), {}
        self.score, self.stats, self.stop_at, self.stopped = 1.0, {"short": 0.0}, None, False

    def work(self, seconds: float, score: float | None = None, short: float = 0.0) -> None:
        """`seconds` of trials; the last one leaves the build at `score`. The stop fires where it falls (Build.tick)."""
        cut = self.stop_at is not None and self.time.at + seconds > self.stop_at
        self.time.at = self.stop_at + 0.1 if cut else self.time.at + seconds
        if score is not None:
            self.score, self.stats = score, {"short": short}
        if cut:
            self.stop_at, self.stopped = None, True
            raise OutOfTime()

    def snapshot(self) -> dict:
        return {"score": self.score, "stats": dict(self.stats), "equipped": dict(self.equipped)}

    def restore(self, snap: dict) -> None:
        self.score, self.stats, self.equipped = snap["score"], dict(snap["stats"]), dict(snap["equipped"])


class Round:
    """A stand-in for Jewels: every part takes the seconds it is told, whatever its deadline says."""

    def __init__(self, time: Time, takes: dict | None = None, tree: tuple = (), pays: dict | None = None) -> None:
        self.build, self.time, self.turns, self.full_rounds = StandIn(time), time, {}, 0
        self.by_seed, self.begun = True, False  # (Jewels.by_seed; whether a look over the seeds was cut short)
        self.takes, self.tree, self.pays = takes or {}, list(tree), pays or {}
        self.ran: list[tuple[str, float]] = []
        self.rebuilt: list[tuple[int, bool]] = []
        self.kept = 0
        self.gear = types.SimpleNamespace(settle=lambda: None)
        for name in jewel_turns.TRIALS:
            setattr(self, name, lambda until, name=name: self.trial(name))

    def seeds(self):
        return types.SimpleNamespace(goes_on=lambda: self.begun)

    def slot(self, socket: int) -> str:
        return f"Jewel {socket}"

    def sync(self) -> list[int]:
        return self.tree

    def item_sockets(self) -> list:
        return []

    def checkpoint(self) -> None:
        self.kept += 1

    def _part(self, name: str, fn, *args) -> bool:
        self.ran.append((name, self.time.at))
        return fn(*args)

    def trial(self, name: str) -> bool:
        self.build.work(self.takes.get(name, 1.0), self.build.score + self.pays[name] if name in self.pays else None)
        return name in self.pays

    def fill(self, socket: int, until: float, rebuild: bool) -> bool:
        self.rebuilt.append((socket, rebuild))
        self.build.work(self.takes.get("fill", 1.0), self.build.score + 0.1)
        self.build.equipped[self.slot(socket)] = "a jewel"
        return True


@pytest.fixture
def time(monkeypatch):
    monkeypatch.setenv(jewel_turns.SWITCH, "1")
    time = Time()
    monkeypatch.setattr(jewel_turns.clock, "now", time.now)
    return time


def names(there: Round) -> list[str]:
    return [name for name, _ in there.ran]


def test_a_long_part_no_longer_starves_the_others(time):
    there = Round(time, takes={"item_socket_trial": 900.0}, tree=(7,))
    jewel_turns.jewel_round(there, time.at + 240)
    assert set(names(there)) >= set(jewel_turns._trials(there)) | {"fill tree socket"}
    assert time.at <= 1240.2  # (and the round ends when it was told to)


def test_a_tree_without_a_socket_takes_one_first_and_another_while_it_pays(time):
    there = Round(time, pays={"try_new_socket": 0.5})
    there.turns = {"round": 4, "try_new_socket": 4}
    assert jewel_turns.jewel_round(there, time.at + 240) is True
    assert names(there)[0] == "try_new_socket" and names(there).count("try_new_socket") == jewel_turns.LAPS
    assert there.kept == jewel_turns.LAPS  # (each one safe from a later stop)


def test_what_a_round_did_not_reach_comes_first_in_the_next(time):
    there = Round(time, takes=dict.fromkeys(jewel_turns.TRIALS, 30.0), tree=(7,))
    there.build.equipped["Jewel 7"] = "a jewel"
    jewel_turns.jewel_round(there, time.at + 6)
    begun = set(names(there))
    there.ran.clear()
    jewel_turns.jewel_round(there, time.at + 6)
    assert begun and names(there)[0] not in begun


def test_the_seeds_have_their_turn_only_where_a_number_is_looked_for(time, monkeypatch):
    """With the search over all seeds off, a request that names the number on its own jewel still has its socket looked for."""
    monkeypatch.setattr(jewels, "TIMELESS_JEWEL", False)
    held = [types.SimpleNamespace(ctx=types.SimpleNamespace(request=types.SimpleNamespace(timeless_seeds=seeds)))
            for seeds in ({"Heroic Tragedy": "a number"}, None)]
    assert [jewels.Jewels.by_seed.fget(h) for h in held] == [True, False]
    there = Round(time, tree=(7,))
    there.by_seed = False
    jewel_turns.jewel_round(there, time.at + 240)
    assert "timeless_trial" not in names(there) and "radius_trial" in names(there)


def test_a_look_over_the_seeds_that_was_cut_short_goes_on_first(time):
    """It holds for the very build it began on, so no other part may change that before."""
    there = Round(time, tree=(7,))
    there.build.equipped["Jewel 7"] = "a jewel"
    there.turns = {"round": 3, "timeless_trial": 3}
    jewel_turns.jewel_round(there, time.at + 240)
    assert names(there)[-1] == "timeless_trial"
    there.ran.clear()
    there.begun = True
    jewel_turns.jewel_round(there, time.at + 240)
    assert names(there)[0] == "timeless_trial"


def test_a_light_round_only_fills_and_the_first_jewel_of_a_full_one_is_built_anew(time):
    there = Round(time, tree=(7, 8))
    jewel_turns.jewel_round(there, time.at + 60, full=False)
    assert names(there) == ["fill tree socket"] * 2 and there.rebuilt == [(7, False), (8, False)]
    there.rebuilt.clear()
    jewel_turns.jewel_round(there, time.at + 60, full=True)
    assert there.rebuilt == [(7, True), (8, False)] and there.full_rounds == 1


def test_a_stopped_part_keeps_its_best_whole_state(time):
    there = Round(time)
    build = there.build

    def two_trials(until: float) -> bool:
        build.snapshot()
        build.work(5.0, 1.8)  # (kept)
        build.snapshot()
        build.work(500.0, 0.2)  # (stopped inside the next)
        return True

    assert jewel_turns.turn(there, "x", time.at + 20, two_trials, 0.0) == (True, True)
    assert build.score == 1.8 and build.stop_at is None and build.stopped is False


def test_a_stopped_part_never_leaves_the_build_worse_or_short(time):
    there = Round(time)
    build = there.build

    def dearer(until: float) -> bool:
        build.work(5.0, 2.5, short=9.0)  # (more damage, but a floor broken: no state to keep)
        build.snapshot()
        build.work(500.0, 2.6, short=9.0)
        return True

    assert jewel_turns.turn(there, "x", time.at + 20, dearer, 0.0) == (False, True)
    assert build.score == 1.0 and build.stats["short"] == 0.0


def test_the_tasks_own_stop_goes_on_up(time):
    there = Round(time)
    there.build.stop_at = time.at + 10
    with pytest.raises(OutOfTime):
        jewel_turns.turn(there, "x", time.at + 50, lambda until: there.build.work(100.0, 5.0), 0.0)
    assert there.build.stop_at is None and there.build.stopped is True
    assert there.build.snapshot.__name__ == "snapshot"  # (the build's own again)


def test_the_items_trials_go_on_where_they_stopped(time):
    there = types.SimpleNamespace(turns={})
    ranked = [(20 - i, i) for i in range(20)]
    seen = []
    for _ in range(4):
        now = jewel_turns.next_trials(there, ranked, lambda entry: f"trial: {entry[1]}", 4)
        seen.append([i for _, i in now])
        for _, i in now:
            jewel_turns.began(there, f"trial: {i}")
    assert seen == [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10, 11], [0, 1, 2, 3]]


def test_off_nothing_changes(monkeypatch):
    monkeypatch.delenv(jewel_turns.SWITCH, raising=False)
    there = types.SimpleNamespace(turns={})
    assert jewel_turns.part_of(50.0, 0.5) == 50.0 and jewel_turns.part_of(math.inf, 0.5) == math.inf
    assert jewel_turns.next_trials(there, [3, 2, 1], str, 2) == [3, 2]
    jewel_turns.began(there, "trial: a")
    assert there.turns == {}


def test_every_trial_of_the_old_round_has_its_turn():
    """A trial added to Jewels._jewel_round has to be named in TRIALS too."""
    parts = re.findall(r'self\._part\("([^"]+)"', inspect.getsource(jewels.Jewels._jewel_round))
    assert set(parts) - {"fill tree socket", "fill item socket"} == set(jewel_turns.TRIALS)
