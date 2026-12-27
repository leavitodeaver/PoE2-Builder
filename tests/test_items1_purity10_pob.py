"""ITEMS1 (real PoB; 1.0.0 line 1752): under 1.0 the bridge reserves a Purity group's supports' Spirit
(bridge.lua installPurityCharge, BRIDGE_RULES10 from PobEngine.call); 0.5's control is test_search36's (charged nothing)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from tests.test_search36 import _search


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


def test_10_the_bridge_charges_a_purity_groups_supports(engine, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    search = _search(engine, True)
    build, gems = search.build, search.gems
    group = next(g for g in build.groups() if g["gems"] and g["gems"][0]["name"] == "Purity of Fire")
    assert gems.free_groups() == []
    spirit = build.call("stats", fields=["SpiritUnreserved"])["SpiritUnreserved"]
    kept = [{"name": x["name"], "level": x["level"], "quality": x["quality"]} for x in group["gems"]]
    build.set_group(index=group["index"], gems=kept + [{"name": "Vitality II"}, {"name": "Precision II"}])
    after = build.call("stats", fields=["SpiritUnreserved"])["SpiritUnreserved"]
    group = next(g for g in build.groups() if g["index"] == group["index"])
    cost = group["skills"][0]["extraSpirit"]
    print("1.0 SpiritUnreserved", spirit, "->", after, "supports' Spirit", cost)
    assert cost > 0 and after == spirit - cost
    # (E0: the live 1.0.1 data charges the group itself, multiplier 1: no zero-multiplier group left, so no note to give)
    assert group["skills"][0]["reservationMultiplier"] == 1 and gems.free_notes() == []
    # (RESEARCH101 R101-65) reservation efficiency acts on the supports' Spirit: 25% -> 60 / 1.25 = 48; the full-Spirit
    # reading is the note's other row
    amulet = "\n".join(["Rarity: RARE", "Efficiency Test", "Gold Amulet", "Implicits: 0",
                        "25% increased Spirit Reservation Efficiency"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    build.refresh()
    group = next(g for g in build.groups() if g["index"] == group["index"])
    less = build.call("stats", fields=["SpiritUnreserved"])["SpiritUnreserved"]
    print("1.0 with 25% efficiency: reserved", group["skills"][0].get("spiritReserved"), "unreserved", after, "->", less)
    assert less - after == cost - round(cost / 1.25)


def test_pobs_own_base_table_follows_the_rules(engine, monkeypatch):
    """(1.0.0 line 1438; the manager's 19:45) PoB's data.itemBases holds 1.0's base numbers. (E0: the live 1.0.1 data has
    them itself, so items10.BASE_OVERRIDES_10 changes nothing over it and switching the rules after the boot puts nothing
    of 0.5's back: the same numbers before, under 0.5's rules and after. Was: 0.5's 1.6 / 7 back under 0.5.)"""
    probe = 'return tostring(data.itemBases["Seaglass Spear"].weapon.AttackRateBase) .. " " .. ' \
            'tostring(data.itemBases["Seaglass Spear"].weapon.CritChanceBase)'
    fork = getattr(engine, "fork", None)  # (a ReplayEngine: probe the real PobEngine under it, live)
    if fork:
        fork(live=True)
    real = getattr(engine, "_engine", None) or engine
    try:
        monkeypatch.delenv("POE2_RULES", raising=False)
        real.sync_rules()
        assert [bytes(x) for x in real.lua.run(probe, "probe10")] == [b"1.55 7.5"]
        monkeypatch.setenv("POE2_RULES", "0.5")
        real.sync_rules()
        assert [bytes(x) for x in real.lua.run(probe, "probe05")] == [b"1.55 7.5"]
        # (RECHECK1B, A80-24) each base's 1.0 damage, the export's own (no factor): Makeshift Crossbow 7-12 -> 6-11; a
        # damage type 1.0 dropped is none (Moon Dagger's cold), one it added is there (Blackfire's fire)
        dmg = ('local w = data.itemBases["Makeshift Crossbow"].weapon; local m = data.itemBases["Moon Dagger"].weapon; '
               'local b = data.itemBases["Blackfire Crossbow"].weapon; return tostring(w.PhysicalMax) .. " " .. '
               'tostring(m.ColdMax) .. " " .. tostring(m.PhysicalMax) .. " " .. tostring(b.FireMax)')
        assert [bytes(x).replace(b"nil", b"0") for x in real.lua.run(dmg, "dmg05")] == [b"11 0 20 36"]
        monkeypatch.delenv("POE2_RULES", raising=False)
        real.sync_rules()
        assert [bytes(x).replace(b"nil", b"0") for x in real.lua.run(dmg, "dmg10")] == [b"11 0 20 36"]
    finally:
        if fork:
            engine.join()
