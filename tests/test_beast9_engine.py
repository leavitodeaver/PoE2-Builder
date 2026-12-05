"""BEAST9 on real PoB: the minion line arctic_howl_ally_freeze gives PoB parses whole into a MinionModifier of
EnemyFreezeBuildup (ModParser "freeze buildup"; "minions have")."""
import faulthandler
import json

import pytest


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


def test_the_ally_freeze_line_parses_into_a_minion_freeze_buildup(engine):
    results = engine.call("parseLines", lines=["Minions have 1% increased Freeze Buildup"])["results"]
    assert results[0]["supported"], results
    parsed = results[0]["parsed"]
    assert [p["name"] for p in parsed] == ["MinionModifier"]
    assert "EnemyFreezeBuildup" in json.dumps(parsed) and '"INC"' in json.dumps(parsed), parsed
