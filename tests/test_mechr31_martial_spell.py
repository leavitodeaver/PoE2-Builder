"""MECHR31: "N% increased Spell Damage while wielding a Martial Weapon" (PoB doesn't parse it) as PoB's own Spell Damage
line while Weapon 1 / 2 is a Martial Weapon (KeywordPopups MartialWeapon)."""
from builder.search import mechr1

LINES = ["40% increased Spell Damage while wielding a Martial Weapon",
         "15% increased Spell Damage while wielding a Martial Weapon"]


def test_held_martial_weapon_gives_the_summed_line():
    mods, notes = mechr1.martial_spell_mods(LINES, [("One Hand Mace", None), ("Shield", None)])
    assert len(mods) == 1 and mods[0]["line"] == "1% increased Spell Damage" and mods[0]["scale"] == 55
    assert notes[0]["value"] == "+55%"


def test_quarterstaff_counts_and_caster_staff_or_wand_does_not():
    assert mechr1.martial_spell_mods(LINES, [("Staff", "Warstaff")])[0]
    assert mechr1.martial_spell_mods(LINES, [("Staff", None)])[0] == []
    mods, notes = mechr1.martial_spell_mods(LINES, [("Wand", None), ("Focus", None)])
    assert mods == [] and notes[0]["value"] == 0


def test_traps_and_talismans_are_martial_and_no_line_is_nothing():
    assert mechr1.martial_spell_mods(LINES[:1], [("TrapTool", None)])[0]
    assert mechr1.martial_spell_mods(LINES[:1], [("Talisman", None)])[0]
    assert mechr1.martial_spell_mods(["40% increased Spell Damage"], [("Dagger", None)]) == ([], [])
