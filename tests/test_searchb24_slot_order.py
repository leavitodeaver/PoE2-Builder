"""(SEARCHB24) POE2_SEARCH_SLOT_ORDER (the gear round's adaptive slot order and per-slot time slice) and
POE2_SEARCH_FLOORS_FIRST (K1: budget kept back for the empty gear slots while floors are short). Pure: no PoB."""
from __future__ import annotations

import types

import pytest

from builder.search import gear as gear_module
from builder.search.gear import Gear

SLOTS = ("Weapon 1", "Body Armour", "Helmet", "Amulet", "Ring 1", "Belt", "Weapon 1 Swap", "Flask 1", "Charm 1")


def test_both_switches_are_off_by_default(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_SLOT_ORDER, raising=False)
    monkeypatch.delenv(gear_module.SWITCH_FLOORS_FIRST, raising=False)
    assert gear_module.slot_order_on() is False and gear_module.floors_first_on() is False


def test_adaptive_order_puts_empty_then_unmeasured_then_by_gain():
    empty = {"Ring 1", "Belt"}
    gains = {"Weapon 1": 0.1, "Body Armour": 2.0, "Helmet": 0.0}  # Amulet unmeasured
    order = gear_module.adaptive_order(["Weapon 1", "Body Armour", "Helmet", "Amulet", "Ring 1", "Belt"],
                                       lambda s: s in empty, gains)
    assert order == ["Ring 1", "Belt", "Amulet", "Body Armour", "Weapon 1", "Helmet"]


def test_slot_end_is_a_share_of_the_time_left_never_past_the_deadline():
    assert gear_module.slot_end(0.0, 100.0, 10) == pytest.approx(gear_module.SLOT_SLICE * 10.0)
    assert gear_module.slot_end(0.0, 100.0, 1) == 100.0
    assert gear_module.slot_end(50.0, 40.0, 3) == 40.0


class FakeBuild:
    def __init__(self, equipped, short=1.0, spent=0.0):
        self.equipped, self.short, self._spent = dict(equipped), short, spent
        self.locked_slots, self.score, self.stats = set(), 0.0, {"x": 1}

    def spent(self):
        return self._spent


def fake_gear(monkeypatch, equipped, budget=150.0, spent=0.0, short=1.0):
    gear = Gear.__new__(Gear)
    gear.build, gear.ctx, gear.lam = FakeBuild(equipped, short, spent), types.SimpleNamespace(budget=budget), 0.0
    gear.slots = {s: None for s in SLOTS}
    gear.restriction = lambda slot: None
    monkeypatch.setattr(gear_module, "shortfall_of", lambda build: build.short)
    return gear


def item(price):
    return types.SimpleNamespace(price=price)


def test_floors_first_caps_a_slot_while_floors_are_short_and_gear_slots_are_empty(monkeypatch):
    monkeypatch.setenv(gear_module.SWITCH_FLOORS_FIRST, "1")
    gear = fake_gear(monkeypatch, {})
    # 5 other empty gear slots (Body, Helmet, Amulet, Ring 1, Belt; the swap slot, flask and charm don't count)
    assert gear.left_for("Weapon 1") == pytest.approx(gear_module.FLOORS_FIRST_SHARES * 150.0 / 6)
    assert gear.left_for("Flask 1") == 150.0  # (flasks aren't capped)
    gear.build.short = 0.0  # floors met: no cap
    assert gear.left_for("Weapon 1") == 150.0


def test_floors_first_lifts_when_every_gear_slot_holds_something(monkeypatch):
    monkeypatch.setenv(gear_module.SWITCH_FLOORS_FIRST, "1")
    full = {s: item(10.0) for s in ("Weapon 1", "Body Armour", "Helmet", "Amulet", "Ring 1", "Belt")}
    gear = fake_gear(monkeypatch, full, spent=60.0)
    assert gear.left_for("Helmet") == pytest.approx(150.0 - 60.0 + 10.0)
    gear.restriction = lambda slot: "empty" if slot == "Belt" else None  # a slot a rule leaves empty never holds money
    del gear.build.equipped["Belt"]
    assert gear.left_for("Helmet") == pytest.approx(150.0 - 60.0 + 10.0)


def test_floors_first_off_is_the_old_left_for(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_FLOORS_FIRST, raising=False)
    gear = fake_gear(monkeypatch, {"Helmet": item(20.0)}, spent=50.0)
    assert gear.left_for("Helmet") == pytest.approx(150.0 - 50.0 + 20.0)
    assert gear.left_for("Weapon 1") == pytest.approx(100.0)


def round_gear(monkeypatch, equipped, gains=None):
    """A Gear whose partial round only records which slots it visits (no item changes)."""
    gear = fake_gear(monkeypatch, equipped, budget=float("inf"))
    gear.visits, gear.shortlist, gear.rares, gear.rare_tried, gear.resume = [], {}, {}, set(), None
    gear.charges = types.SimpleNamespace(charm_limit=1)
    gear.sync_flasks = lambda: None
    gear.build_rare = lambda slot, deadline: None

    def candidates(slot):
        gear.visits.append(slot)
        return []
    gear.candidates, gear.deltas = candidates, lambda slot, raws: []
    if gains is not None:
        gear.slot_gains = dict(gains)
    return gear


def test_off_the_round_visits_in_the_fixed_order(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_SLOT_ORDER, raising=False)
    gear = round_gear(monkeypatch, {"Weapon 1": item(1.0), "Body Armour": item(1.0)})
    gear.gear_round(1e18, full=False)
    assert gear.visits == list(SLOTS)


def test_on_the_round_visits_empty_slots_first_then_by_last_gain(monkeypatch):
    monkeypatch.setenv(gear_module.SWITCH_SLOT_ORDER, "1")
    filled = {s: item(1.0) for s in ("Weapon 1", "Body Armour", "Helmet", "Amulet", "Flask 1")}
    gear = round_gear(monkeypatch, filled, gains={"Weapon 1": 0.5, "Body Armour": 0.0, "Helmet": 3.0, "Flask 1": 0.1})
    gear.gear_round(1e18, full=False)
    # empty gear slots (Ring 1, Belt) first; then unmeasured (Amulet, the swap slot, Charm 1); then by gain
    assert gear.visits == ["Ring 1", "Belt", "Amulet", "Weapon 1 Swap", "Charm 1", "Helmet", "Weapon 1", "Flask 1",
                           "Body Armour"]
    assert gear.slot_gains["Helmet"] == 0.0  # (measured again: this visit gained nothing)


def test_on_a_cut_round_marks_the_slots_it_skipped_unmeasured(monkeypatch):
    monkeypatch.setenv(gear_module.SWITCH_SLOT_ORDER, "1")
    filled = {s: item(1.0) for s in SLOTS}
    gear = round_gear(monkeypatch, filled, gains={s: 1.0 for s in SLOTS})
    gear.gear_round(-1.0, full=False)  # (past its deadline: every slot skipped)
    assert gear.visits == [] and gear.slot_gains == {}
