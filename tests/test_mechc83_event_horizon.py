"""MECHC83: Event Horizon's "Lose 3% of maximum Life and Energy Shield when you use a Chaos Skill" (recovery.CHAOS_USE_LOSS)
at the build's own Chaos skill uses (assumptions.chaos_skill_uses). Pure."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, recovery

LINE = "Lose 3% of maximum Life and Energy Shield when you use a Chaos Skill"


def test_loss_per_use():
    income = recovery.Income()
    recovery.chaos_use_loss_income(income, [LINE], 2000.0, 1000.0, 1.5, "1.5 uses/s")
    assert income.rates["LifeSacrificed"] == pytest.approx(-0.03 * 2000 * 1.5)
    assert income.rates["EnergyShieldSacrificed"] == pytest.approx(-0.03 * 1000 * 1.5)
    empty = recovery.Income()
    recovery.chaos_use_loss_income(empty, ["53% increased Chaos Damage"], 2000.0, 1000.0, 1.5, "")
    assert empty.rates["LifeSacrificed"] == 0 and empty.rates["EnergyShieldSacrificed"] == 0


class _Build:
    def __init__(self, groups, main_group, rates):
        gems = {"Essence Drain": {"skillTypes": ["Spell", "Chaos"]}, "Contagion": {"skillTypes": ["Spell", "Chaos"]},
                "Cast on Critical": {"skillTypes": ["Meta"]}, "Bonestorm": {"skillTypes": ["Spell", "Physical"]},
                "Withering Presence": {"skillTypes": ["Chaos", "Persistent"]}, "Hex Support": {"support": True}}
        self.ctx = SimpleNamespace(gems=gems)
        self._groups, self._main, self._rates = groups, main_group, rates
        self.objective = SimpleNamespace()

    def call(self, what, **kw):
        if what == "groups":
            return {"groups": self._groups, "mainSocketGroup": self._main}
        if what == "useRates":
            return {"rates": [r for r in self._rates if r["index"] in kw["indices"]]}
        raise KeyError(what)


def test_chaos_uses_main_and_side_triggered_left_out():
    groups = [{"index": 1, "gems": [{"name": "Essence Drain"}]},
              {"index": 2, "gems": [{"name": "Contagion"}]},
              {"index": 3, "gems": [{"name": "Cast on Critical"}, {"name": "Contagion"}]},
              {"index": 4, "gems": [{"name": "Bonestorm"}]}]
    rates = [{"index": 2, "name": "Contagion", "cooldown": 4.0, "speed": 2.0},
             {"index": 3, "name": "Contagion", "cooldown": 0, "speed": 2.0, "triggered": True}]
    build = _Build(groups, 1, rates)
    uses, how = assumptions.chaos_skill_uses(build, "Essence Drain", 1.2)
    assert uses == pytest.approx(1.2 + 0.25) and "Contagion" in how
    none, how = assumptions.chaos_skill_uses(_Build([{"index": 1, "gems": [{"name": "Bonestorm"}]}], 1, []),
                                             "Bonestorm", 2.0)
    assert none == 0 and "0" in how


def test_a_loss_alone_still_shows_its_note():
    income = recovery.Income()
    recovery.chaos_use_loss_income(income, [LINE], 2000.0, 0.0, 1.0, "1 use/s")
    notes = recovery.note(income)
    assert notes and "Event Horizon" in notes[0]["basis"]
    assert recovery.note(recovery.Income()) == []
