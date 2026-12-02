"""MECHC71: flasks whose use adds damage, for the button count (THE USER, 27 Nov ~10:45; flasks.damage_flasks)."""
from builder.search import flasks

MAELSTROM = ("Rarity: UNIQUE\nMelting Maelstrom\nUltimate Mana Flask\nEffect is not removed when Unreserved Mana is Filled\n"
             "(200-250)% increased Duration\nEvery 3 seconds during Effect, deal 100% of Mana spent in those seconds as "
             "Chaos Damage to Enemies within 3 metres\nDeals 25% of current Mana as Chaos Damage to you when Effect ends")
WARRIOR = ("Rarity: UNIQUE\nBlood of the Warrior\nGargantuan Life Flask\n90% less Life Recovered\n"
           "Gain 4 Rage when Hit by an Enemy during effect\nNo Inherent loss of Rage during effect")
PLAIN_LIFE = "Rarity: MAGIC\nUltimate Life Flask\n50% increased Amount Recovered"
PLAIN_MANA = "Rarity: MAGIC\nUltimate Mana Flask\n50% increased Amount Recovered"
LAVIANGA = "Rarity: UNIQUE\nLavianga's Spirits\nGargantuan Mana Flask\nThis Flask cannot be Used but applies its Effect constantly"
OPPORTUNITY = ("Rarity: UNIQUE\nOpportunity\nUltimate Life Flask\nCannot be Used manually\n"
               "Used when you release a skill with Perfect Timing")
FLASK = {"kind": "Flask"}


def test_melting_maelstrom_is_a_damage_flask_with_its_pulses():
    out = flasks.damage_flasks({"Flask 2": ("Melting Maelstrom", MAELSTROM, FLASK)}, [], added={"Melting Maelstrom": 1234.0})
    assert [(row["slot"], row["name"], row["dps"]) for row in out] == [("Flask 2", "Melting Maelstrom", 1234.0)]
    assert "Chaos damage" in out[0]["why"][0]


def test_recovery_only_flasks_stay_free():
    slots = {"Flask 1": ("Ultimate Life Flask", PLAIN_LIFE, FLASK), "Flask 2": ("Ultimate Mana Flask", PLAIN_MANA, FLASK)}
    assert flasks.damage_flasks(slots, ["30% increased Movement Speed during any Flask Effect",
                                        "+50% to Chaos Resistance during any Flask Effect"]) == []


def test_build_lines_a_drink_turns_on_make_it_a_damage_flask_by_pool():
    slots = {"Flask 1": ("Ultimate Life Flask", PLAIN_LIFE, FLASK), "Flask 2": ("Ultimate Mana Flask", PLAIN_MANA, FLASK)}
    anyf = flasks.damage_flasks(slots, ["25% increased Damage during any Flask Effect"])
    assert [row["slot"] for row in anyf] == ["Flask 1", "Flask 2"]
    mana = flasks.damage_flasks(slots, ["8% increased Attack and Cast Speed during Effect of any Mana Flask",
                                        "10% increased Cast Speed if you've used a Mana Flask Recently"])
    assert [row["slot"] for row in mana] == ["Flask 2"]
    life = flasks.damage_flasks(slots, ["Gain 8 Rage when you use a Life Flask"])
    assert [row["slot"] for row in life] == ["Flask 1"]


def test_blood_of_the_warrior_always_counts_even_measured_as_adding_nothing():
    # (MECHC86: THE USER, 29 Nov ~08:45: an own-line damage flask is a button whenever picked, whatever the reason; before,
    # a measured 0 (a spell build's Rage: 2b75e's 0238 on Ice Nova) dropped it)
    slots = {"Flask 1": ("Blood of the Warrior", WARRIOR, FLASK)}
    assert [row["dps"] for row in flasks.damage_flasks(slots, [])] == [None]  # (not measured: counted, labelled)
    assert [row["dps"] for row in flasks.damage_flasks(slots, [], measured={"Flask 1": 900.0})] == [900.0]
    spell = flasks.damage_flasks(slots, [], measured={"Flask 1": 0.0}, main_types={"Spell", "Nova"})
    assert [(row["dps"], row["own"]) for row in spell] == [(0.0, True)]
    assert any("a button all the same" in why for why in spell[0]["why"])


def test_a_build_line_flask_measured_at_nothing_stays_free():
    slots = {"Flask 1": ("Ultimate Life Flask", PLAIN_LIFE, FLASK)}
    lines = ["25% increased Damage during any Flask Effect"]
    assert [row.get("own") for row in flasks.damage_flasks(slots, lines)] == [None]
    assert flasks.damage_flasks(slots, lines, measured={"Flask 1": 0.0}) == []


def test_flasks_used_without_a_press_are_never_buttons():
    slots = {"Flask 1": ("Opportunity", OPPORTUNITY, FLASK), "Flask 2": ("Lavianga's Spirits", LAVIANGA,
                                                                          {"kind": "Flask", "constant": True})}
    assert flasks.damage_flasks(slots, ["25% increased Damage during any Flask Effect"]) == []
    assert flasks.damage_flasks({"Charm 1": ("Ruby Charm", "Ruby Charm", {"kind": "Charm"})},
                                ["30% increased Damage while you have an active Charm"]) == []


