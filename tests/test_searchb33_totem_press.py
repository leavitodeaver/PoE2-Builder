"""SEARCHB33 row 2 (the manager 18 Dec: MECHR36 / 37 made a totem's re-placing rate a choice of the search): a side
totem's press trials start at once per its Totem Duration (inner.TOTEM_PRESS), and each chosen placement costs the
player its TotemPlacementTime, not 1 / the row's speed (the totem's own use time). Pure (MECHR11's test shape); the row
is real PoB POE2T32712's Ancestral Warrior Totem."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner, models
from builder.search.inner import PRESS_RATES, Search, duration_press_floor, press_trial_rates

TOTEM = "Ancestral Warrior Totem"
ROW = {"index": 1, "name": TOTEM, "speed": 0.962, "repeats": 1, "totemDuration": 10.032, "totemLife": 2988,
       "totemPlacementTime": 0.66182942890739}


def test_a_totem_floor_is_once_per_its_totem_duration():
    assert duration_press_floor(ROW) == pytest.approx(1 / 10.032, abs=1e-6)
    rates = press_trial_rates(ROW)
    assert rates[0] == pytest.approx(1 / 10.032, abs=1e-6) and rates[1:] == PRESS_RATES[1:]
    assert duration_press_floor({**ROW, "cooldown": 4.0}) == 0.0  # (a cooldown sets its use)
    assert duration_press_floor({**ROW, "totemDuration": 0}) == 0.0  # (no Totem Duration read: PRESS_RATES)
    assert duration_press_floor({"duration": 5.0}) == 0.2  # (a duration skill: as before)


def test_the_switch_off_is_as_before(monkeypatch):
    monkeypatch.setattr(inner, "TOTEM_PRESS", False)
    assert duration_press_floor(ROW) == 0.0 and press_trial_rates(ROW) == PRESS_RATES


def _search(rate: float):
    groups = [{"index": 1, "main": False, "enabled": True, "fullDPS": True, "fromItem": False,
               "gems": [{"name": TOTEM, "support": False, "enabled": True}]},
              {"index": 2, "main": True, "enabled": True, "fullDPS": True, "fromItem": False,
               "gems": [{"name": "Boneshatter", "support": False, "enabled": True}]}]
    gem = {"name": TOTEM, "support": False, "skillTypes": ["SummonsTotem", "Attack", "Melee"]}
    objective = SimpleNamespace(full=False, press_busy=0.0, upkeep_busy=0.0, upkeep_rates={})
    setattr(objective, models.PRESS_CHOICES, {TOTEM: rate})
    build = SimpleNamespace(objective=objective, groups=lambda: groups,
                            ctx=SimpleNamespace(gems={TOTEM: gem}, all_gems={TOTEM: gem}))
    search = Search.__new__(Search)
    search.build = build
    search.press_rows = {TOTEM: {"row": dict(ROW)}}
    search.upkeep_sync = lambda: False
    return search, objective


def test_each_placement_costs_its_placement_time(monkeypatch):
    search, objective = _search(0.25)
    search.press_sync()
    assert objective.press_busy == pytest.approx(0.25 * 0.66182942890739, abs=1e-6)  # (was 0.25 / 0.962 = 0.26)
    monkeypatch.setattr(inner, "TOTEM_PRESS", False)
    search, objective = _search(0.25)
    search.press_sync()
    assert objective.press_busy == pytest.approx(0.25 / 0.962, abs=1e-6)


def test_the_guide_row_says_re_placing():
    search, objective = _search(0.25)
    search.press_rows[TOTEM].update({"without": 1000.0, "with": 1100.0})
    search.build.objective.press_scales = {}
    rows = search.press_guide_rows()
    assert len(rows) == 1 and "Totem Duration" in rows[0]["play"] and "re-placing" in rows[0]["play"]
