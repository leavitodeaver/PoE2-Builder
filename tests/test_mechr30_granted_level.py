"""MECHR30: an item-granted skill is used at the level the character meets the requirements of (0.5.4 line 49), as
PoB builds it; the Pact model reads that level, not the line's alone (an OVERCOUNT before)."""
from builder.search import models


def _groups(level, source="Item:1:Dark Staff", name="Dark Pact"):
    return [{"index": 1, "source": "Skill", "gems": [{"name": "Spark", "level": 20}]},
            {"index": 4, "source": source, "gems": [{"name": name, "level": level}]}]


def test_built_level_read_from_item_group():
    assert models.item_skill_built_level(_groups(3), "Dark Pact") == 3
    assert models.item_skill_built_level(_groups(3), "Abyssal Pact") is None
    # a gem group the player socketed (no item source) is not the item's grant
    assert models.item_skill_built_level(_groups(3, source=None), "Dark Pact") is None
    # two items granting it: the better copy
    assert models.item_skill_built_level(_groups(3) + _groups(14, source="Item:2:Dark Staff"), "Dark Pact") == 14


def test_level_capped_by_build_never_raised():
    assert models.item_skill_level(20, 3) == 3
    assert models.item_skill_level(10, 20) == 10
    assert models.item_skill_level(20, None) == 20


def test_pact_damage_follows_capped_level():
    minions = [("Skeletal Warrior", 1000.0, 2.0, 7.5, 100.0, 0.0)]
    hi = models.pact_press_model("Dark Pact", 20, minions, 50.0)
    lo = models.pact_press_model("Dark Pact", models.item_skill_level(20, 3), minions, 50.0)
    assert hi != lo


def test_pact_scale_is_pobs_hit_over_the_base():
    # level 20 Dark Pact: 52-97, mean 74.5; PoB's hit 149 = x2
    assert models.pact_scale("Dark Pact", 20, 149.0) == 2.0
    assert models.pact_scale("Dark Pact", 20, 0) == 0.0
    assert models.pact_scale("Dark Pact", 20, None) == 0.0


def test_scaled_cast_scales_the_life_part_too():
    minions = [("Skeletal Warrior", 1000.0, 2.0, 7.5, 0.0)]
    plain = models.pact_press_model("Dark Pact", 20, minions, 0.0)
    doubled = models.pact_press_model("Dark Pact", 20, minions, 0.0, 2.0)
    one_cast = (74.5 + 0.13 * 1000.0)
    assert "UNSCALED" in plain[2][0]["basis"]
    assert f"= {2 * one_cast:,.0f}" in doubled[2][0]["basis"]
    assert doubled[0] > plain[0]
