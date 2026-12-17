"""ITEMS23 (17 Dec 2026): unique texts the tool offered that the live 1.0 items don't carry (poe.ninja Conquerors of
Wraeclast, fetched 17 Dec, scratch/items23/sweep2.py / numcheck.py over every offered unique), each checked against the
1.0 Mods rows (game-27434897). The tool's own entries (tool_uniques.json) and PoB's overlay copies (items10.UNIQUE_TEXT_10)
now hold the live lines. Real PoB screen of the changed lines: POE2T31650 (The Eternal Spark's stale stationary Mana
Regeneration line lifted Spark x1.40). Pure."""
from __future__ import annotations

import re

import pytest

from builder.data import tool_uniques_for_rules
from builder.search.items10 import unique_10

TAGS = re.compile(r"\{[^}]*\}")


def _lines(raw: str) -> list[str]:
    return [TAGS.sub("", line).strip() for line in raw.splitlines()]


@pytest.fixture
def rules_10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def _tool(name: str) -> list[str]:
    return _lines(next(e for e in tool_uniques_for_rules() if e["name"] == name)["raw"])


@pytest.mark.parametrize("name, has, lacks", [
    ("Blood Price", "(80-100)% increased Armour", "(140-200)% increased Armour"),
    ("Nightwalker", "(20-30)% increased Damage with Ambushing Skills", "+(1-2) to Shade Limit"),
    ("Nightwalker", "+(20-30) to Evasion Rating", "+23 to Evasion Rating"),
    ("Siegebreaker", "+(60-100) to maximum Life", "+84 to maximum Life"),
    ("Siegebreaker", "Minions have (20-30)% increased maximum Life", "Minions have 25% increased maximum Life"),
    ("The Knight-errant", "(60-100)% increased Armour and Evasion", "(30-50)% increased Armour and Evasion"),
    ("The Leviathan", "(150-300)% increased Armour", "230% increased Armour"),
    ("Ako's Answer", "(130-180)% increased Physical Damage", "149% increased Physical Damage"),
    ("Fidelio", "+(10-20) to Dexterity and Intelligence", "+17 to Dexterity and Intelligence"),
    ("Hand of Weeping Black", "Allies in your Presence deal (6-10) to (12-17) added Attack Physical Damage",
     "Allies in your Presence deal 10 to 14 added Attack Physical Damage"),
    ("Winter's Bite", "(40-50)% less Freeze Duration on Enemies", "(42-50)% less Freeze Duration on Enemies"),
    ("Gloomform", "Evasion Rating is doubled while Sprinting", None),
])
def test_tool_entries_hold_the_live_lines(rules_10, name, has, lacks):
    lines = _tool(name)
    assert has in lines
    if lacks:
        assert lacks not in lines


def _pob_copy(name: str, base: str, body: list[str], variants: int = 0, selected: int = 0) -> dict:
    head = [name, base] + [f"Variant: v{k}" for k in range(1, variants + 1)]
    head += [f"Selected Variant: {selected}"] if selected else []
    return {"name": name, "base": base, "type": "x", "raw": "\n".join(head + ["Implicits: 0"] + body)}


def test_eternal_spark_carries_the_flask_line_not_the_stale_regeneration(rules_10):
    raw = unique_10(_pob_copy("The Eternal Spark", "Crystal Focus", [
        "{range:0.5}(50-70)% increased Energy Shield",
        "{variant:2}40% increased Mana Regeneration Rate",
        "{variant:1}50% increased Mana Regeneration Rate while stationary",
        "{variant:2}40% increased Mana Regeneration Rate while stationary"], variants=2, selected=2))["raw"]
    assert "{variant:2}100% more Mana Recovery from Flasks" in raw.splitlines()
    assert "{variant:2}40% increased Mana Regeneration Rate while stationary" not in raw
    assert "{variant:2}40% increased Mana Regeneration Rate" in raw.splitlines()  # (the live item keeps the plain line)


def test_stale_pob_lines_drop_and_missing_ones_are_added(rules_10):
    apron = _lines(unique_10(_pob_copy("Apron of Emiran", "Hermit Garb", [
        "{range:0.5}(40-60)% reduced Duration of Bleeding on You", "Bleeding you inflict is Aggravated"]))["raw"])
    assert "(40-60)% reduced Duration of Bleeding on You" not in apron
    assert "Bleeding you inflict is Aggravated" in apron
    insignia = _lines(unique_10(_pob_copy("The Black Insignia", "Corsair Cap", [
        "Gain Tailwind on Critical Hit, no more than once per second", "Lose all Tailwind when Hit"]))["raw"])
    assert "Lose all Tailwind when Hit" not in insignia
    barrier = _lines(unique_10(_pob_copy("Bloodbarrier", "Iron Buckler", [
        "Inflict Corrupted Blood equal to 200% of your maximum Life when you Block"]))["raw"])
    assert "Deal Physical damage equal to 5% of target's Corrupted Blood when inflicting Parried" in barrier


def test_the_05_rules_keep_pob_text(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    copy = _pob_copy("The Black Insignia", "Corsair Cap", ["Lose all Tailwind when Hit"])
    assert unique_10(copy) == copy
