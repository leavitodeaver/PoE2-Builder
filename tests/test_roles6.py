"""ROLES6 (THE USER 17 Dec: "when you take / are Hit with <Type> damage" effects read the type you TAKE, after your own
"taken as" lines): the charm ailment-trigger gate and the "Hit with <Type> Recently" share."""
from __future__ import annotations

from dataclasses import replace

import pytest

from builder.search import assumptions as a
from builder.search import boss_hits, flasks

ZAROKH = "Zarokh, the Temporal"  # (Physical hits only: boss_hits.HIT_TABLE)
COIL = {"DamageShiftPhysicalToLightning": 40.0, "DamageShiftPhysicalToPhysical": 60.0}


def test_carried_by_reads_the_types_you_take():
    table = boss_hits.shift_table(COIL)
    assert boss_hits.carried_by({"Physical": 1}, None, "Lightning") == []
    assert boss_hits.carried_by({"Physical": 1}, table, "Lightning") == ["Physical"]
    assert boss_hits.carried_by(("Physical",), table, "Physical") == ["Physical"]
    gone = boss_hits.shift_table({"DamageShiftPhysicalToLightning": 100.0, "DamageShiftPhysicalToPhysical": 0.0})
    assert boss_hits.carried_by(("Physical",), gone, "Physical") == []
    assert boss_hits.carried_by({"Lightning": 3}, None, "Lightning") == ["Lightning"]


SHOCK = "Used when you become Shocked"


def _gain(**kw):
    return replace(flasks.Charges(), boss_hits=0.5, boss_types=("Physical",), ailments=(("Shock", 0.2, "x"),), **kw)


def test_a_shock_charm_fires_when_physical_reaches_you_as_lightning():
    rate, how = flasks.trigger_rate(SHOCK, _gain(taken_types=("Physical", "Lightning")))
    assert rate == pytest.approx(0.2)


def test_a_shock_charm_stays_off_when_nothing_reaches_you_as_lightning():
    rate, how = flasks.trigger_rate(SHOCK, _gain(taken_types=("Physical",)))
    assert rate == 0.0 and "none reaches you as Lightning" in how
    # (a stand-in Charges without taken_types: the boss's own types, as before)
    assert flasks.trigger_rate(SHOCK, _gain())[0] == 0.0


def test_a_take_type_charm_falls_back_to_the_types_you_take():
    rate, how = flasks.trigger_rate("Used when you take Lightning damage from a Hit",
                                    _gain(taken_types=("Physical", "Lightning")))
    assert rate == pytest.approx(0.5) and "damage you take" in how


def _recent(kind, extra=None):
    stats = {"EvadeChance": 0.0, "EffectiveBlockChance": 0.0, **(extra or {})}
    return a.Assumptions.boss_hit_recently_share(ZAROKH, kind, stats)


def test_hit_with_lightning_recently_reads_physical_taken_as_lightning(monkeypatch):
    monkeypatch.setattr(a, "HIT_WITH_TAKEN_AS", True)
    assert _recent("Lightning")[0] == 0.0
    share, how = _recent("Lightning", COIL)
    phys = _recent("Physical")[0]
    assert share == pytest.approx(phys) and share > 0 and "taken as Lightning" in how
    # (all of it moved away: no Physical hit reaches you)
    gone = {"DamageShiftPhysicalToLightning": 100.0, "DamageShiftPhysicalToPhysical": 0.0}
    assert _recent("Physical", gone)[0] == 0.0


def test_hit_with_recently_switch_off_reads_the_boss_types(monkeypatch):
    monkeypatch.setattr(a, "HIT_WITH_TAKEN_AS", False)
    assert _recent("Lightning", COIL)[0] == 0.0


def test_no_shift_reads_as_before(monkeypatch):
    boss = "Arbiter of Divinity"
    stats = {"EvadeChance": 0.0, "EffectiveBlockChance": 0.0}
    monkeypatch.setattr(a, "HIT_WITH_TAKEN_AS", True)
    on = a.Assumptions.boss_hit_recently_share(boss, "Lightning", stats)
    monkeypatch.setattr(a, "HIT_WITH_TAKEN_AS", False)
    off = a.Assumptions.boss_hit_recently_share(boss, "Lightning", stats)
    assert on == off
