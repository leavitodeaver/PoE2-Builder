"""POBAFIX1: PoB-audit fixes in parked lanes' code, through a real engine."""
from __future__ import annotations

import faulthandler

import pytest

PLAIN_LIFE = "Rarity: NORMAL\nGargantuan Life Flask"
BLOOD = ("Rarity: UNIQUE\nBlood of the Warrior\nGargantuan Life Flask\n90% less Life Recovered\n"
         "Effect is not removed when Unreserved Life is Filled\n20% of Damage taken during effect Recouped as Life\n"
         "Gain 4 Rage when Hit by an Enemy during effect\nNo Inherent loss of Rage during effect\n30% increased Duration")


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_blood_of_the_warrior_recovers_a_tenth(engine):
    """Rank 689: the flask's own "90% less Life Recovered" (FlaskRecovery MORE -90, unread by PoB's Item.lua) scales the
    lifeTotal every reader of ours takes from bridge.flaskData."""
    plain, blood = engine.call("flaskData", raws=[PLAIN_LIFE, BLOOD])["results"]
    assert plain["lifeTotal"] > 0
    assert blood["recoveryMore"] == pytest.approx(0.1)
    assert blood["lifeTotal"] == pytest.approx(plain["lifeTotal"] * 0.1)
    assert plain.get("recoveryMore", 1) == pytest.approx(1)
