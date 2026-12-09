"""NEWS1 (R10, the 1.0 Shadow lane): pure tests, no PoB."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder import preview
from builder.preview import stealth

ROOT = Path(__file__).resolve().parents[1]


def _row(name: str) -> dict:
    return next(r for r in preview.gem_rows() if r["name"] == name)


def test_shrouds_possible_stealth_buff_stays_a_labelled_unverified_undercount():
    # 1.0.0.md line 108 "New Skill: Shroud." The 25-Spirit "Gain Stealth after not using Skills or being Hit" card on
    # poe2db's Shroud page is, in the 0.5 files, the Shroud gem's own granted effect (SkillGemShroud -> ShroudPlayer ->
    # "[DNT-UNUSED] Shroud"). Whether 1.0's Shroud grants it is UNVERIFIED (AUDIT67 A67-2): kept as a labelled possible
    # undercount, never counted and never dropped.
    row = _row("Shroud")
    assert row["model"]["cooldown"] == 7 and row["model"]["damage_pct"] == 94
    buff = [text for text in row["not_modelled"] if "25-Spirit" in text]
    assert len(buff) == 1 and "UNVERIFIED" in buff[0] and "UNDERCOUNT" in buff[0]
    assert "possible reserved buff (UNVERIFIED" in json.dumps(_row("Conceal"))
    source = (ROOT / "builder" / "preview" / "stealth.py").read_text(encoding="utf-8")
    assert "SkillGemShroud -> GrantedEffects ShroudPlayer" in source and "different, unused" not in source
    assert stealth.STEALTH_SKILL == "Shroud"


def test_trap_skills_are_scored_on_published_trap_weapons_or_held_with_a_reason():
    # 1.0.0 lines 88-111: the trap skills; AUDIT67 A67-9: score what the unique traps' numbers allow, hold the rest.
    scored = {"Cluster Trap", "Concussive Trap", "Electrocution Trap", "Fire Trap", "Freezing Trap", "Null Trap",
              "Shrapnel Trap"}
    assert scored <= preview.names() and not scored & preview.TRAP_SKILLS
    for name in scored:
        row = _row(name)
        assert row["weaponTypes"] == ["TrapTool"] and row["model"]["cooldown"] > 0, name
    assert _row("Fire Trap")["model"]["damage_pct"] == 352 and _row("Fire Trap")["model"]["storedUses"] == 2
    assert {"Poison Trap", "Weaver's Trap", "Detonate", "Dart Traps"} == preview.TRAP_SKILLS
    assert not preview.TRAP_SKILLS & preview.names()


def test_the_trap_weapons_numbers_are_the_unique_cards_less_their_own_lines():
    from builder.preview import traps

    assert traps.TRAP_BASES["Spike Trap"]["PhysicalMin"] == 19 and traps.TRAP_BASES["Spike Trap"]["PhysicalMax"] == 32
    assert traps.TRAP_BASES["Brazier Trap"]["PhysicalMin"] == 32 - 18 and traps.TRAP_BASES["Brazier Trap"]["PhysicalMax"] == 54 - 35
    assert traps.BRAZIER_TRAP_SPEED == pytest.approx(1.85 / 1.12, abs=0.01)
    uniques = {u["name"]: u for u in preview.unique_rows()}
    assert uniques["Rune Gear"]["base"] == "Spike Trap" and uniques["Miracle Apparatus"]["base"] == "Brazier Trap"
    assert not any(b["name"] == "Brazier Trap" for b in preview.base_rows())  # (traps.py makes it, in PoB and GameData)
    assert "ModFlag.Trap" in traps.installer() and '"TrapTool"' in traps.installer()


def test_shadow_extraction_is_offered_from_poe2dbs_1_0_numbers():
    # 1.0.0 line 107; poe2db 8 Dec (provisional): level 13, 46 Mana, 55% of base, 122% a hit, "Hitting ... twice".
    row = _row("Shadow Extraction")
    m = row["model"]
    assert (m["shown_level"], m["mana"], m["attack_speed_pct"]) == (13, 46, 55)
    assert m["damage_pct"] == 122  # a HIT's damage: PoB scores one 122% hit (AUDIT67 A67-7: never one 244% hit)
    assert row["weaponTypes"] == ["Dagger"] and "PreviewShades" not in row["skillTypes"]
    assert any("Backstab" in text for text in row["not_modelled"])
    assert preview.gem_rows()[-1]["name"] == "Shadow Extraction" or any(
        r["name"] == "Shadow Extraction" for r in preview.gem_rows())
    from builder.preview.lua import installer

    assert "PreviewShadowExtractionPlayer" in installer()


def test_grim_bargain_fills_darkness_from_the_builds_own_crits():
    # 1.0.0 line 99; poe2db 8 Dec (provisional): 5 Darkness a Critical Hit; Darkness consumed counts 10% more.
    assert stealth.grim_bargain_darkness(0.0, 3.0) == 0  # no crits: no Darkness from it (no flat rate)
    assert stealth.grim_bargain_darkness(1.5, 2.0) == pytest.approx(15.0)
    # an Ambush on every use at 30 Darkness, no Shades: x1.9, with Grim Bargain's 10% x1.99
    assert stealth.ambush_more(1.0, 1.0, 30, 0)[1] == pytest.approx(1.9)
    assert stealth.ambush_more(1.0, 1.0, 30, 0, consume=1.1)[1] == pytest.approx(1.99)
    assert stealth.ambush_more(1.0, 1.0, 50, 0)[1] == pytest.approx(1.9)  # the pool stays capped at 30


def test_shadow_extractions_second_hit_is_a_second_122_percent_hit_not_a_bigger_one():
    # AUDIT67 A67-7: two hits of 122% a use; an ailment's magnitude and Armour see a 122% hit, the use counts 2 hits.
    from types import SimpleNamespace

    from builder.preview import skills
    from builder.search import models

    build = SimpleNamespace(call=lambda name, **_: {"groups": []})
    mods, notes, added = skills.skill_model(build, SimpleNamespace(name="Shadow Extraction"),
                                            {"AverageHit": 100.0, "Speed": 1.0})
    assert added == 0 and len(mods) == 1 and len(notes) == 1
    assert mods[0]["value"] == pytest.approx(100) and mods[0]["type"] == "MORE"
    assert mods[0][models.HIT_CUT_PER_USE] == 2
    assert "x2.00" == notes[0]["value"]


def test_the_trap_installer_compiles_in_pobs_luajit():
    from builder.pob.engine import POB_DIR
    from builder.pob.lua import LuaState
    from builder.preview import traps

    lua = LuaState(POB_DIR / "runtime")
    try:
        (ok,) = lua.run("local f, err = loadstring(...); return f and 'ok' or err", "check", traps.installer())
    finally:
        lua.close()
    assert ok == b"ok", ok


def test_whispers_of_the_damned_empowers_by_the_bosss_power_from_the_builds_own_cries():
    # 1.0.0 line 113; poe2db 8 Dec (provisional): 1 Attack per 10 Power up to 50; Empowered Attacks gain 42% as Chaos.
    from builder.preview import whispers

    assert [whispers.empowered_per_cry(p) for p in (0, 9, 20, 49, 50, 80)] == [0, 0, 2, 4, 5, 5]
    assert whispers.empowered_share(0.0, 20, 2.0) == 0  # no cries: nothing (no flat rate)
    assert whispers.empowered_share(1 / 6, 20, 2.0) == pytest.approx(1 / 6)  # 2 Attacks a cry every 6 s of 2 a second
    assert whispers.empowered_share(1 / 6, 50, 0.5) == 1.0  # never more than every use
    row = _row("Whispers of the Damned")
    assert row["model"]["damage_pct"] == 0 and row["model"]["cooldown"] == 6 and "warcry" in row["model"]["baseFlags"]


def test_pestilent_volley_scores_its_explosion_plus_the_one_projectile_that_hits():
    # 1.0.0 line 103; poe2db 8 Dec (provisional): 44% projectiles x6, Explosion 548% (Fire) after 0.6 s.
    from types import SimpleNamespace

    from builder.preview import skills
    from builder.search import models

    row = _row("Pestilent Volley")
    assert row["model"]["damage_pct"] == 548 and ["active_skill_base_physical_damage_%_to_convert_to_fire", 100] in (
        row["model"]["constantStats"])
    build = SimpleNamespace(call=lambda name, **_: {"groups": []})
    mods, notes, _ = skills.skill_model(build, SimpleNamespace(name="Pestilent Volley"), {"AverageHit": 100.0, "Speed": 1.0})
    assert mods[0]["value"] == pytest.approx(100 * 44 / 548, abs=0.01) and mods[0][models.HIT_CUT_PER_USE] == 2
    assert "x6.08" in notes[0]["basis"]  # (the row if every explosion caught the boss)
