"""ITEMS1 (1.0.0 line 1387; AUDIT67 A67-18, the manager's 20:02 ruling): staves' / wands' / foci's increased Spell /
element damage prefixes become MORE at unpublished lower values. The headline keeps 0.5's line, labelled; the assumption
row's text turns each into MORE at half its value (LOW). 0.5: no label, no row."""
from builder.search import items10

RAW = "\n".join(["Rarity: Rare", "Doom Song", "Attuned Wand", "Item Level: 82", "Implicits: 1",
                 "12% increased Spell Damage", "80% increased Fire Damage", "61% increased Spell Physical Damage",
                 "+30 to maximum Mana", "20% increased Cast Speed"])


def test_10_label_and_assumption_text(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    explicits = RAW.split("\n")[6:]
    label = items10.more_spell_label_10("Wand", explicits)
    assert label.startswith("80% increased Fire Damage; 61% increased Spell Physical Damage: 0.5 value; 1.0 makes this")
    assert "1.0.0 line 1387" in label and "40% more Fire Damage with Spells" in label and "LOW" in label
    text = items10.more_spell_text_10("Wand", RAW)
    lines = text.split("\n")
    assert lines[5] == "12% increased Spell Damage"  # (the implicit stays)
    assert "40% more Fire Damage with Spells" in lines and "30% more Physical Damage with Spells" in lines
    assert "80% increased Fire Damage" not in lines and "20% increased Cast Speed" in lines
    assert items10.more_spell_label_10("Bow", explicits) is None
    assert items10.more_spell_text_10("Staff", RAW.replace("80% increased Fire Damage", "+5 to Strength")
                                      .replace("61% increased Spell Physical Damage", "+5 to Dexterity")) is None


def test_05_no_label_no_row(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert items10.more_spell_label_10("Wand", RAW.split("\n")[6:]) is None
    assert items10.more_spell_text_10("Wand", RAW) is None
