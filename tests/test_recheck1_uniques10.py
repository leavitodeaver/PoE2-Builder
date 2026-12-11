"""RECHECK1 (11 Dec): the 1.0 export's own unique wordings (data/snapshot-27312575 Mods) reach the tool's readers."""
from __future__ import annotations


def test_the_taming_1_0_line_gives_33_percent_per_element():
    """UniqueLoreweaveTheTamingElementalGroundBoost1: one line, 33% each (poe2db's (25-50)% not the game's)."""
    from builder.search import conditions

    line = ("Wind Skills which can be boosted by Elemental Ground Surfaces have: 33% chance to count as being boosted "
            "by Ignited Ground, 33% chance to count as being boosted by Shocked Ground, 33% chance to count as being "
            "boosted by Chilled Ground")
    assert conditions.WIND_GROUND_CHANCE.findall(line) == [("33", "Ignited"), ("33", "Shocked"), ("33", "Chilled")]


def test_blood_price_1_0_life_cost_line_is_read():
    """UniqueAttacksGainAddedPhysicalFromPercentLifeCosts1: 'Attacks gain added Physical damage equal to (15-20)% of
    their Life Cost' (lower-case 'damage' in the game's text)."""
    from builder.search import r10_mechb3

    assert r10_mechb3.life_cost_percent(["Attacks gain added Physical damage equal to 18% of their Life Cost"]) == 18.0
