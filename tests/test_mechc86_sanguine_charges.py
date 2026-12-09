"""MECHC86: Sanguine Tides' Life Flask charges from Life spent reach the Life flask, past what its own buff consumes
(flasks.SPENT_LIFE_CHARGES' note; the manager's 2 Dec 12:29 ruling 3)."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from builder.search import flasks

LINES = ["Flasks do not recover Life", "Gain 1 Life Flask Charge per 2% Life spent",
         "On Hitting an Enemy while a Life Flask is at full Charges, 40% of its Charges are consumed",
         "Gain 1% of damage as Physical damage for 5 seconds per Charge consumed this way"]
WARRIOR = {"kind": "Flask", "chargesMax": 75, "chargesUsed": 10, "duration": 7.3, "lifeTotal": 873}


@pytest.fixture(autouse=True)
def _rules_05(monkeypatch):
    """(MECHC103, R10) the 0.5 node: its Life-spent charges are off under 1.0 (flasks.SANGUINE_10's note)."""
    monkeypatch.setenv("POE2_RULES", "0.5")


class Fake:
    equipped = {"Flask 1": SimpleNamespace(name="Blood of the Warrior", raw="r1")}

    def call(self, method, **kw):
        assert method == "flaskData"
        return {"results": [WARRIOR]}


def test_the_charges_from_life_spent_and_the_buffs_need_are_the_builds_own():
    # 400 Life/s of 2,000 Life = 20% a second: 10 charges a second; the buff needs 40% x 75 = 30 charges each 5 s: 6/s
    made, need, how = flasks.spent_life_charges(Fake(), LINES, {"life": 2000.0, "lifeCost": 400.0})
    assert made == pytest.approx(10.0) and need == pytest.approx(6.0)
    assert "Sanguine Tides" in how and "the rest drunk" in how
    assert flasks.spent_life_charges(Fake(), LINES[:1], {"life": 2000.0, "lifeCost": 400.0}) is None  # (no line)
    assert flasks.spent_life_charges(Fake(), LINES, {"life": 2000.0, "lifeCost": 0.0})[0] == 0.0  # (no Life spent)


def test_only_the_surplus_over_the_buff_reaches_the_life_flask():
    gain = replace(flasks.Charges(), spent_charges=10.0, spent_need=6.0)
    assert flasks.charges_per_second(WARRIOR, gain, "Life") == pytest.approx(4.0)
    assert flasks.charges_per_second(WARRIOR, replace(gain, flask_gain_inc=50.0), "Life") == pytest.approx(9.0)
    assert flasks.charges_per_second(WARRIOR, replace(gain, spent_charges=5.0), "Life") == 0.0  # (all to the buff)
    assert flasks.charges_per_second({**WARRIOR, "manaTotal": 100}, gain, "Mana") == 0.0  # (Life flasks only)


def test_a_stun_charm_reads_the_stuns_without_its_own_immunity():
    """(MECHC86; SEARCH55's 67daeb5342 Sunburst Stone Charm: with its slot on, PoB's "Cannot be Stunned" made the Stun
    rate 0, so its own trigger read none, a flip between syncs) flasks.trigger_rate reads Charges.charm_stuns."""
    gain = replace(flasks.Charges(), stuns=0.0, stuns_how="immune", charm_stuns=(0.4, "two a 5 s"))
    rate, how = flasks.trigger_rate("Used when you become Stunned", gain)
    assert rate == pytest.approx(0.4) and "without your charms' Stun immunity" in how
    rate, _ = flasks.trigger_rate("Used when you become Stunned", replace(gain, charm_stuns=None, stuns=0.2))
    assert rate == pytest.approx(0.2)


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_bridge_reads_stun_avoidance_without_a_stone_charms_immunity(engine):
    """(real PoB) bridge.stunAvoidWithoutCharms: PoB's StunAvoidChance with no charm on; with a Stone Charm ("Cannot be
    Stunned") on, PoB reads 100 and the charm-free reading stays the build's own."""
    from test_engine_models import spark_with  # (tests/ is on sys.path under pytest)

    build = spark_with(engine, []).build
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Plate Belt", "Item Level: 82", "Implicits: 2", "+160 to Armour",
                         "Has 3 Charm Slot"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    bare = build.call("chargeGain")
    assert bare["stunAvoidNoCharm"] == pytest.approx(bare["stunAvoid"]) and bare["stunAvoid"] < 100
    stone = chr(10).join(["Rarity: Normal", "Stone Charm", "Item Level: 82", "Implicits: 1", "Used when you become Stunned"])
    build.call("equip", slot="Charm 1", raw=stone, active=True, fields=[])
    on = build.call("chargeGain")
    assert on["active"]["Charm 1"] is True and on["stunAvoid"] == pytest.approx(100)
    assert on["stunAvoidNoCharm"] == pytest.approx(bare["stunAvoid"])