def test_lines_reach_only_the_main_skills_kind():
    # (MECHC71's 2b75e probe: Crystal Elixir's Attack line on an Ice Nova build is no damage flask)
    slots = {"Flask 1": ("Ultimate Life Flask", PLAIN_LIFE, FLASK), "Flask 2": ("Ultimate Mana Flask", PLAIN_MANA, FLASK)}
    attack_line = "40% increased Elemental Damage with Attack Skills during any Flask Effect"
    assert flasks.damage_flasks(slots, [attack_line], main_types={"Spell", "Nova"}) == []
    assert len(flasks.damage_flasks(slots, [attack_line], main_types={"Attack", "Melee"})) == 2
    spell_lines = ["30% increased Spell Damage during any Flask Effect", "10% increased Cast Speed during any Flask Effect"]
    assert flasks.damage_flasks(slots, spell_lines, main_types={"Attack"}) == []
    both = ["8% increased Attack and Cast Speed during Effect of any Mana Flask", "25% increased Damage during any Flask Effect"]
    assert [row["slot"] for row in flasks.damage_flasks(slots, both, main_types={"Spell"})] == ["Flask 1", "Flask 2"]
    warrior = {"Flask 1": ("Blood of the Warrior", WARRIOR, FLASK)}
    # (Rage: Attack damage only; MECHC86: its OWN Rage line still makes it a button, THE USER 29 Nov; the build's Rage
    # line on a spell build adds no reason of its own)
    spell = flasks.damage_flasks(warrior, ["Gain 8 Rage when you use a Life Flask"], main_types={"Spell"})
    assert [row.get("own") for row in spell] == [True]
    assert not any("turns on" in why for why in spell[0]["why"])
    assert len(flasks.damage_flasks(warrior, [], main_types={"Attack"})) == 1


def test_charge_lapse_reads_the_phase_gates_once_never_with_absent_too():
    """MECHC71 (the manager 27 Nov 14:21; MECH-B's bosses.transitions): a preset with gates reads its transitions, once a
    fight each; its ABSENT entry holds the same breaks and is not read as well. Without gates: ABSENT as before."""
    import pytest

    from builder.search import bosses, conditions

    events, every, source = conditions.lapse_events("Arbiter of Ash")
    assert [t for t, _ in events] == [9.0] and every is None and "transitions" in source
    # the worst case's own field: the longest pause among the named presets (never its own gate: the ruling below)
    (pause,), w_every, w_source = conditions.lapse_events(bosses.WORST)
    longest = max(t for n in conditions.lapse_presets() for t, _ in conditions.lapse_events(n)[0] if t)
    assert pause[0] == longest >= 38.0 and w_every is None and "longest pause" in w_source
    z_events, z_every, z_source = conditions.lapse_events("Zarokh, the Temporal")
    assert z_every == (50.0, 70.0) and z_source == "bosses.absent" and z_events == bosses.ABSENT["Zarokh, the Temporal"][0]
    # the King: one 38 s maze a fight, not two (its ABSENT entry is the same break)
    king, how = conditions.charge_lapse({"_boss": "The King in the Mists", "_fight_on": 30.0}, 3.0, 1.5, 15.0)
    assert king == pytest.approx(3.0 - 3.0 * 3.0 / (2 * 1.5) / 30.0) and "transitions" in how and "once a fight" in how
    # the Arbiter's 9 s gate drops an 8 s charge every time; the worst case reads it too, no stand-in said
    arb, how = conditions.charge_lapse({"_boss": "Arbiter of Ash", "_fight_on": 30.0}, 3.0, 1.5, 8.0)
    assert arb == pytest.approx(3.0 - 3.0 * 3.0 / (2 * 1.5) / 30.0) and "9 s" in how
    # against a 15 s duration the 9 s gate rarely catches every charge (e^(-1.5 x 6) < 0.1%): nothing drops
    held, how = conditions.charge_lapse({"_boss": "Arbiter of Ash", "_fight_on": 30.0}, 3.0, 1.5, 15.0)
    assert held == 3.0 and "no lapse against" in how
    # the worst case reads the harshest preset (the King's 38 s maze drops a 15 s charge), not the Arbiter's gate
    worst, how = conditions.charge_lapse({"_fight_on": 30.0}, 3.0, 1.5, 15.0)
    assert worst == pytest.approx(king) and "harshest preset's" in how
    # Olroth's revive has no length: nothing drops (said)
    olroth, how = conditions.charge_lapse({"_boss": "Olroth, Origin of the Fall", "_fight_on": 30.0}, 3.0, 1.5, 8.0)
    assert olroth == 3.0 and "unknown length" in how


