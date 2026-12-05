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


def test_command_recently_regen_model_line_parses_to_life_regen_percent(engine):
    from builder.search import models
    reaver = models.Skill("Summon Skeletal Reaver", group=2, summon={"persistent": True, "duration": 0, "limit": 2})
    mods, _ = models.command_recent_regen_model(
        ["Regenerate 5% of maximum Life per Second if you have used a Command Skill Recently"], [reaver])
    result = engine.call("parseLines", lines=[mods[0]["line"]])["results"][0]
    assert result["supported"] and [m["name"] for m in result["parsed"]] == ["LifeRegenPercent"]
