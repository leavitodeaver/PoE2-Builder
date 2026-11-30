"""MECHC76 (real PoB): the lines models.ward_spend_added and models.corrupted_cost_efficiency hand PoB parse whole, and
PoB parses nothing of the two game lines they stand in for. Boots one PoB engine for the module."""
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


RUNE = "Attacks spend 5% of your maximum Runic Ward if possible to gain that much added Physical damage"
ZERPHI = "Skills from Corrupted Gems have 20% increased Cost Efficiency during any Flask Effect"


def test_the_stand_in_lines_parse_whole(engine):
    rune, _ = models.ward_spend_added([RUNE], 1000, 500, 0, 2.0, "t", True)
    zerphi, _ = models.corrupted_cost_efficiency([ZERPHI])
    assert zerphi[0]["when"] == [{"pob": "GemCorrupted"}]
    for r in parse(engine, [rune[0]["line"], zerphi[0]["line"]]):
        assert r["supported"], r
    flask = parse(engine, [zerphi[0]["line"]])[0]
    assert flask["parsed"][0]["tags"] == ["Condition:UsingFlask"], flask


def test_pob_reads_neither_game_line(engine):
    for r in parse(engine, [RUNE, ZERPHI]):
        assert not r["supported"], r


def test_rite_of_restorations_regeneration_line_parses_whole(engine):
    mods, _ = models.rite_of_restoration({models.RITE_REGEN: 1300, models.RITE_DEFENCE: 14}, 10.0, 1000, 175, 0.75)
    for r in parse(engine, [mods[0]["line"]]):
        assert r["supported"] and r["parsed"][0]["tags"] == [], r


def test_pob_reads_neither_rite_stat_itself(engine):
    """PoB's SacredGroundPlayer has the two per-stage stats in its stat set but nothing maps them: a placed Rite of
    Restoration adds no Life Regeneration in PoB (the base build's LifeRegen is left as it was)."""
    import re
    from pathlib import Path

    from builder import POB_DIR

    text = (Path(POB_DIR) / "src" / "Data" / "SkillStatMap.lua").read_text(encoding="utf-8")
    assert not re.search(r"sacred_ground", text)
