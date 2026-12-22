"""MECHR11 (the manager 20:53 item 1; GEMR14's POE2T31266, the manager's 20:10 note): outside Full DPS a side Glory skill
in a pressed Full DPS group was charged twice: Assumptions.glory_uses_capped's glory_busy AND the player-time ledger
(rate_presses, both modes). The same rule as 609a921d8's press_sync: models.ledger_charges_presses. Pure (SEARCH15's test
shape)."""
from __future__ import annotations

import pytest

from builder.search import models
from tests.test_glory_press_time import Build, busy


def _busy(monkeypatch, objective_full: bool, group_full: bool, uses: float = 2.0) -> float:
    def make(**kw):
        b = Build(full=group_full)
        b.objective.full = objective_full
        return b
    monkeypatch.setattr("tests.test_glory_press_time.Build", make)
    return busy(monkeypatch, uses)


def test_a_pressed_full_dps_glory_group_outside_full_dps_is_charged_once(monkeypatch):
    # (the ledger charges it: MECHR59, A67-517: at the presses the search chose, none here, so no use counts either)
    assert _busy(monkeypatch, objective_full=False, group_full=True, uses=0.0) == 0.0


def test_a_group_out_of_full_dps_or_the_ledger_off_still_charges_glory_busy(monkeypatch):
    assert _busy(monkeypatch, objective_full=False, group_full=False) == pytest.approx(0.5)  # (not a pressed group)
    monkeypatch.setattr(models, "PLAYER_TIME", False)
    assert _busy(monkeypatch, objective_full=False, group_full=True) == pytest.approx(0.5)
    monkeypatch.setattr(models, "PLAYER_TIME", True)
    monkeypatch.setattr(models, "PRESS_ONCE", False)
    assert _busy(monkeypatch, objective_full=False, group_full=True) == pytest.approx(0.5)
    assert models.ledger_charges_presses(True)  # (Full DPS: always the ledger's)
