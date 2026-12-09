"""ITEMS1 (real PoB; 1.0.0 line 558, MECHC103's FOR): under 1.0 a build has Charm 4-6 slots and PoB counts up to 6 charms
(bridge.lua BRIDGE_R10.installCharmCap / addCharmSlots); 0.5: Charm 1-3 and a cap of 3."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData

BELT = "\n".join(["Rarity: RARE", "Charm Test", "Heavy Belt", "Implicits: 1", "Has 3 Charm Slot", "+2 Charm Slots"])
CHARM = "\n".join(["Rarity: NORMAL", "Amethyst Charm"])


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _run(engine, rules, monkeypatch):
    if rules == "0.5":
        monkeypatch.setenv("POE2_RULES", "0.5")
    else:
        monkeypatch.delenv("POE2_RULES", raising=False)
    fork = getattr(engine, "fork", None)  # (a ReplayEngine: the real PobEngine under it, live)
    if fork:
        fork(live=True)
    real = getattr(engine, "_engine", None) or engine
    real.call("newBuild")
    probe = ('return tostring(build.itemsTab.slots["Charm 6"] ~= nil) .. " " .. '
             'tostring(type(BRIDGE_R10.charmCapPerform) == "function")')
    # (TRAIN 171: the patched perform is installed; once the bridge's installDerived has run (any earlier test on this
    # engine), calcs.perform is its wrapper around the patched one, so identity isn't asked: the counts below are)
    slots, patched = bytes(real.lua.run(probe, "charms10")[0]).decode().split(" ")
    real.call("equip", slot="Belt", raw=BELT)
    empty = []
    for i in (1, 2, 3, 4):
        if i == 4 and slots != "true":
            break
        out = real.call("equip", slot=f"Charm {i}", raw=CHARM, active=True, fields=["EmptyCharms"])
        empty.append(out["stats"].get("EmptyCharms"))
    print(rules, slots, patched, empty)
    return slots, patched, empty


def test_10_six_charm_slots(engine, monkeypatch):
    slots, patched, empty = _run(engine, "1.0", monkeypatch)
    assert slots == "true" and patched == "true"
    # the belt's limit (3 + 2 = 5, under the cap of 6): each charm takes one, the 4th too
    assert empty == [4, 3, 2, 1]


def test_05_three(engine, monkeypatch):
    slots, patched, empty = _run(engine, "0.5", monkeypatch)
    assert slots == "false" and patched == "true"  # (the patched perform reads 3 under 0.5)
    assert empty == [2, 1, 0]


def test_charm_slots(monkeypatch):
    from builder.search import items10

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert items10.charm_slots()[-1] == "Charm 6"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.charm_slots() == ["Charm 1", "Charm 2", "Charm 3"]


def test_charm_slots_follow_the_rules(monkeypatch):
    """(the manager 22:05) flasks.CHARM_SLOTS reads the rules at each use: slices, index and membership too."""
    from builder.search import flasks

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert list(flasks.CHARM_SLOTS) == [f"Charm {i}" for i in range(1, 7)]
    assert flasks.CHARM_SLOTS[:4][-1] == "Charm 4" and flasks.CHARM_SLOTS.index("Charm 5") == 4
    assert "Charm 6" in flasks.CHARM_SLOTS and [*{"Flask 1": 0}, *flasks.CHARM_SLOTS][-1] == "Charm 6"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert list(flasks.CHARM_SLOTS) == ["Charm 1", "Charm 2", "Charm 3"] and "Charm 4" not in flasks.CHARM_SLOTS


def test_10_a_fourth_charm_is_scored_by_its_own_uptime(engine, monkeypatch):
    """Under 1.0 Charm 4 within the belt's limit is switched on or off by its own charges / uptime (Gear.sync_flasks
    over CHARM_SLOTS, Gear.counts), exactly as Charm 1: with no charge gain both go off (never always on)."""
    from types import SimpleNamespace

    from builder.search import flasks, gear as gear_mod

    monkeypatch.delenv("POE2_RULES", raising=False)
    fork = getattr(engine, "fork", None)
    if fork:
        fork(live=True)
    real = getattr(engine, "_engine", None) or engine
    real.call("newBuild")
    real.call("equip", slot="Belt", raw=BELT)
    for slot in ("Charm 1", "Charm 4"):
        real.call("equip", slot=slot, raw=CHARM, active=True)
    data = real.call("chargeGain")
    assert data["charmLimit"] == 5 and data["active"].get("Charm 4") is True
    info = real.call("flaskData", raws=[CHARM])["results"][0]
    for gain, on in ((0.0, False), (50.0, True)):
        equips = []
        build = SimpleNamespace(equipped={s: SimpleNamespace(raw=CHARM, name="Amethyst Charm") for s in ("Charm 1", "Charm 4")},
                                call=lambda method, **kw: data, extra_stats={}, refresh=lambda: None,
                                equip=lambda slot, option, active: equips.append((slot, active)))
        g = object.__new__(gear_mod.Gear)
        g.build, g.enforce_restrictions, g.flask_info = build, lambda: None, lambda raws: [info for _ in raws]
        charges = flasks.Charges(charm=gain, charm_limit=5)
        monkeypatch.setattr(gear_mod.Charges, "of", classmethod(lambda cls, b: charges))
        g.sync_flasks()
        share1, share4 = g.share("Charm 1", info, CHARM), g.share("Charm 4", info, CHARM)
        print("charm gain", gain, "uptime", share1, share4, "switched", equips)
        assert share1 == share4
        assert g.counts("Charm 4", info, CHARM) is on and g.counts("Charm 1", info, CHARM) is on
        assert sorted(equips) == ([] if on else [("Charm 1", False), ("Charm 4", False)])
