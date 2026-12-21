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
    assert build.call("getConfig")["input"].get("enemyDistance") is None  # (loads as unset: the reload's artifact)
    # (POE2T28107: PoB keeps a placeholder for many inputs whatever the code carried; its VALUE is PoB's default, which
    # the reload check compares with the lost input's value)
    assert build.call("configPlaceholders")["values"].get("enemyDistance") == 20
    build.set_config({"enemyDistance": 50})  # (not PoB's default: exported as an Input, carried)
    xml = build.call("exportXml")["xml"]
    build.call("loadXml", xml=xml)
    assert build.call("getConfig")["input"].get("enemyDistance") == 50  # (carried: nothing to restore)


def test_support_reservation_reads_pobs_flat_spirit_and_attribute_requirements(ctx, engine):
    # (round 3 (2), POE2T28108's trace: the -8.75 trials were Int supports past the build's Int; Mysticism I's flat
    # Spirit 15 the only Spirit wall there. Gems._reservation_adders reads both from bridge.supportReservation)
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0]
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    out = search.build.call("supportReservation", names=["Mysticism I", "Boundless Energy I", "Energy Retention",
                                                   "Bloodthirst"])["supports"]
    assert float(out["Mysticism I"]["spiritFlat"]) > 0
    # (POE2T28109: a support's own requirement reads 0 in PoB; the wall is CalcSetup's "Support Gems" total, 5 per
    # socketed support of the colour: with one more blue, (blue count + 1) x 5 Int; Bloodthirst is red: Str)
    blue = out["Boundless Energy I"]["reqInt"]
    assert blue >= 5 and blue % 5 == 0 and out["Energy Retention"]["reqInt"] == blue
    assert out["Bloodthirst"]["reqInt"] == 0 and out["Bloodthirst"]["reqStr"] >= 5
    for v in out.values():
        assert {"reqStr", "reqDex", "reqInt", "spiritFlat", "multiplier", "color", "reservation"} <= set(v)
    # (SEARCHB41 row 3) the support's own Reservation Multiplier, apart from its Cost Multiplier: Durability I carries
    # reservationMultiplier 10 in the 1.0 data (poe2db: "Reservation Multiplier: 110%"); Boundless Energy I none
    more = search.build.call("supportReservation", names=["Durability I"])["supports"]
    assert float(more["Durability I"]["reservation"]) == 10 and float(out["Boundless Energy I"]["reservation"]) == 0
