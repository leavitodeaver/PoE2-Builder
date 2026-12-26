"""MECHR50 row 1 (REFBUILD3 M-O0): the main's press scale carries the objective's busy given back (models'
_player_time_ledger), which Objective.dps takes off again as main_dps x busy. The by-source readers (dps_sources,
involvement.entry_rows, full_dps_entry) applied the scale and never took the busy off: Tear Through Reality's rows read
x(1 + busy). Shaped as real PoB POE2T35601 read a private build at the press round; the numbers are round ones. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import involvement, objective as objective_mod
from builder.search.inner import dps_sources

MAIN = "Tear Through Reality"
STATS = {"FullDPS": 90_000.0, "SkillDPS": [
    {"name": "Best Ignite DPS", "source": MAIN, "dps": 40_000.0, "count": 1},
    {"name": MAIN, "dps": 8_000.0, "count": 1},
    {"name": "Chayula's Will", "dps": 30_000.0, "count": 1},
    {"name": "Cyclone", "dps": 7_000.0, "count": 1},
]}


def _objective(busy=0.1331):
    scale = 1.0 + busy
    return SimpleNamespace(full=True, main_entry=MAIN, busy=lambda: busy, entry_scales={}, on_death=set(),
                           press_scales={MAIN: scale, "Cyclone": 0.548, **_ignite_key(scale)})


def _ignite_key(scale):
    from builder.search.models import press_key
    return {press_key("Best Ignite DPS", MAIN): scale}


def test_dps_sources_take_the_busy_off_the_mains_entries():
    rows = {r["name"]: r["dps"] for r in dps_sources(_objective(), STATS, {})}
    assert rows[f"Best Ignite DPS ({MAIN})"] == pytest.approx(40_000.0, abs=0.1)
    assert rows[MAIN] == pytest.approx(8_000.0, abs=0.1)
    assert rows["Chayula's Will"] == pytest.approx(30_000.0)
    assert rows["Cyclone"] == pytest.approx(7_000.0 * 0.548, abs=0.1)


def test_entry_rows_too_and_the_switch(monkeypatch):
    rows = {r["name"]: r["dps"] for r in involvement.entry_rows(_objective(), STATS, {}, MAIN, {})}
    assert rows[MAIN] == pytest.approx(8_000.0)
    monkeypatch.setattr(objective_mod, "SOURCES_BUSY_OFF", False)
    rows = {r["name"]: r["dps"] for r in involvement.entry_rows(_objective(), STATS, {}, MAIN, {})}
    assert rows[MAIN] == pytest.approx(8_000.0 * 1.1331)


def test_busy_back_only_on_the_mains_entries():
    o = _objective()
    assert objective_mod.busy_back(o, {"name": "Cyclone", "dps": 100.0}) == 0.0
    assert objective_mod.busy_back(o, {"name": "Best Ignite DPS", "source": MAIN, "dps": 100.0}) == pytest.approx(13.31)
    assert objective_mod.busy_back(SimpleNamespace(**{**vars(o), "full": False}), {"name": MAIN, "dps": 100.0}) == 0.0
