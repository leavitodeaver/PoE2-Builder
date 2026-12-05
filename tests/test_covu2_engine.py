"""COVU2: its ledger translations through a real PoB engine's modifier parser (parseLines). Boots one engine."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.ledger import item_lines, translate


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


def test_vertex_equipment_line_is_the_item_requirement_multiplier_at_zero(engine):
    entry, lines = translate("Equipment has no Attribute Requirements")
    assert entry.id == "covu2-vertex-equipment-no-attribute-requirements"
    result = engine.call("parseLines", lines=item_lines(lines))["results"][0]
    assert result["supported"], result
    assert [(m["name"], m["type"], m["value"]) for m in result["parsed"]] == [("GlobalItemAttributeRequirements", "MORE", -100)]
