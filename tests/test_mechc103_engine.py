"""MECHC103 (R10): the bridge's parse fallbacks through a real PoB engine's modifier parser (parseLines). Boots one engine."""
from __future__ import annotations

import faulthandler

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


def test_corona_of_the_red_suns_leech_against_ignited_enemies_parses(engine):
    """1.0.0 line 394 (probe POE2T14502: PoB left the line unparsed): Leech N% of Physical Attack Damage as Life against
    Ignited Enemies -> PhysicalDamageLifeLeech BASE N on Attacks, under the enemy's Ignited condition."""
    lines = ["Leech 15% of Physical Attack Damage as Life against Ignited Enemies",
             "Life Leech Recovers based on Fire Damage as well as Physical Damage"]
    leech, fire = engine.call("parseLines", lines=lines)["results"]
    assert leech["supported"], leech
    (mod,) = leech["parsed"]
    assert (mod["name"], mod["type"], mod["value"]) == ("PhysicalDamageLifeLeech", "BASE", 15)
    assert "Ignited" in str(mod["tags"])
    assert fire["supported"] and fire["parsed"][0]["name"] == "LifeLeechBasedOnFireDamage"
