"""RAMP14 (real PoB; coverage, the behaviour slice shared): the bridge's useRates gives the Pustule skills'
growth / expiry / radius stats by gem level (models.pustule_growth_model reads them). Needs the game-data dump."""
from __future__ import annotations

import faulthandler

import pytest


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()



def test_toxic_growth_gives_its_pustule_growth_stats(engine):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Toxic Growth 20/20 1", main=True)
    group = next(g for g in engine.call("groups")["groups"] if g["main"])
    engine.call("setGroup", index=group["index"], mainActiveSkill=1, statSet=2)  # (the Explosion)
    rate = engine.call("useRates", indices=[group["index"]], actives=[1])["rates"][0]
    print("Toxic Growth rate:", rate)
    assert rate["storedPoisonPerPercent"] == 969, rate
    assert rate["pustuleGrowPerMinute"] == 11650 and rate["pustuleExpirePer"] == 466, rate
    assert rate["pustuleRadiusPer"] == 9691 and rate["pustuleRadiusMax"] == 15, rate
