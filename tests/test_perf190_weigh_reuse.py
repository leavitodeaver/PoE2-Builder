"""PERF190 round 2 row 2 (WEIGH_REUSE): in finalize, weigh_uptimes keeps its last weighing when the build is the same
within noise since it. Stand-ins: no PoB."""
from __future__ import annotations

import inspect
import math
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.inner import Search
from builder.search.state import EPSILON


class W:
    """The parts _weigh_mark / _weigh_reuse read: a build whose score is ln DPS x the uptime factor, the conditions'
    part-time effects (var -> uptime), the last ratios (uptime_cache), the PoB code and the shape."""

    _weigh_key = Search._weigh_key
    _weigh_mark = Search._weigh_mark
    _weigh_reuse = Search._weigh_reuse

    def __init__(self):
        self.xml, self.shape, self.dps_now = "<PathOfBuilding/>", "A", 33675.7
        objective = SimpleNamespace(uptime_factor=0.99, flask_uptime_factor=1.0, floor_deltas=[],
                                    dps=lambda stats: self.dps_now * objective.uptime_factor,
                                    score=lambda stats: math.log(self.dps_now * objective.uptime_factor))
        self.build = SimpleNamespace(stats={}, objective=objective, score=0.0, weighed_dps=0.0,
                                     call=lambda name, **kw: {"xml": self.xml})
        self.conditions = SimpleNamespace(uptimes={"conditionEnemyCursed": 0.04}, active={"conditionEnemyCursed": {}})
        self.uptime_cache = {"conditionEnemyCursed": (0.9, {})}
        self.build.score = objective.score({})

    def settle_shape(self):
        return self.shape

    def mark(self, start_key=None):
        self._weigh_mark(inner._part_time(self), start_key)


def test_the_same_build_within_noise_reuses_the_weighing():
    w = W()
    w.mark()
    w.dps_now *= 1 + 5e-7  # (POE2T35448's drift: under EPSILON)
    w.conditions.uptimes["conditionEnemyCursed"] = 0.04 + 3e-6  # (|du| x |1 - r| = 3e-7, under EPSILON)
    assert w._weigh_reuse() is True and w.weigh_reused == 1
    assert w.build.score == pytest.approx(math.log(w.dps_now * 0.99))  # (the score read again under the kept factor)


@pytest.mark.parametrize("change", ["xml", "shape", "dps", "uptime", "effects"])
def test_anything_past_noise_weighs_afresh(change):
    w = W()
    w.mark()
    if change == "xml":
        w.xml = "<PathOfBuilding><Items/></PathOfBuilding>"  # (an item, a passive, a gem, a config box)
    elif change == "shape":
        w.shape = "B"  # (a new mod, a choice, a press)
    elif change == "dps":
        w.dps_now *= 1 + 1e-5
    elif change == "uptime":
        w.conditions.uptimes["conditionEnemyCursed"] = 0.04 + 1e-4  # (1e-4 x 0.1 = 1e-5: over EPSILON)
    else:
        w.conditions.uptimes["conditionShocked"] = 0.5
        w.conditions.active["conditionShocked"] = {}
    assert w._weigh_reuse() is False


def test_nothing_is_remembered_without_an_effect_to_weigh():
    w = W()
    w.conditions.uptimes, w.conditions.active = {}, {}
    w.mark()
    assert w._weigh_last is None and w._weigh_reuse() is False


def test_only_finalize_turns_it_on():
    assert "search.weigh_reuse_on = True" in inspect.getsource(inner.finalize_task)
    src = inspect.getsource(Search._weigh_uptimes)
    assert 'getattr(self, "weigh_reuse_on", False)' in src
    assert src.index("self.gear.sync_flasks()") < src.index("self._weigh_reuse()")  # (the charge state read first)


def test_factors_an_estimate_put_in_between_still_reuse_and_go_back():
    """(round 3, WEIGH_FACTORS) follow_uptimes' estimate in the factors since the weighing is no change of the build: the
    build is read under the weighing's own factors, and a reuse puts them back (POE2T35466's finish pass)."""
    w = W()
    w.mark()
    w.build.objective.uptime_factor = 0.98  # (a settle's follow_uptimes)
    assert w._weigh_reuse() is True
    assert w.build.objective.uptime_factor == 0.99
    assert w.build.score == pytest.approx(math.log(w.dps_now * 0.99))


def test_factors_moved_and_the_build_moved_weighs_afresh_with_the_factors_left_as_they_were():
    w = W()
    w.mark()
    w.build.objective.uptime_factor = 0.98
    w.dps_now *= 1 + 1e-5
    assert w._weigh_reuse() is False
    assert w.build.objective.uptime_factor == 0.98


