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


# (PBEXPORT3; PBEXPORT5: 27335028 first) the newest regenerated overlay, else the older ones
OVERLAY = next((data10.OUT_DIR / f"game-{b}" for b in ("27335028", "27331740", "27312575")
                if (data10.OUT_DIR / f"game-{b}" / "manifest.json").is_file()), data10.OUT_DIR / "game-27312575")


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


def test_the_overlays_own_implicits_are_not_added_to_again(monkeypatch):
    """(AUDIT83 A80-27) On the overlay a base's implicit is the game files' 1.0 text: implicit_10's added rows would give a
    Spiked Club its strike range twice. PoB's 0.5 data under the 1.0 rules still gets them."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    line = "25% increased Melee Strike Range with this weapon"
    overlay_club = {"name": "Spiked Club", "type": "One Hand Mace", "implicit": line,
                    "weapon": {"PhysicalMin": 15, "PhysicalMax": 25}}
    assert items10.base_10(overlay_club, pob10=True)["implicit"] == line
    plain_club = {"name": "Spiked Club", "type": "One Hand Mace", "weapon": {"PhysicalMin": 15, "PhysicalMax": 25}}
    assert items10.base_10(plain_club, pob10=False)["implicit"] == line


def test_renamed_skill_types_read_by_pobs_names(engine):
    """(AUDIT82 A67-168) The overlay's Global.lua gives 1.0's renamed types PoB's values (ShieldSkill = RequiresShield's,
    Hit = Damage's; gemmap-1 3be0c7778) and lists them in SkillTypeAlias; the bridge's value-to-name map keeps PoB's
    names, so our readers (skill bans, conditions: "RequiresShield") see the same name on either data."""
    gems = engine.call("dumpData", part="gems")
    gems = gems.get("gems", gems) if isinstance(gems, dict) else gems
    charge = next(g for g in gems if g.get("name") == "Shield Charge")
    assert "RequiresShield" in charge["skillTypes"] and "ShieldSkill" not in charge["skillTypes"]
    if engine.kind == "overlay":
        flag = _run(engine, "return tostring(SkillType.ShieldSkill == SkillType.RequiresShield and "
                            "SkillType.Hit == SkillType.Damage and "
                            "SkillType.Strike == SkillType.MeleeSingleTarget)", "alias")  # (PBEXPORT3, A80-36)
        assert flag == "true"


def test_a_crossbow_pays_its_mana_on_every_shot_over_the_overlay(engine):
    """(PBEXPORT3, RECHECK6 item 2) 1.0 charges a crossbow ammo skill's cost on each shot (the firing effect's own level
    cost; its Ammo effect costs nothing). Over the overlay the bridge hands PoB the per-shot cost and the shot rate:
    ManaCost = the firing effect's level-20 cost (Ice Shards 9, no cost mods here), ManaPerSecondCost = ManaCost x Speed.
    Over PoB's 0.5 data the bridge leaves PoB's once-per-reload cost alone (GAP6's model corrects that side)."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    raw = "\n".join(["Rarity: RARE", "Shot Probe", "Makeshift Crossbow", "Item Level: 80", "Implicits: 0"])
    engine.call("equip", slot="Weapon 1", raw=raw, fields=[])
    engine.call("addSkillGroup", text="Ice Shards 20/0 1", main=True)
    out = engine.call("stats", fields=["ManaCost", "ManaPerSecondCost", "Speed", "EffectiveReloadTime",
                                       "LedgerCrossbowShotCost", "TotalDPS"])
    print(engine.kind, out)
    # (the manager 18:09, point 3) the overlay's Ice Shards is typed Hit, not Damage: through the alias PoB still sets
    # its hit flag (CalcActiveSkill 179), so it deals hit damage on either data (its whole damage is its hits)
    assert out["TotalDPS"] > 0
    if engine.kind == "overlay":
        shot = float(_run(engine, "return tostring(data.skills.IceShardsPlayer.levels[20].cost.Mana)", "shot"))
        assert shot == 9
        assert out["ManaCost"] == pytest.approx(shot)
        assert out["Speed"] > 0 and out["EffectiveReloadTime"] > 0
        assert out["ManaPerSecondCost"] == pytest.approx(out["ManaCost"] * out["Speed"], rel=1e-6)
        assert out.get("LedgerCrossbowShotCost") == 1
    else:
        assert not out.get("LedgerCrossbowShotCost")


def test_rune_text_has_one_owner_over_the_overlay(monkeypatch):
    """(PBEXPORT3, the manager 23:51) Over the 1.0 overlay the rune text is the game data's: items10.rune_10 doesn't
    put RUNE_TEXT_10's lines on it (the flags stay); over PoB's 0.5 data, under 1.0 rules, it does as before."""
    from builder import rules10
    monkeypatch.setattr(rules10, "on", lambda: True)
    stone = {"name": "Stone Rune", "slots": {"armour": {"1": "+75 to Stun Threshold", "statOrder": [1]}}}
    monkeypatch.setattr(data10, "active", lambda: True)
    assert items10.rune_10(stone)["slots"]["armour"]["1"] == "+75 to Stun Threshold"
    monkeypatch.setattr(data10, "active", lambda: False)
    over = items10.rune_10(stone)["slots"]["armour"]
    assert (over["1"], over["2"]) == ("+80 to Stun Threshold", "+80 to Ailment Threshold")


def test_the_stone_runes_1_0_line_and_the_rune_text_on_real_pob(engine):
    """(PBEXPORT3) Over the overlay PoB keeps the game's Stone Rune text (the bridge's override stands down) and reads its
    joined 1.0 line as PoB's own two mods; over 0.5 data the override splits it as before (engine.sync_rules ran)."""
    engine.call("newBuild")  # (sync_rules: the rune overrides as the rules say)
    text = _run(engine, "local e = data.itemMods.Runes['Stone Rune'].armour return e[1] .. '|' .. tostring(e[2])", "stone")
    parsed = _run(engine, """
        local list, extra = modLib.parseMod("+80 to Stun and Ailment Threshold")
        local out = { }
        for _, m in ipairs(list or { }) do out[#out + 1] = m.name .. "/" .. m.type .. "/" .. tostring(m.value) end
        return table.concat(out, ",") .. "|" .. tostring(extra)""", "stone_parse")
    print(engine.kind, text, parsed)
    if engine.kind == "overlay":
        assert text == "+80 to Stun and Ailment Threshold|nil"
        assert parsed == "StunThreshold/BASE/80,AilmentThreshold/BASE/80|nil"
    else:
        assert text == "+80 to Stun Threshold|+80 to Ailment Threshold"

