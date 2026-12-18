"""FIXUP11 (17 Dec): legality's tag_conflict is order-aware, as the game rolls. A mod's spawn weight reads the tags of the
mods already on the item, so a ONE-WAY block (A adds a tag that zeroes B) is legal when B came first; only a cycle (each
blocks the other, as wands' Flammability and Shock-chance suffixes do) is illegal. Evidence: the live game holds 336 wands with 1.0's 'of
Power' suffix (weight 0 for no_physical_spell_mods) beside a Lightning spell-level mod (adds that tag) and 282 beside a
Chaos one (trade, 17 Dec, scratch/fixup11/trade_power_pair.json); the route tests' generator (rares.choices) builds them."""
from __future__ import annotations

import pytest

from builder.search.legality import ILLEGAL, Checker

POWER = "50% chance when you gain a Power Charge to gain an additional Power Charge"
LIGHTNING = "+4 to Level of all Lightning Spell Skills"
CHAOS = "+4 to Level of all Chaos Spell Skills"
# a real cycle on wands (1.0 data, IgniteChanceIncrease1 / ShockChanceIncrease1): each adds a tag zeroing the other
IGNITE = "55% increased Flammability Magnitude"
SHOCK = "55% increased chance to Shock"


@pytest.fixture(scope="module")
def check():
    import os

    before = os.environ.pop("POE2_RULES", None)  # 1.0's rules: the Power suffix is a 1.0 mod
    try:
        checker = Checker()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is not None:
            os.environ["POE2_RULES"] = before
    if not any(m["id"] == "ChanceForAdditionalPower1" for m in checker.data.mods["Item"]):
        pytest.skip("game data without 1.0's Power suffix")
    return checker


def wand(*affixes: str) -> dict:
    return {"name": "Rare Wand", "base": "Acrid Wand", "type": "Wand", "unique": False, "rare": True,
            "affixes": list(affixes), "runes": []}


def conflicts(found) -> list:
    return [f for f in found if f.rule == "tag_conflict" and f.status == ILLEGAL]


@pytest.mark.parametrize("level", [LIGHTNING, CHAOS])
def test_a_one_way_block_is_legal_in_either_listing_order(check, level):
    assert conflicts(check.check(wand(POWER, level))) == []
    assert conflicts(check.check(wand(level, POWER))) == []


def test_two_ailment_suffixes_that_block_each_other_break_in_any_order(check):
    found = conflicts(check.check(wand(IGNITE, SHOCK)))
    assert found and all("in any order" in f.detail for f in found), found
    assert conflicts(check.check(wand(SHOCK, IGNITE)))


def test_a_cycle_still_breaks_with_a_one_way_pair_beside_it(check):
    assert conflicts(check.check(wand(POWER, LIGHTNING, IGNITE, SHOCK)))
    assert not conflicts(check.check(wand(POWER, LIGHTNING, IGNITE)))
