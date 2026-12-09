"""NEWS1 (R10, the 1.0 Shadow lane): pure tests, no PoB."""

from __future__ import annotations

import json
from pathlib import Path

from builder import preview
from builder.preview import stealth

ROOT = Path(__file__).resolve().parents[1]


def _row(name: str) -> dict:
    return next(r for r in preview.gem_rows() if r["name"] == name)


def test_shroud_is_1_0s_attack_not_the_unused_0_5_stealth_buff():
    # 1.0.0.md line 108 "New Skill: Shroud." The 25-Spirit "Gain Stealth after not using Skills or being Hit" card on
    # poe2db's Shroud page is the 0.5 files' "[DNT-UNUSED] Shroud" (ActiveSkills Id "shroud"), a different skill.
    row = _row("Shroud")
    assert row["model"]["cooldown"] == 7 and row["model"]["damage_pct"] == 94
    text = json.dumps(row)
    assert "25 Spirit" not in text and "reserved buff" not in text
    conceal = json.dumps(_row("Conceal"))
    assert "reserved buff" not in conceal
    source = (ROOT / "builder" / "preview" / "stealth.py").read_text(encoding="utf-8")
    assert "Shroud's reserved buff" not in source and "[DNT-UNUSED] Shroud" in source
    assert stealth.STEALTH_SKILL == "Shroud"


def test_every_announced_trap_skill_is_held_until_trap_weapons_have_damage():
    # 1.0.0 lines 88, 90, 92, 95, 97, 98, 102, 104, 111: the trap skills; Weaver's Trap was missing (PATCH1).
    for name in ("Cluster Trap", "Concussive Trap", "Detonate", "Electrocution Trap", "Fire Trap", "Freezing Trap",
                 "Null Trap", "Poison Trap", "Weaver's Trap", "Shrapnel Trap", "Dart Traps"):
        assert name in preview.TRAP_SKILLS, name
    assert "damage" in preview.TRAP_HOLD
