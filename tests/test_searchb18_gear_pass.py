"""(SEARCHB18) POE2_SEARCH_EXTRA_GEAR_PASS: JEWEL13's extra partial gear round as a switch of its own (gear.py; Search.blocks'
hook). Pure: no PoB."""
from __future__ import annotations

from builder.search import gear as gear_module

STEPS = [("gear", None, ()), ("supports", None, ()), ("jewels", None, ()), ("conditions", None, ())]


class FakeGear:
    def __init__(self):
        self.calls = []
        self.checkpoint = "hook"

    def gear_round(self, deadline, full=True, only=None):
        self.calls.append((deadline, full, only, self.checkpoint))
        return True


def test_off_by_default_leaves_the_steps_as_they_are(monkeypatch):
    monkeypatch.delenv(gear_module.SWITCH_EXTRA_GEAR_PASS, raising=False)
    assert gear_module.with_extra_gear_pass(STEPS, FakeGear(), 1e18, True) is STEPS


def test_on_adds_one_partial_round_after_the_jewels_only_in_a_full_pass(monkeypatch):
    monkeypatch.setenv(gear_module.SWITCH_EXTRA_GEAR_PASS, "1")
    assert gear_module.with_extra_gear_pass(STEPS, FakeGear(), 1e18, False) is STEPS
    gear = FakeGear()
    steps = gear_module.with_extra_gear_pass(STEPS, gear, 1e18, True)
    assert [s[0] for s in steps] == ["gear", "supports", "jewels", "extra gear pass", "conditions"]
    name, fn, args = steps[3]
    assert fn(*args) is True
    assert gear.calls == [(1e18, False, None, None)] and gear.checkpoint == "hook"  # checkpoint off during, back after


def test_past_its_deadline_it_does_nothing(monkeypatch):
    gear = FakeGear()
    assert gear_module.extra_gear_round(gear, 0.0) is False and gear.calls == []
