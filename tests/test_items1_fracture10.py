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
