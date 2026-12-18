"""ITEMS27 (RESEARCH126 C7): Grand Spectrum Sapphire keeps PoB's 6% headline; a labelled, unscored 7% row says what
the game's second row (AllResistancePerStackableJewelUnique__1) would add."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import items10

SAPPHIRE = ("Rarity: Unique\nGrand Spectrum\nSapphire\nVariant: Pre 0.4.0\nVariant: Current\nLimited to: 3\n"
            "{variant:2}+6% to all Elemental Resistances per socketed Grand Spectrum")
RUBY = "Rarity: Unique\nGrand Spectrum\nRuby\nLimited to: 3\n2% increased Maximum Life per socketed Grand Spectrum"


def _jewel(raw):
    return SimpleNamespace(name="Grand Spectrum", raw=raw, type="Jewel", unique=True)


def test_the_row_counts_sapphires_times_grand_spectrums():
    rows = items10._grand_spectrum_rows({"Jewel 1": _jewel(SAPPHIRE), "Jewel 2": _jewel(SAPPHIRE),
                                         "Jewel 3": _jewel(RUBY), "Belt": None})
    assert len(rows) == 1 and "+6% to all Elemental Resistances" in rows[0]["label"]  # (2 x 3 x 1%)
    assert "not scored" in rows[0]["value"] and rows[0]["confidence"] == "MEDIUM"


def test_no_sapphire_no_row():
    assert items10._grand_spectrum_rows({"Jewel 1": _jewel(RUBY)}) == []
    assert items10._grand_spectrum_rows({}) == []


def test_result_rows_carry_it_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(items10, "_cast_time_rows", lambda build, equipped: [])
    rows = items10.result_rows_10(SimpleNamespace(), {"Jewel 1": _jewel(SAPPHIRE)}, {})
    assert any(r["label"].startswith("Grand Spectrum Sapphire at 7%") for r in rows)
