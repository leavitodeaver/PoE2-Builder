"""MECHC88: a charm's own trigger is read with its own slot off (flasks.OWN_OFF's note; SEARCH57's 2b75d For Utopia flip,
MECHC87's POE2T0897 / 0898; the manager's fixed-point ruling)."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from builder.search import flasks

UTOPIA = chr(10).join(["Rarity: Unique", "For Utopia", "Stone Charm", "Item Level: 82", "Implicits: 1",
                       "Used when you become Stunned", "Defend with 200% of Armour during effect"])
RUBY = chr(10).join(["Rarity: Normal", "Ruby Charm", "Item Level: 82", "Implicits: 1",
                     "Used when you take Fire damage from a Hit"])
GOLDEN = chr(10).join(["Rarity: Normal", "Golden Charm", "Item Level: 82", "Implicits: 1",
                       "Used when you kill a Rare or Unique Enemy"])
STONE = {"kind": "Charm", "duration": 3, "chargesUsed": 20, "chargesMax": 40}


def test_the_trigger_is_read_from_the_charms_own_off_reading():
    off = replace(flasks.Charges(), stuns=0.033, stuns_how="the boss's Light Stuns")
    on = replace(flasks.Charges(), stuns=0.0, stuns_how="immune", own_off=((UTOPIA, off),))
    rate, how = flasks.trigger_rate(UTOPIA, on)
    assert rate == pytest.approx(0.033) and "own effect down" in how and "R87-2" in how
    assert flasks.trigger_rate(UTOPIA, replace(on, own_off=()))[0] == 0.0  # (the old live reading: none)
    other = UTOPIA.replace("For Utopia", "Other")
    assert flasks.trigger_rate(other, on)[0] == 0.0  # (another item: the live reading)


def test_its_uptime_is_one_state_whether_its_slot_is_on_or_off():
    """The fixed point: the slot-on Charges (its own effect lowering its trigger) gives the uptime the slot-off one does."""
    base = replace(flasks.Charges(), charm=10.0)
    off = replace(base, stuns=0.05, stuns_how="off")
    on = replace(base, stuns=0.004, stuns_how="on", own_off=((UTOPIA, off),))
    assert flasks.uptime(STONE, on, None, UTOPIA) == pytest.approx(flasks.uptime(STONE, off, None, UTOPIA))
    # (MECHC89: flasks.WASTED's note: the Stuns during its own 3 s are wasted, r d / (1 + r d); was 0.15 = 0.05/s x 3 s)
    assert flasks.uptime(STONE, on, None, UTOPIA) == pytest.approx(0.15 / 1.15)
    assert flasks.uptime(STONE, replace(on, own_off=()), None, UTOPIA) == pytest.approx(0.012 / 1.012)  # (the low state)
    assert flasks.uses_per_second(STONE, on, UTOPIA, None)[0] == pytest.approx(0.05 / 1.15)


class Fake:
    def __init__(self):
        self.commits = 1
        self.asked = []
        self.equipped = {"Charm 1": SimpleNamespace(name="For Utopia", raw=UTOPIA),
                         "Charm 2": SimpleNamespace(name="Ruby Charm", raw=RUBY),
                         "Charm 3": SimpleNamespace(name="Golden Charm", raw=GOLDEN)}

    def call(self, method, **kw):
        assert method == "chargeGainSlotOff"
        self.asked.append(kw["slot"])
        return {"enemySkillTime": 2.0, "stunThreshold": 500.0, "stunAvoid": 0.0}


def test_own_off_reads_switched_on_hit_triggered_charms_once_a_commit():
    build = Fake()
    data = {"active": {"Charm 1": True, "Charm 2": False, "Charm 3": True}}
    gain = flasks.own_off_readings(build, flasks.Charges(), data, 0.0, None, ())
    assert build.asked == ["Charm 1"]  # (Ruby is off: the live reading is its own; Golden waits for a kill)
    assert [raw for raw, _ in gain.own_off] == [UTOPIA]
    flasks.own_off_readings(build, flasks.Charges(), data, 0.0, None, ())
    assert build.asked == ["Charm 1"]  # (the same commit and inputs: kept)
    build.commits = 2
    flasks.own_off_readings(build, flasks.Charges(), data, 0.0, None, ())
    assert build.asked == ["Charm 1", "Charm 1"]
    flasks.own_off_readings(build, flasks.Charges(), {**data, "stunThreshold": 9.0}, 0.0, None, ())
    assert len(build.asked) == 3  # (the live hit inputs moved without a commit: read afresh)
    assert flasks.own_off_readings(build, flasks.Charges(), {"active": {}}, 0.0, None, ()).own_off == ()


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


def test_the_bridge_reads_a_charm_slot_off_and_puts_it_back(engine):
    """(real PoB) bridge.chargeGainSlotOff: For Utopia on makes PoB's Stun avoidance 100 and its Defend with 200% of Armour
    shrinks the Physical hits; the slot-off reading has neither, and the build is as it was afterwards."""
    from test_engine_models import spark_with  # (tests/ is on sys.path under pytest)

    build = spark_with(engine, []).build
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Plate Belt", "Item Level: 82", "Implicits: 1", "+1000 to Armour",
                         "Has 3 Charm Slot"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    bare = build.call("chargeGain")
    build.call("equip", slot="Charm 1", raw=UTOPIA, active=True, fields=[])
    build.equipped["Charm 1"] = SimpleNamespace(name="For Utopia", raw=UTOPIA)
    on = build.call("chargeGain")
    off = build.call("chargeGainSlotOff", slot="Charm 1")
    after = build.call("chargeGain")
    assert on["active"]["Charm 1"] is True and off["active"]["Charm 1"] is False and after["active"]["Charm 1"] is True
    assert on["stunAvoid"] == pytest.approx(100) and off["stunAvoid"] == pytest.approx(bare["stunAvoid"])
    assert off["takenByType"]["Physical"] > on["takenByType"]["Physical"]  # (its 200% Armour gone)
    assert off["takenByType"]["Physical"] == pytest.approx(bare["takenByType"]["Physical"])
    assert after["takenByType"] == on["takenByType"] and after["stunAvoid"] == on["stunAvoid"]
    gain_on = flasks.Charges.of(build)
    assert [raw for raw, _ in gain_on.own_off] == [UTOPIA]
    rate_on, how = flasks.trigger_rate(UTOPIA, gain_on)
    build.call("equip", slot="Charm 1", raw=UTOPIA, active=False, fields=[])
    rate_off, _ = flasks.trigger_rate(UTOPIA, flasks.Charges.of(build))
    assert rate_on == pytest.approx(rate_off) and "own effect down" in how
