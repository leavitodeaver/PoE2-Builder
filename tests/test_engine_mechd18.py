"""MECHD18 (real PoB): the Tornado's Slow and Bitter Dead's rune Slow reach a real build's assumption notes."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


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


def _settled(engine, main: str) -> Search:
    payload = make_payload(BuildRequest(main_skill=main))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle_still()
    return search


def test_a_tornado_main_slows_the_boss(engine):
    search = _settled(engine, "Tornado")
    note = next(n for n in search.assumptions.active if n["label"].startswith("Tornado: the boss Slowed"))
    print("PROBE", note)
    assert note["value"] == "-15% movement speed"


def test_bitter_dead_reports_its_rune_slow(engine):
    search = _settled(engine, "Bitter Dead")
    note = next(n for n in search.assumptions.active if n["label"].startswith("Bitter Dead's rune Slows the boss"))
    print("PROBE", note)
    assert "runes a second" in note["basis"]
