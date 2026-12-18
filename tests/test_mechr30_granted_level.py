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


def test_granted_steps_by_level_and_character_level():
    reqs = [{"level": lv, "levelRequirement": req, "str": 0, "dex": 0, "int": 10 * lv}
            for lv, req in ((1, 0), (2, 3), (3, 6), (20, 90))]
    steps = models.granted_steps(reqs, 20, 80, lambda lv: lv * 1.5)
    assert steps == [[0, 0, 10, 1.5], [0, 0, 20, 3.0], [0, 0, 30, 4.5]]  # level 20 needs character level 90
    assert len(models.granted_steps(reqs, 2, 90, lambda lv: lv)) == 2  # never past the line's level
    assert len(models.granted_steps(reqs, 20, 0, lambda lv: lv)) == 4  # unread character level: every level


def test_fit_added_scales_the_steps():
    mod = models.added_input("DarkPact", 100.0)
    mod["args"] = {**mod["args"], "steps": [[0, 0, 10, 50.0], [0, 0, 300, 100.0]]}
    marker = {**models.raw_mod("DPS", "MORE", -10, "Spark"), models.PLAYER_TIME_KEY: "Dark Pact's casts"}
    got = models.fit_added(100.0, [mod], [], None)
    assert got[1][0]["args"]["steps"][1][3] == 100.0  # no fit below 1: as given
    import builder.search.models as mm
    orig = mm.time_fit
    try:
        mm.time_fit = lambda mods, scales: 0.5
        got = models.fit_added(100.0, [mod, marker], [], {})
    finally:
        mm.time_fit = orig
    assert got[1][0]["args"]["steps"] == [[0, 0, 10, 25.0], [0, 0, 300, 50.0]]


def test_life_part_skips_the_added_flat_a67_438():
    """(AUDIT105 A67-438) PoB's 200 a cast = (74.5 base + 25.5 added flat) x 2: the Life part takes x2, not x200/74.5."""
    assert models.pact_life_scale(200.0, 100.0) == 2.0
    assert models.pact_life_scale(200.0, None) == 0.0
    flat = models.pact_added_hit("Dark Pact", 20, 200.0, 100.0)
    assert abs(flat - 51.0) < 1e-9
    minions = [("Skeletal Warrior", 1000.0, 2.0, 7.5, 0.0)]
    got = models.pact_press_model("Dark Pact", 20, minions, 0.0, 200.0 / 74.5, 2.0, flat)
    assert f"= {(74.5 + 130.0) * 2 + 51.0:,.0f}" in got[2][0]["basis"]
    old = models.pact_press_model("Dark Pact", 20, minions, 0.0, 200.0 / 74.5)
    assert got[0] < old[0]  # (the overcount gone)
    # another level keeps the flat as it is: level 1's base x2 + 51
    lo, hi = models.PACT_DAMAGE["Dark Pact"][1]
    one = models.pact_press_model("Dark Pact", 1, minions, 0.0, 200.0 / 74.5, 2.0, flat)
    assert f"= {((lo + hi) / 2 + 130.0) * 2 + 51.0:,.0f}" in one[2][0]["basis"]
