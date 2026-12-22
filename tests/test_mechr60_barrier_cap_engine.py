"""(MECHR60; real PoB; 1.0.0 line 632) Sorcery Ward's Barrier holds at most 5,000 under the 1.0 data: 30% of Armour +
Evasion below the cap, the cap above it. PoB's own map has no maximum (12,000 at 40,000: an OVERCOUNT of survival)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData

FIELDS = ["Armour", "Evasion", "sharedElementalAegis", "sharedAegis"]
RITUALS, ABLUTION = 38601, 6935  # Obsessive Rituals (Grants Skill: Sorcery Ward), Ceremonial Ablution


@pytest.fixture(scope="module")
def real():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob import data10
    from builder.pob.engine import PobEngine

    if not data10.active():
        pytest.skip("no 1.0 PoB data")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    engine = PobEngine()
    engine.call("newBuild")
    engine.call("setLevel", level=95)
    engine.call("setClass", className="Mercenary", ascendancy="Witchhunter")
    engine.call("addSkillGroup", text="Boneshatter 20/0 1", main=True, fullDPS=True)
    engine.call("allocate", add=[RITUALS])
    yield engine
    if enabled:
        faulthandler.enable()


def _barrier(real, armour):
    mods = [{"kind": "Raw", "name": "Armour", "type": "BASE", "value": armour}]
    return real.call("setAssumptions", mods=mods, fields=FIELDS)["stats"]


def test_the_cap_is_on_both_of_pobs_modifiers(real):
    probe = "return tostring(BRIDGE_DATA10 and BRIDGE_DATA10.barrierCap)"
    assert bytes(real.lua.run(probe, "mechr60_cap")[0]).decode().split(".")[0] == "5000"


def test_thirty_percent_below_the_cap_and_5000_above(real):
    low = _barrier(real, 2000)
    total = low["Armour"] + low["Evasion"]
    print("low", low)
    assert 0 < 0.3 * total < 5000
    assert low["sharedElementalAegis"] == pytest.approx(0.3 * total, rel=0.01)
    high = _barrier(real, 200000)
    print("high", high)
    assert 0.3 * (high["Armour"] + high["Evasion"]) > 5000
    assert high["sharedElementalAegis"] == 5000


def test_ceremonial_ablutions_every_type_barrier_too(real):
    real.call("allocate", add=[ABLUTION])
    high = _barrier(real, 200000)
    print("ablution", high)
    assert high["sharedAegis"] == 5000
