"""ITEMS27: an Aldur rune converts a weapon's penetration line (poe2db's Mod Equivalencies row 76): the game's lines
read "Hits with this Weapon Penetrate (15-25)% <E> Resistance" (1.0) / "Attacks with this Weapon ..." (0.5); before,
the line passed UNCHANGED (taken for a resistance line)."""
from __future__ import annotations

from builder.search import legality, rares

FIRE_10 = "Hits with this Weapon Penetrate (15-25)% Fire Resistance"
COLD_05 = "Attacks with this Weapon Penetrate (15-25)% Cold Resistance"


def test_the_line_takes_the_runes_element():
    assert rares.aldur_line(FIRE_10, "Lightning") == "Hits with this Weapon Penetrate (15-25)% Lightning Resistance"
    assert rares.aldur_line(FIRE_10, "Fire") == FIRE_10
    assert rares.aldur_line(COLD_05, "Fire") == "Attacks with this Weapon Penetrate (15-25)% Fire Resistance"
    assert rares.aldur_line(FIRE_10, "Chaos") == "Attacks with this Weapon Penetrate (15-25)% Chaos Resistance"


def test_other_lines_as_before():
    assert rares.aldur_line("+(20-30)% to Fire Resistance", "Cold") == "+(20-30)% to Fire Resistance"
    assert rares.aldur_line("Damage Penetrates (15-25)% Fire Resistance", "Cold") == \
        "Damage Penetrates (15-25)% Cold Resistance"
    frozen = "Hits with this Weapon Penetrate 50% Cold Resistance against Frozen Enemies"
    assert rares.aldur_line(frozen, "Fire") == frozen  # (no table row: left as it is, as before)


def test_legality_reads_the_shape():
    assert legality.aldur_shape("Hits with this Weapon Penetrate (15-25)% Lightning Resistance", "Lightning")
    assert legality.aldur_shape("Attacks with this Weapon Penetrate (15-25)% Chaos Resistance", "Chaos")
    assert not legality.aldur_shape("+(20-30)% to Lightning Resistance", "Lightning")
