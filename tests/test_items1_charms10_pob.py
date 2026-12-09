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
             'tostring(require("Modules.CalcBase").perform == BRIDGE_R10.charmCapPerform)')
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
