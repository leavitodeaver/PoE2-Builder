"""MECHD20 (real PoB): a melee main is charged its time out of reach after the boss's away moves; a ranged one isn't."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

LABEL = "Catching up to a boss that moved away (melee)"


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


def _search(engine, main: str) -> Search:
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle_still()
    return search


def test_a_melee_main_is_charged_the_catch_up(engine):
    search = _search(engine, "Rolling Slam")
    note = next(n for n in search.assumptions.active if n["label"].startswith(LABEL))
    print("PROBE", note)
    assert note["entry"] == models.MELEE_CATCH_ENTRY and note["value"].endswith("of the main's time")
    mod = next(m for m in search.assumptions.mods if m.get(models.PLAYER_TIME_KEY) == models.MELEE_CATCH_KEY)
    assert mod["skill"] == "Rolling Slam" and -5 < mod["scale"] < 0


def test_a_ranged_main_is_not(engine):
    search = _search(engine, "Lightning Arrow")
    assert not any(n["label"].startswith(LABEL) for n in search.assumptions.active)
