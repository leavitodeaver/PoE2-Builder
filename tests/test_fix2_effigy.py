"""FIX2, U355: Dark Effigy fires one Projectile for each kind of Chaos damage over time Debuff on the boss (ActiveSkills
dark_effigy_projectile). Path of Building counts one more, and asks the BOSS whether Poison is one of them."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models


class Build:
    """A Dark Effigy, and the skills beside it, each kept up all the time."""

    def __init__(self, *skills, **boxes):
        self.held = [{"index": 1, "enabled": True, "skills": [{"name": "Dark Effigy"}, {"name": models.VILE_EFFUSION}]}]
        self.held += [{"index": n, "enabled": True, "skills": [{"name": s}]} for n, s in enumerate(skills, 2)]
        self.boxes, self.objective, self.ctx = boxes, SimpleNamespace(press_scales={}), None

    def groups(self):
        return self.held

    def call(self, name, **args):
        if name == "getConfig":
            return {"input": self.boxes}
        assert name == "useRates"
        return {"rates": [{"name": self.held[args["indices"][0] - 1]["skills"][0]["name"], "speed": 1.0, "duration": 4.0}]}


@pytest.fixture(autouse=True)
def nothing_off(monkeypatch):
    monkeypatch.setattr(assumptions, "pob_disabled", lambda build: set())


def volley(build, pobs):
    """Projectiles a volley, `pobs` being what Path of Building counts (1 + its Debuffs)."""
    mods, _ = assumptions.dark_effigy(build)
    return pobs * (1 + sum(m["value"] for m in mods) / 100)


def test_a_poisoned_boss_and_nothing_else_is_one_projectile():
    assert volley(Build(conditionEnemyPoisoned=True), 2) == pytest.approx(1.0, abs=1e-4)


def test_poison_beside_two_debuff_skills_is_three_not_four():
    assert volley(Build("Essence Drain", "Contagion", conditionEnemyPoisoned=True), 4) == pytest.approx(3.0, abs=1e-4)


def test_poison_on_yourself_brings_no_projectile():
    assert volley(Build("Essence Drain", conditionPoisoned=True), 2) == pytest.approx(1.0, abs=1e-4)
    assert volley(Build("Essence Drain", conditionPoisoned=True, conditionEnemyPoisoned=True), 3) == pytest.approx(2.0, abs=1e-4)


def test_no_debuff_no_projectile():
    assert volley(Build(), 1) == pytest.approx(0.0, abs=1e-4)
