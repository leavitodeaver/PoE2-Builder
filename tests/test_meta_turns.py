"""(U330 C) The meta gems' trials (Gems.meta_round) go on where a turn stopped them, instead of beginning from nothing (fine_turns.
trials_read; OFF by default). No engine: a table says what each pair is worth, and a trial takes two seconds."""

from __future__ import annotations

import types

import pytest

from builder.search import assumptions, fine_turns, models
from builder.search import gems as gems_mod
from builder.search.gems import Gems
from tests.test_jewel_turns import Time

METAS = {"Cast on Critical": 3.0, "Cast on Shock": 2.0, "Cast on Block": 1.0}  # {name: the Energy the build feeds it}
SPELLS = ["Comet", "Arc", "Spark", "Firestorm"]  # (as PoB's what-ifs rank them)


class Metas:
    """The part of Gems that meta_round uses. A build without a meta group scores 1, one with a pair 1 + `worth` of the spell."""

    meta_round = Gems.meta_round

    def __init__(self, time: Time, worth: dict | None = None, holds: bool = True) -> None:
        self.time, self.worth, self.holds, self.tried = time, worth or {}, holds, {}
        self.trials: list[tuple] = []
        self.sweeps, self.meta_shortlist, self.held = 0, None, None
        self.ctx = types.SimpleNamespace(gems={}, request=None)
        self.build = types.SimpleNamespace(score=1.0, groups=self._groups, main_group=lambda: {"index": 1}, call=self._call, set_group=self._set,
                                           worse=lambda before: self.build.score < before, restore=self._restore)

    def _groups(self) -> list:
        return [{"index": 1, "label": "", "fromItem": False, "gems": [{"name": "Ice Shot"}]}] + (
            [{"index": 2, "label": gems_mod.META_LABEL, "fromItem": False, "gems": self.held}] if self.held else [])

    def _call(self, what: str, **given) -> dict:
        if what == "gemDeltas":
            self.sweeps += 1
            self.time.at += 1.0
            return {"results": [{"FullDPS": 100.0 - SPELLS.index(case["newGroup"][1])} for case in given["cases"]]}
        return {"skills": [{"disabled": False}], "lines": [], "input": {}}

    def _set(self, gems: list, label: str, fullDPS: bool) -> dict:
        self.held = gems
        self.build.score = 1.0 + (self.worth.get(gems[1]["name"], -0.1) if self.holds else -0.2)
        return {"index": 2}

    def _restore(self, snap: float) -> None:
        self.held, self.build.score = None, snap

    def trial_meta(self, gems: list) -> float | None:
        self.time.at += 2.0
        self.trials.append(tuple(g["name"] for g in gems))
        return 1.0 + self.worth.get(gems[1]["name"], -0.1)

    resolve = staticmethod(lambda: None)
    budget_left = staticmethod(lambda: 100.0)
    usage_stats = staticmethod(lambda: {})
    meta_candidates = staticmethod(lambda: list(METAS))
    meta_spells = staticmethod(lambda present, left, usage: list(SPELLS))
    _offered = staticmethod(lambda name, left, usage: True)
    usable_level = staticmethod(lambda name: 20)
    _put_held = staticmethod(lambda key: False)


@pytest.fixture
def time(monkeypatch):
    now = Time()
    main = types.SimpleNamespace(energy=False, group=1, triggered=False, attack=True, name="Ice Shot")
    monkeypatch.setattr(gems_mod, "clock", now)
    monkeypatch.setattr(gems_mod, "CURSE_REACH", False)
    monkeypatch.setattr(gems_mod, "minion_rank_stats", lambda build: {})
    monkeypatch.setattr(gems_mod, "gem_group_limit", lambda build: 9)
    monkeypatch.setattr(gems_mod, "takeback_snapshot", lambda build: build.score)
    monkeypatch.setattr(gems_mod, "entry_levels", lambda build, names: dict.fromkeys(names, 20))
    monkeypatch.setattr(models.Skill, "of", staticmethod(lambda row: main))
    monkeypatch.setattr(models, "minion_deaths", lambda skills, main, stats: 0.0)
    monkeypatch.setattr(models, "boss_power", lambda *a: 20.0)
    monkeypatch.setattr(models, "dodge_roll", lambda *a: 0.0)
    monkeypatch.setattr(models, "energy_gain", lambda name, stats, main, skill: (METAS[name], ""))
    monkeypatch.setattr(models, "gem_energy", lambda name, level: 0.0)
    monkeypatch.setattr(assumptions, "minion_death_share", lambda build, main: {})
    return now


ALL = [(meta, spell) for meta in list(METAS)[:gems_mod.META_GEMS_TRIED] for spell in SPELLS[:gems_mod.META_TRIALS]]


def test_the_trials_go_on_after_a_stop_and_none_is_made_twice(monkeypatch, time):
    monkeypatch.setenv(fine_turns.SWITCH, "1")
    gems = Metas(time)
    turns = 0
    while len(gems.trials) < len(ALL):
        assert gems.meta_round(time.at + 4.0) is False
        turns += 1
    assert gems.trials == ALL and gems.sweeps == 2 and 2 < turns < 6
    before = time.at
    assert gems.meta_round(time.at + 60.0) is False
    assert time.at == before and gems.trials == ALL  # (whole, and nothing found: no second more on this build)
    gems.build.score *= 1.0 + 2 * fine_turns.MOVED
    gems.meta_round(time.at + 60.0)
    assert len(gems.trials) == 2 * len(ALL)  # (another build: all of them)


def test_without_the_switch_every_round_begins_anew(monkeypatch, time):
    monkeypatch.delenv(fine_turns.SWITCH, raising=False)
    gems = Metas(time)
    for _ in range(2):
        gems.meta_round(time.at + 60.0)
    assert gems.trials == 2 * ALL and gems.sweeps == 4


@pytest.mark.parametrize("switch", ["1", "0"])
def test_the_best_pair_goes_in(monkeypatch, time, switch):
    monkeypatch.setenv(fine_turns.SWITCH, switch)
    gems = Metas(time, {"Arc": 0.2, "Spark": 0.3})
    assert gems.meta_round(time.at + 60.0) is True
    assert [g["name"] for g in gems.held] == ["Cast on Critical", "Spark"] and gems.build.score == pytest.approx(1.3)


def test_a_pair_that_doesnt_hold_isnt_put_in_again(monkeypatch, time):
    """Its trial read well and the build with it doesn't: the next turn takes the next best of what was read."""
    monkeypatch.setenv(fine_turns.SWITCH, "1")
    gems = Metas(time, {"Arc": 0.2, "Spark": 0.3}, holds=False)
    assert gems.meta_round(time.at + 60.0) is False and gems.held is None
    gems.holds, before = True, len(gems.trials)
    assert gems.meta_round(time.at + 60.0) is True
    assert [g["name"] for g in gems.held] == ["Cast on Shock", "Spark"] and len(gems.trials) == before
