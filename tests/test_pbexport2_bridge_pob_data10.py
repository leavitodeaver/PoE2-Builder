"""(PBEXPORT2, the manager's ruling 11 Dec 12:13) BRIDGE_POB_DATA_10: the one switch for the bridge's 1.0 patches over PoB's
0.5 data. engine/data10.lua sets it when the 1.0 data overlay is loaded (data10.active() at boot, the same decision the
Python side asks). With it, the bridge leaves alone what the overlay carries at 1.0 (the two-handed damage factor, the
weapon-base overrides) and maps / parses what PoB's code lacks for the overlay's new data (Derange's two new stats, the
Fox Idol's "Other Idols ..." line). Pure tests, then real PoB both ways (plain = PoB's own data, overlay = the 1.0 one)."""
from __future__ import annotations

import faulthandler
from types import SimpleNamespace

import pytest

from builder.pob import data10
from builder.search import items10

MACE = {"name": "Felled Greatclub", "type": "Two Hand Mace", "weapon": {"PhysicalMin": 11, "PhysicalMax": 15}}
GEMINI = {"name": "Gemini Crossbow", "type": "Crossbow",
          "weapon": {"PhysicalMin": 29, "PhysicalMax": 118, "AttackRateBase": 1.55, "ReloadTimeBase": 0.8}}


