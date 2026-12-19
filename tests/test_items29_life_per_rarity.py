"""ITEMS29 (19 Dec 2026; REQ1's find): "+1 Life per 2% increased Rarity of Items found" reads PoB's own increased Rarity
in the same calculation (ledger items29-life-per-2pct-item-rarity: bridge LedgerPerStat on EffectiveLootRarityMod, div
0.02 written 0p02, then -50). Real PoB POE2T33746 (Boneshatter skeleton, 1.0 overlay, a ring with 40% increased Rarity):
the game line alone 1,309 Life (unread), with the stand-in 1,331 (+20 base Life x the build's increased Life)."""
from __future__ import annotations

import re
from pathlib import Path

from builder.ledger import item_lines, translate

LINE = "+1 Life per 2% increased Rarity of Items found"
BRIDGE = Path(__file__).resolve().parent.parent / "engine" / "bridge.lua"


def test_the_line_translates_to_the_per_rarity_stand_in():
    found = translate(LINE)
    assert found and found[0].id == "items29-life-per-2pct-item-rarity" and found[0].on_items
    assert item_lines(found[1]) == ["LedgerPerStat:EffectiveLootRarityMod_0p02 +1 to maximum Life", "LedgerMod:Life BASE -50"]


def test_the_stand_in_counts_one_life_per_whole_two_percent():
    # floor(M / 0.02 + 0.0001) - 50, PoB's PerStat rounding (ModStore 625), for M = 1 + increased / 100
    for increased, life in ((0, 0), (1, 0), (2, 1), (40, 20), (79, 39), (150, 75)):
        mod = 1 + increased / 100
        assert int(mod / 0.02 + 0.0001) - 50 == life


def test_the_bridge_reads_a_decimal_per_stat_divisor():
    text = BRIDGE.read_text(encoding="utf-8")
    block = text[text.index("LedgerPerStat = function(v)"):]
    block = block[:block.index("end,")]
    assert '"^(%a+)_(%d+)p(%d+)$"' in block and 'whole .. "." .. frac' in block
    # the ledger name the stand-in uses fits the bridge's tagged-line name pattern [%w_]+
    assert re.fullmatch(r"[A-Za-z0-9_]+", "EffectiveLootRarityMod_0p02")