def test_the_key_may_match_the_last_weighings_start():
    """(round 3) one build's exportXml reads in another form after its effects were switched off and on again."""
    w = W()
    start = w._weigh_key()
    w.xml = "<PathOfBuilding><Config written='1'/></PathOfBuilding>"  # (the form the weighing left)
    w.mark(start)
    w.xml = "<PathOfBuilding/>"  # (the next weighing starts from the first form)
    assert w._weigh_reuse() is True
    w.xml = "<PathOfBuilding><Items/></PathOfBuilding>"
    assert w._weigh_reuse() is False


def test_weigh_factors_off_is_round_2(monkeypatch):
    monkeypatch.setattr(inner, "WEIGH_FACTORS", False)
    w = W()
    w.mark()
    w.build.objective.uptime_factor = 0.98
    assert w._weigh_reuse() is False
    w = W()
    start = w._weigh_key()
    w.xml = "<PathOfBuilding><Config written='1'/></PathOfBuilding>"
    w.mark(start)
    w.xml = "<PathOfBuilding/>"
    assert w._weigh_reuse() is False


def rest_at(monkeypatch, w, rest):
    """inner._models_at_rest as the models brought to rest: the DPS goes to `rest` (under the factors set)."""
    def at_rest(search):
        search.dps_now = rest
        return search.build.objective.dps(search.build.stats)
    monkeypatch.setattr(inner, "_models_at_rest", at_rest)


def test_weigh_rest_a_build_short_of_rest_is_brought_to_rest_and_reused(monkeypatch):
    monkeypatch.setattr(inner, "WEIGH_REST", True)
    """(round 3, WEIGH_REST; POE2T35469) the same build read 0.09% off the last weighing, its models short of rest: at
    rest it reads the weighing's own DPS, and the weighing is kept, the score read at rest under its factors."""
    w = W()
    rested = w.dps_now
    w.mark(None)
    w._weigh_last["on"] = rested  # (the weighing's own at-rest DPS, factor 1)
    w.dps_now *= 1 + 9e-4  # (the settles in between)
    rest_at(monkeypatch, w, rested)
    assert w._weigh_reuse() is True
    assert w.build.score == pytest.approx(math.log(rested * 0.99))
    assert w.build.objective.uptime_factor == 0.99


def test_weigh_rest_at_rest_off_by_more_than_noise_weighs_afresh(monkeypatch):
    monkeypatch.setattr(inner, "WEIGH_REST", True)
    w = W()
    rested = w.dps_now
    w.mark(None)
    w._weigh_last["on"] = rested
    w.build.objective.uptime_factor = 0.98
    rest_at(monkeypatch, w, rested * (1 + 1e-5))
    assert w._weigh_reuse() is False
    assert w.build.objective.uptime_factor == 0.98  # (the factors as they were)


def test_weigh_rest_checks_the_key_before_resting(monkeypatch):
    monkeypatch.setattr(inner, "WEIGH_REST", True)
    w = W()
    w.mark(None)
    w._weigh_last["on"] = w.dps_now
    w.xml = "<PathOfBuilding><Items/></PathOfBuilding>"
    called = []
    monkeypatch.setattr(inner, "_models_at_rest", lambda search: called.append(1) or 0.0)
    assert w._weigh_reuse() is False and not called


def test_weigh_rest_off_compares_as_it_stands(monkeypatch):
    monkeypatch.setattr(inner, "WEIGH_REST", False)
    w = W()
    rested = w.dps_now
    w.mark(None)
    w._weigh_last["on"] = rested
    w.dps_now *= 1 + 9e-4
    rest_at(monkeypatch, w, rested)
    assert w._weigh_reuse() is False


def test_weigh_rest_is_off_by_default():
    import os

    if os.environ.get("POE2_SEARCH_WEIGH_REST") is None:
        assert inner.WEIGH_REST is False


def test_with_the_inputs_key_a_drift_in_pobs_calculated_rows_is_the_same_build(monkeypatch):
    """(PERF192, weigh_inputs_on) exportXml's PlayerStat / Buffs rows are results, not the build."""
    def xml(dps, gem="Despair"):
        return (f'<PathOfBuilding2><Build level="95"><PlayerStat stat="TotalDPS" value="{dps}"/><Buffs buffList="a" '
                f'curseList="{dps}"/></Build><Skills><Gem nameSpec="{gem}"/></Skills></PathOfBuilding2>')

    for on in (False, True):
        monkeypatch.setenv("POE2_SEARCH_WEIGH_INPUTS", "1" if on else "0")
        w = W()
        w.xml = xml("10098.050289637")
        w.mark()
        w.xml = xml("10098.04826421")
        assert w._weigh_reuse() is on
        w = W()
        w.xml = xml("1")
        w.mark()
        w.xml = xml("1", gem="Enfeeble")
        assert w._weigh_reuse() is False  # (an input moved)