def test_base_10_leaves_the_overlays_bases_alone(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    # PoB's data is the 1.0 overlay: the dump's bases are the game files' 1.0 numbers already
    assert items10.base_10(MACE, pob10=True)["weapon"] == MACE["weapon"]
    assert items10.base_10(GEMINI, pob10=True)["weapon"] == GEMINI["weapon"]  # the files' 0.8 reload, not the table's 1.1
    # PoB's 0.5 data under the 1.0 rules: the 1.0 table and the two-handed factor apply, as before
    plain = items10.base_10(MACE, pob10=False)["weapon"]
    assert plain["PhysicalMin"] == pytest.approx(11 * 13 / 14)
    assert items10.base_10(GEMINI, pob10=False)["weapon"]["ReloadTimeBase"] == 1.1
    # asked of data10 when not given (once per GameData.bases, not per base)
    monkeypatch.setattr(data10, "active", lambda: True)
    assert items10.base_10(MACE)["weapon"] == MACE["weapon"]
    monkeypatch.setattr(data10, "active", lambda: False)
    assert items10.base_10(MACE)["weapon"]["PhysicalMin"] == pytest.approx(11 * 13 / 14)


def test_no_two_handed_reading_row_on_the_overlay(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    crossbow = {"Weapon 1": SimpleNamespace(type="Crossbow", sub_type=None)}
    monkeypatch.setattr(data10, "active", lambda: False)
    assert items10._two_hand_rows(crossbow)
    monkeypatch.setattr(data10, "active", lambda: True)
    assert items10._two_hand_rows(crossbow) == []


OVERLAY = data10.OUT_DIR / "game-27312575"


@pytest.fixture(scope="module", params=["plain", "overlay"])
def engine(request):
    if request.param == "overlay" and not (OVERLAY / "manifest.json").is_file():
        pytest.skip(f"no 1.0 overlay at {OVERLAY}")
    from builder.pob.engine import PobEngine, base_overrides_lua

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    with pytest.MonkeyPatch.context() as mp:
        mp.delenv("POE2_RULES", raising=False)
        if request.param == "overlay":
            mp.setenv("POE2_POB_DATA", "1.0")
            mp.setenv("POE2_POB_DATA_DIR", str(OVERLAY))
        else:
            mp.setenv("POE2_POB_DATA", "off")
        made = PobEngine()
        made.lua.run(base_overrides_lua(True), "rules10")  # (sync_rules' base step, without the rune table's dump read)
        made.kind = request.param
    yield made
    made.close()
    if enabled:
        faulthandler.enable()


def _run(engine, code: str, name: str) -> str:
    answer = engine.lua.run(code, name)[0]
    return answer.decode() if isinstance(answer, bytes) else str(answer)


def test_the_switch_is_on_exactly_with_the_overlay(engine):
    assert _run(engine, "return tostring(BRIDGE_POB_DATA_10)", "flag") == ("true" if engine.kind == "overlay" else "nil")


def test_weapon_bases_are_counted_once(engine):
    code = """
        local mace = data.itemBases["Felled Greatclub"].weapon
        local gem = data.itemBases["Gemini Crossbow"].weapon
        return string.format("%.4f %.4f %.4f", mace.PhysicalMin, mace.PhysicalMax, gem.ReloadTimeBase)"""
    low, high, reload = (float(x) for x in _run(engine, code, "bases").split())
    if engine.kind == "overlay":  # the game files' 1.0 numbers, untouched (1.0 WeaponTypes: 11-15, reload 800 ms)
        assert (low, high, reload) == (11, 15, 0.8)
    else:  # PoB's 0.5 bases (13-18) x 1.3/1.4 and the notes' table (reload 1.1)
        assert low == pytest.approx(13 * 13 / 14, abs=1e-3) and high == pytest.approx(18 * 13 / 14, abs=1e-3)
        assert reload == pytest.approx(1.1)


def test_derange_takes_its_1_0_numbers_once(engine):
    code = """
        local set = data.skills.SupportDerangePlayer.statSets[1]
        local out = { }
        for _, row in ipairs(set.constantStats) do out[#out + 1] = row[1] .. "=" .. tostring(row[2]) end
        local dot = set.statMap["support_derange_damage_over_time_+%_final"]
        local cost = set.statMap["base_skill_gain_es_cost_%_of_mana_cost"]
        local d = dot and dot[1]
        out[#out + 1] = "dot:" .. (d and (d.name .. "/" .. d.type .. "/" .. tostring(d.flags == ModFlag.Dot)
            .. "/" .. tostring(#d)) or "none")
        out[#out + 1] = "cost:" .. (cost and cost[1] and cost[1].name or "none")
        return table.concat(out, ",")"""
    answer = _run(engine, code, "derange").split(",")
    if engine.kind == "overlay":
        # the data's own 30 and 100, each mapped once to PoB's mod; no bridge row added beside them
        assert "support_derange_damage_over_time_+%_final=30" in answer
        assert "base_skill_gain_es_cost_%_of_mana_cost=100" in answer
        assert "dot:Damage/MORE/true/0" in answer and "cost:ManaCostAsEnergyShieldCost" in answer
        assert not any(x.startswith("gem77_") for x in answer)
    else:  # PoB's 0.5 row set to 1.0's 30 and the bridge's own cost row, as before
        assert "support_shield_sacrifice_damage_over_time_+%_final_per_100_intelligence=30" in answer
        assert "gem77_derange_mana_cost_as_energy_shield_cost_%_r10=100" in answer
        assert "dot:none" in answer


def test_the_fox_idols_1_0_line_is_read(engine):
    code = """
        local list, extra = modLib.parseMod("Other Idols socketed in this item gain the benefits of their Bonded modifiers")
        local m = list and list[1]
        return (m and m.name .. "/" .. m.type .. "/" .. tostring(m.value) or "none") .. "|" .. tostring(extra)"""
    answer = _run(engine, code, "fox")
    if engine.kind == "overlay":
        assert answer == "SocketedIdolsUseBondedModifiers/FLAG/true|nil"
    else:  # PoB's 0.5 data never carries this line; PoB alone leaves it unread
        assert not answer.startswith("SocketedIdolsUseBondedModifiers") or not answer.endswith("|nil")


def test_the_models_1_0_corrections_to_pobs_05_values_follow_the_same_switch(monkeypatch):
    """models.pob_data_05(): POB_DATA_05 (vendor PoB is 0.5) and the overlay not loaded. On the overlay PoB reads 1.0's
    numbers, so e.g. the Sniper's Gas Arrow cooldown scale (4 s over PoB's 0.5 6 s) is not applied again."""
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "_POB_DATA_05_SEEN", {})
    monkeypatch.setattr(data10, "active", lambda: False)
    assert models.pob_data_05() and models.sniper_cooldown_scale() == pytest.approx(4 / 6)
    monkeypatch.setattr(models, "_POB_DATA_05_SEEN", {})
    monkeypatch.setattr(data10, "active", lambda: True)
    assert not models.pob_data_05() and models.sniper_cooldown_scale() == 1.0
    monkeypatch.setattr(models, "POB_DATA_05", False)  # vendor PoB at 1.0: off whatever the overlay
    monkeypatch.setattr(models, "_POB_DATA_05_SEEN", {})
    monkeypatch.setattr(data10, "active", lambda: False)
    assert not models.pob_data_05()
