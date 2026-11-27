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


def test_blood_of_the_warrior_counts_unless_measured_as_adding_nothing():
    slots = {"Flask 1": ("Blood of the Warrior", WARRIOR, FLASK)}
    assert [row["dps"] for row in flasks.damage_flasks(slots, [])] == [None]  # (not measured: counted, labelled)
    assert [row["dps"] for row in flasks.damage_flasks(slots, [], measured={"Flask 1": 900.0})] == [900.0]
    assert flasks.damage_flasks(slots, [], measured={"Flask 1": 0.0}) == []  # (a spell build: Rage adds nothing)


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
    assert flasks.damage_flasks(warrior, [], main_types={"Spell"}) == []  # (Rage: Attack damage only)
    assert flasks.damage_flasks(warrior, ["Gain 8 Rage when you use a Life Flask"], main_types={"Spell"}) == []
    assert len(flasks.damage_flasks(warrior, [], main_types={"Attack"})) == 1
