"""MECHR63 row 4 (A67-542): pressing a Trap or Molten Forge ends Demon Form ("use a Skill that isn't a Spell")."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions
from builder.search import conditions as conditions_mod

GEMS = {"Fire Trap": ["Attack", "Trapped"], "Boneshatter": ["Attack"], "Cast on Shock": ["Meta", "Persistent"],
        "Spark": ["Spell"], "Volcanic Eruption": ["Attack", "Triggered"]}


@pytest.fixture
def presses(monkeypatch):
    monkeypatch.setattr(assumptions, "gem_of", lambda ctx, name, skill_id=None: (
        {"name": name, "skillTypes": GEMS[name]} if name in GEMS else {}))
    monkeypatch.setattr(assumptions.models, "press_choices", lambda build: {})
    monkeypatch.setattr(conditions_mod, "skill_use_rate", lambda row, choices: (0.25, "its cooldown", ""))
    build = SimpleNamespace(ctx=None, call=lambda method, indices: {"rates": [{"index": i} for i in indices]})
    return lambda *skills: assumptions.non_spell_presses(build, [
        {"name": n, "group": g, "triggered": t, "spell": "Spell" in GEMS.get(n, ())} for n, g, t in skills], "Whirling Slash")[0]


def test_a_thrown_trap_ends_the_form(presses):
    assert presses(("Fire Trap", 2, False), ("Fire Trap", 2, True)) == 0.25


def test_an_attack_with_a_supports_triggered_part_ends_the_form(presses):
    assert presses(("Boneshatter", 2, False), ("Volcanic Eruption", 2, True)) == 0.25


def test_a_metas_group_still_fires_on_its_own(presses):
    assert presses(("Cast on Shock", 2, False), ("Boneshatter", 2, True)) == 0.0
    assert presses(("An item's meta PoB can't type", 3, False), ("Boneshatter", 3, True)) == 0.0
    assert presses(("Boneshatter", 4, True)) == 0.0


def test_only_the_metas_own_group_is_skipped(presses):
    assert presses(("Cast on Shock", 2, False), ("Spark", 2, True), ("Fire Trap", 5, False), ("Fire Trap", 5, True)) == 0.25
