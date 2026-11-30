"""MECHC77 (pure): Unbound Potential from The Unleashed's Runic Bindings (models.UNBOUND_LINE's note) and its visits from
the build's presses (conditions.Conditions._unbound_visits)."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import conditions, models

LINE = "Lose all Runic Bindings when you Shapeshift to gain that much Unbound Potential"
MAIN = models.Skill(name="Rampage", attack=True, melee=True)


def test_the_average_is_the_share_of_each_stay_under_five_seconds():
    assert models.unbound_average(0.2, 0.2) == pytest.approx(1 - math.exp(-1.0))
    assert models.unbound_average(0.2, 0.1) == pytest.approx((1 - math.exp(-1.0)) / 2)  # half the stays begin after a Spell
    assert models.unbound_average(0.0, 0.0) == 0.0
    assert models.unbound_average(0.5, 0.0) == 0.0  # shifts back with no Spell: no Binding
    assert models.unbound_average(10.0, 10.0) == pytest.approx(1.0, abs=1e-9)  # can't pass one a visit


def test_a_loop_decays_one_every_five_seconds():
    assert models.unbound_loop(10, 50.0) == pytest.approx(5.5)  # 10 + 9 + ... + 1 over ten 5 s steps
    assert models.unbound_loop(1, 2.0) == pytest.approx(1.0)
    assert models.unbound_loop(2, 20.0) == pytest.approx((2 * 5 + 1 * 5) / 20)
    assert models.unbound_loop(15, 50.0) == pytest.approx(5.5)  # at most 10


def test_the_model_adds_damage_on_the_main_skill_and_defence_at_its_share():
    mods, notes = models.unbound_potential_model([LINE], MAIN, (0.25, 0.25, ["Spark"], "presses"), 0.8)
    average = 1 - math.exp(-1.25)
    assert (mods[0]["line"], mods[0]["skill"]) == ("1% increased Damage", "Rampage")  # (the main skill alone)
    assert mods[0]["scale"] == pytest.approx(20 * average, abs=0.01)
    assert [m["line"] for m in mods[1:]] == ["1% increased Armour", "1% increased Energy Shield"]
    assert all(m["scale"] == pytest.approx(10 * average * 0.8, abs=0.01) for m in mods[1:])
    assert notes[0]["entry"] == models.UNBOUND_ENTRY and "Spark" in notes[0]["basis"]
    assert "UNVERIFIED" in notes[0]["basis"] and "Without the Spell presses: 0" in notes[0]["play"]


def test_no_line_no_animal_main_no_spell_and_forbidden():
    assert models.unbound_potential_model(["Gain 1 Runic Binding on Hit with Spells"], MAIN, (1, 1, [], ""), 1) == ([], [])
    mods, notes = models.unbound_potential_model([LINE], MAIN, None, 1.0)
    assert mods == [] and notes[0]["value"] == "0" and "animal form" in notes[0]["basis"]
    mods, notes = models.unbound_potential_model([LINE], MAIN, (0.4, 0.0, [], "a warcry"), 1.0)
    assert mods == [] and "no flat rate" in notes[0]["basis"]
    mods, notes = models.unbound_potential_model([LINE], MAIN, (0.4, 0.4, ["Spark"], ""), 1.0, {models.UNBOUND_ENTRY})
    assert mods == [] and notes[0]["value"] == "not counted"


def _conditions(main_types, gems, uses):
    groups = [{"index": 1, "gems": [{"name": "Rampage"}] + [{"name": n} for n in gems]}]
    build = SimpleNamespace(call=lambda name, **_: {"groups": groups},
                            ctx=SimpleNamespace(gems={"Rampage": {"skillTypes": sorted(main_types)}, **gems}))
    return SimpleNamespace(main_types=set(main_types), main_skill="Rampage", build=build,
                           _group_uses=lambda groups, names, rows=None: {n: uses[n] for n in names if n in uses},
                           _chosen_use=lambda name: 0.0)


def test_visits_come_from_the_presses_that_shift_back(monkeypatch):
    from builder.request import constraints

    monkeypatch.setattr(constraints, "presses", lambda gem: True)
    gems = {"Spark": {"skillTypes": ["Spell", "Damage", "Projectile"]},
            "Infernal Cry": {"skillTypes": ["Warcry", "Buff"]},
            "Furious Slam": {"skillTypes": ["Attack", "Damage", "Shapeshift", "Bear"]}}
    me = _conditions({"Attack", "Shapeshift", "Bear", "Damage"}, gems,
                     {"Spark": 0.2, "Infernal Cry": 0.1, "Furious Slam": 0.3})
    back, spell, names, how = conditions.Conditions._unbound_visits(me, 1.5)
    assert back == pytest.approx(0.3) and spell == pytest.approx(0.2) and names == ["Spark"]
    human = _conditions({"Spell", "Damage"}, gems, {"Spark": 0.2})
    assert conditions.Conditions._unbound_visits(human, 1.5) is None  # a Human-form main skill: not read here
