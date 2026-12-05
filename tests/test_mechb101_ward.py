"""MECHB101: the player-time ledger charges a pressed Ward-cost group only the uses Runic Ward paid for (AUDIT58 A58-1:
THE USER's Wardbound Minions asked the whole fight while Ward paid for 8.8%, and Eternal Hunt's Command got none;
models.WARD_PRESS_TIME)."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions

HUNT = "Eternal Hunt's Command"


def _rows(paid=None):
    ward = {"index": 13, "name": "Wardbound Minions", "speed": 1.0, "castRate": 1.0, "totalDPS": 0.0}
    if paid is not None:
        ward[models.WARD_PAID] = paid
    return [{"index": 1, "name": "Companion: Morvak", "speed": 1.0, "castRate": 1.0, "totalDPS": 0.0,
             models.MINION_DPS: 160000.0}, ward]


def _asks():
    return models.TimeAsks(charged=[(HUNT, 1 / 15)], gross={HUNT: 67000.0},
                           free="Companion: Morvak's minions are persistent")


def _run(paid=None):
    return models.press_model(_rows(paid), 1, {13}, choices={"Wardbound Minions": 1.0}, asks=_asks())


def test_an_unpaid_ward_press_no_longer_eats_the_hunts_time():
    before, _ = _run()
    assert before[models.TIME_FIT + HUNT] == pytest.approx(0.0)  # (the effect group, paid first, took the fight)
    after, notes = _run(0.088)
    assert after[models.TIME_FIT + HUNT] == pytest.approx(1.0)
    # its press scale is untouched here: the Ward plan still holds it after the ledger
    assert after["Wardbound Minions"] == pytest.approx(before["Wardbound Minions"])
    note = next(n for n in notes if n["label"] == "Wardbound Minions: pressed beside the main skill*")
    assert "only the 8.8% of those uses Runic Ward pays for" in note["basis"]


def test_the_switch_off_reads_as_before(monkeypatch):
    monkeypatch.setattr(models, "WARD_PRESS_TIME", False)
    scales, _ = _run(0.088)
    assert scales[models.TIME_FIT + HUNT] == pytest.approx(0.0)
    assert models.ward_paid({models.WARD_PAID: 0.3}) == 1.0


def _assumptions(sustain):
    a = Assumptions.__new__(Assumptions)
    a.build = SimpleNamespace(ward_sustain=sustain)
    return a


def test_ward_paid_rows_marks_only_pressed_side_ward_users():
    a = _assumptions({"Wardbound Minions": (1.0, 0.088, 50.0), "Main": (2.0, 0.176, 10.0),
                      "WardRecoveryPerSecond": 4.4, "_share": 0.088})
    rows = [{"index": 1, "name": "Main"}, {"index": 13, "name": "Wardbound Minions"}, {"index": 5, "name": "Other"},
            {"index": 6, "name": "Wardbound Minions", models.WARD_PAID: 0.5}]
    a.ward_paid_rows(rows, 1, {13, 5})
    assert models.WARD_PAID not in rows[0] and models.WARD_PAID not in rows[2] and models.WARD_PAID not in rows[3]
    assert rows[1][models.WARD_PAID] == pytest.approx(0.088)
    assert a.build.ward_paid_told == {"Wardbound Minions": pytest.approx(0.088)}
    a.build.ward_sustain = {"WardRecoveryPerSecond": 4.4, "_share": 1.0}
    a.ward_paid_rows(rows, 1, {13, 5})
    assert models.WARD_PAID not in rows[1] and a.build.ward_paid_told == {}


def test_ward_freed_time_gives_back_only_what_the_ledger_was_charged_beyond_the_share():
    a = _assumptions({})
    use = models.WardUse("Wardbound Minions", "pressed", 1.0, 50.0, 13)
    rows = {"Wardbound Minions": {"speed": 1.0, "castRate": 1.0}}
    scales = {"Main": 0.5}
    a.build.ward_paid_told = {"Wardbound Minions": 0.088}
    assert a.ward_freed_time([use], 0.088, rows, "Main", None, scales) == [] and scales["Main"] == 0.5
    a.build.ward_paid_told = {}  # (before: the ledger charged every asked use)
    notes = a.ward_freed_time([use], 0.088, rows, "Main", None, scales)
    assert scales["Main"] == pytest.approx(min(1.0, 0.5 + 0.912)) and notes
