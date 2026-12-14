"""PBEXPORT6 (BUILDTEST6 bt19 via the manager 13 Dec 15:40, an OVERCOUNT over the 1.0 overlay): Armour Implosion's
Implosion goes off only when a supported hit Consumes Fully Broken Armour, and the supported skill Breaks no Armour
itself (conditions.ARMOUR_IMPLOSION's note). bt19's ON Titan Earthquake had 57% of its DPS from the Implosion with the
boss never Fully Broken. Pure (stand-in builds)."""
from __future__ import annotations

import types

import pytest

from builder.search import assumptions, conditions

LINE = "Break 100 Armour on Hit"
STATS = {"Speed": 1.0, "HitChance": 100, "CritChance": 0, "_main_types": {"Attack"}, "_enemy_armour": 1200}


def test_a_supported_main_breaks_no_armour_so_nothing_implodes(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    plain = conditions._armour_broken([LINE], dict(STATS))[0]
    stats = {**STATS, "_main_cannot_break": True, "_implosion_uses": 1.0}
    up, basis = conditions._armour_broken([LINE], stats)
    assert plain == pytest.approx(0.5) and up == 0.0 and basis == ""
    assert not stats.get("_implosion_rate")


def test_another_skill_s_breaks_feed_one_implosion_a_consume(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    # a side group Breaks 100 Armour a second (12 s to Fully Break 1200); the main's 1 hit/s Consumes each Full Break
    stats = {**STATS, "_main_cannot_break": True, "_implosion_uses": 1.0,
             "_break_others": [("Side Slam", 100.0, "Side Slam 100/s")]}
    up, basis = conditions._armour_broken([LINE], stats)
    cycle = 12.0 + 0.5  # (Breaking, then Consumed 0.5 s in on average)
    assert stats["_implosion_rate"] == pytest.approx(1 / cycle)
    assert "Breaks no Armour" in basis and "Side Slam" in basis and up == pytest.approx(0.5 / cycle)
    assert stats["_battershout_rate"] == 0


def _build(rate, how, speed=2.0, main_name="Earthquake"):
    groups = [{"index": 1, "enabled": True, "gems": [{"name": "Earthquake"}, {"name": "Armour Implosion"}],
               "skills": [{"name": "Earthquake"}, {"name": "Implosion"}]}]
    b = types.SimpleNamespace(groups=lambda: groups, armour_implosion=(rate, how),
                              call=lambda what, **kw: {"rates": [{"name": "Implosion", "speed": speed}]})
    return b, types.SimpleNamespace(name=main_name)


def test_pob_s_implosion_entry_is_scaled_to_the_consumes():
    build, main = _build(0.0, "no Armour Break source in the build: no Full Break for it to Consume")
    mods, notes = assumptions.armour_implosion(build, main)
    assert mods == [] and notes[0]["full_dps"] == {"Implosion": 0.0} and "no Armour Break source" in notes[0]["basis"]
    build, main = _build(0.1, "cycle")
    _, notes = assumptions.armour_implosion(build, main)
    assert notes[0]["full_dps"]["Implosion"] == pytest.approx(0.05)


def test_no_implosion_no_change():
    groups = [{"index": 1, "enabled": True, "gems": [{"name": "Earthquake"}], "skills": [{"name": "Earthquake"}]}]
    build = types.SimpleNamespace(groups=lambda: groups, call=lambda what, **kw: {"rates": []})
    assert assumptions.armour_implosion(build, types.SimpleNamespace(name="Earthquake")) == ([], [])
