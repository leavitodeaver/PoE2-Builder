"""MECHB89: the main skill's activeSkills row by its own group first (assumptions.main_row; MECHB88's by-name lookups,
MECHB87's main-info fix). Pure."""
from builder.search import assumptions


def test_the_main_groups_copy_wins_over_a_same_named_one():
    rows = [{"name": "Lightning Bolt", "group": 2, "triggered": False},
            {"name": "Lightning Bolt", "group": 9, "triggered": True}, {"name": "Spark", "group": 9}]
    assert assumptions.main_row(rows, "Lightning Bolt", 9)["triggered"] is True
    # (no copy in the main group, or no group known: the first by name, as before; none of that name: None)
    assert assumptions.main_row(rows, "Lightning Bolt", 5)["group"] == 2
    assert assumptions.main_row(rows, "Lightning Bolt", None)["group"] == 2
    assert assumptions.main_row(rows, "Arc", 9) is None
