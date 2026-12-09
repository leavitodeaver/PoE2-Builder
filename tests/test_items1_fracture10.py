"""R10 ITEMS1: Fracturing Orbs count only Fracturable modifiers in 1.0 (1.0.0 lines 1393-1394)."""
from __future__ import annotations

from builder.search import influence
from builder.search.rares import Affix

PLAIN = [Affix(f"M{k}", f"g{k}", "Prefix", 1, (f"line {k}",)) for k in range(4)]
DESECRATED = Affix("D1", "gd", "Suffix", 1, ("desecrated line",), desecrated="ulaman")


def test_desecrated_mods_are_not_counted_in_10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert influence.fracturable_count(PLAIN + [DESECRATED]) == 4
    prices = {influence.FRACTURE: 1.0}
    cost, how = influence.fracture_lock(influence.fracturable_count(PLAIN + [DESECRATED]), 0.5, prices)
    assert cost == 4 * 1.0 + 3 * 0.5 and "1 in 4" in how and "fracturable" in how


def test_05_counts_every_mod(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert influence.fracturable_count(PLAIN + [DESECRATED]) == 5


def test_influence_mods_are_fracturable_and_the_other_reading_is_a_row(monkeypatch):
    """(RESEARCH101 R101-63) influence-rune mods count as fracturable in 1.0; the other reading (they can't be Fractured)
    is a row: a route whose landed mod nothing but a Fracturing Orb protects has no route under it."""
    from types import SimpleNamespace

    monkeypatch.delenv("POE2_RULES", raising=False)
    inf = Affix("I1", "gi", "Prefix", 1, ("influence line",), influence="decay")
    assert influence.fracturable_count(PLAIN[:3] + [inf]) == 4
    low = SimpleNamespace(influence="decay", lines=("Low",), odds=1 / 200, side_odds=1 / 100, type="Prefix", level=45)
    a3 = SimpleNamespace(influence="decay", lines=("Other",), odds=1 / 300, side_odds=1 / 150, type="Prefix", level=75)
    prices = {influence.CHAOS: 0.1, influence.EXALT: 0.0015, influence.ANNUL: 0.29, "Fracturing Orb": 9.87,
              "Omen of Whittling": 13.94, "Omen of Sinistral Erasure": 20.35, "Omen of Dextral Erasure": 13.58}
    _, steps, _ = influence.price("Katla's Gloom", 0.05, 0.08, 0.4, prices, [low, a3])
    assert any(s.startswith("row (R101-63's other reading") and "no route" in s for s in steps)
    monkeypatch.setenv("POE2_RULES", "0.5")
    _, steps, _ = influence.price("Katla's Gloom", 0.05, 0.08, 0.4, prices, [low, a3])
    assert not any("R101-63" in s for s in steps)
