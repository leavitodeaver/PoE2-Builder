"""ITEMS11: Belmund's Bandolier (RESEARCH112): staged on its 1.0 base, and its two Ammunition lines
(assumptions.belmund_bandolier; real PoB: POE2T24127, POE2T24128)."""
import pytest

from builder import ledger, preview
from builder.search import assumptions

PROC = "25% chance when you Reload an empty clip for that Crossbow skill to not expend Ammunition for 4 seconds"
BOLTS = "Ammunition Skills load (100-150)% increased number of Bolts"


def test_it_is_staged_on_loaded_belt():
    row = {r["name"]: r for r in preview.unique_rows()}["Belmund's Bandolier"]
    assert row["base"] == "Loaded Belt" and "Has (1-2) Charm Slots" in row["raw"] and PROC in row["raw"]
    base = {b["name"]: b for b in preview.base_rows()}["Loaded Belt"]
    assert base["like"] == "Heavy Belt" and base["req"] == {"level": 65}


def test_the_window_equals_pobs_average_speed():
    b, f, r, p, w = 6.0, 2.0, 1.0, 0.25, 4.0
    q = assumptions.belmund_window_chance(b, f, p, w)
    assert q == pytest.approx(8 / (8 + 24))
    eb = b / (1 - q)  # (PoB: EffectiveBoltCount, Speed = EB / (EB / F + R))
    assert eb / (eb / f + r) == pytest.approx((w * f + b / p) / (w + (b / f + r) / p))
    assert assumptions.belmund_window_chance(0.0, f, p, w) == 0.0


def test_the_lines_are_ledger_models():
    for text in (PROC, BOLTS):
        entry = ledger.model_entry(text)
        assert entry is not None and entry.raw["model"] == "belmund_bandolier", text
