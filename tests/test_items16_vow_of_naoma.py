"""ITEMS16 (13 Dec 2026, RESEARCH113 batch 35): Vow of Naoma, 1.0's rename and rework of The Dancing Mirage, on its live
1.0 text (4 listings: +(20-30)% Lightning Resistance, Grants Skill: Dancing Mirages) under the 1.0 rules; PoB's 0.5 text
under the 0.5 rules, unchanged."""
from __future__ import annotations

import os
import re

import pytest

from builder.data import GameData, tool_uniques


def _with_rules(rules: str, fn):
    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = rules
    try:
        return fn()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


def _lines(row: dict) -> list[str]:
    return [re.sub(r"\{[^}]*\}", "", line).strip() for line in row["raw"].splitlines()]


def test_vow_of_naoma_takes_the_live_1_0_text():
    ten = _with_rules("1.0", lambda: {u["name"]: u for u in GameData().uniques})
    five = _with_rules("0.5", lambda: {u["name"]: u for u in GameData().uniques})
    vow = ten["Vow of Naoma"]
    assert "The Dancing Mirage" not in ten and vow["base"] == "Wayfarer Jacket" and vow["type"] == "Body Armour"
    lines = _lines(vow)
    assert "+(20-30)% to Lightning Resistance" in lines and "+(10-20)% to Lightning Resistance" not in lines
    assert "Grants Skill: Level (1-20) Dancing Mirages" in lines  # (THE USER's rule: granted levels roll to 20)
    assert {"(150-200)% increased Evasion and Energy Shield", "20% less Damage taken if you have not been Hit Recently",
            "100% increased Evasion Rating if you have been Hit Recently"} <= set(lines)
    old = _lines(five["The Dancing Mirage"])
    assert "+(10-20)% to Lightning Resistance" in old and "Vow of Naoma" not in five
    entry = next(r for r in tool_uniques() if r["name"] == "Vow of Naoma")
    assert entry["only_1_0"] and entry["replaces_1_0"] == "The Dancing Mirage"
    assert any("4 live listings" in s for s in entry["sources"])
