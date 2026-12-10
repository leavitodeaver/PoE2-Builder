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


def test_rapid_casting_three_counts_spells_over_eight_seconds_with_instant_ones():
    main = models.Skill(name="Spark", group=1, spell=True, cast_time=0.7)
    six = models.Skill(name="Frost Wall", group=2, spell=True, cast_time=0.5, cooldown=6.0)  # 8 s yes, 4 s no
    instant = models.Skill(name="Flame Wall", group=3, spell=True, cast_time=0.0)  # instant: 8 s count only
    three = models.Skill(name="Ice Nova", group=4, spell=True, cast_time=0.8, cooldown=3.0)  # both
    found = [main, six, instant, three]
    mods, notes = pobaudit1.rapid_casting_eight_model(10, found, main, set(), None)
    # 8 s, instants in: 4 Spells; PoB's Recently, non-instant: Spark + Ice Nova = 2; so +10% x 2 more
    assert len(mods) == 1 and mods[0]["name"] == "Speed" and mods[0]["type"] == "INC"
    assert abs(mods[0]["value"] - 20) < 1e-6 and mods[0]["modFlags"] == ["Cast"]
    assert "4.00 Spells per 8 s" in notes[0]["basis"]
    assert pobaudit1.rapid_casting_eight_model(10, [main], main, set(), None) == ([], [])  # only itself: no gap
    assert pobaudit1.rapid_casting_eight_model(0, found, main, set(), None) == ([], [])  # no support
    attack = models.Skill(name="Strike", group=1, attack=True)
    assert pobaudit1.rapid_casting_eight_model(10, found, attack, set(), None) == ([], [])
    assert pobaudit1.rapid_casting_eight_model(10, found, main, set(), None,
                                               {pobaudit1.RAPID_CASTING_ENTRY}) == ([], [])


def test_exposure_uptime_periodic_tries():
    assert pobaudit1.exposure_uptime(4.0, 1.0, 4.0) == 1.0
    assert abs(pobaudit1.exposure_uptime(8.0, 1.0, 4.0) - 0.5) < 1e-9
    assert abs(pobaudit1.exposure_uptime(2.0, 0.5, 4.0) - 0.75) < 1e-9  # two tries in the window
    assert pobaudit1.exposure_uptime(0.0, 1.0, 4.0) == 0.0


def _primal_sets(normal=2.0, final=1.0):
    return [{"label": "Normal Strikes", "Speed": normal, "TotalDPS": 100}, {"label": "Spirits", "Speed": 1.0},
            {"label": "Final Strike", "Speed": final, "TotalDPS": 150}]


def _read(applied=50.0, other=None):
    row = {"exposure": [{"value": 50, "source": pobaudit1.PRIMAL_SOURCE}],
           "resists": [{"value": 45, "source": "Config"}, {"value": -applied, "source": pobaudit1.PRIMAL_SOURCE}]}
    if other:
        row["exposure"].append({"value": other, "source": "Config"})
    return {"found": True, **{e: row for e in ("Fire", "Cold", "Lightning")}}


def test_primal_exposure_cuts_pobs_always_on_50_to_the_final_strikes_uptime():
    main = models.Skill(name="Primal Strikes", group=1, attack=True, stat_set="Normal Strikes")
    # combo 0.5 + 0.5 + 1 = 2 s, Exposure 4 s, every Final Strike lands: up all the time, nothing to cut
    mods, notes = pobaudit1.primal_exposure_model(main, _primal_sets(), 100, False, 4.0, _read())
    assert mods == [] and notes
    # slow combo 0.5 + 0.5 + 7 = 8 s: half the time, so +25 resistance back on each element
    mods, _ = pobaudit1.primal_exposure_model(main, _primal_sets(final=1 / 7), 100, False, 4.0, _read())
    assert {m["name"] for m in mods} == {"FireResist", "ColdResist", "LightningResist"}
    assert all(m["enemy"] and abs(m["value"] - 25) < 1e-6 for m in mods)
    # another Exposure source of 30 holds the floor: 50 -> 30, +20 back
    mods, _ = pobaudit1.primal_exposure_model(main, _primal_sets(final=1 / 7), 100, False, 4.0, _read(other=30))
    assert abs(mods[0]["value"] - 20) < 1e-6
    # PoB applied another source, not Primal Strikes': nothing
    assert pobaudit1.primal_exposure_model(main, _primal_sets(final=1 / 7), 100, False, 4.0, _read(applied=0)) == ([], [])
    other = models.Skill(name="Ice Strike", group=1, attack=True, stat_set="Normal Strikes")
    assert pobaudit1.primal_exposure_model(other, _primal_sets(), 100, False, 4.0, _read()) == ([], [])
    assert pobaudit1.primal_exposure_model(main, _primal_sets(final=1 / 7), 100, False, 4.0, _read(),
                                           {pobaudit1.PRIMAL_EXPOSURE_ENTRY}) == ([], [])


def test_burning_inscription_ground_names_its_fire_from_maximum_mana():
    assert pobaudit1.burning_inscription_fire("Burning Inscription", {"Mana": 1000}) == 200
    assert pobaudit1.burning_inscription_fire("Incinerate", {"Mana": 1000}) is None
    assert pobaudit1.burning_inscription_fire("Burning Inscription", {}) is None


def test_ignited_ground_gives_burning_inscriptions_piece_its_fire():
    from builder.search import conditions
    pieces: list = []
    conditions.ignited_ground({"Burning Inscription": (0.5, "test")}, [], {"Mana": 1000}, None, pieces)
    assert pieces and pieces[0][0] == "Burning Inscription's ground" and pieces[0][3] == 200
    pieces = []
    conditions.ignited_ground({"Incinerate": (0.5, "test")}, [], {"Mana": 1000}, None, pieces)
    assert pieces[0][3] is None


def test_held_share_from_supply_and_other_users():
    import math
    from builder.search import assumptions
    assert pobaudit1.held_share(0.0, 1.0, 0.0, 3, 20.0, assumptions.infusion_found) == 0.0
    assert abs(pobaudit1.held_share(0.1, 0.0, 0.0, 3, 20.0, assumptions.infusion_found) - (1 - math.exp(-2))) < 1e-9
    assert pobaudit1.held_share(0.1, 0.0, 0.0, 3, math.inf, assumptions.infusion_found) == 1.0
    assert 0 < pobaudit1.held_share(0.5, 1.0, 0.0, 3, 20.0, assumptions.infusion_found) < 1


def test_inhibitor_counts_the_infusion_types_held(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    main = _main()
    mods, notes = pobaudit1.inhibitor_infusion_model(4, {"Fire": (1.0, "a"), "Cold": (0.5, "b"), "Lightning": (0.0, "c"),
                                                         "Verisium": (0.0, "d")}, main)
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("Damage", "MORE", 6.0)]
    assert notes[0]["entry"] == pobaudit1.INHIBITOR_ENTRY
    mods, notes = pobaudit1.inhibitor_infusion_model(4, {"Fire": (0.0, "a")}, main)
    assert mods == [] and notes
    assert pobaudit1.inhibitor_infusion_model(4, {"Fire": (1.0, "a")}, main, {pobaudit1.INHIBITOR_ENTRY}) == ([], [])


def test_inhibitor_counts_no_infusions_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert rules10.on()
    mods, notes = pobaudit1.inhibitor_infusion_model(4, {"Fire": (1.0, "a"), "Cold": (1.0, "b")}, _main())
    assert mods == [] and notes and "Charge Inhibitor" in notes[0]["basis"]
    assert pobaudit1.inhibitor_held(None, {}) == {}
