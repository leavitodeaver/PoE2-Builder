"""MECHD32 (10 Dec): Escalating Mayhem and the Hazard shred count Hazards through NEWS1's shared reader
(models.hazard_sources; AUDIT68's move): a 1.0 trap with Rearm I counts, which the old HAZARD_SKILLS list missed."""
import math
from types import SimpleNamespace

import pytest

from builder.search import conditions, models

MAYHEM = ["10% increased Damage for each Hazard triggered Recently, up to 50%"]
SHRED = ["Enemies affected by your Hazards Recently have 25% reduced Armour"]


def _build():
    groups = [{"index": 1, "gems": [{"name": "Spark", "enabled": True}]},
              {"index": 2, "gems": [{"name": "Fire Trap", "enabled": True}, {"name": "Rearm I", "enabled": True}]}]
    gems = {"Fire Trap": {"tags": ["hazard"], "weaponTypes": ["TrapTool"]}, "Spark": {"tags": ["spell"]}}
    return SimpleNamespace(ctx=SimpleNamespace(gems=gems),
                           call=lambda name, indices=None, **_: {"groups": groups} if name == "groups"
                           else {"rates": [{"name": "Fire Trap"}]})


def test_both_readers_count_a_trap_and_its_rearm_through_the_shared_reader(monkeypatch):
    from builder import rules10

    monkeypatch.setattr(models, "press_choices", lambda build: {})
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, presses: (0.5, "pressed", False))
    spark = models.Skill("Spark", group=1, spell=True)
    sources = models.hazard_sources(_build(), spark, {"Speed": 2.0}, texts=[])
    assert [r["name"] for r in sources] == ["Fire Trap"]
    rearm = (25.0 if rules10.on() else 20.0) / 100  # (Rearm I at the rules in force: 1.0.0 line 1323)
    assert sources[0]["rearm"] == pytest.approx(rearm)
    rate = 0.5 * (1 + rearm)
    mods, notes = models.escalating_mayhem_model(MAYHEM, {"Speed": 2.0}, spark, {}, sources)
    assert mods == [models.line("1% increased Damage", min(50.0, 10 * rate * models.RECENTLY))]
    assert "Fire Trap" in notes[0]["basis"] and "rearms" in notes[0]["basis"]
    # (the old list had no traps: 0 there, the UNDERCOUNT this move closes)
    assert models.escalating_mayhem_model(MAYHEM, {"Speed": 2.0}, spark, {})[0] == []
    mods, notes = models.hazard_shred_model(SHRED, {"Speed": 2.0}, spark, {}, frozenset(), sources)
    share = 1 - math.exp(-rate * models.RECENTLY)
    assert mods[0]["value"] == pytest.approx(-25 * share, abs=1e-3) and notes[0]["value"] == pytest.approx(share, abs=1e-3)
    # a triggered Hazard skill with no group row (an item-granted one) still counts at its trigger rate, once
    rate2, parts = models.hazard_rate_on_boss({}, spark, {"Doedre's Dark Design": 0.25, "Fire Trap": 9.0}, sources)
    assert rate2 == pytest.approx(rate + 0.25) and any("Doedre" in p for p in parts)


def test_the_stand_in_rows_keep_the_old_reading_where_no_build_is_read():
    spear = models.Skill("Spearfield", group=1, attack=True)
    rows = models.hazard_rows_without_build({"Speed": 0.5, "HazardRearmChance": 20}, spear, {"Caltrops": 1.0})
    assert [(r["name"], r["main"]) for r in rows] == [("Spearfield", True), ("Caltrops", False)]
    mods, _ = models.escalating_mayhem_model(MAYHEM, {"Speed": 0.5, "HazardRearmChance": 20}, spear, {})
    assert mods == [models.line("1% increased Damage", 24.0)]


def test_a_side_spearfield_counts_its_own_spears_a_use():
    """(AUDIT69 A67-70) a SIDE Hazard skill's uses x its own Hazards on the boss a use (hazard_side_counts: the group's
    useRates area, the scored boss's radius), as the main's; no area read: one a use."""
    big = {"_boss": "Atziri, the Fell Serpent"}  # (1.0 m: 30 / 9 spears a use at a 6 m field, test_models' MECHB35 case)
    group = {"index": 2, "gems": [{"name": "Spearfield"}]}
    rows = [{"name": "Spearfield", "placed": 0.5, "rearm": 0.0, "main": False, "group": group}]
    build = SimpleNamespace(call=lambda name, indices=None, **_: {"rates": [{"name": "Spearfield", "AreaOfEffectRadius": 60}]})
    counted = models.hazard_side_counts(build, rows, big)
    per = models.hazards_on_boss(models.Skill("Spearfield"), {**big, "AreaOfEffectRadius": 60})[0]
    assert per > 1 and counted[0]["per_use"] == pytest.approx(per)
    rate, parts = models.hazard_rate_on_boss(big, None, {}, counted)
    assert rate == pytest.approx(0.5 * per) and "a use" in parts[0]
    blind = SimpleNamespace(call=lambda name, indices=None, **_: {"rates": [{"name": "Spearfield"}]})
    assert models.hazard_rate_on_boss(big, None, {}, models.hazard_side_counts(blind, rows, big))[0] == pytest.approx(0.5)
