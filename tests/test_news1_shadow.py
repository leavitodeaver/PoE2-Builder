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


def test_every_announced_trap_skill_is_held_until_trap_weapons_have_damage():
    # 1.0.0 lines 88, 90, 92, 95, 97, 98, 102, 104, 111: the trap skills; Weaver's Trap was missing (PATCH1).
    for name in ("Cluster Trap", "Concussive Trap", "Detonate", "Electrocution Trap", "Fire Trap", "Freezing Trap",
                 "Null Trap", "Poison Trap", "Weaver's Trap", "Shrapnel Trap", "Dart Traps"):
        assert name in preview.TRAP_SKILLS, name
    assert "damage" in preview.TRAP_HOLD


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
