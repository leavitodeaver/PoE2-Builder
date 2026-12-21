"""MECHR11 row 2 (MECHR10's named gap (b), an UNDERCOUNT outside Full DPS): dps() cut the main's whole per_second by its
time share, a DoT with a duration too, though fewer uses keep it up (Duration x uses x share >= 1). Objective.main_dot_time
adds it back by pooled_main_dot's rule. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import models, objective
from builder.search.objective import Objective


def _obj(scales, reach):
    ns = SimpleNamespace(press_scales=dict(scales), main_dot_reach=reach)
    return ns


def _stats(dot, hits=0.0):
    return {"CombinedDPS": hits + dot, "TotalDot": dot}


def test_a_dot_kept_up_on_fewer_uses_reads_whole():
    # Duration x uses 3.8 at the full rate; half the time: still up all fight. dps reads (main x 0.5 + added):
    # with this, main x 0.5 + 1000 x 0.5 = the DoT whole (owndot's added part is 0 here: up 1 at the full rate)
    ns = _obj({models.MAIN_TIME: 0.5, models.MAIN_SHARE: 0.5}, 3.8)
    extra = Objective.main_dot_time(ns, _stats(1000.0), 0.5)
    assert 1000.0 * 0.5 + extra == pytest.approx(1000.0)


def test_a_short_dot_and_the_give_back():
    # reach 0.5: u(1) 0.5 (owndot added -500), u(0.4) 0.2; s 0.4 + give-back 0.1 = MAIN_TIME 0.5
    ns = _obj({models.MAIN_TIME: 0.5, models.MAIN_SHARE: 0.4}, 0.5)
    extra = Objective.main_dot_time(ns, _stats(1000.0), 0.5)
    total = 1000.0 * 0.5 + extra + 1000.0 * (0.5 - 1.0)  # (+ owndot's added change)
    assert total == pytest.approx(1000.0 * (0.2 + 0.1))


def test_no_duration_minion_no_dot_or_no_time_are_left():
    assert Objective.main_dot_time(_obj({models.MAIN_SHARE: 0.5}, None), _stats(1000.0), 0.5) == 0.0
    assert Objective.main_dot_time(_obj({models.MAIN_SHARE: 0.5}, 3.8), _stats(0.0, 500.0), 0.5) == 0.0
    # (no time at all, probe POE2T30193: reach 0.94, owndot took 6%; the main reads 0, not below)
    assert Objective.main_dot_time(_obj({models.MAIN_SHARE: 0.0}, 0.94), _stats(1000.0), 0.0) == pytest.approx(60.0)
    minion = {**_stats(10.0), "Minion.CombinedDPS": 900.0}
    assert Objective.main_dot_time(_obj({models.MAIN_SHARE: 0.5}, 3.8), minion, 0.5) == 0.0
    # (no ledger: share 1 - busy is the main's own time)
    assert Objective.main_dot_time(_obj({}, 3.8), _stats(1000.0), 0.5) == pytest.approx(1000.0 * 0.5)


def test_dps_reads_it_and_the_switch(monkeypatch):
    ns = SimpleNamespace(full=False, press_scales={models.MAIN_TIME: 0.5, models.MAIN_SHARE: 0.5}, main_dot_reach=3.8,
                         added_dps=0.0, life_factor=1.0, uptime_factor=1.0, cull_scale=1.0, whole_scales={},
                         busy=lambda: 0.0, main_entry=None, entry_scales={})
    for name in ("main_cull", "main_entry_scale", "whole", "main_dot_time", "walk_main"):  # (+ SEARCHB38 walk_main)
        setattr(ns, name, getattr(Objective, name).__get__(ns))
    stats = {**_stats(1000.0), objective.ADDED_FIELD: 0.0}
    assert Objective.dps(ns, stats) == pytest.approx(1000.0 * objective.alloy_scale(stats))
    monkeypatch.setattr(objective, "MAIN_DOT_TIME", False)
    assert Objective.dps(ns, stats) == pytest.approx(500.0 * objective.alloy_scale(stats))
