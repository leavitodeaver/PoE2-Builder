"""PERF188 row 3 (POE2T35432, THE USER's reference build: chargeGainSlotOff took 137 s of 5 settles' 276 s): the charm
slots one reading needs off go to the bridge in ONE call, bridge.chargeGainSlotsOff (n + 1 recalculations, not 2n),
each read with only its own slot off, as one chargeGainSlotOff call each gives."""
from types import SimpleNamespace

import pytest

from builder.search import flasks
from tests.test_mechc88_charm_own_off import RUBY, UTOPIA, engine  # noqa: F401 (the real-PoB fixture)


class Fake:
    def __init__(self):
        self.commits, self.asked = 1, []
        self.equipped = {"Charm 1": SimpleNamespace(name="For Utopia", raw=UTOPIA),
                         "Charm 2": SimpleNamespace(name="Ruby Charm", raw=RUBY)}

    def call(self, method, **kw):
        self.asked.append((method, kw.get("slot") or tuple(kw.get("slots") or ())))
        one = lambda slot: {"enemySkillTime": 2.0, "stunThreshold": 500.0 + len(slot), "stunAvoid": 0.0}  # noqa: E731
        if method == "chargeGainSlotsOff":
            return {"readings": [one(s) for s in kw["slots"]]}
        return one(kw["slot"])


DATA = {"active": {"Charm 1": True, "Charm 2": True}}


def test_two_triggered_charms_are_read_in_one_call_and_kept_a_commit():
    build = Fake()
    gain = flasks.own_off_readings(build, flasks.Charges(), DATA, 0.0, None, ())
    assert build.asked == [("chargeGainSlotsOff", ("Charm 1", "Charm 2"))]
    assert [raw for raw, _ in gain.own_off] == [UTOPIA, RUBY]
    flasks.own_off_readings(build, flasks.Charges(), DATA, 0.0, None, ())
    assert len(build.asked) == 1  # (the same commit and inputs: kept, as before)


def test_the_switch_off_reads_one_slot_a_call(monkeypatch):
    monkeypatch.setattr(flasks, "SLOTS_OFF_BATCH", False)
    build = Fake()
    batched = Fake()
    monkeypatch.setattr(flasks, "SLOTS_OFF_BATCH", False)
    one = flasks.own_off_readings(build, flasks.Charges(), DATA, 0.0, None, ())
    assert build.asked == [("chargeGainSlotOff", "Charm 1"), ("chargeGainSlotOff", "Charm 2")]
    monkeypatch.setattr(flasks, "SLOTS_OFF_BATCH", True)
    both = flasks.own_off_readings(batched, flasks.Charges(), DATA, 0.0, None, ())
    assert one.own_off == both.own_off  # (the same readings either way)


def test_the_bridge_batch_reads_what_one_call_a_slot_reads(engine):  # noqa: F811
    """(real PoB) two hit-triggered charms on: each batched reading equals its own chargeGainSlotOff, and the build reads
    as before afterwards."""
    from test_engine_models import spark_with  # (tests/ is on sys.path under pytest)

    build = spark_with(engine, []).build
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Plate Belt", "Item Level: 82", "Implicits: 1", "+1000 to Armour",
                         "Has 3 Charm Slot"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    build.call("equip", slot="Charm 1", raw=UTOPIA, active=True, fields=[])
    build.call("equip", slot="Charm 2", raw=RUBY, active=True, fields=[])
    on = build.call("chargeGain")
    single = [build.call("chargeGainSlotOff", slot=s) for s in ("Charm 1", "Charm 2")]
    batch = build.call("chargeGainSlotsOff", slots=["Charm 1", "Charm 2"])["readings"]
    after = build.call("chargeGain")
    drop = lambda r: {k: v for k, v in r.items() if "time" not in k.lower() or k == "enemySkillTime"}  # noqa: E731
    assert [drop(r) for r in batch] == [drop(r) for r in single]
    assert batch[0]["active"]["Charm 1"] is False and batch[0]["active"]["Charm 2"] is True
    assert batch[1]["active"]["Charm 1"] is True and batch[1]["active"]["Charm 2"] is False
    assert drop(after) == drop(on)
    # (a slot not active reads as chargeGain does)
    build.call("equip", slot="Charm 2", raw=RUBY, active=False, fields=[])
    live = build.call("chargeGain")
    batch = build.call("chargeGainSlotsOff", slots=["Charm 2", "Charm 1"])["readings"]
    assert drop(batch[0]) == drop(live) and batch[1]["active"]["Charm 1"] is False
    assert drop(build.call("chargeGain")) == drop(live)
