"""GEMR29 round 2 (the manager 12:26): Cyclone / Arctic Cyclone / Blade Plunge's 1.0 channel end animations as rows only
(the headline x1). Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import plunge
from builder.search import assumptions as asm
from builder.search import live_stats
from builder.search import r10_gemr1 as g


def _end(name: str) -> float:
    """(REL11) seconds `name`'s end takes at 2 uses a second: 180% of 0.5 s = 0.9 in 1.0.0; the live build's own % (1.0.1 made
    Cyclone's shorter)."""
    pct = live_stats.value(g.CHANNEL_END_SETS[name], "channel_end_duration_as_%_of_use_time", 180.0)
    assert pct == 180.0 or live_stats.since_1_0_1()
    return pct / 100 * 0.5


def test_held_channel_rows_and_cyclone_dual_wield():
    # 2 uses/s: 0.5 s a use; 180% -> 0.9 s an end; 0.3 rolls/s -> 0.27 of the time
    assert g.channel_end_row_factor("Arctic Cyclone", 2.0, 0.3, dual=False) == pytest.approx(1 - 0.3 * _end("Arctic Cyclone"))
    # Cyclone dual wielding: PoB's use time holds its 35% less; the end ignores it: 0.9 x 0.65
    assert g.channel_end_row_factor("Cyclone", 2.0, 0.3, dual=True) == pytest.approx(1 - 0.3 * _end("Cyclone") * 0.65)
    assert g.channel_end_row_factor("Arctic Cyclone", 2.0, 0.3, dual=True) == pytest.approx(1 - 0.3 * _end("Arctic Cyclone"))
    assert g.channel_end_row_factor("Spark", 2.0, 0.3, dual=False) == 1.0


def test_blade_plunge_release_row():
    assert g.channel_end_row_factor("Blade Plunge", 2.0, 0.0, False, plunges=3) == pytest.approx(3 / 3.8)


def _build(weapons="main"):
    return SimpleNamespace(call=lambda what, **kw: {"rates": [{"weapons": weapons}]} if what == "useRates" else {},
                           main_group=lambda: {"index": 1})


def test_notes_are_rows_only(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(asm, "roll_rate", lambda b, t, **kw: {"rolls": 0.3, "how": "test rolls"})
    note = g.channel_end_note(_build("both"), "Cyclone", 2.0)[0]
    assert note["value"] == "x1" and "ignores its 35% less" in note["basis"]
    assert note["rows"] == [f"the end paid: x{1 - 0.3 * _end('Cyclone') * 0.65:.3f}"]
    n = plunge.best_channel(2.0, plunge.blade_limit())[0]
    pl = g.channel_end_note(_build(), "Blade Plunge", 2.0)[0]
    assert pl["value"] == "x1" and pl["rows"] == [f"the end paid: x{n / (n + 0.8):.3f}"]
    assert g.channel_end_note(_build(), "Worldcutter", 2.0) == []  # (read by its own model)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert g.channel_end_note(_build(), "Cyclone", 2.0) == []
