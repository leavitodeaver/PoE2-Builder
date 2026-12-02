"""BEAST1 on real PoB: every line the tamed beasts' monster modifiers become parses whole (models.BEAST_STAT_LINES,
BEAST_AURA_LINES; probe POE2T0050 chose them)."""
import faulthandler

import pytest

from builder.search import models


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    pob = PobEngine()
    yield pob
    pob.close()
    if enabled:
        faulthandler.enable()


def test_every_beast_mod_line_parses_whole(engine):
    texts = sorted({t for t, _, _ in models.BEAST_STAT_LINES.values()}
                   | {t for p, m, _ in models.BEAST_AURA_LINES.values() for t in (*p, *m)}
                   | set(models.BEAST_TEXT_LINES.values()) | {models.BEAST_FAR_SHOT_LINE})  # (BEAST2; BEAST3)
    results = engine.call("parseLines", lines=texts)["results"]
    assert [r["line"] for r in results if not r["supported"]] == []
    minion = [r for r in results if r["line"].startswith("Minions")]
    assert minion and all(p["name"] == "MinionModifier" for r in minion for p in r["parsed"])
