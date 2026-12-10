"""POBA1: the PoB audit's fixes (builder/search/pobaudit1.py). Pure: no PoB."""

from __future__ import annotations

from builder import rules10
from builder.search import models, pobaudit1

SUPPORT = {pobaudit1.ARAKAALI_PER: 8, pobaudit1.ARAKAALI_MAX: 40}


def _main():
    return models.Skill.of({"name": "Poisonburst Arrow", "group": 1}) if hasattr(models.Skill, "of") else \
        models.Skill(name="Poisonburst Arrow", group=1)


def test_arakaali_more_caps_at_40_percent_under_1_0_and_at_40_poisons_under_0_5():
    assert pobaudit1.arakaali_more(8, 40, 3, True) == 24
    assert pobaudit1.arakaali_more(8, 40, 10, True) == 40
    assert pobaudit1.arakaali_more(8, 40, 10, False) == 80
    assert pobaudit1.arakaali_more(8, 40, 50, False) == 320
    assert pobaudit1.arakaali_more(8, 40, 0, True) == 0


def test_arakaali_counts_the_main_skills_poisons_up_to_the_limit():
    main = _main()
    stats = {"PoisonStackPotential": 0.5, "PoisonStacksMax": 4}  # 2 Poisons running, limit 4
    mods, notes = pobaudit1.arakaali_lust_model(main, SUPPORT, stats)
    assert len(mods) == 1 and mods[0]["name"] == "Damage" and mods[0]["type"] == "MORE"
    assert mods[0]["value"] == 16 and mods[0].get("modFlags") == ["Hit"]
    assert notes[0]["entry"] == pobaudit1.ARAKAALI_ENTRY
    # past the limit: the lower reading leads (the Poisons that act), the uncapped count a row
    mods, notes = pobaudit1.arakaali_lust_model(main, SUPPORT, {"PoisonStackPotential": 3.0, "PoisonStacksMax": 1})
    assert mods[0]["value"] == 8
    assert "24.0%" in notes[0]["basis"]


def test_arakaali_needs_the_support_and_poisons():
    main = _main()
    assert pobaudit1.arakaali_lust_model(main, {}, {"PoisonStackPotential": 1, "PoisonStacksMax": 1}) == ([], [])
    mods, notes = pobaudit1.arakaali_lust_model(main, SUPPORT, {"PoisonStackPotential": 0, "PoisonStacksMax": 1})
    assert mods == [] and notes
    assert pobaudit1.arakaali_lust_model(None, SUPPORT, {}) == ([], [])
    assert pobaudit1.arakaali_lust_model(main, SUPPORT, {"PoisonStackPotential": 1, "PoisonStacksMax": 1},
                                         {pobaudit1.ARAKAALI_ENTRY}) == ([], [])


def test_own_extra_charges_adds_the_skills_quality_chance_to_its_own_lines_only():
    rows = [{"name": "Siphoning Strike", "levelStats": {pobaudit1.OWN_EXTRA_CHARGE_STAT: 50}},
            {"name": "Combat Frenzy", "levelStats": {}},
            {"name": "Power Siphon", "disabled": True, "levelStats": {pobaudit1.OWN_EXTRA_CHARGE_STAT: 10}}]
    lines = [{"source": "gem:Siphoning Strike", "text": "grant you a Power Charge"},
             {"source": "gem:Power Siphon", "text": "gain a Power Charge on kill"},
             {"source": "item:Ring", "text": "grant you a Power Charge"}]
    got = pobaudit1.own_extra_charges(rows, lines, {"grant you a Power Charge": (0.3, 0.15)})
    assert got["grant you a Power Charge"] == (0.8, 0.15)
    assert "gain a Power Charge on kill" not in got
    capped = pobaudit1.own_extra_charges(rows, lines, {"grant you a Power Charge": (0.7, 0.0)})
    assert capped["grant you a Power Charge"] == (1.0, 0.0)
    assert pobaudit1.own_extra_charges([], lines, {}) == {}


def test_attack_speed_cost_model_scales_the_main_skills_cost_by_its_attack_speed_modifiers():
    main = _main()
    mods, notes = pobaudit1.attack_speed_cost_model(
        main, {"found": True, "scales": True, "inc": 30, "more": 1.1})
    assert len(mods) == 1 and mods[0]["name"] == "Cost" and mods[0]["type"] == "MORE"
    assert abs(mods[0]["value"] - 43.0) < 1e-6  # 1.3 x 1.1 = 1.43
    assert notes[0]["value"] == "x1.430" and notes[0]["entry"] == pobaudit1.SPEED_COST_ENTRY
    slow, _ = pobaudit1.attack_speed_cost_model(main, {"found": True, "scales": True, "inc": -20, "more": 1})
    assert abs(slow[0]["value"] + 20.0) < 1e-6  # less attack speed: a lower cost
    assert pobaudit1.attack_speed_cost_model(main, {"found": True, "scales": False, "inc": 30, "more": 1}) == ([], [])
    assert pobaudit1.attack_speed_cost_model(main, {"found": True, "scales": True, "inc": 0, "more": 1}) == ([], [])
    assert pobaudit1.attack_speed_cost_model(main, {"found": True, "scales": True, "inc": 30, "more": 1},
                                             {pobaudit1.SPEED_COST_ENTRY}) == ([], [])


def test_plague_bearer_fresh_bonus_holds_only_for_poisons_on_an_unpoisoned_boss():
    import math
    stat = pobaudit1.PLAGUE_FRESH_STAT
    mods, notes = pobaudit1.plague_bearer_fresh_model({stat: 60}, {"PoisonStackPotential": 1.0, "PoisonStacksMax": 1})
    assert len(mods) == 1 and mods[0]["name"] == "AilmentMagnitude" and mods[0]["type"] == "INC"
    assert mods[0]["keywordFlags"] == ["Poison"]
    assert abs(mods[0]["value"] + 60 * (1 - math.exp(-1.0))) < 0.01
    assert notes[0]["entry"] == pobaudit1.PLAGUE_FRESH_ENTRY
    none, note = pobaudit1.plague_bearer_fresh_model({stat: 60}, {"PoisonStackPotential": 0, "PoisonStacksMax": 1})
    assert none == [] and note  # no Poisons kept up: the whole bonus holds
    assert pobaudit1.plague_bearer_fresh_model({}, {"PoisonStackPotential": 1, "PoisonStacksMax": 1}) == ([], [])
    assert pobaudit1.plague_bearer_fresh_model({stat: 60}, {"PoisonStackPotential": 1, "PoisonStacksMax": 1},
                                               {pobaudit1.PLAGUE_FRESH_ENTRY}) == ([], [])
