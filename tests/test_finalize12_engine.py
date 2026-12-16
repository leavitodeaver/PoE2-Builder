"""FINALIZE12 on real PoB (AUDIT96's NIT A67-314): bridge.configPlaceholders names the config inputs a loaded code
carried as PoB Placeholders (an input at PoB's own default), so the reload check restores those and names any other
input the code lost as a real difference."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
from builder.search.context import Context, make_payload


@pytest.fixture(scope="module")
def ctx():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    return Context(make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], require=Choices())))


@pytest.fixture(scope="module")
def engine(ctx):
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_reloaded_code_names_its_placeholder_inputs(ctx, engine):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0]
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_config({"enemyDistance": 20})  # (PoB's own default: exported as a Placeholder, SEARCH33)
    xml = build.call("exportXml")["xml"]
    build.call("loadXml", xml=xml)
    assert "enemyDistance" in build.call("configPlaceholders")["names"]
    assert build.call("getConfig")["input"].get("enemyDistance") != 20  # (loads as unset: the reload's artifact)
    build.set_config({"enemyDistance": 50})  # (not PoB's default: exported as an Input, carried)
    xml = build.call("exportXml")["xml"]
    build.call("loadXml", xml=xml)
    assert build.call("getConfig")["input"].get("enemyDistance") == 50
    assert "enemyDistance" not in build.call("configPlaceholders")["names"]
