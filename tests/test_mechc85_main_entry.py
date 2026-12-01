"""MECHC85 (MECHB89's main_row): the main skill's activeSkills row by its own group first. Pure."""
from types import SimpleNamespace

from builder.search import conditions


def test_the_main_groups_copy_is_read_first():
    me = SimpleNamespace(main_skill="Lightning Bolt", build=SimpleNamespace(main_group=lambda: {"index": 9}))
    rows = [{"name": "Lightning Bolt", "group": 2}, {"name": "Lightning Bolt", "group": 9}, {"name": "Spark", "group": 9}]
    assert conditions.main_entry(me.build, me.main_skill, rows)["group"] == 9
    assert conditions.main_entry(me.build, me.main_skill, rows[:1])["group"] == 2
    assert conditions.main_entry(me.build, me.main_skill, rows[2:]) == {}
