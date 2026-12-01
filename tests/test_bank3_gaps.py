"""BANK3: the labelled gaps read (Walking Calamity's buff at the opening Rage climb, ...)."""

import pytest

from builder.search import bosses, conditions


def test_boosted_climb_matches_the_triangles():
    assert conditions.ramp_deficit_boosted(30, 2, 0.1, 60, 0, 10) == conditions.ramp_deficit(30, 2, 0.1, 60)
    # (no fill: a 30-Rage climb at 2 + 5 a second ends inside the buff: 30^2 / (2 x 7))
    assert conditions.ramp_deficit_boosted(30, 2, 0.0, None, 5, 10) == pytest.approx(30 * 30 / 14)
    # (100 Rage: 10 s at 7/s (650 Rage-seconds), then 30 left at 2/s (225))
    assert conditions.ramp_deficit_boosted(100, 2, 0.0, None, 5, 10) == pytest.approx(875.0)
    assert conditions.ramp_deficit_boosted(100, 2, 0.2, 60, 5, 10) < conditions.ramp_deficit(100, 2, 0.2, 60)


def test_calamity_start_needs_uses_and_glory_that_survives_the_gap():
    assert conditions.calamity_start({"_boss": "The King in the Mists"}) == (0.0, "")  # (no Walking Calamity uses)
    seconds, how = conditions.calamity_start({"_calamity_up": (0.3, ""), "_boss": "The King in the Mists"})
    assert seconds == 10.0 and "first targetable moment" in how  # (the King's 5 + 2 s keeps 50 Glory)
    seconds, how = conditions.calamity_start({"_calamity_up": (0.3, ""), "_boss": bosses.WORST})
    assert seconds == 0.0 and "not read" in how  # (the worst case: the Raven's 49 s empties it)


def test_aberration_walk_row_refills_before_the_gap():
    from builder.search import bank

    start = bank.fight_start(bank.charges("Power", 10.0), 3.0, full=3.0, stats={"_boss": "The Aberration"})
    row = dict(start.rows)
    label = next(k for k in row if k.startswith("refilled on the walk's monsters"))
    assert row[label] == 3.0  # (8.5 s after a refill keeps 10 s charges)
    assert start.value == 0.0  # (the headline: the 5 s load + 8.5 s = 13.5 s outlasts 10 s)


def test_rage_on_mana_spent_runs_in_the_walk_in():
    from builder.search import bank

    line = "Gain 8 Rage after Spending a total of 200 Mana"
    stats = {"ManaPerSecondCost": 100.0, "ManaRegenRecovery": 40.0}
    (t,) = conditions._walk_in_mana_rage([line], stats)
    assert t.amount == 8.0 and t.every == 5.0  # (held to the 40 Mana/s regeneration: 200 / 40)
    assert conditions._walk_in_mana_rage([line], {"ManaPerSecondCost": 0.0, "ManaRegenRecovery": 40.0}) == []
    found = conditions.rage_bank_sources([line], stats, 0.0)
    assert found["timed"] and found["timed"][0].every == 5.0
    # (a 4 s loss pause and 5 s between gains: each gain decays 1 s at 5/s before the next; from 0 over 13 s: 8, 8 -> 3+8)
    assert bank.through(bank.RAGE, 0.0, 13.0, found["timed"], 30.0) > 0


def test_player_paced_boss_waits_for_the_builds_own_gains():
    from builder.search import bank

    regen = (bank.Timed(5.0, None, "Eternal Rage"),)
    assert bank.paced_waits("Olroth, Origin of the Fall") == (31.0,)
    assert bank.paced_waits("Atziri, the Fell Serpent") == () and bank.paced_waits("The King in the Mists") == ()
    assert bank.fight_start(bank.RAGE, 30.0, regen, full=0.0, stats={"_boss": "Vessel of Kulemak"}).value == 30.0
    # (a carried bank still reads engaging at once: the load only)
    assert bank.fight_start(bank.RAGE, 30.0, (), full=30.0, stats={"_boss": "Vessel of Kulemak"}).value > 0
    assert bank.fight_start(bank.RAGE, 30.0, regen, full=0.0, stats={"_boss": bosses.WORST}).value == 10.0


def test_a_corpse_targeting_main_skill_gets_no_walk_in_mana_rage():
    line = "Gain 8 Rage after Spending a total of 200 Mana"
    stats = {"ManaPerSecondCost": 100.0, "ManaRegenRecovery": 40.0, "_main_types": {"Spell", "TargetsDestructibleCorpses"}}
    assert conditions._walk_in_mana_rage([line], stats) == []
    stats["_main_types"] = {"Spell", "Area"}
    assert len(conditions._walk_in_mana_rage([line], stats)) == 1


def test_links_commands_and_mana_drain_get_no_walk_in_mana_rage():
    line = "Gain 8 Rage after Spending a total of 200 Mana"
    base = {"ManaPerSecondCost": 100.0, "ManaRegenRecovery": 40.0}
    for types, main in (({"Spell", "Link"}, "Soul Link"), ({"CommandsMinions"}, "Command: Bone Storm"),
                        ({"Spell"}, "Mana Drain"), ({"Minion"}, "Bind Spectre")):
        assert conditions._walk_in_mana_rage([line], {**base, "_main_types": types, "_main_skill": main}) == []
    assert len(conditions._walk_in_mana_rage([line], {**base, "_main_types": {"Spell"}, "_main_skill": "Spark"})) == 1
