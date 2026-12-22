"""(MECHR60, FRESH_AUDIT C7; real PoB) An Abyssal Lich with Umbral Well (node 26085) and each Skeletal gem: PoB's own
calculation holds the 1.0 buff x the gem's count, a Reaver gives no speed (the OVERCOUNT: 20% each), a Frost Mage gives
extra Cold damage, and 0.5's rules keep PoB's own buffs."""
from __future__ import annotations

import faulthandler
import json

import pytest

from builder.data import GameData

WELL_NODE = 26085  # Necromantic Conduit; Umbral Well for the Abyssal Lich
COUNT = 3
WANT = {"Skeletal Warrior": ("BlockChance", "INC", 10), "Skeletal Sniper": ("PierceChance", "BASE", 25),
        "Skeletal Cleric": ("EnergyShield", "INC", 15), "Skeletal Arsonist": ("AilmentMagnitude", "INC", 20),
        "Skeletal Storm Mage": ("ManaRegen", "INC", 20), "Skeletal Frost Mage": ("DamageGainAsCold", "BASE", 10),
        "Skeletal Brute": ("EnemyImmobilisationBuildup", "INC", 25), "Skeletal Reaver": ("ImpaleEffect", "INC", 20)}
FIELDS = ["TotalDPS", "Speed"]
MODS = """
local out, dkjson = { }, require("dkjson")
local list = build.calcsTab.mainEnv.player.modDB.mods
for name, mods in pairs(list) do
  for _, mod in ipairs(mods) do
    if tostring(mod.source):find("Umbral Well", 1, true) and mod.name ~= "UmbralWell" then
      out[#out + 1] = { mod.name, mod.type, mod.value, mod.keywordFlags or 0 }
    end
  end
end
return dkjson.encode({ mods = out, count = #out })
"""


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _lich(engine, monkeypatch, rules):
    if rules == "0.5":
        monkeypatch.setenv("POE2_RULES", "0.5")
    else:
        monkeypatch.delenv("POE2_RULES", raising=False)
    fork = getattr(engine, "fork", None)  # (a ReplayEngine: the real PobEngine under it, live)
    if fork:
        fork(live=True)
    real = getattr(engine, "_engine", None) or engine
    real.call("newBuild")
    real.call("setLevel", level=95)
    real.call("setClass", className="Witch", ascendancy="Abyssal Lich")
    real.call("addSkillGroup", text="Spark 20/0 1", main=True, fullDPS=True)
    return real


def _souls(real):
    found = json.loads(bytes(real.lua.run(MODS, "mechr60")[0]).decode())
    return sorted(tuple(m) for m in found["mods"]) if found["count"] else []


def _with(real, gem):
    """the build's stats and Umbral Well mods with COUNT minions of `gem` summoned (its group removed after)."""
    real.call("setGroup", gems=[{"name": gem, "support": False, "level": 20, "quality": 0, "enabled": True}])
    index = len(real.call("groups")["groups"])  # (a new group goes last)
    stats = real.call("setGemCount", group=index, gem=1, count=COUNT, fields=FIELDS)["stats"]
    souls = _souls(real)
    real.call("setGroup", index=index, gems=[], enabled=False)
    return stats, souls


def test_each_soul_gives_its_1_0_buff(engine, monkeypatch):
    real = _lich(engine, monkeypatch, "1.0")
    none, souls = _with(real, "Skeletal Reaver")
    assert souls == []  # without Umbral Well a Skeletal gem's minions stay minions
    real.call("allocate", add=[WELL_NODE])
    base = real.call("stats", fields=FIELDS)
    for gem, (stat, kind, size) in WANT.items():
        stats, souls = _with(real, gem)
        print(f"{gem}: {souls} DPS {base['TotalDPS']:.1f} -> {stats['TotalDPS']:.1f}, speed {base['Speed']:.3f} -> "
              f"{stats['Speed']:.3f}")
        assert [(s[0], s[1], s[2]) for s in souls] == [(stat, kind, size * COUNT)], gem
        assert stats["Speed"] == pytest.approx(base["Speed"], rel=1e-6), gem
        if gem == "Skeletal Frost Mage":
            assert stats["TotalDPS"] > 1.05 * base["TotalDPS"]
        else:
            assert stats["TotalDPS"] == pytest.approx(base["TotalDPS"], rel=1e-3), gem


def test_0_5_keeps_pobs_own_buffs(engine, monkeypatch):
    real = _lich(engine, monkeypatch, "0.5")
    real.call("allocate", add=[WELL_NODE])
    _, souls = _with(real, "Skeletal Reaver")
    assert {s[0] for s in souls} == {"Speed", "WarcrySpeed", "TotemPlacementSpeed", "ReloadSpeed"}
