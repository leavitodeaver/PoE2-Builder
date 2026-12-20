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

    def mark(self):
        self._weigh_mark(inner._part_time(self))


def test_the_same_build_within_noise_reuses_the_weighing():
    w = W()
    w.mark()
    w.dps_now *= 1 + 5e-7  # (POE2T35448's drift: under EPSILON)
    w.conditions.uptimes["conditionEnemyCursed"] = 0.04 + 3e-6  # (|du| x |1 - r| = 3e-7, under EPSILON)
    assert w._weigh_reuse() is True and w.weigh_reused == 1
    assert w.build.score == pytest.approx(math.log(w.dps_now * 0.99))  # (the score read again under the kept factor)


@pytest.mark.parametrize("change", ["xml", "shape", "dps", "uptime", "effects", "factor"])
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
    elif change == "effects":
        w.conditions.uptimes["conditionShocked"] = 0.5
        w.conditions.active["conditionShocked"] = {}
    else:
        w.build.objective.uptime_factor = 0.98  # (a restore or another path set the factors)
    assert w._weigh_reuse() is False


def test_nothing_is_remembered_without_an_effect_to_weigh():
    w = W()
    w.conditions.uptimes, w.conditions.active = {}, {}
    w.mark()
    assert w._weigh_last is None and w._weigh_reuse() is False


def test_only_finalize_turns_it_on():
    assert "search.weigh_reuse_on = True" in inspect.getsource(inner.finalize_task)
    src = inspect.getsource(Search.weigh_uptimes)
    assert 'getattr(self, "weigh_reuse_on", False)' in src
    assert src.index("self.gear.sync_flasks()") < src.index("self._weigh_reuse()")  # (the charge state read first)
