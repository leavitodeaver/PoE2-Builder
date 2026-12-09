"""MECHC73: Uhtred's Rite makes a Life flask a damage flask (AUDIT43 A43-1); Melting Maelstrom's pulses reach 3 metres
(A43-10)."""
from builder.search import flasks, models

LIFE = {"kind": "Flask"}
MAELSTROM = ("Every 3 seconds during Effect, deal 100% of Mana spent in those seconds as Chaos Damage to Enemies within "
             "3 metres")


def group(index, gems, enabled=True, full=False):
    return {"index": index, "enabled": enabled, "fullDPS": full,
            "gems": [{"name": n, "support": s, "enabled": True} for n, s in gems]}


def test_uhtreds_rite_on_the_main_skill_makes_a_life_flask_a_damage_flask():
    groups = [group(1, [("Ice Strike", False), ("Uhtred's Rite", True)]),
              group(2, [("Frost Wall", False), ("Uhtred's Rite", True)], enabled=False)]
    texts = flasks.support_flask_texts(groups, 1)
    assert texts == ["Uhtred's Rite: Supported Skills deal 20% more damage during effect of any Life Flask"]
    slots = {"Flask 1": ("Ultimate Life Flask", "Ultimate Life Flask", LIFE),
             "Flask 2": ("Ultimate Mana Flask", "Ultimate Mana Flask", LIFE)}
    out = flasks.damage_flasks(slots, texts, main_types={"Attack", "Melee"})
    assert [row["slot"] for row in out] == ["Flask 1"]  # (Life only: the Mana flask stays free)


def test_uhtreds_rite_elsewhere_counts_only_in_a_full_dps_group():
    side = [group(1, [("Spark", False)]), group(2, [("Frost Wall", False), ("Uhtred's Rite", True)])]
    assert flasks.support_flask_texts(side, 1) == []
    side[1]["fullDPS"] = True
    assert len(flasks.support_flask_texts(side, 1)) == 1


def lines(text):
    return [{"text": text, "source": "item:Flask 2"}]


def test_maelstrom_pulses_reach_three_metres():
    stats = {"ManaPerSecondCost": 100.0}
    near, notes = models.maelstrom_model(lines(MAELSTROM), stats, metres=2.0)
    assert near == 100.0 and "within the pulses' 3 metres" in notes[0]["basis"]
    assert models.maelstrom_model(lines(MAELSTROM), stats, metres=3.0)[0] == 100.0
    far, notes = models.maelstrom_model(lines(MAELSTROM), stats, metres=5.0)
    assert far == 0.0 and notes and "hit nothing" in notes[0]["basis"]
    assert models.maelstrom_inputs(lines(MAELSTROM), far, metres=5.0) == []
    assert models.maelstrom_inputs(lines(MAELSTROM), near, metres=2.0)
    unset, notes = models.maelstrom_model(lines(MAELSTROM), stats)  # (no distance: within, said)
    assert unset == 100.0 and "No fight distance set" in notes[0]["basis"]


def test_alchemists_boon_alternate_quality_counts_with_advanced_thaumaturgy():
    groups = [group(1, [("Spark", False)]), group(2, [("Alchemist's Boon", False)])]
    groups[1]["gems"][0]["quality"] = 20
    assert flasks.support_flask_texts(groups, 1) == []  # (no Advanced Thaumaturgy: no alternate quality)
    texts = flasks.support_flask_texts(groups, 1, alt_quality=True)
    assert texts == ["Alchemist's Boon (Advanced Thaumaturgy): 20% increased Attack Speed during effect of any Life Flask",
                     "Alchemist's Boon (Advanced Thaumaturgy): 20% increased Cast Speed during effect of any Mana Flask"]
    slots = {"Flask 1": ("Ultimate Life Flask", "Ultimate Life Flask", LIFE),
             "Flask 2": ("Ultimate Mana Flask", "Ultimate Mana Flask", LIFE)}
    assert [r["slot"] for r in flasks.damage_flasks(slots, texts, main_types={"Spell"})] == ["Flask 2"]
    assert [r["slot"] for r in flasks.damage_flasks(slots, texts, main_types={"Attack"})] == ["Flask 1"]
    assert flasks.ALT_QUALITY_LINE.match("Gem Quality grants Socketed Skills an additional effect")


