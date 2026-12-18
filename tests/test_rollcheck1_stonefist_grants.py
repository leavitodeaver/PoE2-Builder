"""ROLLCHECK1 (17 Dec 2026; THE USER 8 Dec "all items can roll up to level 20", 17 Dec "items can roll higher levels. we
talked about this"): Way of the Stonefist's transform keeps a unique's OWN rolled grant line, never poe2db's one shown
"Level 1" (stonefist_uniques.json). Before: Facebreaker's Smash to Smithereens etc. were built by PoB at level 1 (an
UNDERCOUNT). Pure: texts only."""
from __future__ import annotations

from builder.search import stonefist


def test_the_items_own_rolled_grant_is_kept():
    own = ["{range:0.8947}Grants Skill: Level (1-20) Smash to Smithereens"]
    poe2db = ["Grants Skill: Level 1 Smash to Smithereens", "Has +3 to Evasion Rating per player level"]
    assert stonefist.rolled_grants(poe2db, own) == [own[0], poe2db[1]]


def test_a_grant_only_poe2db_writes_rolls_up_to_20():
    # the assumed level-20 roll (granted_rolls.TOP_LEVEL); a bare (1-20) would load PoB's middle roll, 11
    assert stonefist.rolled_grants(["Grants Skill: Level 1 Gelid Palm"], []) == \
        ["{range:1.0000}Grants Skill: Level (1-20) Gelid Palm"]


def test_a_different_skill_of_the_item_is_not_taken():
    own = ["Grants Skill: Level (1-20) Untether"]
    assert stonefist.rolled_grants(["Grants Skill: Level 1 Crushing Fear"], own) == \
        ["{range:1.0000}Grants Skill: Level (1-20) Crushing Fear"]


def test_no_transformed_unique_keeps_a_fixed_grant_level():
    """Every poe2db transformed unique with a grant: none comes out at a single level (checked over the whole file)."""
    import re
    for name, unique in stonefist.unique_texts().items():
        for line in stonefist.rolled_grants(unique["implicit"], []):
            assert not re.match(r"^(?:\{[^}]*\})*Grants Skill: Level \d+ ", line), (name, line)


def test_the_transform_carries_a_uniques_rolled_grant():
    raw = "\n".join(["Rarity: UNIQUE", "Facebreaker", "Gauze Wraps", "Implicits: 1",
                     "{range:0.5}Grants Skill: Level (1-20) Smash to Smithereens", "+10% to Fire Resistance"])
    if "Facebreaker" not in stonefist.unique_texts():
        return
    text, _ = stonefist.transform(raw, {})
    assert "{range:0.5}Grants Skill: Level (1-20) Smash to Smithereens" in text.split("\n")
    assert "Grants Skill: Level 1 Smash to Smithereens" not in text
