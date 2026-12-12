"""PARSE1 (12 Dec 2026): 1.0 item lines PoB's parser can't read, translated by ledger/entries/parse1-items10.yaml to
lines PoB parses for the same game stat. Pure: the translations. The real-PoB proof of each (the raw line counts
nothing, the stand-in moves the numbers) is in the entries' notes (POE2T24300 / 24302, scratch/parse1/pprobe.py)."""

from __future__ import annotations

import pytest

from builder import ledger

CASES = [
    ("Gain (15-25)% of Damage as Extra Cold Damage against Frozen targets", "parse1-extra-cold-vs-frozen-targets",
     ["Gain (15-25)% of Damage as Extra Cold Damage against Frozen Enemies"]),
    ("Gain 100% of Damage as Extra Lightning Damage against Frozen targets", "parse1-extra-lightning-vs-frozen-targets",
     ["Gain 100% of Damage as Extra Lightning Damage against Frozen Enemies"]),
    ("Hits with this Weapon Penetrate 50% Cold Resistance against Frozen Enemies", "parse1-local-cold-pen-vs-frozen",
     ["Attacks with this Weapon Penetrate 50% Cold Resistance against Frozen Enemies"]),
    ("Hits with this weapon Penetrate infinite Cold Resistance of Chilled monsters",
     "parse1-local-infinite-pen-cold-chilled",
     ["Attacks with this Weapon Penetrate 1000% Cold Resistance against Chilled Enemies"]),
    ("Hits with this weapon Penetrate infinite Lightning Resistance of Shocked monsters",
     "parse1-local-infinite-pen-lightning-shocked",
     ["Attacks with this Weapon Penetrate 1000% Lightning Resistance against Shocked Enemies"]),
    ("Inflicts Bleeding on Hit", "parse1-local-bleed-on-hit", ["Causes Bleeding on Hit"]),
    ("Every Rage also grants 1 to 3 Added Physical Damage to Melee Attacks", "parse1-melee-added-phys-per-rage",
     ["Melee Attacks have Adds 1 to 3 Physical Damage per Rage"]),
    ("Gains 1 to 2 Added Chaos damage per Rage", "parse1-local-chaos-per-rage",
     ["Attacks with this Weapon have Adds 1 to 2 Chaos Damage per Rage"]),
    ("Culling Strike against Unique Enemies", "parse1-local-cull-vs-unique", ["Culling Strike"]),
    ("Bow Attacks have +(25-50)% Surpassing chance to fire an additional Projectile",
     "parse1-bow-surpassing-additional-projectile", ["+(25-50)% Surpassing chance to fire an additional Arrow"]),
    ("Bow Attacks have +125% Surpassing chance to fire an additional Projectile",
     "parse1-bow-surpassing-additional-projectile", ["+125% Surpassing chance to fire an additional Arrow"]),
    ("Enemies in your Presence Gain 10% of their Physical Damage as Extra Fire Damage",
     "parse1-molten-tenet-enemy-extra-fire", ["Enemies in your Presence Gain 10% of Physical Damage as Extra Fire Damage"]),
]


@pytest.mark.parametrize("line, entry, lines", CASES)
def test_the_1_0_line_translates_to_pobs_own_wording(line, entry, lines):
    found = ledger.translate(line)
    assert found is not None, line
    assert found[0].id == entry
    assert found[1] == lines
    assert found[0].on_items


@pytest.mark.parametrize("line", [
    "Gain 20% of Damage as Extra Cold Damage against Chilled targets",  # not the Frozen stat
    "Hits with this weapon Penetrate infinite Fire Resistance of Ignited monsters",  # no such entry
    "Inflicts Bleeding on Hit with Spells",
    "Culling Strike against Rare Enemies",
])
def test_near_misses_are_not_taken_by_these_entries(line):
    found = ledger.translate(line)
    assert found is None or not found[0].id.startswith("parse1-")
