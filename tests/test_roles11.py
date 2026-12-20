"""ROLES11: a skill an item line triggers (PoB's ExtraSkill triggered = true: "Curse Enemies with Enfeeble on Block",
"... Enfeeble on Hit") has no presses and no cost of yours and isn't a Spell you cast (real PoB POE2T34246 / 34247:
Boneshatter 18.36 -> 24.93). Pure: no PoB."""
from pathlib import Path

from builder.search import conditions, models

BRIDGE_LUA = Path(__file__).resolve().parent.parent / "engine" / "bridge.lua"  # (TRAIN187 fix: not cwd-relative; PobEngine / replay chdir into PoB src)


def test_an_item_triggered_row_has_no_presses_of_yours():
    # the probe's row: Enfeeble from a ring, a duration (once per its 8 s duration was charged before), PoB's cast speed
    row = {"index": 3, "name": "Enfeeble", "duration": 8.02, "speed": 0.958, "manaCost": 0, "itemTriggered": True}
    each, why, low = conditions.skill_use_rate(row, {})
    assert each == 0.0 and "triggering a skill doesn't count as using it" in why and not low
    plain = {k: v for k, v in row.items() if k != "itemTriggered"}
    assert conditions.skill_use_rate(plain, {})[0] > 0  # (the same row pressed by the player keeps its upkeep)


def test_an_item_triggered_spell_is_not_a_different_spell_cast():
    raw = {"name": "Enfeeble", "group": 3, "spell": True, "castTime": 0.7, "itemTriggered": True}
    skill = models.Skill.of(raw)
    assert skill.item_triggered and not skill.triggered
    _mods, notes = models.different_skills_counts([skill], None, set())
    assert not any("Different Non-Instant Spells" in n["label"] for n in notes)
    cast = models.Skill.of({**raw, "itemTriggered": False})
    _mods, notes = models.different_skills_counts([cast], None, set())
    assert any("Different Non-Instant Spells" in n["label"] for n in notes)


def test_bridge_zeroes_an_item_triggered_rows_cost_and_flags_it():
    text = open(BRIDGE_LUA, encoding="utf-8").read()
    at = text.index("if src and src.triggered then")
    block = text[at:at + 600]
    assert "entry.itemTriggered = true" in block and "entry.manaCost, entry.lifeCost" in block
    assert "itemTriggered = (activeSkill.activeEffect and activeSkill.activeEffect.srcInstance" in text
