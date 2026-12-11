"""SEARCHB27 (the manager 08:31, BUILDTEST7 F4a): with POE2_SEARCH_LATE_FLASK_FIRST=1 a build whose main skill is cut to
what its Mana pays (mana_cap_scale < 1) gets its EMPTY Mana flask slot first in the late fill (Gear.late_order); without
the cut, or with the slot filled or the switch off, the order is the old one (flasks after every gear slot). Pure."""
from builder.search import gear as gear_module
from tests.test_searchb16_late_fill import fake_gear, item

GAINS = {"Ring 1": 0.0, "Ring 2": 0.1, "Belt": 0.4, "Boots": 0.1, "Flask 1": 0.0, "Flask 2": 0.9}
SLOTS = ["Ring 1", "Ring 2", "Flask 1", "Flask 2", "Belt", "Boots"]
OLD = ["Belt", "Boots", "Ring 2", "Ring 1", "Flask 1", "Flask 2"]


def ordered(monkeypatch, cap, on=True, worn=None):
    if on:
        monkeypatch.setenv(gear_module.SWITCH_LATE_FLASK_FIRST, "1")
    else:
        monkeypatch.delenv(gear_module.SWITCH_LATE_FLASK_FIRST, raising=False)
    gear = fake_gear(monkeypatch, {"Ring 2": item("Vitalic Ring"), **(worn or {})}, {})
    del gear.late_order  # (the real one)
    gear.build.mana_cap_scale = cap
    gear.late_screen = lambda slot: gear.build.score + GAINS[slot]
    return gear.late_order(SLOTS)


def test_cost_cut_build_tries_its_mana_flask_first(monkeypatch):
    assert ordered(monkeypatch, 0.49) == ["Flask 2", "Belt", "Boots", "Ring 2", "Ring 1", "Flask 1"]


def test_no_cut_old_order(monkeypatch):
    assert ordered(monkeypatch, 1.0) == OLD


def test_switch_off_old_order(monkeypatch):
    assert ordered(monkeypatch, 0.49, on=False) == OLD


def test_a_worn_mana_flask_isnt_moved(monkeypatch):
    assert gear_module.cost_cut_flask_slots(type("B", (), {"mana_cap_scale": 0.5, "locked_slots": set(),
                                                          "equipped": {"Flask 2": object()}})()) == []


def test_the_mana_flask_joins_the_late_slots_without_a_rescore(monkeypatch):
    """(POE2T17097) finalize calls fill_empty without the gate's rescore, so late_slots(flasks=False) had no flask slot."""
    monkeypatch.setenv(gear_module.SWITCH_LATE_FLASK_FIRST, "1")
    gear = fake_gear(monkeypatch, {}, {})
    gear.build.mana_cap_scale = 0.46
    assert "Flask 2" in gear.late_slots(flasks=False)
    gear.build.mana_cap_scale = 1.0
    assert "Flask 2" not in gear.late_slots(flasks=False)
