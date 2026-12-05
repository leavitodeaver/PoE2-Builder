"""COVU1: its ledger translations through a real PoB engine's modifier parser (parseLines). Boots one engine."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.ledger import translate


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_cat_o_nine_tails_thorns_stand_in_parses_to_life_percent_thorns(engine):
    entry, lines = translate("Gain Physical Thorns damage equal to 8% - 12% of maximum Life")
    assert entry.id == "covu1-cat-o-nine-tails-thorns-from-life"
    result = engine.call("parseLines", lines=lines)["results"][0]
    assert result["supported"], result
    names = sorted(m["name"] for m in result["parsed"])
    assert names == ["PhysicalMax", "PhysicalMin"]
    assert all("PercentStat" in m["tags"] for m in result["parsed"])
