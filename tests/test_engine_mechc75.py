"""MECHC75 (real PoB): models.endurance_recent_model's correction lines parse whole, and PoB's own parse of the game's
"Endurance Charge consumed Recently" lines is what ENDURANCE_RECENT_ENTRY's note says (the "if" lines on a held spendable
charge, the "per charge" lines parsed only in part). Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.search import models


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


def parse(engine, lines):
    return engine.call("parseLines", lines=lines)["results"]


def test_every_correction_line_parses_whole(engine):
    texts = ["20% increased Armour if you've consumed an Endurance Charge Recently",
             "100% increased Thorns damage if you've consumed an Endurance Charge Recently",
             "25% increased Magnitude of Ignite if you've consumed an Endurance Charge Recently",
             "3% increased Fire Damage per Endurance Charge consumed Recently",
             "Gain 2% of Damage as Extra Fire Damage per Endurance Charge consumed Recently"]
    mods, _ = models.endurance_recent_model(texts, 0.5, "test", 3.0)
    lines = sorted({m["line"] for m in mods})
    assert len(lines) == 5
    for r in parse(engine, lines):
        assert r["supported"], r
        assert all(p["tags"] == [] for p in r["parsed"]), r  # no condition left on a correction


def test_pob_turns_the_if_lines_on_a_held_charge_and_drops_the_per_charge_lines(engine):
    held = parse(engine, ["25% increased Magnitude of Ignite if you've consumed an Endurance Charge Recently",
                          "20% increased Armour if you've consumed an Endurance Charge Recently"])
    for r in held:
        assert r["supported"] and r["parsed"][0]["tags"] == ["Multiplier:RemovableEnduranceCharge"], r
    for r in parse(engine, ["3% increased Fire Damage per Endurance Charge consumed Recently",
                            "Gain 2% of Damage as Extra Fire Damage per Endurance Charge consumed Recently"]):
        assert not r["supported"] and r["extra"], r  # parsed only in part: PoB applies none of it
