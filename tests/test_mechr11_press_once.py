"""MECHR11 (real PoB POE2T30194, an UNDERCOUNT outside Full DPS): Search.press_sync charged a pressed Full DPS group's
presses as objective.press_busy outside Full DPS, while the player-time ledger (Assumptions.rate_presses, run in both
modes) charged the same presses: the main's share read 1 - 2 x their time. Pure (TIME4's test shape)."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import inner, models
from builder.search.inner import Search

FIREBALL = "Fireball"


def _search(full: bool, full_dps: bool):
    groups = [{"index": 1, "main": False, "enabled": True, "fullDPS": full_dps, "fromItem": False,
               "gems": [{"name": FIREBALL, "support": False, "enabled": True}]},
              {"index": 2, "main": True, "enabled": True, "fullDPS": True, "fromItem": False,
               "gems": [{"name": "Contagion", "support": False, "enabled": True}]}]
    gem = {"name": FIREBALL, "support": False, "skillTypes": ["Spell", "Damage"]}
    objective = SimpleNamespace(full=full, press_busy=0.0, upkeep_busy=0.0, upkeep_rates={})
    setattr(objective, models.PRESS_CHOICES, {FIREBALL: 0.1})
    build = SimpleNamespace(objective=objective, groups=lambda: groups,
                            ctx=SimpleNamespace(gems={FIREBALL: gem}, all_gems={FIREBALL: gem}))
    search = Search.__new__(Search)
    search.build = build
    search.press_rows = {FIREBALL: {"row": {"index": 1, "name": FIREBALL, "speed": 0.538, "castRate": 0.538}}}
    search.upkeep_sync = lambda: False
    return search, objective


def test_outside_full_dps_a_pressed_full_dps_group_is_charged_once():
    search, objective = _search(full=False, full_dps=True)
    search.press_sync()
    assert objective.press_busy == 0.0  # (the ledger charges it)


def test_a_group_out_of_full_dps_or_the_ledger_off_still_charges_busy(monkeypatch):
    search, objective = _search(full=False, full_dps=False)
    search.press_sync()
    assert objective.press_busy > 0.18  # (not a pressed group: the ledger never sees it)
    search, objective = _search(full=False, full_dps=True)
    monkeypatch.setattr(models, "PLAYER_TIME", False)
    search.press_sync()
    assert objective.press_busy > 0.18
    monkeypatch.setattr(models, "PLAYER_TIME", True)
    monkeypatch.setattr(inner, "PRESS_ONCE", False)
    search.press_sync()
    assert objective.press_busy > 0.18
