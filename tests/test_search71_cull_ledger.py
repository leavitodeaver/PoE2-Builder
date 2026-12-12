"""SEARCH71 (probe POE2T16956 on bt05's delivered build: Hand of Chayula's Culling Strike II priced at the asked 2
presses a second while the player-time ledger gave it 0% of the fight: +4.6%, an OVERCOUNT): Assumptions.other_culler's
uses of a pressed side culler are at most the ledger's grant (models.TIME_USES). Pure, MECH132's fake build."""
import pytest

from tests.test_mech132 import _assumptions


def _found(monkeypatch, granted, on=True):
    from builder.search import assumptions, models

    monkeypatch.setattr(assumptions, "CULL_LEDGER_USES", on)
    mult = 1 / 0.95
    row = {"index": 2, "name": "Glacial Cascade", "speed": 3.0, "hitChance": 80.0, "cullMultiplier": mult,
           "hitDPS": 100.0}
    a = _assumptions([row], {"Glacial Cascade": 2.0})
    a.build.objective.press_scales = {} if granted is None else {models.TIME_USES + "Glacial Cascade": granted}
    return a.other_culler(mult)


def test_a_side_culler_the_ledger_gives_no_time_culls_never(monkeypatch):
    found = _found(monkeypatch, 0.0)
    assert found["hits"] == 0.0 and "ledger" in found["uses_how"]


def test_a_cut_side_culler_hits_at_the_granted_rate(monkeypatch):
    assert _found(monkeypatch, 0.5)["hits"] == pytest.approx(0.5 * 0.8)


def test_no_grant_or_the_switch_off_keeps_the_asked_rate(monkeypatch):
    assert _found(monkeypatch, None)["hits"] == pytest.approx(2.0 * 0.8)
    assert _found(monkeypatch, 0.0, on=False)["hits"] == pytest.approx(2.0 * 0.8)
    assert _found(monkeypatch, 5.0)["hits"] == pytest.approx(2.0 * 0.8)  # (a grant above the ask never raises it)
