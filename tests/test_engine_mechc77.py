"""MECHC77 (real PoB): the lines models.unbound_potential_model hands PoB parse whole, and PoB parses nothing of The
Unleashed's two Runic Binding lines or of Atziri's Step's Deflected Light Stun line. Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.search import models

GAIN = "Gain 1 Runic Binding on Hit with Spells, no more than once every 0.5 seconds"
LOSE = "Lose all Runic Bindings when you Shapeshift to gain that much Unbound Potential"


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


def test_the_stand_in_lines_parse_whole(engine):
    mods, _ = models.unbound_potential_model([LOSE], models.Skill(name="Rampage"), (0.3, 0.3, ["Spark"], ""), 1.0)
    assert len(mods) == 3
    for r in parse(engine, [m["line"] for m in mods]):
        assert r["supported"] and r["parsed"][0]["tags"] == [], r


def test_pob_reads_neither_game_line(engine):
    """(and MECHC77's Atziri's Step line: recovery.DEFLECTED_NO_LIGHT_STUN, ModCache 6860's leftover text; Forgotten
    Warden's: recovery.WARDEN_DEFLECTION, ModCache 259 parsed in part, never applied)"""
    for r in parse(engine, [GAIN, LOSE, "Cannot be Light Stunned by Deflected Hits",
                            "+100 to Deflection Rating per 50 missing Energy Shield"]):
        assert not r["supported"], r
