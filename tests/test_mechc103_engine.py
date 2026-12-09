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


def test_biting_gale_deflect_share_blends_pobs_deflect_chance(engine):
    """1.0.0 line 279: the bridge's installBitingGaleDeflect: with MECHC103_DEFLECT_ALL_SHARE 50 PoB's DeflectChance is
    50% + half its own; 100: every hit; none: PoB's own."""
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.request.schema import BuildRequest
    from builder.search import models, recovery
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Titan"]))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    rating = [models.line("+2000 to Deflection Rating", 1.0)]
    own = build.call("setAssumptions", mods=rating, fields=["DeflectChance"])["stats"]["DeflectChance"]
    half = build.call("setAssumptions", mods=rating + [models.raw_mod(recovery.DEFLECT_ALL_SHARE, "BASE", 50.0)],
                      fields=["DeflectChance"])["stats"]["DeflectChance"]
    full = build.call("setAssumptions", mods=rating + [models.raw_mod(recovery.DEFLECT_ALL_SHARE, "BASE", 100.0)],
                      fields=["DeflectChance"])["stats"]["DeflectChance"]
    print(own, half, full)
    assert 0 < own < 95
    assert half == pytest.approx(50 + own / 2, abs=0.6)
    assert full == pytest.approx(100.0)
    back = build.call("setAssumptions", mods=rating, fields=["DeflectChance"])["stats"]["DeflectChance"]
    assert back == pytest.approx(own)
