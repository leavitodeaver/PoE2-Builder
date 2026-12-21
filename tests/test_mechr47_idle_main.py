"""MECHR47 (the manager 19 Dec 20:38; REFBUILD1 probe 5 POE2T35206, THE USER's build, an UNDERCOUNT): a cooldown-gated
main (Tear Through Reality, 0.32 uses a second of ~0.52 s each) was given the whole rest of the fight and priced each
second at its whole DPS over it, so the channelled side Cyclone got 0. Now the main needs only its own uses' time
(models.main_need) and the rest is the presses'."""
from __future__ import annotations

import pytest

from builder.search import models

TTR = {"index": 4, "name": "Tear Through Reality", "speed": 0.32, "cooldown": 3.1, "castRate": 1 / 0.52,
       "totalDPS": 40_000.0, "combinedDPS": 40_000.0}
CYCLONE = {"index": 7, "name": "Cyclone", "speed": 2.47, "totalDPS": 6_000.0, "combinedDPS": 6_000.0}


def _ledger(pin=None, ask=0.9):
    spent = [{"rate": CYCLONE, "ratio": ask, "time": ask, "weight": 6_000.0, "full": 6_000.0}]
    asks = models.TimeAsks(cuts=[], objective=0.0, free="", pin=pin)
    return models.player_time_ledger([TTR, CYCLONE], TTR, spent, {}, [], asks)


def test_main_need_is_its_uses_times_its_use_time():
    assert models.main_need(TTR) == pytest.approx(0.32 * 0.52)
    assert models.main_need({**TTR, "cooldown": 0}) is None  # (no cooldown: the whole fight)
    assert models.main_need({"name": "Spark", "speed": 2.0, "cooldown": 0.5}) is None  # (Speed not capped: need 1)


def test_the_channelled_side_skill_gets_the_time_the_cooldown_main_leaves():
    scales, notes = _ledger()
    need = 0.32 * 0.52
    assert scales[models.MAIN_SHARE] == pytest.approx(1.0)  # (the main keeps its whole rate)
    assert scales[models.PRESS_FIT + "Cyclone"] == pytest.approx((1 - need) / 0.9)  # (was 0: the main's pay won)
    assert scales["Cyclone"] == pytest.approx(1 - need)
    assert "its cooldown leaves the rest" in notes[-1]["basis"]


def test_the_side_pin_gives_the_main_what_the_presses_leave_up_to_its_need():
    scales, _ = _ledger(pin=models.LEDGER_PIN_SIDE)
    assert scales[models.PRESS_FIT + "Cyclone"] == pytest.approx(1.0)
    assert scales[models.MAIN_SHARE] == pytest.approx(min(1.0, 0.1 / (0.32 * 0.52)))


def test_the_switch_off_is_the_old_reading(monkeypatch):
    monkeypatch.setattr(models, "LEDGER_IDLE_MAIN", False)
    scales, _ = _ledger()
    assert scales[models.MAIN_SHARE] == pytest.approx(0.1)  # (the main cut to the 10% left: its uses need 17%)
    scales, _ = _ledger(ask=1.5)
    assert scales[models.PRESS_FIT + "Cyclone"] == pytest.approx(0.0)  # (over-asked: the main's 40,000 a second won all)


def test_an_over_asked_fight_still_gives_the_side_skill_the_idle_time():
    scales, _ = _ledger(ask=1.5)
    need = 0.32 * 0.52
    assert scales[models.MAIN_SHARE] == pytest.approx(1.0)
    assert scales[models.PRESS_FIT + "Cyclone"] == pytest.approx((1 - need) / 1.5)
