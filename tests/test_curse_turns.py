"""(U330 C) The seeded curse trial (Gems.curse_round) goes on where a turn stopped it, instead of beginning from nothing (fine_turns.
trials_read; OFF by default). No engine: curses and supports that are worth what a table says, a trial that takes two seconds."""

from __future__ import annotations

import types

import pytest

from builder.search import fine_turns
from builder.search import gems as gems_mod
from builder.search.gems import Gems
from tests.test_jewel_turns import Time

SEEDS = {"Doom": 0.3, "Hex": 0.1}
CURSES = {"Despair": 0.2, "Enfeeble": -0.4, "Conductivity": 0.1, "Temporal Chains": -0.5}
MORE = {"Focus": 0.05}


class Curses:
    """The part of Gems that curse_round uses. A build without a curse scores 1; with one, what its gems bring, less 0.45."""

    curse_round, seed_sets = Gems.curse_round, Gems.seed_sets

    def __init__(self, time: Time, takes: float = 2.0) -> None:
        self.time, self.takes, self.tried, self.trials = time, takes, {}, []
        self.curse_task, self.curses_tried, self.held = True, False, None
        self.ctx = types.SimpleNamespace(request=types.SimpleNamespace(max_buttons=None))
        self.build = types.SimpleNamespace(score=1.0, main_group=lambda: {"index": 1}, groups=self._groups, set_group=self._set,
                                           restore=self._restore, gem_deltas=self._deltas)

    def worth(self, names: list) -> float:
        return 1.0 + sum({**SEEDS, **CURSES, **MORE}[n] for n in names) - 0.45 if names else 1.0

    def _groups(self) -> list:
        main = {"index": 1, "label": "", "fromItem": False, "gems": [{"name": "Comet"}]}
        return [main] + ([{"index": 2, "label": gems_mod.CURSE_LABEL, "fromItem": False, "gems": self.held}] if self.held else [])

    def _set(self, index: int = 2, gems: list | None = None, label: str = "", fullDPS: bool | None = None) -> dict:
        if gems is not None:
            self.held = gems
            self.build.score = self.worth([g["name"] for g in gems])
        return {"index": index}

    def _restore(self, snap: float) -> None:
        self.held, self.build.score = None, snap

    def _deltas(self, rows: list) -> list:
        return [(self.worth([*(g["name"] for g in self.held), r["gem"]]), {}) for r in rows]

    def resolve(self) -> None:
        self.time.at += self.takes
        self.trials.append(tuple(g["name"] for g in self.held))

    def curse_damage_supports(self) -> list:
        return list(SEEDS)

    def priced_seeds(self, seeds: list, beside: float = 0.0) -> tuple:
        return seeds, seeds

    def curse_candidates(self, present: set, left: float) -> list:
        return list(CURSES)

    def candidates(self, index: int, groups: list) -> list:
        return [n for n in MORE if n not in {g["name"] for g in self.held}]

    used_supports = staticmethod(lambda groups, except_group: set())
    blasphemy_held = staticmethod(lambda groups: {})
    release_curse = staticmethod(lambda index, curse: lambda: None)
    usable_level = staticmethod(lambda name: 20)
    curse_reaches = staticmethod(lambda curse, gems: True)
    usable = staticmethod(lambda name: True)
    affordable = staticmethod(lambda name, price, left: True)
    families = staticmethod(lambda name: {name})
    budget_left = staticmethod(lambda: 100.0)
    gem_cost = staticmethod(lambda name: 0.0)
    owes = staticmethod(lambda *names: 0.0)


@pytest.fixture
def curses(monkeypatch):
    monkeypatch.setenv(fine_turns.SWITCH, "1")
    time = Time()
    monkeypatch.setattr(gems_mod.clock, "now", time.now)
    monkeypatch.setattr(gems_mod, "CURSE_SEEDS", True)
    monkeypatch.setattr(gems_mod, "gem_group_limit", lambda build: 9)
    monkeypatch.setattr(gems_mod, "takeback_snapshot", lambda build: build.score)
    return lambda takes=2.0: Curses(time, takes)


def turns(found: Curses, seconds: float, most: int = 20) -> int:
    """Turns of `seconds` until the trial is through or has brought its curse."""
    for n in range(1, most + 1):
        if found.curse_round(found.time.at + seconds) or found.curses_tried:
            return n
    return most + 1


def test_short_turns_come_to_the_same_end_as_a_long_one(curses):
    whole = curses()
    assert turns(whole, 100.0) == 1 and [g["name"] for g in whole.held] == ["Despair", "Doom", "Hex", "Focus"]
    parts = curses()
    assert turns(parts, 3.0) > 1 and parts.held == whole.held and parts.build.score == whole.build.score


def test_without_the_turns_it_begins_from_nothing_as_before(curses, monkeypatch):
    monkeypatch.delenv(fine_turns.SWITCH)
    found = curses()
    assert turns(found, 3.0) == 21 and found.held is None and len(set(found.trials)) < len(found.trials)


def test_what_was_read_on_another_build_is_read_anew(curses):
    found = curses()
    found.curse_round(found.time.at + 3.0)
    had = dict(fine_turns.trials_read(found, "curse", 1.0))
    assert had and fine_turns.trials_read(found, "curse", 1.0 + fine_turns.MOVED / 2) == had
    assert fine_turns.trials_read(found, "curse", 1.0 + 2 * fine_turns.MOVED) == {}


def test_a_turn_that_learned_nothing_waits_for_a_longer_one(curses):
    """The hard stop comes inside its first trial: the same time again would learn nothing either."""
    found, given = curses(), []
    search = types.SimpleNamespace(build=found.build, gems=found)
    whole = found.curse_round

    def stopped(until: float) -> bool:
        given.append(until - found.time.at)
        return False

    found.curse_round = stopped
    name, trial, _ = fine_turns.with_curse(search, [("persistent", None, ()), ("marks", None, ())], 0.0)[1]
    assert name == "curses"
    for seconds in (4.0, 4.0, 4.9, 5.0):
        trial(found.time.at + seconds)
    assert given == [pytest.approx(4.0), pytest.approx(5.0)]
    found.curse_round = whole
    trial(found.time.at + 6.5)  # (this one learns something: the next may be shorter)
    found.curse_round = stopped
    trial(found.time.at + 4.0)
    assert given[2:] == [pytest.approx(4.0)]
