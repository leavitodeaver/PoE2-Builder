"""MECHR11 row 1 (MECHR10's named gap (a), an OVERCOUNT in Full DPS): PoB's pooled "Full DoT DPS" entry holds every Full
DPS group's plain DoT at its whole rate (Calcs.lua 197-198), so a pressed SIDE skill's DoT counted nonstop whatever its
press rate. Now models.SIDE_DOT carries each pressed group's change, Objective.pooled_side_dot reads it. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import models, objective
from builder.search.objective import Objective


def _g(dot, ratio, uses, duration=None, fit=1.0, name="Side", storm=None):
    return {"rate": {"name": name, "totalDot": dot, "duration": duration}, "ratio": ratio, "uses": uses,
            "fit": fit, "storm": storm}


def test_a_dot_with_a_duration_is_up_duration_x_granted_uses():
    # 4 s DoT, 0.1 uses/s: up 40%; at fit 0.5, 20%; 0.5 uses/s: up all fight (no change)
    assert models.side_dot_change(_g(100.0, 0.1, 0.1, 4.0), 1.0) == pytest.approx(-60.0)
    assert models.side_dot_change(_g(100.0, 0.1, 0.1, 4.0), 0.5) == pytest.approx(-80.0)
    assert models.side_dot_change(_g(100.0, 0.5, 0.5, 4.0), 1.0) == pytest.approx(0.0)


def test_no_duration_is_up_while_used_and_a_storm_by_its_uptime():
    assert models.side_dot_change(_g(100.0, 0.25, 0.3), 1.0) == pytest.approx(-75.0)  # (a channel: its ratio)
    assert models.side_dot_change(_g(100.0, 0.9, 0.1, 6.0, storm=0.6), 0.5) == pytest.approx(-70.0)
    assert models.side_dot_change(_g(0.0, 0.1, 0.1, 4.0), 1.0) == 0.0  # (no DoT, no change)


def test_groups_of_one_name_add_and_no_dot_writes_no_key():
    spent = [_g(100.0, 0.1, 0.1, 4.0), _g(50.0, 0.1, 0.1, 2.0), _g(0.0, 0.1, 0.1, 2.0, name="Hits")]
    out = models.side_dot_scales(spent)
    assert out == {models.SIDE_DOT + "Side": pytest.approx(-60.0 - 40.0)}


def _ledger(asked_uses: float):
    """A side Fireball-like group with a 4 s DoT (totalDot 100) pressed at `asked_uses`, through press_model + the
    ledger, nothing else asking time."""
    rates = [{"index": 1, "name": "Main", "speed": 1.0, "totalDPS": 1000.0, "combinedDPS": 1000.0, "castTime": 1.0},
             {"index": 2, "name": "Side", "speed": 2.0, "totalDPS": 50.0, "combinedDPS": 150.0, "castTime": 0.5,
              "totalDot": 100.0, "duration": 4.0}]
    asks = models.TimeAsks()
    return models.press_model(rates, 1, {2}, choices={"Side": asked_uses}, asks=asks)[0]


def test_press_model_writes_the_side_key_at_the_granted_rate():
    scales = _ledger(0.1)
    uses = scales.get(models.TIME_USES + "Side")
    assert uses is not None and uses > 0
    want = 100.0 * (min(1.0, 4.0 * uses) - 1.0)
    assert scales.get(models.SIDE_DOT + "Side", 0.0) == pytest.approx(want)


def _obj(scales, main="Main"):
    ns = SimpleNamespace(entry_scales={}, press_scales=dict(scales), cull_scale=1.0, main_entry=main)
    ns.pooled_main_dot = lambda stats, entry: Objective.pooled_main_dot(ns, stats, entry)
    ns.pooled_side_dot = lambda: Objective.pooled_side_dot(ns)
    return ns


def test_the_objective_takes_the_side_change_off_the_pooled_entry_never_past_it(monkeypatch):
    stats = {"SkillDPS": [{"name": "Full DoT DPS", "dps": 150.0}, {"name": "Side", "dps": 40.0}], "TotalDot": 0.0}
    ns = _obj({models.SIDE_DOT + "Side": -60.0})
    assert Objective.rescaled(ns, stats) == pytest.approx(-60.0)
    ns = _obj({models.SIDE_DOT + "Side": -100.0, models.SIDE_DOT + "Other": -100.0})
    assert Objective.rescaled(ns, stats) == pytest.approx(-150.0)  # (capped at the entry)
    # (with the main's own cut: together never past the entry)
    ns = _obj({"Main": 0.0, models.MAIN_SHARE: 0.0, models.SIDE_DOT + "Side": -100.0})
    assert Objective.rescaled(ns, {**stats, "TotalDot": 100.0}) == pytest.approx(-150.0)
    monkeypatch.setattr(objective, "POOLED_DOT_SIDE", False)
    assert Objective.rescaled(_obj({models.SIDE_DOT + "Side": -60.0}), stats) == 0.0


def test_a_duration_borrowed_from_another_stat_set_is_not_the_dots():
    """Probe POE2T30191: side Incinerate (a channel, DoT 110.8) pressed 0.25/s at speed 2.58 carried its ground set's
    8.019 s (MECHB75's durationSet), so the cone's DoT read as up all fight. Now: up while used, its ratio."""
    g = _g(110.8, 0.25 / 2.58336, 0.25, 8.019)
    g["rate"]["durationSet"] = "Ground"
    assert models.side_dot_change(g, 1.0) == pytest.approx(110.8 * (0.25 / 2.58336 - 1.0))