def test_maelstrom_reaches_the_bosss_edge_with_a_centre_row():
    """R72-5 (MEDIUM-LOW): the pulses' 3 m reach the boss's edge: 3 m + its hit radius from its centre."""
    stats = {"ManaPerSecondCost": 100.0}
    edge = (0.4, "the King's 0.4 m hit radius")
    at, notes = models.maelstrom_model(lines(MAELSTROM), stats, metres=3.3, boss_radius=edge)
    assert at == 100.0 and "R72-5" in notes[0]["basis"] and "the lower bound): 0" in notes[0]["basis"]
    assert models.maelstrom_inputs(lines(MAELSTROM), at, metres=3.3, boss_radius=0.4)
    near, notes = models.maelstrom_model(lines(MAELSTROM), stats, metres=2.0, boss_radius=edge)
    assert near == 100.0 and "the lower bound): the same" in notes[0]["basis"]
    far, notes = models.maelstrom_model(lines(MAELSTROM), stats, metres=3.5, boss_radius=edge)
    assert far == 0.0 and "3.4 m" in notes[0]["play"]
    assert models.maelstrom_inputs(lines(MAELSTROM), far, metres=3.5, boss_radius=0.4) == []
    assert models.maelstrom_model(lines(MAELSTROM), stats, metres=3.3)[0] == 0.0  # (no radius: the centre's 3 m)


MOUNTAIN_LINES = ["100% Surpassing chance per enemy Power to gain Mountain's Teachings on Immobilising an enemy, up to a "
                  "maximum of 30",
                  "Lose a Mountain's Teaching when you are Hit, or when you use or Sustain an Attack that benefits from "
                  "Mountain's Teachings"]


def test_mountains_teachings_held_share_reads_gains_losses_and_the_20_second_rule():
    import math
    assert models.mountain_held_share(0.0, 20, 4.0) == 0.0
    assert abs(models.mountain_held_share(0.1, 20, 0.0) - (1 - math.exp(-2.0))) < 1e-3  # (no losses: the 20 s rule)
    assert abs(models.mountain_held_share(0.02, 20, 0.5) - (1 - math.exp(-0.4))) < 2e-3  # (the 20 s rule binds first)
    assert 0.40 < models.mountain_held_share(0.1, 20, 4.0) < 0.48  # (each gain's 20 last ~5 s of losses)
    assert models.mountain_held_share(2.0, 20, 4.0) > 0.99
    sine = MOUNTAIN_LINES + ["30% Surpassing chance per enemy Power to gain Mountain's Teachings on Immobilising an enemy "
                             "if you have the Way of the Mountain Ascendancy Passive Skill"]
    assert models.mountain_chance(sine) == (130.0, 30) and models.mountain_chance(sine[2:]) == (0.0, 30)


def test_way_of_the_mountain_gives_attack_damage_on_its_held_share():
    main = models.Skill(name="Tempest Flurry", group=1, attack=True)
    mods, notes = models.mountain_model(MOUNTAIN_LINES, {"Speed": 3.0, "FreezeBuildup": 0.0}, main, (20.0, "unique"),
                                        (1.0, "test"))
    assert mods == [] and notes[0]["value"] == "0"  # (no Immobilises: none held)
    spell = models.Skill(name="Spark", group=1, attack=False)
    assert models.mountain_model(MOUNTAIN_LINES, {"Speed": 3.0}, spell, (20.0, ""), (1.0, ""))[0] == []
    assert models.mountain_model(MOUNTAIN_LINES[1:], {"Speed": 3.0}, main, (20.0, ""), (1.0, "")) == ([], [])


