"""ROLLCHECK1 (17 Dec 2026, THE USER: a ROLLED item value read as FIXED because one source showed one number): unique
lines the tool held at one roll now hold the item's range (game 27464856 Mods min / max; poe.ninja Conquerors of
Wraeclast 17 Dec, scratch/rollcheck1/flat_vs_live.py / flat_vs_mods.py). Pure: texts only."""
from __future__ import annotations

import re

import pytest

from builder.data import GameData, tool_uniques_for_rules

TAGS = re.compile(r"\{[^}]*\}")


@pytest.fixture
def rules_10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def _lines(raw: str) -> list[str]:
    return [TAGS.sub("", line).strip() for line in raw.splitlines()]


@pytest.mark.parametrize("name, has, lacks", [
    ("Ako's Answer", "+(12-18)% to Block chance", "+15% to Block chance"),  # QuarterstaffImplicitAdditionalBlock1 12..18
    ("Siegebreaker", "Has (1-2) Charm Slot", "Has 1 Charm Slot"),  # UniqueAdditionalCharm2 1..2; live (1-2)
])
def test_tool_entries_hold_the_roll(rules_10, name, has, lacks):
    lines = _lines(next(e for e in tool_uniques_for_rules() if e["name"] == name)["raw"])
    assert has in lines and lacks not in lines


def test_liminal_coil_more_spell_damage_is_its_range(rules_10):
    """UniqueMoreSpellDamageOnWand5 43..53 (47% was one listing's roll, 13 Dec)."""
    from builder.search.unique_lines10 import UNIQUE_LINES_10
    _, swaps, _ = UNIQUE_LINES_10["Liminal Coil"]
    assert ("(71-113)% increased Spell Damage", "(43-53)% more Spell Damage") in swaps
    pool = next(u for u in GameData().uniques if u["name"] == "Liminal Coil")
    lines = _lines(pool["raw"])
    assert "(43-53)% more Spell Damage" in lines and "47% more Spell Damage" not in lines
