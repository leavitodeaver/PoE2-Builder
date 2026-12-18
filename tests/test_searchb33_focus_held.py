"""SEARCHB33 (the manager 18 Dec 12:29; TRAIN185C's POE2T32578 / 32582: test_searchd1_wholerun's Gloves-only run "changed"
9 held items with DPS before = after). The result's fill_item_lines fills an entry's empty affixes IN PLACE on the
delivered gear, the seed's entries (items kept from the user's code) stay empty: focus_report read the same item as two.
Both sides now go through the same filled view, on copies. Pure."""
from __future__ import annotations

import copy

from builder.pob import codes
from builder.search.run import fill_item_lines, focus_report
from tests.test_gear_item_lines import XML

CODE = codes.encode(XML)


def _final_and_seed():
    seed = {"code": CODE, "dps": 100.0, "groups": [],
            "gear": {"Weapon 2": {"name": "Optimizer Weapon 2", "unique": False, "affixes": [], "price": 1.0},
                     "Gloves": {"name": "Old Gloves", "unique": False, "affixes": ["+10 to Strength"], "price": 1.0}}}
    final = copy.deepcopy(seed)
    final["gear"]["Gloves"] = {"name": "New Gloves", "unique": False, "affixes": ["+20 to Strength"], "price": 2.0}
    return seed, final


def test_a_held_item_filled_only_on_the_delivered_side_is_not_a_change():
    seed, final = _final_and_seed()
    fill_item_lines(final["gear"], final["code"])  # (what self.result does to `final` before focus_report)
    assert final["gear"]["Weapon 2"]["affixes"] and not seed["gear"]["Weapon 2"]["affixes"]
    out = focus_report({"kind": "slot", "slot": "Gloves"}, {}, seed, final, None)
    assert out["held_changed"] == [], out["held_changed"]
    assert out["before"]["name"] == "Old Gloves" and out["after"]["name"] == "New Gloves"
    assert seed["gear"]["Weapon 2"]["affixes"] == []  # (the seed's own entries untouched: copies)


def test_a_real_held_change_is_still_reported():
    seed, final = _final_and_seed()
    final["gear"]["Weapon 2"] = {"name": "Another Shield", "unique": False, "affixes": ["+1 to Level"], "price": 3.0}
    out = focus_report({"kind": "slot", "slot": "Gloves"}, {}, seed, final, None)
    assert out["held_changed"] == ["item in Weapon 2"]
