"""THE USER, 14 Dec 2026: "there are no details for each item on the gear result page". A gear entry whose affixes list
is empty (the finish's quick rares, items kept from the user's code, charms) gets its item's lines from the delivered
code: explicit lines as affixes, the implicit lines (runes' enchants included) as implicits; uniques and entries that
already list affixes are left alone."""
from __future__ import annotations

from builder.pob import codes
from builder.search.run import fill_item_lines

XML = """<PathOfBuilding2><Items>
<Item id="9">
Rarity: RARE
Optimizer Weapon 2
Runeforged Tawhoan Tower Shield
Armour: 422
Item Level: 82
Quality: 20
LevelReq: 80
Implicits: 1
Grants Skill: Raise Shield
+44% to Cold Resistance
{crafted}+173 to maximum Life
Corrupted
</Item>
<Item id="6">
Rarity: UNIQUE
Benevolence
Commander Sword
Implicits: 0
Chaos Incarnate
</Item>
<Slot itemId="9" itemPbURL="" name="Weapon 2"/>
<Slot itemId="6" itemPbURL="" name="Weapon 1"/>
<Slot itemId="0" itemPbURL="" name="Ring 3"/>
</Items></PathOfBuilding2>"""


def test_empty_affixes_are_filled_from_the_code():
    gear = {"Weapon 2": {"name": "Optimizer Weapon 2", "unique": False, "affixes": []},
            "Weapon 1": {"name": "Benevolence", "unique": True, "affixes": []},
            "Helmet": {"name": "Rare Helmet", "unique": False, "affixes": ["kept as listed"]}}
    fill_item_lines(gear, codes.encode(XML))
    assert gear["Weapon 2"]["affixes"] == ["+44% to Cold Resistance", "+173 to maximum Life"]
    assert gear["Weapon 2"]["implicits"] == ["Grants Skill: Raise Shield"]
    assert gear["Weapon 1"]["affixes"] == []  # a unique: its own card shows its lines
    assert gear["Helmet"]["affixes"] == ["kept as listed"]


def test_no_code_or_bad_code_changes_nothing():
    gear = {"Weapon 2": {"name": "x", "unique": False, "affixes": []}}
    assert fill_item_lines(gear, None) == gear
    assert fill_item_lines(gear, "not a code")["Weapon 2"]["affixes"] == []