def test_surging_beast_gives_arcane_surge_on_long_stays_in_animal_form():
    """COV64's routed item (an UNDERCOUNT: 0 before): Arcane Surge on shifting back to Human form after 8 s shifted."""
    import math
    from builder.search import conditions

    lines = ["Gain Arcane Surge when you Shapeshift to Human form after", "being Shapeshifted for at least 8 seconds"]
    animal = {"_human_shifts": (0.1, "test"), "_main_types": {"Shapeshift", "Wolf", "Attack"}}
    up, how = conditions._arcane_surge_source(lines[0], lines, animal)
    events = 0.1 * math.exp(-0.8)
    from builder.search import r10_mechc2  # (R10 MECHCB1: 8 s by default in 1.0)
    seconds = r10_mechc2.arcane_surge_default_s(conditions.ARCANE_SURGE_DURATION)
    assert abs(up - (1 - math.exp(-events * seconds))) < 1e-9 and "after 8 s+" in how
    human = {"_human_shifts": (0.5, "test"), "_main_types": {"Spell"}}
    assert conditions._arcane_surge_source(lines[0], lines, human)[0] == 0.0  # (each stay is one use: under 8 s)
    assert conditions._arcane_surge_source(lines[0], lines, {"_main_types": {"Attack"}})[0] == 0.0  # (no shift back)


def test_boon_of_the_beast_gives_spell_damage_from_each_stay_in_form():
    """(MECHC74; COV64's routed item, an UNDERCOUNT: 0 before) Boon of the Beast from the build's stays in form."""
    import math
    from builder.search import conditions

    text = ("When you Shapeshift to Human form, gain 10% increased Spell Damage per second you were Shapeshifted, up to "
            "a maximum of 80%, for 8 seconds")
    spell = models.Skill(name="Spark", group=1, spell=True)
    # a Human-form main: one 1.25 s use of a Wolf skill a stay, 0.25 presses a second
    rate, stays, how = conditions.human_stays({"Spell"}, {"Howl": ({"Shapeshift", "Wolf"}, 0.25, 0.8)}, 2.0)
    assert rate == 0.25 and stays == [(0.25, 1.25)] and "1.25 s" in how
    mods, notes = models.beast_boon_model([text], spell, (rate, stays, how))
    up = 1 - math.exp(-0.25 * 8)
    assert abs(mods[0]["scale"] - round(10 * up, 6)) < 1e-4  # whole seconds: 1 s, 10%
    assert f"{12.5 * up:.2f}%" in notes[0]["value"]  # part seconds: 12.5%
    # an animal-form main: exponential gaps at r, whole seconds: 10 x sum e^(-r k), k = 1..8
    assert abs(models.beast_boon_value(10, 80, 0.5, None) - 10 * sum(math.exp(-0.5 * k) for k in range(1, 9))) < 1e-9
    assert models.beast_boon_value(10, 80, 0.5, None, whole=False) > models.beast_boon_value(10, 80, 0.5, None)
    # no shift back, not a Spell, no line: no mod
    assert models.beast_boon_model([text], spell, (0.0, None, "none"))[0] == []
    assert models.beast_boon_model([text], models.Skill(name="Maul", group=1, attack=True), (rate, stays, how))[0] == []
    assert models.beast_boon_model(["other"], spell, (rate, stays, how)) == ([], [])


def test_a_stay_in_form_is_one_use_before_the_cooldown_cap():
    """(MECHC74, probe POE2T5348) Ferocious Roar's stay read its cooldown-capped ceiling (8.02 s): one use's rate is the
    bridge's castRate, PoB's Speed only without it."""
    from builder.search import conditions

    assert conditions.one_use_rate({"castRate": 1.6, "speed": 0.1247, "cooldown": 8.0, "warcry": True}) == 1.6
    assert conditions.one_use_rate({"speed": 1.25}) == 1.25
    assert conditions.one_use_rate({}) == 0.0
