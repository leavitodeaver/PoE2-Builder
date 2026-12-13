"""R10 MODEL14: GEMMAP1's model-needed 1.0 gems. Premeditation and Potential (r10_models10), Potential's Power Charge
consumers (conditions), and the 0.3.0-removed per-quarter-second supports kept out of the search (context.GONE_GEMS).
Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import r10_models10
from builder.search.conditions import Conditions
from builder.search.context import GONE_GEMS


def test_premeditation_scales_with_the_empowered_share():
    mods, notes = r10_models10.premeditation_mods("Boneshatter", 0.5, 2.0, 15.0, "how")
    assert mods[0]["name"] == "Damage" and mods[0]["type"] == "MORE"
    assert mods[0]["value"] == pytest.approx(15.0 * 0.25)
    assert "x1.038" in notes[0]["value"]
    assert r10_models10.premeditation_mods("Boneshatter", 0.0, 2.0, 15.0, "none")[0] == []  # (no Empowerer: x1)
    assert r10_models10.premeditation_mods("Boneshatter", 5.0, 2.0, 15.0, "")[0][0]["value"] == pytest.approx(15.0)


def test_potential_scales_with_the_charges_that_reach_it():
    mods, notes = r10_models10.potential_mods("Spark", 0.6, 2.4, 40.0, "flow")
    assert mods[0]["name"] == "CritChance" and mods[0]["value"] == pytest.approx(10.0)
    assert "cannot generate Power Charges" in notes[0]["basis"]
    assert r10_models10.potential_mods("Spark", 0.0, 2.4, 40.0, "no source")[0] == []  # (no flat rate)
    assert r10_models10.potential_mods("Spark", 1.0, 0.0, 40.0, "")[0] == []


def test_potential_makes_its_hit_skills_power_charge_consumers():
    groups = [{"enabled": True, "gems": [{"name": "Spark"}, {"name": "Potential"}, {"name": "Cast on Critical"}]},
              {"enabled": True, "gems": [{"name": "Fireball"}]},
              {"enabled": False, "gems": [{"name": "Frostbolt"}, {"name": "Potential"}]}]
    fake = SimpleNamespace(build=SimpleNamespace(call=lambda method, **kw: {"groups": groups}))
    types = {"Spark": {"Hit", "Spell"}, "Cast on Critical": {"Meta"}, "Fireball": {"Hit"}, "Frostbolt": {"Hit"},
             "Potential": set()}
    assert Conditions._potential_skills(fake, types) == ["Spark"]
    types["Spark"] |= {"Triggered"}
    assert Conditions._potential_skills(fake, types) == []


def test_the_removed_quarter_second_supports_are_never_offered():
    for name in ("Unabating", "Unyielding", "Unbending", "Untouchable"):
        assert name in GONE_GEMS
    for live in ("Potential", "Premeditation"):
        assert live not in GONE_GEMS
