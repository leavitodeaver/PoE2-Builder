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


RATE_AMULET = ("Rarity: RARE\nRate Charm\nGold Amulet\n30% increased Flask Life Recovery rate\n"
               "20% increased Flask Mana Recovery rate\n15% increased Life Recovery rate")
RATE_FLASK = "Rarity: MAGIC\nUltimate Life Flask\n50% increased Recovery rate"


def test_charge_gain_sends_the_flask_rates(engine):
    """Ranks 49 / 64 / 437 / 466 / 505 / 523: chargeGain sends the build's global flask and pool recovery rates; a
    flask's OWN local Recovery rate stays in its flaskData duration and never reaches the global sum (no double count)."""
    engine.call("equip", slot="Amulet", raw=None, fields=[])
    before = engine.call("chargeGain")
    engine.call("equip", slot="Amulet", raw=RATE_AMULET, fields=["Life"])
    engine.call("equip", slot="Flask 1", raw=RATE_FLASK, active=True, fields=[])
    after = engine.call("chargeGain")
    assert after["lifeFlaskRateInc"] - before["lifeFlaskRateInc"] == pytest.approx(30)
    assert after["manaFlaskRateInc"] - before["manaFlaskRateInc"] == pytest.approx(20)
    assert after["flaskRateInc"] == pytest.approx(before["flaskRateInc"])  # the flask's own 50% not leaked
    assert after["lifeRateMod"] == pytest.approx(before["lifeRateMod"] + 0.15)
    own = engine.call("flaskData", raws=[RATE_FLASK, PLAIN_LIFE.replace("Gargantuan", "Ultimate")])["results"]
    assert own[0]["duration"] == pytest.approx(own[1]["duration"] / 1.5, abs=0.05)
    engine.call("equip", slot="Flask 1", raw=None, active=False, fields=[])
    engine.call("equip", slot="Amulet", raw=None, fields=[])