def test_the_worst_case_lapse_never_reads_its_own_gate(monkeypatch):
    """THE MANAGER'S RULING (27 Nov 21:33, from MECHB74): the default boss takes EACH effect at its worst. MECH-B's A42-1
    makes the worst case's gate a 0 s pause (the refill's worst); the lapse reads the longest pause among the presets'
    gates instead, whatever bosses.GATES[WORST] holds."""
    import pytest

    from builder.search import bosses, conditions

    stats = {"_fight_on": 30.0}
    before = conditions.charge_lapse(stats, 3.0, 1.5, 15.0)
    before_field = conditions.lapse_events(bosses.WORST)
    zero = tuple(g._replace(seconds=0.0) for g in bosses.GATES[bosses.WORST])
    monkeypatch.setitem(bosses.GATES, bosses.WORST, zero)
    assert bosses.transitions(bosses.WORST) and all(t == 0.0 for t, _ in bosses.transitions(bosses.WORST))
    assert conditions.lapse_events(bosses.WORST) == before_field
    after = conditions.charge_lapse(stats, 3.0, 1.5, 15.0)
    assert after == before and after[0] < 3.0
    king, _ = conditions.charge_lapse({**stats, "_boss": "The King in the Mists"}, 3.0, 1.5, 15.0)
    assert after[0] <= king + 1e-9
    monkeypatch.setattr(conditions, "WORST_LAPSE", False)  # (MECHC69's reading: no lapse for the worst case)
    assert conditions.charge_lapse(stats, 3.0, 1.5, 15.0) == (3.0, "")


def test_without_the_gate_reading_the_worst_case_takes_the_stand_in(monkeypatch):
    import pytest

    from builder.search import conditions

    monkeypatch.setattr(conditions, "GATE_LAPSE", False)
    held, how = conditions.charge_lapse({"_fight_on": 30.0}, 3.0, 1.5, 15.0)
    assert held == pytest.approx(3.0 - 3.0 * 3.0 / (2 * 1.5) / 30.0) and "harshest preset's" in how


def test_maelstrom_pulses_count_every_skills_mana_spend():
    """MECHC71 (the manager 27 Nov 15:59, item 3; POE2T5301: 2b75b's main skill costs no Mana, so its pulses read 0):
    "Mana spent in those seconds" is every skill's, so the other groups' spend adds to the main skill's."""
    import pytest

    from builder.search import models

    line = ("Every 3 seconds during Effect, deal 100% of Mana spent in those seconds as Chaos Damage to Enemies within "
            "3 metres")
    lines = [{"source": "item:Flask 2", "text": line}]
    alone, _ = models.maelstrom_model(lines, {"ManaPerSecondCost": 0.0})
    both, notes = models.maelstrom_model(lines, {"ManaPerSecondCost": 10.0}, side=(25.0, "Cry 25 Mana x 1/s"))
    assert alone == 0.0 and both == pytest.approx(35.0)
    assert "other skills 25.0 Mana/s" in notes[0]["basis"] and "35.0 Mana/s in all" in notes[0]["basis"]
    (inp,) = models.maelstrom_inputs(lines, both, side=25.0)
    assert inp["fn"] == "maelstrom" and inp["args"]["side"] == 25.0


def test_side_mana_spend_sums_the_other_groups_costs_at_their_rates():
    import pytest
    from types import SimpleNamespace

    from builder.search import assumptions

    groups = [{"index": 1, "gems": [{"name": "Main", "support": False}]},
              {"index": 2, "gems": [{"name": "Cry", "support": False}]},
              {"index": 3, "gems": [{"name": "Aura", "support": False}]},
              {"index": 4, "enabled": False, "gems": [{"name": "Off", "support": False}]}]
    asked = []

    def call(name, **kw):
        asked.append(kw.get("indices"))
        return {"rates": [{"index": 2, "name": "Cry", "manaCost": 30.0, "cooldown": 6.0},
                          {"index": 3, "name": "Aura", "manaCost": 0.0}]}

    build = SimpleNamespace(main_group=lambda: groups[0], groups=lambda: groups, call=call)
    total, how = assumptions.side_mana_spend(build)
    assert asked == [[2, 3]] and total == pytest.approx(30.0 / 6.0) and "Cry 30.0 Mana" in how
    none = SimpleNamespace(main_group=lambda: groups[0], groups=lambda: groups[:1], call=call)
    assert assumptions.side_mana_spend(none) == (0.0, "")


def test_an_own_line_row_is_a_button_name_whatever_its_measure():
    """(MECHC86; THE USER, 29 Nov) constraints.damage_flask_button counts a row marked "own" at 0 DPS or "counts" False."""
    from builder.request.constraints import damage_flask_button

    row = {"slot": "Flask 1", "name": "Blood of the Warrior", "dps": 0.0, "why": ["Rage"], "own": True}
    assert damage_flask_button(row) == "Flask: Blood of the Warrior"
    assert damage_flask_button({**row, "counts": False}) == "Flask: Blood of the Warrior"
    assert damage_flask_button({**row, "own": False}) is None
