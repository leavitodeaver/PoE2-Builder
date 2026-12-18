"""MECHR26 row 1 (POE2T32000): a same-name copy (an item-granted Spark out of Full DPS beside a pressed Spark gem) takes no
name-keyed press; two groups both in Full DPS keep theirs (each charged and scored, per group)."""
from builder.search import conditions, mechr1, models


def _g(index, name, full, item=False, enabled=True):
    return {"index": index, "enabled": enabled, "fullDPS": full, "fromItem": item,
            "gems": [{"name": name, "enabled": True, "support": False}]}


def test_name_copy_row_gets_no_press():
    choices = {"Spark": 0.5}
    own = {"index": 3, "name": "Spark", "speed": 0.92}
    copy = {"index": 4, "name": "Spark", "speed": 0.92, "nameCopy": True}
    assert models.press_choice(own, choices) == 0.5
    assert models.press_choice(copy, choices) is None
    assert conditions.skill_use_rate(own, choices)[0] == 0.5
    assert conditions.skill_use_rate(copy, choices)[0] == 0.0


def test_name_copy_groups_rule():
    # the item's own Spark out of Full DPS beside the gem's in it: the item's is the copy
    assert mechr1.name_copy_groups([_g(3, "Spark", True), _g(4, "Spark", False, item=True)]) == {4}
    # the gem's out of Full DPS, the item's in it: the gem's is the copy
    assert mechr1.name_copy_groups([_g(3, "Spark", False), _g(4, "Spark", True, item=True)]) == {3}
    # both in Full DPS: none (each pressed, charged and scored)
    assert mechr1.name_copy_groups([_g(3, "Spark", True), _g(4, "Spark", True)]) == set()
    # both out of Full DPS: the player's own beats the item's; two alike: the later one
    assert mechr1.name_copy_groups([_g(3, "Spark", False), _g(4, "Spark", False, item=True)]) == {4}
    assert mechr1.name_copy_groups([_g(3, "Spark", False), _g(5, "Spark", False)]) == {5}
    # a disabled group never makes a copy, and other names don't
    assert mechr1.name_copy_groups([_g(3, "Spark", True, enabled=False), _g(4, "Spark", False, item=True)]) == set()
    assert mechr1.name_copy_groups([_g(3, "Arc", True), _g(4, "Spark", False, item=True)]) == set()


def test_name_copy_duration_row_reads_no_upkeep():
    # (POE2T32001) the staff's Spark (2.01 s duration, no cooldown) read 0.497/s once per its duration, unpaid
    copy = {"index": 4, "name": "Spark", "speed": 0.92, "duration": 2.01, "nameCopy": True}
    assert conditions.skill_use_rate(copy, {"Spark": 0.5})[0] == 0.0
    assert conditions.skill_use_rate(copy, {})[0] == 0.0
    own = {"index": 3, "name": "Spark", "speed": 0.92, "duration": 2.01}
    assert conditions.skill_use_rate(own, {})[0] > 0.4
