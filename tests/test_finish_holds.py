"""The number a finish delivers holds when its build is read afresh (31 Dec 2026): a search showed 249,245 DPS for a build whose
code reads 0. (1) inner.Search.include_granted: a granted skill's trial the time limit cuts goes back whole. (2) inner.read_afresh /
fresh_score's `short`: past the time limit the delivered code is still loaded and read once. (3) run.put_aside_note: a finished
build whose number fell gives way to the best one that holds, and the result says so."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search import run as run_module
from builder.search.state import OutOfTime
from test_search51_granted_skip import _Build, _search


@pytest.mark.parametrize("where", ["press_round", "_rescore"])
def test_a_granted_skills_trial_cut_in_the_middle_goes_back_whole(monkeypatch, where):
    monkeypatch.setattr(inner, "pressed_group", lambda group, gems, granted=None: True)

    def stopped(*args):
        raise OutOfTime

    build = _Build()
    search = _search(build, [])
    setattr(search, where, stopped)
    with pytest.raises(OutOfTime):
        search.include_granted()
    assert build.flags[2] == (True, False)
    assert not search.granted_failed  # (cut, not tried and found wanting: it is asked again)


def test_a_cut_on_the_way_back_goes_back_whole_too(monkeypatch):
    monkeypatch.setattr(inner, "pressed_group", lambda group, gems, granted=None: True)
    build, calls = _Build(), []
    build.snapshot = lambda: {**build.flags, "presses": "all"}
    build.restore = lambda snap: (build.flags.update({k: v for k, v in snap.items() if k != "presses"}), calls.append("whole"))
    search = _search(build, [])

    def rescore():
        calls.append("read")
        if calls.count("read") == 2:  # (the trial's own reading, then the way back's)
            raise OutOfTime

    search._rescore = rescore
    with pytest.raises(OutOfTime):
        search.include_granted()
    assert calls == ["read", "read", "whole"] and build.flags[2] == (True, False)


class _Finished:
    """A finished build at 1,000 DPS that stays there when it is settled again."""

    def __init__(self, dps=1000.0):
        self.build = SimpleNamespace(objective=SimpleNamespace(dps=lambda stats: dps, life_factor=0.9), stats={})
        self.uptime_cache, self.uptime_floor, self.uptime_groups = {"shock": (0.5, {})}, {}, {}

    def settle(self):
        return False


def test_past_the_time_limit_the_code_is_read_the_short_way():
    asked = []

    def score(short):
        asked.append(short)
        return 0.0

    drift, unchecked = inner.read_afresh(_Finished(), score, late=True)
    assert drift["fresh"] == 0.0 and drift["flagged"] and not unchecked
    assert asked == [{"dps": 1000.0, "life_factor": 0.9, "uptime_cache": {"shock": (0.5, {})}, "uptime_floor": {}, "uptime_groups": {}}]
    final = {"dps": 1000.0, "reapply_drift": drift}
    assert run_module.unsettled_headline(final) == (0.0, 1000.0)  # (what the page shows, and what it read at first)


def test_inside_the_time_limit_the_long_reading_stays():
    asked = []
    drift, unchecked = inner.read_afresh(_Finished(), lambda short: asked.append(short) or 1000.0, late=False)
    assert asked == [None] and drift["fresh"] == 1000.0 and not drift["flagged"] and not unchecked


def test_a_number_nothing_checked_is_said(monkeypatch):
    def stopped(short):
        raise OutOfTime

    assert inner.read_afresh(_Finished(), stopped, late=True)[1]  # (the short reading's own time ran out)
    assert not inner.read_afresh(_Finished(), None, late=True)[1]  # (switched off, not cut)
    monkeypatch.setattr(inner, "FRESH_SHORT", False)
    drift, unchecked = inner.read_afresh(_Finished(), lambda short: 1000.0, late=True)
    assert drift["fresh"] is None and unchecked  # (as before)


def _fresh(monkeypatch, reads, charges=0):
    """fresh_score's stand-in Search: what it does, in order; `reads`: the DPS after the settling, then after the weighing."""
    done = []

    class Fresh:
        def __init__(self, *args, **kwargs):
            self.build = SimpleNamespace(call=lambda name, **kw: done.append(name), refresh=lambda: None, stats={}, stop_at=None,
                                         objective=SimpleNamespace(life_factor=1.0, dps=lambda stats: reads["weigh" in done]))
            self.gems = SimpleNamespace(refresh_infused=lambda: False)
            self.ctx = SimpleNamespace(request=None)
            self.weigh_life = lambda: None
            self.weigh_uptimes = lambda: done.append("weigh")
            self.settle = lambda: False
            made.append(self)

        def __getattr__(self, name):  # (every choice of the play the long way makes)
            if name.startswith("__"):
                raise AttributeError(name)
            return lambda *args: done.append(name)

    made: list = []
    monkeypatch.setattr(inner, "Search", Fresh)
    for name in ("_put_virtual_state", "adopt_code_items"):
        monkeypatch.setattr(inner, name, lambda *args: None)
    for name in ("boss_config", "boss_stats"):
        monkeypatch.setattr(inner, name, lambda request: {})
    monkeypatch.setattr(inner, "press_choices", lambda build: {})
    monkeypatch.setattr(inner, "final_charges", lambda search: done.append("charges") or charges)
    return done, made


SHORT = {"dps": 1000.0, "life_factor": 0.9, "uptime_cache": {"shock": (0.5, {})}, "uptime_floor": {}, "uptime_groups": {}}


def test_the_short_reading_chooses_nothing_and_weighs_nothing_where_the_build_holds(monkeypatch):
    done, made = _fresh(monkeypatch, reads=(1000.0, 5.0))
    assert inner.fresh_score(None, {}, {}, "<PathOfBuilding2/>", short=SHORT) == 1000.0
    assert done == ["loadXml", "correct_passives", "resetConfig", "press_sync", "charges"]
    assert made[0].uptime_cache == SHORT["uptime_cache"] and made[0].uptime_cache is not SHORT["uptime_cache"]
    assert made[0].build.objective.life_factor == 0.9 and made[0].build.stop_at is not None


def test_the_short_reading_weighs_a_build_that_moved(monkeypatch):
    done, _ = _fresh(monkeypatch, reads=(600.0, 580.0))
    assert inner.fresh_score(None, {}, {}, "<PathOfBuilding2/>", short=SHORT) == 580.0
    assert done[-2:] == ["charges", "weigh"]


def _final(dps, afresh=None):
    return {"dps": dps, "reapply_drift": {"after": [dps, dps], "fresh": dps if afresh is None else afresh}}


def test_a_finished_build_that_does_not_hold_gives_way_and_the_result_says_so():
    finals = [_final(249_245.0, 0.0), _final(180_000.0), _final(150_000.0)]
    assert run_module.pick_final(finals, lambda f: -run_module.shown_dps(f)) == 1
    note = run_module.put_aside_note(finals, 1)
    assert "249,245" in note and "only 0 when" in note and "180,000" in note
    assert run_module.put_aside_note([_final(100.0), _final(90.0)], 0) is None
    assert run_module.put_aside_note([_final(100.0), _final(90.0, 50.0)], 0) is None  # (it was behind anyway)
    assert run_module.put_aside_note([_final(100.0, 0.0)], 0) is None  # (the one shown: the UNSETTLED note says it)
