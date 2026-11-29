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
