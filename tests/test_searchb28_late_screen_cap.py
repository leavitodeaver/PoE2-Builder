"""SEARCHB28: the late fill's order screen (Gear.late_order's late_screen calls) runs only until LATE_SCREEN_SHARE of the
late fill's window is gone (POE2_SEARCH_LATE_SCREEN_CAP, ON by default). Before, it screened every late slot first and on
short runs took the whole window: POE2T21000 / 21003 / 17098 tried no late slot at all. Pure: no PoB."""
import types

import pytest

from builder.search import gear as gear_module
from builder.search.gear import Gear


def fake(monkeypatch, empty, white=()):
    g = Gear.__new__(Gear)
    g.build = types.SimpleNamespace(score=1.0, equipped={s: object() for s in white}, locked_slots=set(),
                                    mana_cap_scale=1.0)
    g.screened = []
    return g


def clocked(monkeypatch, g, gains, step=1.0):
    now = [0.0]
    monkeypatch.setattr(gear_module.clock, "now", lambda: now[0])

    def screen(slot):
        g.screened.append(slot)
        now[0] += step
        return g.build.score + gains[slot]
    g.late_screen = screen


def test_on_by_default_and_off_with_zero(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_LATE_SCREEN_CAP, raising=False)
    assert gear_module.late_screen_cap_on()
    monkeypatch.setenv(gear_module.SWITCH_LATE_SCREEN_CAP, "0")
    assert not gear_module.late_screen_cap_on()


def test_the_screen_stops_at_until_and_the_rest_follow_empty_first(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_LATE_SCREEN_CAP, raising=False)
    monkeypatch.delenv(gear_module.SWITCH_LATE_FLASK_FIRST, raising=False)
    g = fake(monkeypatch, empty=None, white=("Helmet",))
    gains = {"Helmet": 0.9, "Gloves": 0.1, "Ring 1": 0.5, "Belt": 0.3}
    clocked(monkeypatch, g, gains)
    order = g.late_order(["Helmet", "Gloves", "Ring 1", "Belt", "Flask 2"], until=2.0)
    # (screened in fallback order, empty before white: Gloves at t=0, Ring 1 at t=1; at t=2 the screen stops)
    assert g.screened == ["Gloves", "Ring 1"]
    assert order == ["Ring 1", "Gloves", "Belt", "Helmet", "Flask 2"]


def test_off_screens_every_slot_as_before(monkeypatch):
    monkeypatch.setenv(gear_module.SWITCH_LATE_SCREEN_CAP, "0")
    monkeypatch.delenv(gear_module.SWITCH_LATE_FLASK_FIRST, raising=False)
    g = fake(monkeypatch, empty=None, white=("Helmet",))
    gains = {"Helmet": 0.9, "Gloves": 0.1, "Ring 1": 0.5, "Belt": 0.3}
    clocked(monkeypatch, g, gains)
    order = g.late_order(["Helmet", "Gloves", "Ring 1", "Belt", "Flask 2"], until=2.0)
    assert g.screened == ["Helmet", "Gloves", "Ring 1", "Belt"]
    assert order == ["Helmet", "Ring 1", "Belt", "Gloves", "Flask 2"]


def test_no_until_screens_everything(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_LATE_SCREEN_CAP, raising=False)
    monkeypatch.delenv(gear_module.SWITCH_LATE_FLASK_FIRST, raising=False)
    g = fake(monkeypatch, empty=None)
    clocked(monkeypatch, g, {"Gloves": 0.1, "Belt": 0.3})
    assert g.late_order(["Gloves", "Belt"]) == ["Belt", "Gloves"] and g.screened == ["Gloves", "Belt"]


def test_the_cost_cut_mana_flask_still_goes_first(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_LATE_SCREEN_CAP, raising=False)
    monkeypatch.setenv(gear_module.SWITCH_LATE_FLASK_FIRST, "1")
    g = fake(monkeypatch, empty=None)
    g.build.mana_cap_scale = 0.5
    clocked(monkeypatch, g, {"Gloves": 0.1, "Belt": 0.3, "Boots": 0.2})
    mana = next(s for s, pool in gear_module.FLASK_SLOTS.items() if pool == "Mana")
    order = g.late_order(["Gloves", "Belt", "Boots", mana], until=1.0)
    assert order[0] == mana and order[1:] == ["Gloves", "Belt", "Boots"] and g.screened == ["Gloves"]
