"""(FIX5, U603) Under 1.0 a gas cloud explodes when a Detonator skill hits it, not on an Ignited or burning boss."""
import math

import pytest

from builder.search import assumptions as A
from builder.search import models


class _Build:
    ailment_others, ailment_ground = {}, {}

    def call(self, what, **kw):
        if what == "stats":
            return {"Speed": 1.0, "HitChance": 100, "IgniteChancePerHit": 0, "IgniteDuration": 4.0}
        return {"sets": []}


@pytest.fixture
def asked(monkeypatch):
    """The boss Ignited 60 % of the fight, a burning ground half of it, and Detonators at `asked.rate` a second."""
    a = object.__new__(A.Assumptions)
    a.build, a.rate = _Build(), 0.0
    monkeypatch.setattr(A, "persistent_ground", lambda build, group, name, base, seconds: (seconds, False, 0))
    monkeypatch.setattr(A, "ailment_uptime", lambda read, kind: 0.6)
    monkeypatch.setattr(A.Assumptions, "detonator_rate", lambda self, i: (self.rate, "the build's"))
    monkeypatch.setattr(A.Assumptions, "fire_dot_uptime", lambda self, i: (0.5, 2.0, "a burning ground"))
    monkeypatch.setattr(A.Assumptions, "skill_spot", lambda self, i, name: None)
    monkeypatch.setattr(A.Assumptions, "cloud_stay", lambda self, *args: None)
    monkeypatch.setattr(A.Assumptions, "cloud_born", lambda self, *args: (1.0, ""))
    monkeypatch.setattr(models, "GAS_DETONATOR_ONLY", True)
    monkeypatch.delenv("POE2_RULES", raising=False)
    return a


def test_the_snipers_and_decomposes_clouds_wait_for_a_detonator(asked, monkeypatch):
    for burning in (False, True):
        assert asked.cloud_set_off(0, 8.0, burning)[0] == 0.0
    asked.rate = 0.1
    share, how = asked.cloud_set_off(0, 8.0, True)
    assert share == pytest.approx(1 - math.exp(-0.8)) and "a Detonator skill alone" in how and "Ignited 60%" not in how
    monkeypatch.setattr(models, "GAS_DETONATOR_ONLY", False)
    asked.rate = 0.0
    assert asked.cloud_set_off(0, 8.0)[0] > 0.6  # (as before: the Ignite's share, and more with the ground)
    assert asked.cloud_set_off(0, 8.0, True)[0] > asked.cloud_set_off(0, 8.0)[0]


def test_the_older_rules_keep_the_ignite(asked, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert asked.cloud_set_off(0, 8.0)[0] > 0.6


def test_gas_grenades_cloud_does_not_go_up_on_burning_ground(asked, monkeypatch):
    kw = {"cloud": (6, 6.0), "every_use": ("Impact",), "burning": True, "skill": "Gas Grenade", "base_seconds": 6.0}
    share, how, _ = asked.gas_arrow_share(0, "Explosion", **kw)
    assert share == 0.0 and "only Detonators do" in how
    monkeypatch.setattr(models, "GAS_DETONATOR_ONLY", False)
    assert asked.gas_arrow_share(0, "Explosion", **kw)[0] > 0.3


def test_the_play_names_what_sets_the_cloud_off(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    cloud = {"label": "Poison Cloud", "Speed": 0.5, "PoisonDPS": 40.0, "PoisonStacksMax": 1, "PoisonStackPotential": 1.0, "Duration": 4.0}
    blast = {"label": "Explosion", "Speed": 0.5, "TotalDPS": 200.0}
    play = lambda: models.decompose_model(cloud, blast, 100.0, 0.25, "HOW", False, 0.0)[0]["play"]
    monkeypatch.setattr(models, "GAS_DETONATOR_ONLY", True)
    assert "with a Detonator skill for" in play() and "Burning" not in play()
    monkeypatch.setattr(models, "GAS_DETONATOR_ONLY", False)
    assert "Burning effect (Ignite" in play()
