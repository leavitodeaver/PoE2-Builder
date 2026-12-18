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


def test_row_75_the_quarterstaff_hybrid_converts_as_a_pair():
    """ITEMS27 (game data first): Amanamu's '(86-99)% increased Fire Damage' + '(14-23)% increased Ignite Magnitude';
    the Chaos output is the game's own ConvertedAbyssModQuarterstaffChaosAndAilment1."""
    fire = ["(86-99)% increased Fire Damage", "(14-23)% increased Ignite Magnitude"]
    assert rares.aldur_pair(fire, "Lightning") == ["(86-99)% increased Lightning Damage",
                                                   "(14-23)% increased Magnitude of Shock you inflict"]
    assert rares.aldur_pair(fire, "Chaos") == ["(86-99)% increased Chaos Damage",
                                               "(14-23)% increased Magnitude of Ailments you inflict"]
    assert rares.aldur_pair(fire, "Fire") == fire
    assert rares.aldur_pair(["(86-99)% increased Fire Damage", "(14-23)% increased Freeze Buildup"], "Cold") is None
    assert rares.aldur_pair(["(25-34)% increased Fire Damage"], "Cold") is None


def test_the_hybrids_are_the_games_rows():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27464856" / "Data"
    if not root.is_dir():
        import pytest

        pytest.skip("no 1.0 overlay data")
    text = (root / "ModVeiled.lua").read_text(encoding="utf-8") + (root / "ModItem.lua").read_text(encoding="utf-8")
    for element, ailment in rares.ALDUR_HYBRID_AILMENT.items():
        assert f'"(86-99)% increased {element} Damage", "(14-23)% {ailment}"' in text, element
